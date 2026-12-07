variable "environment" {
  description = "Zielumgebung; bestimmt Environment- und Name-Tags."
  type        = string

  validation {
    condition     = contains(["staging", "prod"], var.environment)
    error_message = "environment muss staging oder prod sein."
  }
}

variable "resource_name_prefix" {
  description = "Stamm fuer die unveraenderlichen Namen von Key-Pair und Security Group (<prefix>-ssh). Aenderung erzwingt Ersatz."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{0,40}$", var.resource_name_prefix))
    error_message = "resource_name_prefix darf nur Kleinbuchstaben, Ziffern und Bindestriche enthalten."
  }
}

variable "availability_zone" {
  description = "Zone des bestehenden Standard-Subnetzes."
  type        = string
}

variable "ami_id" {
  description = "Vorab gepruefte Amazon-Linux-AMI in der gewaehlten Region."
  type        = string

  validation {
    condition     = can(regex("^ami-([0-9a-f]{8}|[0-9a-f]{17})$", var.ami_id))
    error_message = "ami_id muss eine unveraenderte, gueltig formatierte AMI-ID sein."
  }
}

variable "instance_type" {
  description = "EC2-Typ; die erlaubte Auswahl legt das jeweilige Rootmodul fest."
  type        = string
}

variable "ssh_public_key_path" {
  description = "Pfad zum eigenen oeffentlichen Ed25519-Schluessel ausserhalb des Repositorys."
  type        = string

  validation {
    condition     = can(regex("^ssh-ed25519 ", file(pathexpand(var.ssh_public_key_path))))
    error_message = "Der Pfad muss auf eine lesbare oeffentliche Ed25519-.pub-Datei zeigen, nicht auf den privaten Schluessel."
  }
}

variable "ssh_allowed_cidr" {
  description = "Einzelne IPv4-/32 fuer TCP/22 oder null fuer keinen SSH-Ingress."
  type        = string
  default     = null

  validation {
    condition     = var.ssh_allowed_cidr == null || (can(cidrnetmask(var.ssh_allowed_cidr)) && can(regex("/32$", var.ssh_allowed_cidr)))
    error_message = "SSH muss null sein oder auf genau eine gueltige IPv4-Adresse mit /32 beschraenkt sein."
  }
}

variable "disable_api_termination" {
  description = "AWS-Terminierungsschutz der EC2-Instanz."
  type        = bool
  default     = false
}

variable "tag_root_volume" {
  description = "Systemdisk mit Name/Environment/Project taggen."
  type        = bool
  default     = false
}
