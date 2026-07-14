# Cloud Deployment (GCP)

This Terraform module provisions the ALM platform on Google Cloud:

- Cloud Run service for the FastAPI backend.
- Cloud Run service for the Angular/Nginx frontend.
- Cloud SQL PostgreSQL instance for persisted ALM data.
- Secret Manager entries for the database URL, JWT secret and seed password.
- IAM permissions required for Cloud Run to access Cloud SQL and secrets.

## Prerequisites

1. Authenticate the Google Cloud CLI.
2. Select or create a GCP project with billing enabled.
3. Build and push both container images to a registry reachable by Cloud Run.

Example image build and push flow:

```bash
gcloud auth configure-docker southamerica-east1-docker.pkg.dev

gcloud artifacts repositories create tcc-alm \
  --repository-format=docker \
  --location=southamerica-east1

docker build -t southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/backend:latest ../../backend
docker build -t southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/frontend:latest ../../frontend

docker push southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/backend:latest
docker push southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/frontend:latest
```

## Deploy

Create a local `terraform.tfvars` file:

```hcl
project_id          = "PROJECT_ID"
backend_image       = "southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/backend:latest"
frontend_image      = "southamerica-east1-docker.pkg.dev/PROJECT_ID/tcc-alm/frontend:latest"
seed_admin_password = "change-this-password"

# Optional: enable "Sign in with Google" (see the section below). Leave empty to disable.
google_client_id = "" # e.g. "1234567890-abc.apps.googleusercontent.com"
```

Then run:

```bash
terraform init
terraform plan
terraform apply
```

## Post-Deployment Checks

After deployment, verify the stack:

```bash
terraform output frontend_url
terraform output backend_url
terraform output health_check_command
$(terraform output -raw health_check_command)
```

Also confirm:

- The frontend login page loads.
- The dashboard runs a calculation successfully.
- Cloud Run revision identifiers are recorded.
- The Cloud SQL instance connection name from Terraform output is reachable.

## CI/CD (GitHub Actions)

Automated pipelines live in `.github/workflows/`:

- **ci.yml** — runs on every push/PR: pytest, `npm run build`, Docker image build, `terraform validate`.
- **deploy.yml** — after CI succeeds on `main`: pushes images to Artifact Registry and updates Cloud Run services.
- **terraform.yml** — validates Terraform on infra PRs; manual `plan` / `apply` for bootstrapping or infra changes.

Run the one-time GCP setup script from the repository root:

```bash
./.github/scripts/gcp-cicd-setup.sh PROJECT_ID
```

Configure GitHub secrets (`GCP_PROJECT_ID`, `GCP_SA_KEY`, `TF_VAR_seed_admin_password`, optional `TF_VAR_brapi_token`) as documented in the root `README.md`.

For Terraform state shared between local runs and CI, enable the GCS backend described in `backend.tf.example`.

## Sign in with Google (optional)

Google sign-in is enabled whenever the backend receives a non-empty
`ALM_GOOGLE_CLIENT_ID` (provided here via the `google_client_id` variable). The
client ID is a public value - no client secret is used, since the app verifies
Google **ID tokens** rather than running an authorization-code exchange.

Create the OAuth client in the GCP Console:

1. **APIs & Services → OAuth consent screen**: configure the consent screen
   (External, app name, support email). Add test users if the app stays in
   "Testing".
2. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Web application**.
   - **Authorized JavaScript origins**: add the frontend origin(s), e.g.
     `http://localhost:4200` (dev) and the deployed frontend Cloud Run URL
     (`terraform output frontend_url`). The Google Identity Services button flow
     uses JavaScript origins; **no redirect URI is required**.
3. Copy the generated **Client ID** into `terraform.tfvars` (`google_client_id`)
   and re-run `terraform apply`. For local development, run the backend with
   `ALM_GOOGLE_CLIENT_ID=<client-id>` (the SPA fetches it from `/api/v1/auth/config`).

New accounts created through Google sign-in are provisioned with the `viewer`
role by default (`ALM_GOOGLE_DEFAULT_ROLE`); restrict sign-in to a single email
domain by setting `ALM_GOOGLE_ALLOWED_DOMAIN`.

## Local Cloud-Like Run

From the repository root:

```bash
docker compose up --build
```

Open `http://localhost:8080` and use the default credentials configured in
`docker-compose.yml`.
