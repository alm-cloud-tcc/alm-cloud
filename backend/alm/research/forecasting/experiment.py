"""Orchestration of the comparative forecasting study.

Ties the frozen snapshot to features, temporal splits, models, metrics and
interpretability, for each forecast horizon. Produces reproducible CSV tables
(under ``backend/qa/forecasting``) and figures (under the dissertation's
``figuras`` directory when available). Run with::

    python -m alm.research.forecasting.experiment

A fixed seed makes every stage reproducible from the same snapshot.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from alm.research.forecasting import data as data_mod
from alm.research.forecasting import interpret as interpret_mod
from alm.research.forecasting import metrics as metrics_mod
from alm.research.forecasting import selection as selection_mod
from alm.research.forecasting import store as store_mod
from alm.research.forecasting.features import build_panel, feature_columns, latest_feature_rows
from alm.research.forecasting.models import FoldContext, default_models
from alm.research.forecasting.splits import walk_forward_folds

RESULTS_FILE = "results.json"
STATUS_FILE = "status.json"

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_QA_DIR = _BACKEND_DIR / "qa" / "forecasting"


def _slug(name: str) -> str:
    table = str.maketrans("áâãéêíóôõúüç ", "aaaeeiooouuc_")
    return name.lower().translate(table).replace("(", "").replace(")", "").replace("__", "_")


@dataclass(frozen=True)
class ForecastConfig:
    horizons: tuple[int, ...] = (1, 5)
    n_folds: int = 5
    min_train_frac: float = 0.4
    seed: int = 7
    include_lstm: bool = True
    qa_dir: Path = _QA_DIR
    figures_dir: Path = field(default_factory=lambda: _resolve_figures_dir())


def _resolve_figures_dir() -> Path:
    """Prefer the dissertation figuras/ tree when the monorepo layout is present.

    In the Cloud Run Job image the app lives at ``/app``, so walking up past the
    filesystem root would raise IndexError — fall back to the QA figures dir.
    """
    try:
        docs_figures = _BACKEND_DIR.parents[1] / "tcc-docs" / "TCC LaTeX" / "figuras"
    except IndexError:
        return _QA_DIR / "figures"
    if docs_figures.parent.exists():
        return docs_figures
    return _QA_DIR / "figures"


def _daily_log_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return np.log(prices.astype(float)).diff()


def _run_horizon(
    horizon: int,
    prices: pd.DataFrame,
    macro: pd.DataFrame,
    returns: pd.DataFrame,
    config: ForecastConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (aggregate metrics, per-fold metrics) for one horizon."""
    panel = build_panel(prices, macro, horizon=horizon)
    names = feature_columns()
    unique_dates = np.array(sorted(panel["date"].unique()))
    folds = walk_forward_folds(
        unique_dates, n_folds=config.n_folds, horizon=horizon, min_train_frac=config.min_train_frac
    )
    models = default_models(include_lstm=config.include_lstm)

    pooled: dict[str, list[np.ndarray]] = {m.name: [] for m in models}
    pooled_true: dict[str, list[np.ndarray]] = {m.name: [] for m in models}
    train_times: dict[str, float] = {m.name: 0.0 for m in models}
    infer_times: dict[str, float] = {m.name: 0.0 for m in models}
    per_fold_rows: list[dict] = []

    for fold in folds:
        train_mask = panel["date"].isin(fold.train_dates)
        test_mask = panel["date"].isin(fold.test_dates)
        x_train = panel.loc[train_mask, names].to_numpy(dtype=float)
        y_train = panel.loc[train_mask, "target"].to_numpy(dtype=float)
        x_test = panel.loc[test_mask, names].to_numpy(dtype=float)
        y_test = panel.loc[test_mask, "target"].to_numpy(dtype=float)
        test_pairs = panel.loc[test_mask, ["date", "asset"]].reset_index(drop=True)
        if x_train.shape[0] == 0 or x_test.shape[0] == 0:
            continue
        ctx = FoldContext(
            horizon=horizon, feature_names=names,
            x_train=x_train, y_train=y_train, x_test=x_test,
            test_pairs=test_pairs, returns=returns,
            train_dates=fold.train_dates, test_dates=fold.test_dates, seed=config.seed,
        )
        for model in models:
            try:
                pred = model.predict_fold(ctx)
            except Exception as exc:  # a single model failing must not abort the study
                print(f"    ! {model.name} (h={horizon}, fold {fold.index}): {exc}")
                continue
            train_times[model.name] += pred.train_seconds
            infer_times[model.name] += pred.infer_seconds
            fold_metrics = metrics_mod.compute_all(y_test, pred.values)
            pooled[model.name].append(np.asarray(pred.values, dtype=float))
            pooled_true[model.name].append(y_test)
            per_fold_rows.append(
                {"horizon": horizon, "fold": fold.index, "model": model.name, **fold_metrics.as_dict()}
            )
        print(f"  h={horizon} fold {fold.index}: treino={x_train.shape[0]} teste={x_test.shape[0]}")

    # Aggregate over pooled test predictions.
    agg_rows: list[dict] = []
    naive_pred = (
        np.concatenate(pooled["Ingênuo (passeio aleatório)"])
        if pooled.get("Ingênuo (passeio aleatório)")
        else None
    )
    naive_true = (
        np.concatenate(pooled_true["Ingênuo (passeio aleatório)"])
        if pooled_true.get("Ingênuo (passeio aleatório)")
        else None
    )
    per_fold = pd.DataFrame(per_fold_rows)
    # Robustness: dispersion of RMSE across folds (lower = more stable).
    rmse_std = (
        per_fold.groupby("model")["rmse"].std(ddof=0).to_dict() if not per_fold.empty else {}
    )
    for model in models:
        if not pooled[model.name]:
            continue
        y_pred = np.concatenate(pooled[model.name])
        y_true = np.concatenate(pooled_true[model.name])
        m = metrics_mod.compute_all(y_true, y_pred)
        dm_stat, dm_p = (float("nan"), float("nan"))
        if naive_pred is not None and model.name != "Ingênuo (passeio aleatório)":
            if y_pred.shape == naive_pred.shape:
                dm_stat, dm_p = metrics_mod.diebold_mariano(naive_true, y_pred, naive_pred)
        agg_rows.append(
            {
                "horizon": horizon, "model": model.name, **m.as_dict(),
                "train_seconds": round(train_times[model.name], 4),
                "infer_seconds": round(infer_times[model.name], 4),
                "rmse_std_folds": float(rmse_std.get(model.name, float("nan"))),
                "dm_stat_vs_naive": dm_stat, "dm_pvalue_vs_naive": dm_p,
            }
        )

    agg = pd.DataFrame(agg_rows)
    _plot_rmse_per_fold(per_fold, horizon, config.figures_dir)
    return agg, per_fold


