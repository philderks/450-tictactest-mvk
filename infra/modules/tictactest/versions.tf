# Gemeinsames Modul fuer staging und prod. Kein provider-Block: das Modul erbt
# den Standard-Provider "aws" (ohne Alias) des jeweiligen Rootmoduls.
terraform {
  required_version = ">= 1.6.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
