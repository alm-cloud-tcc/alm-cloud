#!/usr/bin/env bash
# One-time GCP setup for GitHub Actions CI/CD.
# Requires: gcloud CLI authenticated with Owner/Editor on the project.
#
# Usage:
#   ./.github/scripts/gcp-cicd-setup.sh YOUR_GCP_PROJECT_ID
#
# After running, add the printed JSON key to GitHub secret GCP_SA_KEY.

set -euo pipefail

PROJECT_ID="${1:?Usage: $0 PROJECT_ID}"
REGION="${GCP_REGION:-southamerica-east1}"
REPO="${ARTIFACT_REGISTRY_REPO:-tcc-alm}"
SA_NAME="tcc-alm-github"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
KEY_FILE="$(mktemp)"

cleanup() {
  rm -f "${KEY_FILE}"
}
trap cleanup EXIT

echo "Project: ${PROJECT_ID}"
echo "Region:  ${REGION}"
echo "Repo:    ${REPO}"

gcloud config set project "${PROJECT_ID}"

gcloud services enable \
  artifactregistry.googleapis.com \
  run.googleapis.com \
  sqladmin.googleapis.com \
  secretmanager.googleapis.com \
  iamcredentials.googleapis.com \
  serviceusage.googleapis.com \
  iam.googleapis.com

if ! gcloud iam service-accounts describe "${SA_EMAIL}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${SA_NAME}" \
    --display-name="ALM GitHub Actions"
fi

# Roles needed for Deploy (image push + Cloud Run update) and Terraform apply
# (enable APIs, Cloud SQL, secrets, run SA + IAM bindings).
for role in \
  roles/run.admin \
  roles/artifactregistry.writer \
  roles/iam.serviceAccountUser \
  roles/iam.serviceAccountAdmin \
  roles/cloudsql.admin \
  roles/secretmanager.admin \
  roles/storage.admin \
  roles/serviceusage.serviceUsageAdmin \
  roles/resourcemanager.projectIamAdmin; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="${role}" \
    --quiet >/dev/null
done

if ! gcloud artifacts repositories describe "${REPO}" --location="${REGION}" >/dev/null 2>&1; then
  gcloud artifacts repositories create "${REPO}" \
    --repository-format=docker \
    --location="${REGION}"
fi

gcloud iam service-accounts keys create "${KEY_FILE}" \
  --iam-account="${SA_EMAIL}"

cat <<EOF

Done. Configure GitHub repository settings:

Secrets (Settings → Secrets and variables → Actions):
  GCP_PROJECT_ID              = ${PROJECT_ID}
  GCP_SA_KEY                  = (contents of generated key file)
  TF_VAR_seed_admin_password  = strong admin password for cloud
  TF_VAR_brapi_token          = optional brapi.dev token

Variables (optional overrides):
  GCP_REGION                  = ${REGION}
  ARTIFACT_REGISTRY_REPO      = ${REPO}
  SERVICE_PREFIX              = tcc-alm
  TF_VAR_google_client_id     = optional Google OAuth client ID

Service account key (add to GCP_SA_KEY secret):
EOF

cat "${KEY_FILE}"

cat <<EOF

First deploy:
  1. Push images manually or run the Deploy workflow after CI passes.
  2. Run Actions → Terraform → workflow_dispatch → apply (bootstrap infra).
  3. Subsequent pushes to main deploy automatically via the Deploy workflow.

EOF
