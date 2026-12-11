variable "aws_region" {
  description = "AWS-Region fuer das Learner Lab. Vor einem Wechsel die Lab-Vorgaben pruefen."
  type        = string
  default     = "us-east-1"
}

variable "availability_zone" {
  description = "Zone des bestehenden Standard-Subnetzes; muss zur gewaehlten Region passen."
  type        = string
  default     = "us-east-1a"
}

variable "instance_type" {
  description = "EC2-Typ fuer prod; Groesse konfigurierbar innerhalb burstfaehiger t3-Typen."
  type        = string
  default     = "t3.micro"

  validation {
    condition     = contains(["t3.micro", "t3.small", "t3.medium"], var.instance_type)
    error_message = "Fuer prod sind nur t3.micro, t3.small und t3.medium vorgesehen."
  }
}

variable "ami_id" {
  description = "Vorab gepruefte Amazon-Linux-AMI in der gewaehlten Region."
  type        = string

  validation {
    condition     = can(regex("^ami-([0-9a-f]{8}|[0-9a-f]{17})$", var.ami_id))
    error_message = "ami_id muss eine unveraenderte, gueltig formatierte AMI-ID sein."
  }
}

variable "ssh_public_key_path" {
  description = "Eigener oeffentlicher Ed25519-Schluessel fuer prod (Notzugriff), getrennt von staging."
  type        = string

  validation {
    condition     = can(regex("^ssh-ed25519 ", file(pathexpand(var.ssh_public_key_path))))
    error_message = "Der Pfad muss auf eine lesbare oeffentliche Ed25519-.pub-Datei zeigen, nicht auf den privaten Schluessel."
  }
}
