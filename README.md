# ALM Platform

Integrated **Asset and Liability Management (ALM)** for Brazilian EFPC defined-benefit plans.

## Capabilities

- Public Brazilian market-data ingestion through Bacen SGS, with deterministic
  fallback for offline operation.
- Persisted portfolios, liability cohorts and versioned assumptions.
- Inflation-aware BD liability projections and simplified NTN-B-like assets.
- Interest-rate risk metrics, curve sensitivity, SELIC/adverse scenarios,
  Markowitz portfolio optimization and ALM-native immunization.
- Calculation-run audit trail and client-side PDF export from the reports page.
- Cloud-ready deployment through Docker, Docker Compose and Terraform for GCP
  Cloud Run + Cloud SQL.

## Local Development

Backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest --cov=alm --cov-report=term-missing
uvicorn alm.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run build
npm start
```

Default admin credentials:

- Email: `admin@example.com`
- Password: `admin123`

## Cloud-Like Local Run

```bash
docker compose up --build
```

Open `http://localhost:8080`. The frontend proxies `/api/*` to the backend,
and the backend uses PostgreSQL from the compose stack.

## Typical Workflow

1. Log in with the admin user.
2. Import assumptions from Bacen, or use deterministic fallback mode.
3. Select or create a portfolio, liability cohort and assumption set.
4. Run the dashboard and inspect funding, duration and sensitivity metrics.
5. Run SELIC/adverse scenarios, portfolio optimization and immunization.
6. Generate reports from the Relatórios page (client-side PDF export).
7. Review the audit trail at `/api/v1/dashboard/audit-summary`.

## Quality Assurance

```bash
./scripts/reproduce_backend.sh
```

The script writes backend test output, Alembic migration heads and API audit
commands under `qa/` by default.

## Cloud Deployment

Terraform lives in `infra/terraform`. It provisions:

- Cloud Run backend and frontend services.
- Cloud SQL PostgreSQL.
- Secret Manager entries for database URL, JWT secret and seed password.
- IAM bindings needed for Cloud Run to access Cloud SQL and secrets.

See `infra/terraform/README.md` for the full deployment procedure.

## CI/CD

GitHub Actions workflows in `.github/workflows/`:

| Workflow      | Trigger                          | Purpose                                                         |
| ------------- | -------------------------------- | --------------------------------------------------------------- |
| **CI**        | Push / PR to `main`              | Backend tests, frontend build, Docker build, Terraform validate |
| **Deploy**    | CI success on `main`, or manual  | Build/push images to Artifact Registry, update Cloud Run        |
| **Terraform** | PR (validate), manual plan/apply | Bootstrap or update GCP infrastructure                          |

### One-time setup

```bash
./.github/scripts/gcp-cicd-setup.sh YOUR_GCP_PROJECT_ID
```

Add these GitHub **secrets**:

- `GCP_PROJECT_ID` — GCP project id
- `GCP_SA_KEY` — service account JSON key (from the setup script)
- `TF_VAR_seed_admin_password` — initial admin password for cloud
- `TF_VAR_brapi_token` — optional brapi.dev token

Optional **variables**: `GCP_REGION`, `ARTIFACT_REGISTRY_REPO`, `SERVICE_PREFIX`, `TF_VAR_google_client_id`.

### Deploy flow

1. **Bootstrap** (once): Actions → **Terraform** → Run workflow → `apply`
2. **Routine releases**: merge to `main` → CI passes → **Deploy** runs automatically
3. **Infra changes**: open a PR (Terraform validate runs) → merge → run Terraform `apply` manually if needed

For remote Terraform state in CI, copy `infra/terraform/backend.tf.example` to `backend.tf` and use a GCS bucket.
