provider "google" {
  project = var.project_id
  region  = var.region
}

resource "random_password" "db_password" {
  length  = 24
  special = false
}

resource "random_password" "jwt_secret" {
  length  = 48
  special = false
}

resource "google_project_service" "required" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "run.googleapis.com",
    "sqladmin.googleapis.com",
    "secretmanager.googleapis.com",
    "storage.googleapis.com",
  ])

  project            = var.project_id
  service            = each.key
  disable_on_destroy = false
}

resource "google_service_account" "run" {
  account_id   = "${var.service_prefix}-run"
  display_name = "ALM Cloud Run service account"

  depends_on = [google_project_service.required]
}

resource "google_sql_database_instance" "main" {
  name             = "${var.service_prefix}-postgres"
  database_version = "POSTGRES_16"
  region           = var.region

  # Cheapest viable Cloud SQL shape for demos / free-trial credits.
  # POSTGRES_16+ defaults to ENTERPRISE_PLUS (no shared-core tiers) unless
  # edition is pinned. Cloud SQL is not Always Free — only Cloud Run / Secret
  # Manager / Artifact Registry have meaningful Always Free quotas.
  settings {
    edition           = "ENTERPRISE"
    tier              = "db-f1-micro"
    availability_type = "ZONAL"
    disk_size         = 10
    disk_type         = "PD_HDD"
    disk_autoresize   = false

    backup_configuration {
      enabled = false
    }
  }

  deletion_protection = false

  depends_on = [google_project_service.required]
}

resource "google_sql_database" "alm" {
  name     = "alm"
  instance = google_sql_database_instance.main.name
}

resource "google_sql_user" "alm" {
  name     = "alm"
  instance = google_sql_database_instance.main.name
  password = random_password.db_password.result
}

locals {
  database_url = "postgresql+psycopg2://alm:${random_password.db_password.result}@/alm?host=/cloudsql/${google_sql_database_instance.main.connection_name}"
}

resource "google_secret_manager_secret" "database_url" {
  secret_id = "${var.service_prefix}-database-url"

  replication {
    auto {}
  }

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "database_url" {
  secret      = google_secret_manager_secret.database_url.id
  secret_data = local.database_url
}

resource "google_secret_manager_secret" "jwt_secret" {
  secret_id = "${var.service_prefix}-jwt-secret"

  replication {
    auto {}
  }

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "jwt_secret" {
  secret      = google_secret_manager_secret.jwt_secret.id
  secret_data = random_password.jwt_secret.result
}

resource "google_secret_manager_secret" "seed_admin_password" {
  secret_id = "${var.service_prefix}-seed-admin-password"

  replication {
    auto {}
  }

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "seed_admin_password" {
  secret      = google_secret_manager_secret.seed_admin_password.id
  secret_data = var.seed_admin_password
}

resource "google_secret_manager_secret_iam_member" "run_database_url" {
  secret_id = google_secret_manager_secret.database_url.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

resource "google_secret_manager_secret_iam_member" "run_jwt_secret" {
  secret_id = google_secret_manager_secret.jwt_secret.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

resource "google_secret_manager_secret_iam_member" "run_seed_admin_password" {
  secret_id = google_secret_manager_secret.seed_admin_password.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.run.email}"
}

resource "google_project_iam_member" "run_cloudsql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.run.email}"
}

resource "google_cloud_run_v2_service" "backend" {
  name     = "${var.service_prefix}-backend"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.run.email

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = [google_sql_database_instance.main.connection_name]
      }
    }

    containers {
      image = var.backend_image

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle = true
      }

      ports {
        container_port = 8000
      }

      env {
        name  = "ALM_ENVIRONMENT"
        value = "cloud"
      }

      env {
        name = "ALM_DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.database_url.secret_id
            version = "latest"
          }
        }
      }

      env {
        name = "ALM_SECRET_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.jwt_secret.secret_id
            version = "latest"
          }
        }
      }

      env {
        name  = "ALM_SEED_ADMIN_EMAIL"
        value = var.seed_admin_email
      }

      env {
        name = "ALM_SEED_ADMIN_PASSWORD"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.seed_admin_password.secret_id
            version = "latest"
          }
        }
      }

      env {
        name  = "ALM_CORS_ORIGINS"
        value = jsonencode(var.cors_origins)
      }

      env {
        name  = "ALM_GOOGLE_CLIENT_ID"
        value = var.google_client_id
      }

      env {
        name  = "ALM_BRAPI_TOKEN"
        value = var.brapi_token
      }

      env {
        name  = "ALM_GCP_PROJECT"
        value = var.project_id
      }

      env {
        name  = "ALM_GCP_REGION"
        value = var.region
      }

      env {
        name  = "ALM_FORECAST_BUCKET"
        value = google_storage_bucket.forecast.name
      }

      env {
        name  = "ALM_FORECAST_JOB"
        value = google_cloud_run_v2_job.forecast.name
      }

      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }
    }
  }

  depends_on = [
    google_project_iam_member.run_cloudsql_client,
    google_secret_manager_secret_iam_member.run_database_url,
    google_secret_manager_secret_iam_member.run_jwt_secret,
    google_secret_manager_secret_iam_member.run_seed_admin_password,
  ]
}

