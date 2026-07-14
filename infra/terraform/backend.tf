# Optional remote state for team / CI Terraform apply.
# 1. Create a bucket: gsutil mb -l southamerica-east1 gs://YOUR_PROJECT_ID-tfstate
# 2. Copy this file to backend.tf and replace the bucket name.
# 3. Run terraform init -migrate-state

terraform {
  backend "gcs" {
    bucket = "alm-cloud-484214-tfstate"
    prefix = "tcc-alm"
  }
}
