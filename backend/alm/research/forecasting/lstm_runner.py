"""Standalone LSTM trainer, run as a separate process.

This module is invoked as ``python -m alm.research.forecasting.lstm_runner``
by :class:`~alm.research.forecasting.models.LSTMModel`. It is the only place
that imports torch. Keeping torch out of the parent process avoids the OpenMP
runtime clash with xgboost, which segfaults when both share a process.

Input (``--input`` npz): ``x_train``, ``y_train``, ``x_test`` (already
standardized) and ``feature_names``. The return-lag columns form the temporal
sequence fed to the LSTM; the remaining columns are static inputs concatenated
to the final hidden state. Output (``--output`` npy): the test predictions.
"""

from __future__ import annotations

import argparse

import numpy as np


def _split_columns(feature_names: list[str]) -> tuple[list[int], list[int]]:
    """Order the return-lag columns as a time sequence; keep the rest as static.

    Sequence order is oldest to newest: ret_lag_10, ret_lag_5, ..., ret_lag_1,
    ret_0. Any column not recognised as a return lag becomes a static feature.
    """
    lag_order = ["ret_lag_10", "ret_lag_5", "ret_lag_3", "ret_lag_2", "ret_lag_1", "ret_0"]
    name_to_idx = {n: i for i, n in enumerate(feature_names)}
    seq_idx = [name_to_idx[n] for n in lag_order if n in name_to_idx]
    static_idx = [i for i, n in enumerate(feature_names) if n not in set(lag_order)]
    return seq_idx, static_idx


def _run(input_path: str, output_path: str, seed: int) -> None:
    import time

    import torch
    from torch import nn

    torch.manual_seed(seed)
    np.random.seed(seed)
    # A single thread makes CPU training deterministic across runs (reproducibility).
    torch.set_num_threads(1)

    data = np.load(input_path, allow_pickle=True)
    x_train = data["x_train"].astype("float32")
    y_train = data["y_train"].astype("float32")
    x_test = data["x_test"].astype("float32")
    feature_names = [str(n) for n in data["feature_names"].tolist()]

    seq_idx, static_idx = _split_columns(feature_names)
    seq_len = max(len(seq_idx), 1)
    n_static = len(static_idx)

    def to_seq(x: np.ndarray) -> tuple[torch.Tensor, torch.Tensor]:
        seq = x[:, seq_idx].reshape(x.shape[0], seq_len, 1) if seq_idx else np.zeros((x.shape[0], 1, 1), "float32")
        static = x[:, static_idx] if static_idx else np.zeros((x.shape[0], 0), "float32")
        return torch.from_numpy(seq), torch.from_numpy(static)

    seq_tr, static_tr = to_seq(x_train)
    seq_te, static_te = to_seq(x_test)
    y_tr = torch.from_numpy(y_train).reshape(-1, 1)

    class Net(nn.Module):
        def __init__(self, hidden: int = 16) -> None:
            super().__init__()
            self.lstm = nn.LSTM(input_size=1, hidden_size=hidden, batch_first=True)
            self.head = nn.Sequential(
                nn.Linear(hidden + n_static, 16), nn.ReLU(), nn.Linear(16, 1)
            )

        def forward(self, seq: torch.Tensor, static: torch.Tensor) -> torch.Tensor:
            _, (h_n, _) = self.lstm(seq)
            last = h_n[-1]
            return self.head(torch.cat([last, static], dim=1))

    model = Net()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = nn.MSELoss()

    model.train()
    n = seq_tr.shape[0]
    batch = 256
    generator = torch.Generator().manual_seed(seed)
    t_train = time.perf_counter()
    for _ in range(40):  # epochs
        perm = torch.randperm(n, generator=generator)
        for start in range(0, n, batch):
            idx = perm[start : start + batch]
            optimizer.zero_grad()
            pred = model(seq_tr[idx], static_tr[idx])
            loss = loss_fn(pred, y_tr[idx])
            loss.backward()
            optimizer.step()
    train_seconds = time.perf_counter() - t_train

    model.eval()
    t_infer = time.perf_counter()
    with torch.no_grad():
        preds = model(seq_te, static_te).reshape(-1).numpy()
    infer_seconds = time.perf_counter() - t_infer
    np.savez(
        output_path,
        preds=preds.astype("float64"),
        train_seconds=np.float64(train_seconds),
        infer_seconds=np.float64(infer_seconds),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train an LSTM in an isolated process.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    _run(args.input, args.output, args.seed)


if __name__ == "__main__":
    main()
