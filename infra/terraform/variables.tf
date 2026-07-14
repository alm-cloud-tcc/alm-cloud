variable "project_id" {
  description = "GCP project that will host the ALM platform."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run, Artifact Registry and Cloud SQL."
  type        = string
  default     = "southamerica-east1"
}

variable "service_prefix" {
  description = "Prefix applied to cloud resources."
  type        = string
  default     = "tcc-alm"
}

variable "backend_image" {
  description = "Container image URI for the FastAPI backend."
  type        = string
}

variable "frontend_image" {
  description = "Container image URI for the Angular/Nginx frontend."
  type        = string
}

variable "job_image" {
  description = "Container image URI for the forecasting Cloud Run Job (research stack)."
  type        = string
}

variable "seed_admin_email" {
  description = "Seed admin email for the initial deployment."
  type        = string
  default     = "admin@example.com"
}

variable "seed_admin_password" {
  description = "Seed admin password for the initial deployment. Change for any shared environment."
  type        = string
  sensitive   = true
}

variable "allow_unauthenticated" {
  description = "Grant public invocation to Cloud Run services."
  type        = bool
  default     = true
}

variable "cors_origins" {
  description = "Origins allowed for direct browser calls to the backend. The cloud frontend normally uses a same-origin Nginx proxy."
  type        = list(string)
  default     = ["http://localhost:8080"]
}

variable "google_client_id" {
  description = "Google OAuth 2.0 Web client ID for Sign in with Google. Public value (not a secret); empty disables Google sign-in."
  type        = string
  default     = ""
}

variable "brapi_token" {
  description = "brapi.dev token for live B3 equity data (real assets). Empty may hit rate limits."
  type        = string
  default     = ""
  sensitive   = true
}
