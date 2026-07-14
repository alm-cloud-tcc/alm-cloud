#!/usr/bin/env bash
# Reproduce the comparative forecasting study (alm.research.forecasting).
#
# It runs entirely off the frozen data snapshot when one is present, so the
# metrics are reproducible; pass --refetch to collect a fresh snapshot first.
# Outputs: CSV tables under backend/qa/forecasting and figures under the
# dissertation's figuras directory.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
PY="$BACKEND_DIR/.venv/bin/python"

cd "$BACKEND_DIR"

if [[ "${1:-}" == "--refetch" ]]; then
    echo "Coletando novo snapshot ao vivo..."
    "$PY" -c "from alm.config import get_settings; get_settings.cache_clear()
from alm.research.forecasting import data
snap = data.fetch_snapshot(); print(data.save_snapshot(snap))"
fi

echo "Executando o estudo de previsão..."
"$PY" -m alm.research.forecasting.experiment
