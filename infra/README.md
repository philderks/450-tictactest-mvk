# IaC-Grundlage für TicTacTest

## Aktueller Einstieg (seit Auftrag 324-2, 2. Dezember 2026)

**Was:** Zwei Umgebungen aus **einem Modul**, jede mit **eigenem Root und eigenem
lokalem State**. Hintergrund, Variantenvergleich und Belege:
[docs/environments.md, Teil 5](../docs/environments.md#teil-5-umsetzung-324-2--staging-und-prod-als-getrennte-roots);
manueller SSM-Deploy und seine Grenzen:
[docs/deployment.md](../docs/deployment.md#auftrag-324-2-bis-teilaufgabe-3).
Diese Abgabe umfasst 324-2 Teilaufgaben 1–3; die GitHub-Actions-Anbindung (Teil 4) ist
nicht enthalten.

```text
infra/modules/tictactest/   die eigentliche Infrastruktur (EC2, Key, SG, EIP, Bootstrap)
infra/envs/staging/         Root staging  -> eigener terraform.tfstate
infra/envs/prod/            Root prod     -> eigener terraform.tfstate
infra/retired-root.tf       sperrt die alte Root infra/ (jeder tofu-Befehl dort scheitert)
infra/bootstrap/, scripts/  Laufzeit-Dateien und Betriebswerkzeuge (unverändert genutzt)
```

**Regel 1: Nie direkt in `infra/` arbeiten.** Immer `-chdir=infra/envs/staging` oder
`-chdir=infra/envs/prod`. Die Sperre in `infra/` ist Absicht und wird nicht entfernt.

**Regel 2: Das Ziel steht im Pfad. Vor jedem `apply` den Pfad und den Plan lesen.**
Keine Variante (Roots, tfvars, Workspaces) verhindert einen Befehl im falschen
Verzeichnis.

### Erstes Einrichten pro Root

```bash
# Einmal pro Root; lokale Werte ausserhalb von Git, Modus 0600:
cp infra/envs/staging/terraform.tfvars.example infra/envs/staging/terraform.tfvars
chmod 600 infra/envs/staging/terraform.tfvars
# Werte eintragen (AMI, eigener .pub-Pfad, bei staging die Admin-/32). Für prod analog
# mit eigenem Schlüsselpaar; prod hat keine SSH-Freigabe.
```

### Prüfen und planen (verändert nichts in AWS)

```bash
for env in staging prod; do
  tofu -chdir=infra/envs/$env init -input=false
  tofu -chdir=infra/envs/$env validate
done
tofu fmt -check -recursive infra/modules
tofu fmt -check -recursive infra/envs
python3 -B -m unittest discover -s infra/tests -v

# Plan pro Ziel; nur lesend gegen AWS. Ziel ausdrücklich im Pfad:
AWS_PROFILE=tictactest-lab tofu -chdir=infra/envs/staging plan -input=false
AWS_PROFILE=tictactest-lab tofu -chdir=infra/envs/prod plan -input=false
```

### Ändern (nur nach geprüftem gespeichertem Plan)

```bash
umask 077
AWS_PROFILE=tictactest-lab tofu -chdir=infra/envs/staging plan -input=false \
  -out=.terraform/change.tfplan
tofu -chdir=infra/envs/staging show .terraform/change.tfplan
# Lesen: richtiges Ziel? Anzahl add/change/destroy? Steht irgendwo "must be replaced"?
AWS_PROFILE=tictactest-lab tofu -chdir=infra/envs/staging apply -input=false \
  .terraform/change.tfplan
```

Für prod gilt dasselbe mit `infra/envs/prod`, aber nur nach ausdrücklicher Freigabe.
Ein **Löschen** von prod ist hier bewusst nicht als Befehl aufgeführt. Der
EC2-Terminierungsschutz in prod schützt nur die Instanz, nicht EIP, Security Group oder
Key-Pair, und ist kein OpenTofu-`prevent_destroy`.

### State: Migration und Sicherung sind getrennte Dinge

| | Was | Wann |
|---|---|---|
| **Migration** | Einmalig: alter State aus `infra/` nach `infra/envs/staging/`, Adressen per [moved.tf](envs/staging/moved.tf) umbenannt | **Abgeschlossen** am 2. Dezember 2026 (0 add, 4 change nur Tags, 0 destroy, 5 moved) |
| **Sicherung** | Kopie eines States ausserhalb von Git, Modus `0600` | Vor jedem riskanten Schritt; ist ein datierter Nachweis |

**Grenzen:**

- Eine alte Sicherung **nie** über einen gültigen State kopieren: Sie beschreibt
  eventuell gelöschte IDs (staging wurde am 2. Dezember neu aufgebaut).
- Den restlichen alten State in `infra/` nicht als Arbeitsstand verwenden.
- prod hat **keinen** übernommenen State und kein `moved`.
- `moved.tf` darf bleiben; für einen leeren State ist es wirkungslos.

### Werte nach einer Infrastrukturänderung

Nach einem Apply, der ID/IP/URL ändert (z. B. Wiederaufbau), die Werte für den nächsten
manuellen SSM-Lauf erneut aus dem Root des Ziels lesen, etwa
`tofu -chdir=infra/envs/staging output -raw instance_id` bzw. `frontend_url`; welche
Variablen das Skript nutzt, steht in
[docs/deployment.md](../docs/deployment.md#auftrag-324-2-bis-teilaufgabe-3). Ein Abgleich
mit GitHub-Environments gehört zu Teil 4 und ist nicht Teil dieser Abgabe;
`.github/workflows/deploy.yml` nutzt unverändert `learner-lab`.

### Wichtig für die Abschnitte weiter unten

Alles ab «Historie: Webapp-Auftrag 2 und IaC-Grundauftrag» ist **Lernhistorie**. Dort
stehen Befehle mit `tofu -chdir=infra …` und Dateien wie `main.tf`, `variables.tf`,
`elastic-ip.tf`, `instance-profile.tf`, `bootstrap.tf` direkt in `infra/`. Diese Dateien
liegen heute in [modules/tictactest/](modules/tictactest/) bzw. als Beispielwerte in
`envs/*/terraform.tfvars.example`; die Befehle scheitern heute absichtlich an der Sperre.
Nicht durch Umschreiben des Pfads «reparieren».

---

## Historie: Webapp-Auftrag 2 und IaC-Grundauftrag

> Ab hier unverändert der Stand vor 324-2, mit einzelnen Pfadhinweisen in Klammern.

Hier entsteht die Infrastruktur im bestehenden TicTacTest-Repository. Das entspricht
Abschnitt 3 des Auftragsblatts «OpenTofu / Terraform – Erste Cloud-Infrastruktur»
(Version `261025-2975cf8f-DIRTY-c8d191ad`). Die zugehörigen Begriffe und Befehle
behandelt das gleich versionierte Handout für Lernende.

## Roter Faden

1. **Vorbereitung:** Werkzeuge installieren und Git vor lokalen Betriebsdaten schützen.
2. **Zugriff:** temporäre Learner-Lab-Zugangsdaten ausserhalb von Git einrichten;
   Konto, Region und vorhandene Ressourcen zuerst nur lesend prüfen.
3. **Konfiguration:** eine EC2-Instanz der Grössenordnung `micro`, ein eigenes
   SSH-Key-Paar und eine Security Group für SSH beschreiben; SSH auf die tatsächlich
   benötigten Quelladressen beschränken. Einen öffentlichen Endpunkt ausgeben.
4. **Plan und Test:** Konfiguration initialisieren und validieren, Plan gemeinsam
   prüfen, erst nach Freigabe anwenden und echten SSH-Zugriff testen.
5. **Abschluss:** State, Git-Regeln, Kostenkontrolle und den CI/CD-Ausblick erklären;
   Testressourcen nach abgesprochener Freigabe entfernen und das Ergebnis prüfen.

Darauf baut Webapp-Auftrag 2 auf: Die Grundlage für den Betrieb und das manuelle
Deployment der veröffentlichten TicTacTest-Artefakte erweitern. Anwendung und
Infrastruktur bleiben getrennt; ein Release ist keine Infrastruktur-Neuerstellung.

## Nachgewiesener Stand bis Auftrag 3 (historisch)

- Der Nutzer hat das Learner Lab laut eigener Angabe gestartet.
- In der Hermes-Entwicklungsumgebung sind OpenTofu `1.13.9` und AWS CLI `2.41.0`
  installiert; beide Versionsbefehle wurden erfolgreich ausgeführt.
- Der OpenTofu-Download wurde gegen die veröffentlichten SHA-256-Prüfsummen und
  die offiziellen GitHub-Asset-Digests geprüft. Das AWS-CLI-Paket wurde vor der
  Installation mit dem Signaturschlüssel aus der offiziellen AWS-Dokumentation geprüft.
- `infra/.gitignore` schützt lokale Variablen, State, Providerdateien, Plan-Dateien
  und übliche Schlüsseldateien vor versehentlichem Hinzufügen.
- Das Profil `tictactest-lab` wurde vom Nutzer ausserhalb des Repositorys angelegt.
  Der AWS-Ordner hat Modus `0700`, die Zugangsdaten-Datei Modus `0600` und gehört
  dem ausführenden Benutzer. Die Zugangsdaten wurden nicht angezeigt.
- Die reine Identitätsabfrage `sts get-caller-identity` war mit diesem Profil und
  expliziter Region `us-east-1` erfolgreich; AWS meldet eine angenommene
  Learner-Lab-Rolle `voclabs`. Konto-ID und persönliche Sitzungskennung werden
  nicht ins Repository übernommen. Das bestätigt die Anmeldung, nicht sämtliche
  EC2-Berechtigungen oder die erlaubten Regionen.
- Die lesenden EC2-/Netzwerkabfragen in `us-east-1` waren erfolgreich; die
  Ergebnisse und Grenzen stehen im Abschnitt «Lesende Bestandsaufnahme».
- Die erste Konfigurationsbasis besteht aus `main.tf` (Provider und
  Versionsanforderungen) und `variables.tf` (Regionsvariable); heute aufgeteilt auf
  [modules/tictactest/](modules/tictactest/) und die Roots unter `envs/`. `tofu init`,
  `tofu fmt -check` und `tofu validate` waren erfolgreich. Installiert wurde der
  signierte AWS-Provider `6.73.0`; `.terraform.lock.hcl` hält diese Auswahl fest.
- Ein lokaler Konsolentest schlug vor dem Anlegen der Variable mit «undeclared
  input variable» fehl und liefert danach den erwarteten Standard `us-east-1`.
- Datenquellen, Ressourcen und Outputs sind ergänzt. Der erste echte AWS-Plan
  enthielt nur drei Neuerstellungen: Instanz, SSH-Key-Pair und Security Group.
  Der Planchecker bestand mit 21 Prüfungen.
- Ein eigenes Ed25519-Key-Paar wurde lokal ausserhalb des Repositorys erzeugt;
  der private Schlüssel hat Modus `0600` und wird von OpenTofu nicht gelesen.
- Ungültige Eingaben wurden tatsächlich abgewiesen: weltweiter SSH-Zugriff,
  ein grösserer Instanztyp und eine fehlende öffentliche Schlüsseldatei.
- Der Nutzer hat die Anzeige als «Used $0 of $50» präzisiert und das Anwenden
  freigegeben. Nach erneuter Plan-, Konto-, Regions- und SSH-Quellprüfung war
  `apply` erfolgreich: **3 hinzugefügt, 0 geändert, 0 gelöscht**.
- Die AWS-API bestätigt die laufende Instanz, das eigene Key-Pair, die
  eingeschränkte Security Group, die verschlüsselte Systemdisk, IMDSv2 und
  Standard-CPU-Credits. Instanz- und Systemstatus sind jeweils `ok`.
- Echter SSH-Login vom Hermes-Host als `ec2-user` war erfolgreich. Der
  SSH-Hostschlüssel wurde vorher mit dem Fingerprint aus der authentifizierten
  EC2-Konsolenausgabe verglichen. Das System meldet Amazon Linux
  `2023.12.20261117`.
- Ein anschliessender `plan -detailed-exitcode` endete mit Exitcode `0`:
  keine Infrastrukturänderungen. State, lokale Variablen und Plan-Dateien sind
  mit Modus `0600` geschützt und von Git ausgeschlossen.
- Die erste manuelle EC2-Deployment-Etappe ist separat nachgewiesen:
  [TicTacTest v1.1.0 auf EC2](../docs/deployment.md). Die veröffentlichte Webapp
  ist installiert und über den privaten Administrationszugang spielbar; dafür
  wurden weder die Security Group geöffnet noch weitere AWS-Ressourcen erstellt.
- Die feste Adresse aus Auftrag 2, Teil 1 ist am 23. November 2026 ergänzt:
  `elastic-ip.tf` (heute [modules/tictactest/elastic-ip.tf](modules/tictactest/elastic-ip.tf))
  verwaltet eine Elastic IP und ihre Zuordnung zur bestehenden Instanz. Die EC2 wurde nicht ersetzt; ein anschliessender Plan ist ein No-op.
  `public_ip` liefert jetzt die Elastic IP, `elastic_ip_allocation_id` ihre ID.
- Nach ausdrücklicher Freigabe ist auch der HTTP-Zugang öffentlich: nginx
  lauscht auf Port 80, ttyd und der Administrationslistener bleiben auf Loopback.
  Nur TCP/80 wurde zusätzlich in derselben Security Group erlaubt; SSH bleibt
  auf den Administrationshost beschränkt. `frontend_url`, `console_url` und
  `backend_version_url` liefern die öffentlichen HTTP-Adressen. TLS ist offen.
- Das vorhandene `LabInstanceProfile` mit `LabRole` ist über eine `data`-Quelle
  eingebunden und der bestehenden EC2 in-place zugeordnet. Ein echter STS-Aufruf
  auf der EC2 bestätigt ihre Rollenidentität bei deaktivierten lokalen
  Credential-Dateien; keine Access Keys wurden auf den Server kopiert.
- Die Erststarteinrichtung ist jetzt als versionsunabhängige User Data aus
  genau vier Runtime-Dateien beschrieben. Ein echter frischer EC2-Start hat
  die gepinnten Pakete, den Dienstbenutzer und beide aktivierten Units ohne
  manuelles Runtime-Setup eingerichtet; die App-Version bleibt eine Deploymentwahl.
- **Webapp-Auftrag 2 ist technisch abgeschlossen:** zwei Releases manuell,
  Release B `1.2.0` auf derselben EC2 ohne Apply und mit No-op-Folgeplan;
  tatsächlicher Sessionwechsel, Dienstabsturz, Konfigurationsänderung und
  gesondert freigegebener vollständiger destroy/apply-Test sind dokumentiert.
  Nach dem Wiederaufbau läuft derselbe unveränderte Release auch nach erneutem
  Boot automatisch. Die aktuelle EIP/URL kommt aus den Outputs, nicht aus alten
  Screenshots oder Quellcodewerten. [Befehle, Reflexion und Abnahme](../docs/deployment.md#abschliessende-abnahme-auftrag-2).
- Der Löschtest entfernte nur die fünf eigenen Ressourcen; Standardnetz und
  `LabInstanceProfile`/`LabRole` blieben erhalten. Die früheren IDs sind ungültig;
  eine alte State-Sicherung darf den neuen gültigen State nicht überschreiben.
- **Kosten:** Für Auftrag 3 laufen wieder eine micro-Instanz und ihre EIP.
  Das ist kein endgültiges Aufräumen nach Kursende. Das aktuelle Lab-Budget ist
  nicht gemessen; die frühere Angabe «Used $0 of $50» ist keine heutige Messung.
  Die Deploymentautomatisierung aus Auftrag 3 und optionale S3-Protokolle sind
  noch nicht implementiert. Der lokale Split-Deployer/Smokeclient ist mit echten
  Release-JARs und isolierten Prozessen geprüft; die laufende EC2 wurde dafür
  nicht umgestellt. Vor Nutzung des aktuellen Deployercodes die gesonderte
  [Split-Vorbereitung und Migrationsgrenze](../docs/deployment.md#13-lokaler-split-deployer--24-november-2026)
  beachten; die historischen Auftrag-2-Befehle sind keine Live-Migrationsanleitung.

## Auftrag 2, Teil 1: feste Adresse — 23. November 2026

Beim nächsten Start der Lab-Instanz war die automatisch zugeteilte öffentliche
IPv4 anders. Die Dienste und das unveränderte Release `1.1.0` liefen bereits
wieder, aber der private SSH-Tunnel zeigte noch auf die vorherige Adresse.

Diese kleine Erweiterung behebt die wechselnde Zieladresse:

- `aws_eip.server` reserviert eine IPv4 im VPC-Bereich des Kontos.
- `aws_eip_association.server` ordnet sie der bestehenden `aws_instance.server`
  zu. `allow_reassociation = false` verhindert eine unbeabsichtigte Übernahme
  einer bereits anders zugeordneten Adresse.
- `public_ip` bezieht seinen Wert jetzt aus `aws_eip.server.public_ip` und
  hängt zusätzlich von der abgeschlossenen Zuordnung ab.
- `elastic_ip_allocation_id` liefert die Allocation-ID für Diagnose und Betrieb.

Instanz, AMI, Disk, SSH-Key und Security Group wurden dabei nicht geändert.
`associate_public_ip_address` an der bestehenden Instanz wurde bewusst nicht
umgestellt; ein unnötiger Instanzersatz wäre kein akzeptabler Weg zur festen IP.
In dieser EIP-Etappe blieben die Listener auf Loopback und der Browserzugang
noch privat. Der danach freigegebene öffentliche HTTP-Schritt ist unten und
in `docs/deployment.md` separat dokumentiert.

Vom Repository-Hauptverzeichnis wurden diese Schritte tatsächlich ausgeführt:

```bash
tofu -chdir=infra fmt -check
tofu -chdir=infra validate
python3 -B -m unittest discover -s infra/tests -v

# Plan und JSON bleiben unter dem ignorierten Provider-/Arbeitsverzeichnis.
umask 077
AWS_PROFILE=tictactest-lab tofu -chdir=infra plan -input=false \
  -out=.terraform/elastic-ip.tfplan
tofu -chdir=infra show -json .terraform/elastic-ip.tfplan \
  > infra/.terraform/elastic-ip-plan.json

# Erst nach Prüfung: nur EIP und Zuordnung neu, bisherige Ressourcen alle no-op.
AWS_PROFILE=tictactest-lab tofu -chdir=infra apply -input=false \
  .terraform/elastic-ip.tfplan
tofu -chdir=infra output -raw public_ip
tofu -chdir=infra output -raw elastic_ip_allocation_id
AWS_PROFILE=tictactest-lab tofu -chdir=infra plan -input=false -detailed-exitcode
```

Ergebnis: **2 hinzugefügt, 0 geändert, 0 gelöscht**; der anschliessende Plan
endete mit Exitcode `0`. AWS bestätigt die Zuordnung zur selben Instanz und
Netzwerkschnittstelle. SSH wurde gegen den schon vertrauten Hostschlüssel
geprüft, der Tunnel auf die feste Adresse umgestellt und danach eine vollständige
Browserpartie gewonnen. Beide Versionen bleiben `1.1.0`, der Jar-Hash unverändert.
Alle 20 lokalen Infrastruktur-/Runtime-Tests bestanden.

Der ursprüngliche `tests/check_plan.py` ist weiterhin ein historischer Checker
für den **ersten Drei-Ressourcen-Plan** des Grundauftrags. Nicht auf diesen
EIP-Erweiterungsplan oder auf einen No-op anwenden; beim EIP-Plan wurden die
beiden Creates und alle drei bestehenden No-op-Ressourcen separat aus dem
realen Plan-JSON geprüft.

Vor dem Apply wurde der State ausserhalb von Git mit Modus `0600` gesichert;
nach erfolgreicher Prüfung wurde auch die aktuelle Momentaufnahme aktualisiert.
Konkrete IPs, Allocation-/Association-IDs, Plan-JSON und Nachweise bleiben in
lokalen Betriebsdateien, nicht im öffentlichen Quellcode.

**Lebenszyklus und Kosten:** Eine Elastic IP bleibt beim normalen Stop/Start
reserviert und zugeordnet. Ein erneuter Lab-Session-Wechsel mit dieser EIP wurde
noch nicht als eigenes Experiment durchgeführt. Wird die EIP freigegeben oder
mit `tofu destroy` gelöscht, ist dieselbe Adresse bei einem späteren Apply nicht
garantiert. Öffentliche IPv4-Adressen sind kostenpflichtig, auch wenn die
zugeordnete Instanz gestoppt ist; die Reservierung später ausdrücklich mit
aufräumen. Kein Stop/Start- oder Destroy-Experiment wurde hier vorweggenommen.

Referenzen: AWS EC2 User Guide, «Elastic IP addresses» und «Amazon VPC pricing»:
<https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/elastic-ip-addresses-eip.html>,
<https://aws.amazon.com/vpc/pricing/>.

## Auftrag 2: öffentlicher HTTP-Zugang — 23. November 2026

Nach ausdrücklicher Zustimmung zum öffentlichen, unverschlüsselten Zugriff wurde
nur die bestehende Security Group in-place um **IPv4 TCP/80 von `0.0.0.0/0`**
ergänzt. Der historische Ressourcen-/Gruppenname mit `ssh` und die bisherige
Beschreibung bleiben erhalten, damit keine unnötige Ersatzressource entsteht.
Die tatsächlichen einzelnen Port-Regeln sind massgeblich: SSH bleibt auf die
Administrations-IP beschränkt; Port 7681, 8080 und 443 sind nicht freigegeben.

`bootstrap/nginx.conf` lauscht zusätzlich auf `0.0.0.0:80`. Das statische Frontend,
die Versionsabfrage und der WebSocket-Proxy bleiben im selben Origin. Der
bisherige private Listener `127.0.0.1:8080` bleibt für Administration erhalten,
ttyd weiterhin nur auf `127.0.0.1:7681`.

Der Webdienst bleibt `User=tictactest`. Nur diese Unit erhält
`CapabilityBoundingSet=CAP_NET_BIND_SERVICE` und
`AmbientCapabilities=CAP_NET_BIND_SERVICE`, damit Port 80 ohne root-Prozess
gebunden werden kann. `NoNewPrivileges` und das übrige Hardening bleiben aktiv;
die Java-/ttyd-Unit erhält diese Capability ausdrücklich nicht.

Der aktuelle Deployment-Healthcheck heisst `check_application_listeners` und
erwartet exakt den öffentlichen HTTP-Listener plus die beiden privaten
Listener. Er akzeptiert insbesondere keine öffentliche ttyd-/Admin-Bindung.

Der geprüfte gespeicherte Plan unter `.terraform/public-http.tfplan` wurde
angewendet: **0 hinzugefügt, 1 geändert, 0 gelöscht**. Alle anderen verwalteten
Ressourcen blieben unverändert. AWS-Regeln, tatsächliche Listener, Dienst-UID und
effektive Capability wurden danach zurückgelesen. Von ausserhalb der EC2 waren
Port 80 und beide Versionen erreichbar, 7681/8080 nicht; interne Release-/Config-
Pfade lieferten 404. Eine vollständige Partie im isolierten Chromium über die
öffentliche HTTP-Adresse endete mit einem CROSS-Sieg. Der nachfolgende Plan
ist ein No-op; 21 lokale Infrastruktur-/Runtime-Tests bestanden.

Die manuellen Installations- und Apply-Befehle stehen in `docs/deployment.md`.
Die bestehende EC2, Elastic IP, Release-Version und private HTTPS-Vorschau
wurden nicht ersetzt. Keine S3-, IAM-, TLS- oder Deployment-Pipeline-Änderung
ist in diesem Schritt enthalten. Damals blieben auch das Instance Profile,
die Erstkonfiguration über IaC, der zweite Release und die übrigen
Robustheitsexperimente offen. Der Profil-Schritt folgt im nächsten Abschnitt.

## Auftrag 2: vorhandenes Instance Profile — 23. November 2026

**Rolle und Profil sind nicht dasselbe:** Die vorhandene `LabRole` bestimmt die
AWS-Berechtigungen. Das ebenfalls vorhandene `LabInstanceProfile` verbindet
diese Rolle mit EC2. `instance-profile.tf` (heute
[modules/tictactest/instance-profile.tf](modules/tictactest/instance-profile.tf)) liest das Profil als
`data.aws_iam_instance_profile.lab`; `aws_instance.server.iam_instance_profile`
referenziert dessen Namen. Es werden keine IAM-Rollen, Policies oder Profile
erstellt oder verändert. Das Lab bleibt für ihre Verwaltung verantwortlich.

Neue Outputs `instance_profile_name` und `instance_profile_role` enthalten nur
die Namen, keine Schlüssel oder Tokens. Die Anwendungsversion und der private
SSH-Schlüssel haben mit diesen AWS-Berechtigungen nichts zu tun.

Nach fehlgeschlagenem Offline-Vertragstest vor der Implementierung bestanden
alle 22 Infrastruktur-/Runtime-Tests, `tofu fmt -check` und `tofu validate`.
Der gespeicherte echte Plan wurde separat aus seinem JSON geprüft: ausschliesslich
`iam_instance_profile` an derselben EC2 ändert sich; alle anderen Ressourcen
bleiben No-op. Keine Ersetzung, keine Änderung an Disk, Netzwerk oder Elastic IP.

Der genehmigte Apply ergab **0 hinzugefügt, 1 geändert, 0 gelöscht**. AWS meldet
die Zuordnung als `associated`. Danach wurde auf der EC2 tatsächlich
`sts get-caller-identity` ausgeführt: AWS-Umgebungs-Credentials wurden aus dem
Testprozess entfernt und Shared-/Config-Dateien auf `/dev/null` gesetzt. Die
zurückgegebene Rollenidentität entspricht `LabRole` mit der Instanz als Session.
Der AWS-Client bezog die temporären Credentials automatisch über die
Instanzmetadaten; wir haben sie weder angezeigt noch als Dateien hinterlegt.

Boot-ID, Dienst-PIDs, Jar-SHA-256 und öffentliche IP waren vor/nach dem Apply
gleich. Beide Versionen bleiben `1.1.0`; eine vollständige Browserpartie über
die öffentliche HTTP-Adresse wurde erneut gewonnen. Der anschliessende Plan
endet mit Exitcode `0`, keine Änderungen. Betriebsnachweise und gesicherter
State liegen ausserhalb von Git. Befehle zum Nachvollziehen stehen in
`docs/deployment.md`.

**Grenze des Nachweises:** STS bestätigt die Identität, nicht beliebige S3-,
SSM- oder sonstige AWS-Berechtigungen. Die Rechte stammen aus der vorgegebenen
LabRole und wurden nicht erweitert. Ein kompromittierter Prozess auf der EC2
könnte gegebenenfalls ebenfalls Rollen-Credentials beziehen; ein Instance
Profile ersetzt nicht die weitere Absicherung des öffentlichen Diensts.

Automatische Ersteinrichtung durch IaC, Release B und die übrigen
Robustheitsexperimente bleiben weiter offen. Kein cloud-init-, S3-, SSM-, TLS-
oder weiterer Deployment-Schritt wurde nebenbei implementiert.

## Erste Konfigurationsbasis: Provider und Variable

Dieser erste Lernschritt gehörte zu Abschnitt 3 des IaC-Auftrags. Seine
Konfiguration beschrieb zunächst nur das Provider-Plugin und die Region.
Die später ergänzten Ressourcen stehen im folgenden Abschnitt.

Heute: Provider-Block und Region in `envs/<ziel>/main.tf` bzw. `variables.tf`,
Lockdatei je Root als `envs/<ziel>/.terraform.lock.hcl`.

- `main.tf`: `required_providers` wählt `hashicorp/aws` in Version `6.x`;
  `provider "aws"` erhält die Region über `var.aws_region`. Der Block
  `terraform` heisst auch bei OpenTofu so und enthält die Versionsanforderungen.
- `variables.tf`: deklariert `aws_region` als Zeichenkette mit dem Standard
  `us-east-1`. Die Variable ist die Eingabe; `var.aws_region` liest ihren Wert.
- `.terraform.lock.hcl`: von OpenTofu erzeugte, versionierbare Provider-Lockdatei,
  keine Zugangsdaten-Datei und kein Infrastruktur-State.

Aus dem Repository-Hauptverzeichnis wurden erfolgreich ausgeführt:

```bash
tofu -chdir=infra init -input=false
tofu -chdir=infra fmt -check
tofu -chdir=infra validate
printf 'var.aws_region\n' | tofu -chdir=infra console
```

`init` lädt das Plugin und bereitet in dieser Konfiguration den lokalen
Arbeitsbereich vor. `validate` prüft die Konfiguration; es ist kein Nachweis
für AWS-Schreibrechte, erreichbare Instanzen oder einen vollständigen Auftrag.
`console` wertete hier nur die lokale Regionsvariable aus. Keine dieser Prüfungen
erstellte eine EC2-Instanz. In diesem ersten Lernschritt wurde noch kein Plan
ausgeführt; der echte Ressourcenplan folgte erst nach der Konfiguration unten.

Für spätere AWS-Abfragen mit OpenTofu das Profil ohne Geheimnisse im Code wählen,
zum Beispiel mit `AWS_PROFILE=tictactest-lab` vor dem jeweiligen Befehl. Die
Zugangsdaten bleiben in der vom Nutzer gepflegten Datei ausserhalb von Git.

## Ressourcen und erster echter Plan

Dieser zweite Konfigurationsschritt gehört ebenfalls zu Abschnitt 3 des
IaC-Grundauftrags, noch nicht zum Deployment der Webapp.

| HCL-Block | Bedeutung |
| --- | --- |
| `data.aws_vpc.default` | Vorhandene Standard-VPC lesen, nicht erstellen oder übernehmen. |
| `data.aws_subnet.selected` | Vorhandenes Standard-Subnetz in der gewählten Zone lesen. |
| `data.aws_ami.server` | Die feste AMI-ID gegen ein Amazon-Abbild für `x86_64` prüfen. |
| `aws_key_pair.ssh` | Nur den öffentlichen Teil des eigenen Schlüssels bei AWS registrieren. |
| `aws_security_group.ssh` | Eingehend ausschliesslich TCP/22 von einer IPv4-Adresse mit `/32` erlauben. |
| `aws_instance.server` | Eine `t3.micro` mit diesen Netzwerk- und SSH-Einstellungen beschreiben. |
| `output.public_ip` / `output.instance_id` | Nach Erstellung Adresse und Instanz-ID ausgeben. |

Die Instanz referenziert Security Group und Key-Pair. Dadurch erkennt OpenTofu
die Abhängigkeiten selbst; die Reihenfolge der Blöcke im Text ist nicht die
Ausführungsreihenfolge.

### Lokale Werte und SSH

`terraform.tfvars.example` (heute je Root unter
[envs/staging/](envs/staging/terraform.tfvars.example) bzw.
[envs/prod/](envs/prod/terraform.tfvars.example)) enthält bereinigte Beispielwerte.
`terraform.tfvars` enthält die tatsächlichen lokalen Werte, hat Modus `0600` und wird von Git
ignoriert. Die Dokumentationsadresse im Beispiel muss durch die echte öffentliche
Adresse des SSH-Clients ersetzt werden. Aktuell ist nur der Hermes-Host als
SSH-Quelle vorgesehen; der persönliche Rechner ist nicht zusätzlich freigegeben.

Das eigene Schlüsselpaar liegt auf dem Hermes-Host unter
`~/.ssh/tictactest_lab_ed25519` und der zugehörigen `.pub`-Datei. Es wurde ohne
Passphrase für den automatisierten Test erzeugt; Dateirechte schützen den
privaten Schlüssel. Nur die `.pub`-Datei wird von der Konfiguration gelesen.
Keine `tls_private_key`-Ressource verwenden, die den privaten Schlüssel in den
OpenTofu-State schreiben würde. Das vorhandene Lab-Key-Pair `vockey` bleibt
unverändert.

### Erster geprüfter Erstellungsplan

Im Repository-Hauptverzeichnis:

```bash
tofu -chdir=infra fmt -check
tofu -chdir=infra validate
AWS_PROFILE=tictactest-lab tofu -chdir=infra plan -input=false -out=.terraform/iac.tfplan
tofu -chdir=infra show -json .terraform/iac.tfplan > infra/.terraform/iac-plan.json
python3 infra/tests/check_plan.py infra/.terraform/iac-plan.json
```

Tatsächlich beobachtet: **3 erstellen, 0 ändern, 0 löschen**. Der Checker wurde
zuerst gegen den noch leeren Basisplan ausgeführt und scheiterte erwartungsgemäss
an den fehlenden Ressourcen. Nach Ergänzung bestand der echte Plan 21 Prüfungen.
Ein eigener Prüfskriptfehler wurde anhand des realen JSON-Formats korrigiert:
bereits gelesene Datenquellen stehen hier im `prior_state`, neue verwaltete
Ressourcen im `planned_values`.

Die Instanz hat eine verschlüsselte 8-GiB-`gp3`-Systemdisk, die mit der Instanz
gelöscht werden soll, und verlangt IMDSv2. CPU-Credits stehen auf `standard`,
nicht `unlimited`. Ausgehende Verbindungen sind erlaubt; die einzige eingehende
Regel ist SSH von der vorgesehenen Einzeladresse. Es gibt weder HTTP-Freigabe
noch installierte TicTacTest-Dienste. Eine öffentliche IP wird bei Erstellung
zugewiesen, ist hier aber noch nicht mit einer Elastic IP dauerhaft festgelegt.

Ein erfolgreicher Plan beweist noch keinen erfolgreichen Start oder SSH-Zugriff.
Vor `apply` sind Lab-Budget und Nutzerfreigabe erforderlich. Bei abgelaufenen
Zugangsdaten, geänderten Eingaben, geändertem SSH-Quellnetz oder einem späteren
Zeitpunkt den Plan erneut prüfen, statt einen alten Plan blind anzuwenden.

### Nachgewiesene Erstellung und SSH-Verbindung

Nach der Budgetklärung und Freigabe wurde der frisch geprüfte gespeicherte Plan
mit `AWS_PROFILE=tictactest-lab` angewendet. AWS-API-Abfragen lasen anschliessend
die konkret erstellte Instanz, Security Group, das Key-Pair und die Systemdisk
zurück. Beobachtet wurden:

- Instanz: `running`, `t3.micro`, das vorgesehene Amazon-Linux-Abbild und das
  eigene Key-Pair; Instanz- und Systemstatus jeweils `ok`.
- Firewall: eingehend nur TCP/22 von der vorgesehenen IPv4-Einzeladresse;
  kein HTTP und keine zusätzliche IPv6-, Gruppen- oder Prefix-List-Freigabe.
- Systemdisk: 8 GiB, `gp3`, verschlüsselt, an die richtige Instanz angehängt;
  `DeleteOnTermination` ist aktiv.
- Instanzmetadaten verlangen Tokens; CPU-Credits stehen auf `standard`.
- Die Netzverbindung per SSH funktioniert tatsächlich als `ec2-user`;
  `uname -sr` meldet `Linux 6.18.62-127.179.amzn2023.x86_64`.

Vor dem ersten Login wurde der Ed25519-Hostschlüssel aus `ssh-keyscan` nicht
blind akzeptiert, sondern sein SHA-256-Fingerprint mit der über die AWS-API
gelesenen EC2-Bootausgabe verglichen. Der übereinstimmende Schlüssel liegt in
`~/.local/share/tictactest-iac/known_hosts`, ausserhalb von Git. Der Login lief
mit `StrictHostKeyChecking=yes`, `IdentitiesOnly=yes` und `BatchMode=yes`.

Ein erneuter Login ist **auf dem Hermes-Host** aus dem Repository möglich:

```bash
host="$(tofu -chdir=infra output -raw public_ip)"
ssh -i "$HOME/.ssh/tictactest_lab_ed25519" \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$HOME/.local/share/tictactest-iac/known_hosts" \
  "ec2-user@$host"
```

Dieser Schlüssel und die erlaubte Quell-IP sind nicht automatisch auf dem
persönlichen Rechner vorhanden. Bei geänderter öffentlicher Server-IP muss die
Hostschlüsselzuordnung erneut sicher geprüft werden.

Zur Wiederholbarkeitsprüfung wurde danach ausgeführt:

```bash
AWS_PROFILE=tictactest-lab tofu -chdir=infra plan -input=false -detailed-exitcode
```

Ergebnis: Exitcode `0`, keine Änderungen. Den Checker für den ersten
Erstellungsplan nicht auf einen späteren No-op-, Änderungs- oder Löschplan
anwenden: Er erwartet absichtlich genau die drei erstmaligen Neuerstellungen.

### Was der State jetzt bedeutet

(Heute liegt je ein State in `envs/staging/` und `envs/prod/`; die Adresse lautet dort
`module.tictactest.aws_instance.server`.)

`terraform.tfstate` verknüpft die HCL-Adressen wie `aws_instance.server` mit den
echten AWS-Objekten. Dadurch kann OpenTofu beim nächsten Plan dieselben Objekte
wiedererkennen, statt erneut einen Server anzulegen. Der State ist keine
Anmeldedatei und nicht die Provider-Lockdatei; er enthält aber interne
Laufzeitinformationen und muss geschützt, gesichert und aus Git herausgehalten
werden. Vorhandenen State nicht als vermeintlichen Build-Abfall löschen. Eine
byteidentische Sicherung des aktuellen State wurde mit Modus `0600` unter
`~/.local/share/tictactest-iac/terraform.tfstate` ausserhalb des Repositorys
angelegt; sie ist eine Momentaufnahme, kein automatisch aktuelles Backup.

Dieser Abschnitt beschreibt den ersten Apply. Der damals offene Löschtest ist
inzwischen im [Wiederaufbau-Nachweis](../docs/deployment.md#vollständig-löschen-und-wieder-aufbauen--23-november-2026)
tatsächlich durchgeführt; danach wurden die Ressourcen für Auftrag 3 neu erstellt.
Für Kostenkontrolle weiterhin klein dimensionieren, das aktuelle Lab-Budget
beobachten und nach Kursende mit Freigabe vollständig entfernen. Eine reine
SSH-Abmeldung beendet den Server nicht.

## Historische lesende Bestandsaufnahme vor der Konfiguration

Mit dem Profil `tictactest-lab` wurden die AWS-APIs tatsächlich abgefragt:

| Prüfung | Beobachtung | Bedeutung für die nächste Etappe |
| --- | --- | --- |
| VPC | Eine verfügbare Standard-VPC ist vorhanden. | Das bestehende Netz verwenden, nicht neu erstellen. |
| Subnetze und Routing | Verfügbare Subnetze mit automatischer öffentlicher IPv4-Zuweisung; die Haupt-Routentabelle hat eine aktive Standardroute zum angeschlossenen Internet Gateway. | Die Netzwerkgrundlage für einen öffentlichen SSH-Endpunkt ist vorhanden; eine konkrete Verbindung ist noch nicht getestet. |
| Instanztypen | `t2.micro` und `t3.micro` werden in der Region angeboten; `t3.micro` auch in `us-east-1a`. | `t3.micro` ist der vorgesehene kleine Instanztyp. Das Angebot ist keine Zusage für freie Kapazität oder die Berechtigung zum Starten. |
| Betriebssystem-Abbild | Der öffentliche AWS-SSM-Parameter für Amazon Linux 2023 liefert `ami-00f43ee0e98d52529`; EC2 bestätigt ein verfügbares Amazon-Abbild mit `x86_64`, EBS-Root und HVM. | Eine echte passende AMI wurde gefunden, nicht die Platzhalter-AMI aus dem Handout übernommen. |
| Vorhandene Instanzen | Die Abfrage nach `pending`, `running`, `stopping` und `stopped` liefert keine Instanzen. | In dieser Region wurde in diesen Zuständen keine bestehende Instanz gefunden; das ist keine Aussage über andere Regionen oder andere AWS-Dienste. |
| SSH-Key-Paare | Das Lab-Key-Paar `vockey` ist vorhanden. | Für den Auftrag trotzdem ein eigenes Paar vorsehen; der private Schlüssel bleibt ausserhalb des Repositorys. |

Verwendete lesende Aktionen: `ec2 describe-vpcs`, `describe-subnets`,
`describe-route-tables`, `describe-internet-gateways`, `describe-instance-types`,
`describe-instance-type-offerings`, `describe-instances`, `describe-key-pairs`,
`describe-images` sowie `ssm get-parameter` für den öffentlichen AMI-Parameter.
Interne Netzwerk-IDs und persönliche Kontodaten werden hier nicht festgehalten.

Auf Grundlage dieser Bestandsaufnahme wurde die Konfiguration oben erstellt.
Bestehende Netzressourcen werden lediglich referenziert. Die anfänglich noch
offene Bereitstellung und Erreichbarkeit wurde anschliessend wie oben beschrieben
erfolgreich geprüft. Das Lab-Budget weiterhin in der Learner-Lab-Oberfläche
beobachten; der ursprüngliche Budgetstand ist keine aktuelle Kostenmessung.

Die Werkzeuge sind auf dem Hermes-Host installiert, nicht automatisch auf dem
persönlichen Rechner. In dessen Entwicklungsumgebung wäre eine eigene Installation
nötig. Die Versionsnummern oben dokumentieren den geprüften Stand, nicht dauerhaft
«die neueste Version».

```bash
# In der eingerichteten Entwicklungsumgebung:
tofu version
aws --version
```

## Warum zwei Werkzeuge?

- **AWS CLI:** einzelne AWS-API-Abfragen ausführen, zum Beispiel später das
  verwendete Konto prüfen. Hiermit wird zuerst der Zugriff überprüft.
- **OpenTofu:** den gewünschten Infrastrukturzustand in `.tf`-Dateien beschreiben
  und geplante Änderungen vor dem Anwenden anzeigen lassen.

Der Nutzer hat `us-east-1` als Lab-Region angegeben und die temporären Zugangsdaten
selbst hinterlegt. Der erfolgreiche erste Test lautet:

```bash
aws --profile tictactest-lab --region us-east-1 --no-cli-pager sts get-caller-identity
```

Dieser Befehl fragt nur die verwendete AWS-Identität ab und erstellt keine
Infrastruktur. Der erfolgreiche Test gilt für die zum Testzeitpunkt gültige
Lab-Sitzung; abgelaufene Zugangsdaten müssen erneuert werden. Keine Schlüssel,
Token, Credential-Screenshots oder State-Dateien in den Chat senden.

## Was gehört in Git?

| In Git | Nicht in Git |
| --- | --- |
| `.tf`-Konfiguration ohne Geheimnisse | AWS Access Keys, Secret Keys und Session Tokens |
| Dieses README und `.gitignore` | Private SSH-Schlüssel und lokale Zugangsdaten |
| Bereinigte `*.tfvars.example` | Lokale `*.tfvars` und `*.tfvars.json` |
| Die von `init` erzeugte `.terraform.lock.hcl` | `.terraform/`, State, State-Backups und gespeicherte Pläne |

Die Lockdatei hält Provider-Auswahl und Prüfsummen fest. Sie ist **nicht der State**.
Ignorieren ist kein sicherer Geheimnisspeicher: Zugangsdaten und private Schlüssel
werden grundsätzlich ausserhalb des Repositorys aufbewahrt. `.gitignore` schützt
auch keine bereits getrackten Dateien und kann mit `git add -f` umgangen werden.

## Quellen für die Werkzeugvorbereitung

- Offizielle OpenTofu-Releases: <https://github.com/opentofu/opentofu/releases>
- Offizielle AWS-CLI-Installation und Signaturprüfung:
  <https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html>
- Für 324-2: OpenTofu Refactoring (`moved`)
  <https://opentofu.org/docs/language/modules/develop/refactoring/>, `tofu state mv`
  <https://opentofu.org/docs/cli/commands/state/mv/>, Workspaces
  <https://opentofu.org/docs/language/state/workspaces/>

Das Handout enthält Lernbeispiele. Seine Beispiel-AMI und Beispielregion werden
nicht ungeprüft für das echte Learner Lab übernommen. Das S3-Minimalbeispiel
ersetzt nicht die ausdrücklich verlangte EC2-Instanz mit SSH-Zugriff.
