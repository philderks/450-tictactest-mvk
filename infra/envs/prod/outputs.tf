output "environment" {
  description = "Zielumgebung dieses Rootmoduls; vor Deploys gegen das Ziel pruefen."
  value       = local.environment
}

output "aws_region" {
  description = "Region dieses Rootmoduls."
  value       = var.aws_region
}

output "instance_id" {
  description = "ID der von dieser Konfiguration verwalteten Instanz."
  value       = module.tictactest.instance_id
}

output "instance_profile_name" {
  description = "Vorhandenes Learner-Lab-Profil der EC2, keine Zugangsdaten."
  value       = module.tictactest.instance_profile_name
}

output "instance_profile_role" {
  description = "Name der im vorhandenen Profil enthaltenen IAM-Rolle."
  value       = module.tictactest.instance_profile_role
}

output "public_ip" {
  description = "Feste Elastic IPv4 fuer HTTP (kein SSH-Ingress); bleibt bei Stop/Start zugeordnet."
  value       = module.tictactest.public_ip
}

output "elastic_ip_allocation_id" {
  description = "Allocation-ID der von OpenTofu verwalteten festen IPv4."
  value       = module.tictactest.elastic_ip_allocation_id
}

output "frontend_url" {
  description = "Oeffentliche HTTP-Spielseite; noch ohne TLS."
  value       = module.tictactest.frontend_url
}

output "console_url" {
  description = "Web-Konsole hinter dem oeffentlichen HTTP-Proxy."
  value       = module.tictactest.console_url
}

output "backend_version_url" {
  description = "HTTP-Versionsabfrage des ausgewaehlten Release-Jars."
  value       = module.tictactest.backend_version_url
}
