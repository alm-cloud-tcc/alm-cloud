output "backend_url" {
  description = "Cloud Run backend URL."
  value       = google_cloud_run_v2_service.backend.uri
}

output "frontend_url" {
  description = "Cloud Run frontend URL."
  value       = google_cloud_run_v2_service.frontend.uri
}

output "database_instance_connection_name" {
  description = "Cloud SQL connection name used by Cloud Run."
  value       = google_sql_database_instance.main.connection_name
}

output "health_check_command" {
  description = "Health check command for post-deployment verification."
  value       = "curl -fsS ${google_cloud_run_v2_service.backend.uri}/api/v1/health"
}

output "forecast_job_name" {
  description = "Cloud Run Job that runs the forecasting study."
  value       = google_cloud_run_v2_job.forecast.name
}

output "forecast_bucket" {
  description = "GCS bucket holding the forecasting results and snapshot."
  value       = google_storage_bucket.forecast.name
}