def _plot_rmse_per_fold(per_fold: pd.DataFrame, horizon: int, figures_dir: Path) -> None:
    if per_fold.empty:
        return
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for model, grp in per_fold[per_fold["horizon"] == horizon].groupby("model"):
        grp = grp.sort_values("fold")
        ax.plot(grp["fold"], grp["rmse"], marker="o", label=model)
    ax.set_xlabel("Dobra (walk-forward)")
    ax.set_ylabel("RMSE do retorno")
    ax.legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(figures_dir / f"ml_rmse_por_dobra_h{horizon}.png", dpi=150)
    plt.close(fig)


def _latest_forecast(
    horizon: int,
    prices: pd.DataFrame,
    macro: pd.DataFrame,
    returns: pd.DataFrame,
    config: ForecastConfig,
) -> list[dict]:
    """Genuine forward forecast per asset from the most recent observation.

    Each model is fit on the full labelled panel and predicts the forward return
    for the latest feature row of each asset. The predicted price reconstructs
    the level from the base price. These values are illustrative, not
    investment advice.
    """
    panel = build_panel(prices, macro, horizon=horizon)
    infer = latest_feature_rows(prices, macro, horizon=horizon)
    names = feature_columns()
    all_dates = np.array(sorted(panel["date"].unique()))
    infer_dates = np.array(sorted(infer["date"].unique()))
    test_pairs = infer[["date", "asset"]].reset_index(drop=True)
    ctx = FoldContext(
        horizon=horizon, feature_names=names,
        x_train=panel[names].to_numpy(dtype=float),
        y_train=panel["target"].to_numpy(dtype=float),
        x_test=infer[names].to_numpy(dtype=float),
        test_pairs=test_pairs, returns=returns,
        train_dates=all_dates, test_dates=infer_dates, seed=config.seed,
    )
    rows: list[dict] = []
    base_prices = infer["base_price"].to_numpy(dtype=float)
    for model in default_models(include_lstm=config.include_lstm):
        try:
            preds = model.predict_fold(ctx).values
        except Exception as exc:
            print(f"    ! previsão {model.name} (h={horizon}): {exc}")
            continue
        for i, (_, pair) in enumerate(test_pairs.iterrows()):
            r = float(preds[i])
            base = float(base_prices[i])
            rows.append(
                {
                    "horizon": horizon,
                    "asset": pair["asset"],
                    "base_date": str(pd.Timestamp(pair["date"]).date()),
                    "model": model.name,
                    "predicted_return": r,
                    "base_price": base,
                    "predicted_price": base * float(np.exp(r)),
                }
            )
    return rows


