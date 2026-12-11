# Einmalige Adressmigration der bisherigen Root-Konfiguration infra/ in das Modul.
# Nur verwaltete Ressourcen; data-Quellen werden neu gelesen (moved ist fuer data
# nicht zulaessig und nicht noetig). Nach erfolgreicher Migration duerfen diese
# Bloecke bleiben; sie sind fuer einen neuen, leeren State wirkungslos.
moved {
  from = aws_key_pair.ssh
  to   = module.tictactest.aws_key_pair.ssh
}

moved {
  from = aws_security_group.ssh
  to   = module.tictactest.aws_security_group.ssh
}

moved {
  from = aws_instance.server
  to   = module.tictactest.aws_instance.server
}

moved {
  from = aws_eip.server
  to   = module.tictactest.aws_eip.server
}

moved {
  from = aws_eip_association.server
  to   = module.tictactest.aws_eip_association.server
}
