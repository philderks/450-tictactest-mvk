# Rootmodul STAGING. Nur mit: tofu -chdir=infra/envs/staging ...
# Lokaler State: infra/envs/staging/terraform.tfstate (Standard-Backend "local").
# Bestandsumgebung: uebernimmt den bisherigen State aus infra/ (siehe moved.tf).
terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

# Zugangsdaten bleiben ausserhalb von Git (AWS_PROFILE=tictactest-lab).
provider "aws" {
  region = var.aws_region
}

locals {
  environment = "staging"
}

module "tictactest" {
  source = "../../modules/tictactest"

  environment = local.environment
  # Legacy-Stamm fuer key_name/SG-Name (unveraenderlich, sonst Ersatz der EC2).
  resource_name_prefix = var.instance_name

  availability_zone   = var.availability_zone
  ami_id              = var.ami_id
  instance_type       = var.instance_type
  ssh_public_key_path = var.ssh_public_key_path
  ssh_allowed_cidr    = var.ssh_allowed_cidr

  disable_api_termination = false
  tag_root_volume         = true
}