def _write_status(qa_dir: Path, state: str, **extra) -> None:
    qa_dir.mkdir(parents=True, exist_ok=True)
    payload = {"state": state, "updated_at": datetime.now(tz=timezone.utc).isoformat(), **extra}
    (qa_dir / STATUS_FILE).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_experiment(config: ForecastConfig | None = None, *, refetch: bool = False) -> dict:
    config = config or ForecastConfig()
    config.qa_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _run_experiment_inner(config, refetch=refetch)
    except Exception as exc:
        _write_status(data_mod.DATA_DIR, "failed", error=str(exc))
        raise


def _run_experiment_inner(config: ForecastConfig, *, refetch: bool) -> dict:
    # In cloud, reuse a snapshot already in the bucket before deciding to fetch.
    if not refetch and not data_mod.snapshot_exists():
        try:
            store_mod.download_snapshot()
        except Exception as exc:  # non-fatal; fetch path below still applies
            print(f"Snapshot do GCS indisponível ({exc}).")

    if refetch or not data_mod.snapshot_exists():
        print("Coletando snapshot ao vivo...")
        try:
            snapshot = data_mod.fetch_snapshot()
            data_mod.save_snapshot(snapshot)
        except Exception as exc:
            if not data_mod.snapshot_exists():
                raise
            print(f"Coleta falhou ({exc}); usando o snapshot existente.")
            snapshot = data_mod.load_snapshot()
    else:
        snapshot = data_mod.load_snapshot()
        print(f"Snapshot carregado: {snapshot.metadata['price_start']} a {snapshot.metadata['price_end']}")

    prices = snapshot.prices.sort_index()
    returns = _daily_log_returns(prices)

    config.qa_dir.mkdir(parents=True, exist_ok=True)
    all_agg: list[pd.DataFrame] = []
    all_fold: list[pd.DataFrame] = []
    rankings: list[pd.DataFrame] = []
    selections: list[pd.DataFrame] = []
    sensitivities: list[pd.DataFrame] = []
    forecasts: list[dict] = []

    for horizon in config.horizons:
        print(f"== Horizonte {horizon} dia(s) ==")
        agg, per_fold = _run_horizon(horizon, prices, snapshot.macro, returns, config)
        all_agg.append(agg)
        all_fold.append(per_fold)

        panel = build_panel(prices, snapshot.macro, horizon=horizon)
        names = feature_columns()
        x = panel[names].to_numpy(dtype=float)
        y = panel["target"].to_numpy(dtype=float)

        # Feature selection (explicit, reproducible) on the full panel.
        selection = selection_mod.select_features(x, y, names, seed=config.seed).ranking.copy()
        selection.insert(0, "horizon", horizon)
        selections.append(selection)

        # Interpretability: SHAP, permutation, PDP and sensitivity.
        interp = interpret_mod.run_interpretability(
            x, y, names, config.figures_dir, seed=config.seed, horizon_label=f"h{horizon}"
        )
        ranking = interp.ranking.copy()
        ranking.insert(0, "horizon", horizon)
        rankings.append(ranking)
        sensitivity = interp.sensitivity.copy()
        sensitivity.insert(0, "horizon", horizon)
        sensitivities.append(sensitivity)

        # Latest forward forecast per asset (illustrative).
        forecasts.extend(_latest_forecast(horizon, prices, snapshot.macro, returns, config))

    agg_all = pd.concat(all_agg, ignore_index=True)
    fold_all = pd.concat(all_fold, ignore_index=True)
    ranking_all = pd.concat(rankings, ignore_index=True)
    selection_all = pd.concat(selections, ignore_index=True)
    sensitivity_all = pd.concat(sensitivities, ignore_index=True)

    agg_all.to_csv(config.qa_dir / "metrics_aggregate.csv", index=False)
    fold_all.to_csv(config.qa_dir / "metrics_per_fold.csv", index=False)
    ranking_all.to_csv(config.qa_dir / "feature_ranking.csv", index=False)
    selection_all.to_csv(config.qa_dir / "feature_selection.csv", index=False)
    sensitivity_all.to_csv(config.qa_dir / "sensitivity.csv", index=False)

    # Frontend-facing JSON: everything the UI needs in one file. It lives inside
    # the package (next to the snapshot) so it ships in the Docker image and is
    # served without importing any ML library.
    results = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "metadata": snapshot.metadata,
        "horizons": list(config.horizons),
        "aggregate": agg_all.replace({np.nan: None}).to_dict(orient="records"),
        "per_fold": fold_all.replace({np.nan: None}).to_dict(orient="records"),
        "feature_ranking": ranking_all.replace({np.nan: None}).to_dict(orient="records"),
        "feature_selection": selection_all.replace({np.nan: None}).to_dict(orient="records"),
        "sensitivity": sensitivity_all.replace({np.nan: None}).to_dict(orient="records"),
        "latest_forecast": forecasts,
        "figures": sorted(p.name for p in config.figures_dir.glob("ml_*.png")),
    }
    data_mod.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (data_mod.DATA_DIR / RESULTS_FILE).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_status(data_mod.DATA_DIR, "done", generated_at=results["generated_at"])

    # Publish to the shared bucket so the API instance can serve it.
    try:
        store_mod.upload_artifacts(data_mod.DATA_DIR)
    except Exception as exc:  # non-fatal: local artifacts are already written
        print(f"Falha ao enviar artefatos ao GCS ({exc}).")

    print("\nTabela agregada:")
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(agg_all.round(5).to_string(index=False))
    print(f"\nCSVs em: {config.qa_dir}")
    print(f"results.json em: {data_mod.DATA_DIR}")
    print(f"Figuras em: {config.figures_dir}")
    return {
        "aggregate": agg_all,
        "per_fold": fold_all,
        "ranking": ranking_all,
        "latest_forecast": forecasts,
        "metadata": snapshot.metadata,
    }


def main() -> None:
    import sys

    run_experiment(refetch="--refetch" in sys.argv[1:])


if __name__ == "__main__":
    main()
