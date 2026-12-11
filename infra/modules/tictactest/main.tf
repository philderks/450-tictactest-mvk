locals {
  # Kanonischer Anzeigename je Umgebung (Tags); unabhaengig vom Legacy-Namensstamm.
  name = "tictactest-${var.environment}"

  common_tags = {
    Project     = "TicTacTest"
    Environment = var.environment
  }

  # Leere Liste => kein TCP/22-Ingress (prod). Sonst genau eine /32 (staging).
  ssh_ingress_cidrs = var.ssh_allowed_cidr == null ? [] : [var.ssh_allowed_cidr]

  # description erzwingt bei Aenderung Ersatz: mit SSH bleibt der bisherige Text.
  security_group_description = var.ssh_allowed_cidr == null ? "Public HTTP only; no external SSH ingress" : "SSH access from the approved administration host only"
}

# data liest vorhandene AWS-Objekte; diese Netzressourcen gehoeren nicht uns.
data "aws_vpc" "default" {
  default = true
}

data "aws_subnet" "selected" {
  vpc_id            = data.aws_vpc.default.id
  availability_zone = var.availability_zone
  default_for_az    = true
}

# Eine feste AMI pruefen, statt bei jedem Plan unbemerkt ein neues Image zu waehlen.
data "aws_ami" "server" {
  owners = ["amazon"]

  filter {
    name   = "image-id"
    values = [var.ami_id]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}

# Nur der Public Key geht zu AWS. Der private Schluessel wird nicht von IaC gelesen.
# key_name ist unveraenderlich; staging behaelt deshalb seinen Legacy-Stamm.
resource "aws_key_pair" "ssh" {
  key_name   = "${var.resource_name_prefix}-ssh"
  public_key = file(pathexpand(var.ssh_public_key_path))

  tags = merge(local.common_tags, {
    Name = "${local.name}-ssh"
  })
}

# name und description sind unveraenderlich; Tags sind in-place aenderbar.
resource "aws_security_group" "ssh" {
  name        = "${var.resource_name_prefix}-ssh"
  description = local.security_group_description
  vpc_id      = data.aws_vpc.default.id

  dynamic "ingress" {
    for_each = local.ssh_ingress_cidrs

    content {
      description = "SSH from the administration host"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = [ingress.value]
    }
  }

  # Oeffentliches HTTP nur zum Frontend/Proxy; ttyd bleibt intern.
  ingress {
    description = "Public HTTP for the TicTacTest frontend and console proxy"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Ausgehende Verbindungen fuer Betriebssystem-Updates erlauben.
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, {
    Name = "${local.name}-sg"
  })
}

resource "aws_instance" "server" {
  ami                         = data.aws_ami.server.id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnet.selected.id
  vpc_security_group_ids      = [aws_security_group.ssh.id]
  key_name                    = aws_key_pair.ssh.key_name
  associate_public_ip_address = true
  iam_instance_profile        = data.aws_iam_instance_profile.lab.name

  # AWS-seitiger Terminierungsschutz (prod); kein lifecycle.prevent_destroy.
  disable_api_termination = var.disable_api_termination

  # User-data changes use stop/start, but cloud-init runs this only on first boot.
  user_data                   = local.bootstrap_user_data
  user_data_replace_on_change = false

  # Kleine, verschluesselte Systemdisk; beim Loeschen der Instanz mit entfernen.
  root_block_device {
    volume_size           = 8
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true

    # Tag-Aenderungen an der Systemdisk sind in-place, ohne Ersatz der EC2.
    tags = var.tag_root_volume ? merge(local.common_tags, { Name = "${local.name}-root" }) : null
  }

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  # Standardmodus vermeidet kostenpflichtige Unlimited-Zusatzcredits.
  credit_specification {
    cpu_credits = "standard"
  }

  tags = merge(local.common_tags, {
    Name = local.name
  })
}
