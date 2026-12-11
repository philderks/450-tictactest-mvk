# Rootmodul PROD. Nur mit: tofu -chdir=infra/envs/prod ...
# Lokaler State: infra/envs/prod/terraform.tfstate (Standard-Backend "local").
# Neue Umgebung: kein moved, keine Uebernahme von staging-State.
terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# Zugangsdaten bleiben ausserhalb von Git.
provider "aws" {
  region = var.aws_region
}

locals {
  environment = "prod"
}

module "tictactest" {
  source = "../../modules/tictactest"

  environment          = local.environment
  resource_name_prefix = "tictactest-prod"

  availability_zone   = var.availability_zone
  ami_id              = var.ami_id
  instance_type       = var.instance_type
  ssh_public_key_path = var.ssh_public_key_path
  # Kein externer SSH-Ingress; der eigene Key dient Bootstrap und Notzugriff.
  ssh_allowed_cidr = null

  # AWS-seitiger Schutz gegen versehentliches Terminieren.
  disable_api_termination = true
  # Neue Instanz: vollstaendige Tags auch auf der Systemdisk.
  tag_root_volume = true
}