resource "google_cloud_run_v2_service" "frontend" {
  name     = "${var.service_prefix}-frontend"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.run.email

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      image = var.frontend_image

      resources {
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
        cpu_idle = true
      }

      ports {
        container_port = 8080
      }

      env {
        name  = "BACKEND_ORIGIN"
        value = google_cloud_run_v2_service.backend.uri
      }
    }
  }
}

resource "google_cloud_run_service_iam_member" "backend_public" {
  count    = var.allow_unauthenticated ? 1 : 0
  location = google_cloud_run_v2_service.backend.location
  project  = var.project_id
  service  = google_cloud_run_v2_service.backend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

resource "google_cloud_run_service_iam_member" "frontend_public" {
  count    = var.allow_unauthenticated ? 1 : 0
  location = google_cloud_run_v2_service.frontend.location
  project  = var.project_id
  service  = google_cloud_run_v2_service.frontend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# --------------------------------------------------------------------------- #
# Forecasting study: shared GCS state + dedicated Cloud Run Job
# --------------------------------------------------------------------------- #
resource "google_storage_bucket" "forecast" {
  name                        = "${var.project_id}-${var.service_prefix}-forecast"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true

  depends_on = [google_project_service.required]
}

resource "google_storage_bucket_iam_member" "run_forecast_object_admin" {
  bucket = google_storage_bucket.forecast.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.run.email}"
}

resource "google_cloud_run_v2_job" "forecast" {
  name                = "${var.service_prefix}-forecast"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.run.email
      timeout         = "900s"
      max_retries     = 1

      containers {
        image = var.job_image

        resources {
          limits = {
            cpu    = "2"
            memory = "4Gi"
          }
        }

        env {
          name  = "ALM_FORECAST_BUCKET"
          value = google_storage_bucket.forecast.name
        }

        env {
          name  = "ALM_GCP_PROJECT"
          value = var.project_id
        }

        env {
          name  = "ALM_GCP_REGION"
          value = var.region
        }

        env {
          name  = "ALM_BRAPI_TOKEN"
          value = var.brapi_token
        }
      }
    }
  }

  depends_on = [
    google_project_service.required,
    google_storage_bucket_iam_member.run_forecast_object_admin,
  ]
}

# The backend service account triggers the job (run.jobs.run) and acts as the
# job's runtime identity (actAs on itself, since job and API share the SA).
resource "google_cloud_run_v2_job_iam_member" "run_invoke_forecast" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.forecast.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.run.email}"
}

resource "google_service_account_iam_member" "run_act_as_self" {
  service_account_id = google_service_account.run.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.run.email}"
}
