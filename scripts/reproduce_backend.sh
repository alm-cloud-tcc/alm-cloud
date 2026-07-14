#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
QA_DIR="${1:-$ROOT_DIR/qa}"

mkdir -p "$QA_DIR"

cd "$BACKEND_DIR"

echo "[1/3] Running numerical and API tests..."
pytest --cov=alm --cov-report=term-missing | tee "$QA_DIR/backend-tests.txt"

echo "[2/3] Capturing migration heads..."
alembic heads | tee "$QA_DIR/alembic-heads.txt"

cat > "$QA_DIR/api-audit-commands.md" <<'EOF'
# API Audit Capture

Start the backend:

```bash
cd backend
uvicorn alm.main:app --port 8000
```

Then capture audit data:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin@example.com&password=admin123" \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -fsS http://localhost:8000/api/v1/health
curl -fsS -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/dashboard/audit-summary
curl -fsS -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/dashboard/runs
```
EOF

echo "[3/3] QA files written to $QA_DIR"
