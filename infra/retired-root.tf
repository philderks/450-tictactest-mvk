# infra/ ist seit Auftrag 324-2 KEIN aktives Rootmodul mehr.
# Aktive Roots: infra/envs/staging und infra/envs/prod (Modul infra/modules/tictactest).
#
# Schutz: Ohne Ressourcen wuerde ein Plan hier gegen den alten lokalen State
# alle bisherigen Objekte zum Loeschen vorsehen. Diese unerfuellbare
# Versionsanforderung laesst init/plan/apply/destroy in infra/ sofort scheitern.
# Erst entfernen, wenn infra/terraform.tfstate gesichert und migriert ist; auch
# danach als Falsches-Verzeichnis-Schutz behalten.
terraform {
  required_version = "< 0.0.0"
}
