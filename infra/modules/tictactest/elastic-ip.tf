# Feste Adresse unabhaengig vom Instanz-Start/Stop; eine eigene EIP pro Umgebung.
resource "aws_eip" "server" {
  domain = "vpc"

  tags = merge(local.common_tags, {
    Name = "${local.name}-eip"
  })
}

# Nur die Adresse zuordnen; die bestehende EC2 wird nicht neu erstellt.
# Die Association ist nicht taggbar; Zuordnung ueber getrennten State und IDs.
resource "aws_eip_association" "server" {
  allocation_id       = aws_eip.server.id
  instance_id         = aws_instance.server.id
  allow_reassociation = false
}
