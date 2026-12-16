# Umgebungskonzept dev / staging / prod (Auftrag 324-1)

## Verbindlicher Stand · 16.12.2026

| Merkmal | staging | prod |
|---|---|---|
| Ziel | Automatisch nach Release; kurz exklusiv für einen Patch reservieren | Nur abgenommenes Versionspaar nach Review |
| Anzeige | STAGING im Header durch nginx | Kein STAGING, keine Debug-/Trace-Marker, internen TicTacTest-Pfade, localhost-Verweise oder Java-Stacktraces in Seite und Browserkonsole |
| Routing | Konsole und Versionsdateien auf demselben Ursprung | Wie staging, eigene Instanz und Elastic IP |
| Zugriff | Öffentliches Lab-HTTP, Administration über SSM, SSH nur vom freigegebenen /32-Host | Öffentliches Lab-HTTP, kein externer SSH-Zugriff; SSM mit Zielprüfung |

G1 = Release, G2 = technische Prüfung und dokumentierte Abnahme, G3 = manuelle Zustimmung. Beide Deploy-Jobs verwenden den Stand von `main`, die App kommt ausschliesslich aus Release-Assets. Beim Patch wird nach dem Test wieder der ursprüngliche oder ein neuerer Kandidat auf staging bereitgestellt. [Verbindliche Kriterien](testkonzept.md#quality-gates-und-abnahme-324-3) · [Ablauf und Adressen](deployment.md).

## Archiv 324-1 und 324-2

Die folgenden Abschnitte dokumentieren frühere Planungsstände. Bei Abweichungen gilt die Matrix oben.

> **Stand 2. Dezember 2026:** Teil 1–4 dieses Dokuments sind der **historische
> Konzeptstand 324-1** und bleiben inhaltlich unverändert («heute» meint dort den
> 19. November 2026). Was mit 324-2 **Teilaufgaben 1–3** tatsächlich umgesetzt wurde,
> steht in
> [Teil 5: Umsetzung 324-2](#teil-5-umsetzung-324-2--staging-und-prod-als-getrennte-roots).
> Teilaufgabe 4 von 324-2 (GitHub-Actions-Anbindung) ist nicht Teil dieser Abgabe.
> Die Infrastruktur liegt seither in `infra/modules/tictactest/` und den Roots
> `infra/envs/staging/` und `infra/envs/prod/`; die Links unten zeigen auf diese Dateien.

Dieses Dokument beantwortet den Konzeptauftrag 324-1: was in TicTacTest heute als
Umgebung vorhanden ist, was mit 324-2/324-3 umgesetzt werden soll und was nur Konzept
bleibt. An AWS, Workflows oder Code wurde **nichts** geändert.

Ist-Aussagen stammen aus der Repo-Doku und den verlinkten Nachweisen
([deployment.md](deployment.md), [webkonsole.md](webkonsole.md),
[RELEASE.md](../RELEASE.md), [infra/README.md](../infra/README.md), Workflows
[ci.yml](../.github/workflows/ci.yml), [release.yml](../.github/workflows/release.yml),
[deploy.yml](../.github/workflows/deploy.yml)). Es gab **keine** Live-Prüfung. IPs,
Instanz-/Konto-IDs und Zugangsdaten stehen bewusst nicht hier.

## Statuslegende

| Kürzel | Bedeutung |
|---|---|
| **I** | **Ist:** vorhanden und in der Repo-Doku belegt |
| **P** | **Projekt-Soll:** für 324-2/324-3 vorgesehen, noch nicht umgesetzt |
| **K** | **Konzept:** ausserhalb der Projektumsetzung (z. B. Rangliste mit Backups, Hochverfügbarkeit, Betriebsplattform) |

Grundannahmen:

- Heute gibt es **genau eine** Learner-Lab-Umgebung: eine EC2 mit Elastic IP, bespielt
  per [deploy.yml](../.github/workflows/deploy.yml) über das GitHub Environment
  `learner-lab` (**I**). Sie wird mit 324-2 zu **staging** (**P**). **prod existiert
  nicht.**
- Kein TLS (HTTP), Frontend aus nginx auf derselben EC2, kein persistenter Spielstand
  (**I**).
- **dev** meint hier die **lokale Entwicklungsumgebung**; der Integrationsbranch `dev`
  aus [RELEASE.md](../RELEASE.md) ist ein Git-Branch, keine Laufzeitumgebung.
- **CI** ist eine kurzlebige Prüf- und Buildumgebung auf GitHub-Runnern, keine
  Zielumgebung.

---

## Teil 1: Was ist eine Umgebung?

Eine **Umgebung** ist ein abgegrenzter, benannter Ort, an dem ein bestimmter Stand der
Anwendung für einen bestimmten Zweck läuft. Sie besteht aus fünf Bestandteilen:
Infrastruktur, Konfiguration (inkl. Secrets), Artefakte, Daten sowie Personen/Zugriffe.
Umgebungen dürfen **dieselben Artefakte** ausführen und unterscheiden sich in
Konfiguration, Daten und Zugriffen ([12-Factor III](https://12factor.net/de/config)).
Technisch sollen sie sich möglichst gleichen, damit ein Test in der einen etwas über die
andere aussagt ([12-Factor X](https://12factor.net/de/dev-prod-parity)).

### Die fünf Bestandteile in der heutigen AWS-Umgebung

Die Konfiguration ist in öffentlich/geheim aufgeteilt, bleibt aber **ein** Bestandteil.

| Bestandteil | Konkret bei TicTacTest | Status |
|---|---|---|
| **1 Infrastruktur** | EC2 `t3.micro` (damals `infra/variables.tf`, heute [staging/variables.tf](../infra/envs/staging/variables.tf), nur micro-Typen zulässig), Amazon Linux 2023 x86_64, Elastic IP, Security Group: öffentlich TCP/80, TCP/22 nur Admin-/32. Per OpenTofu (damals `infra/main.tf`, heute [Modul main.tf](../infra/modules/tictactest/main.tf)), State privat auf dem Admin-Host. [install-runtime.sh](../infra/bootstrap/install-runtime.sh): Java 25 und nginx gepinnt, ttyd 1.7.7 mit SHA-256, zwei systemd-Units (Console, Web). | I |
| **2 Konfiguration – öffentlich** | [nginx.conf](../infra/bootstrap/nginx.conf) mit fünf Routen: `/`, `/version.txt` (Frontend), `/config.js` (aus der Infrastruktur), `/backend-version.txt` (aktiviertes JAR, belegt **nicht** den JVM-Start; dafür Console-Probe), `/console/` (WebSocket auf ttyd `127.0.0.1:7681`). Environment-Variables: Region, Konto-ID, Instanz-ID, Frontend-URL. | I |
| **2 Konfiguration – geheim** | Drei Secrets für temporäre Lab-Credentials, nur im Deployjob auf `main`. SSH-Key und OpenTofu-State ausserhalb von Git. Die EC2 nutzt `LabInstanceProfile`/`LabRole`. | I |
| **3 Artefakte** | Pro Release: JAR, Frontend-ZIP, Runtime-ZIP, je mit `.sha256`; Release-Text mit Tag und Commit. Die EC2 lädt die Assets vom Release und prüft Prüfsummen. Zeiger `current` (Backend + Runtime) und `frontend-current`. | I |
| **4 Daten** | Kein Spielstand: jede Konsolenverbindung ist ein eigener Java-Prozess. Access-Log flüchtig unter `/run/`, Fehler im Journal. Betriebsmetadaten (`release.env`, Zeiger) nach `destroy` per Deploy des bekannten Tupels neu erzeugbar; Host-Backups nur auf der Instanzdisk, bei `destroy` verloren. | I |
| **5 Personen/Zugriffe** | Spielende: HTTP/80. Betreiber: SSH von /32, OpenTofu lokal, GitHub-Secrets. Pipeline: SSM Run Command, kein SSH. Reviewer: PRs, Workflow-Logs. | I |

### Diskussionsfragen

#### Welche Fehler hätten mehrere Umgebungen verhindert oder begrenzt?

Grundlage sind Fehler aus [webkonsole.md](webkonsole.md) und
[deployment.md](deployment.md). Keiner wäre durch staging **verhindert** worden, aber
dort statt in prod aufgefallen: Begrenzt werden die **Folgen**.

| Fehler | Warum lokal unsichtbar | Effekt eines staging |
|---|---|---|
| **`v1.5.1` startete auf EC2 nicht** (absichtlich defekter Testrelease; `main()` brach mit echtem Terminal ab, «Defekter Release») | Der JAR-Check in `Release` startet ohne PTY, ttyd mit | Einzige Umgebung zeigte rund 2 s `1.5.1`, dann automatischer Rollback. Mit staging nur dort sichtbar. |
| **nginx-Logging unter systemd** (`/dev/stdout` ist Journal-Socket, «Beobachtete Integrationsfallen») | Lokal kein systemd-nginx mit unserer Unit | Fällt vor Betrieb für Spielende auf. |
| **ttyd band an `0.0.0.0`** (fehlendes `AF_NETLINK` in der Sandbox) | Sandbox-Optionen fehlen lokal | Sicherheitsfehler nur mit gleicher Unit/OS sichtbar. |
| **User-Data wirkt nicht auf bestehenden Host** (cloud-init nur beim Erststart) | Nur im AWS-Lebenszyklus | Wiederaufbau-Test auf staging, ohne prod abzubauen. |

**Nicht verhindert oder begrenzt:**

| Fehler | Begründung |
|---|---|
| **Abgelaufene Lab-Credentials** (`ExpiredToken`, Abschnitt 16) | Gilt fürs ganze Konto, blockiert staging **und** prod; mehr Umgebungen heisst eher mehr Secrets. |
| **Fehlende CORS-Freigabe** ([webkonsole.md](webkonsole.md), Teil 3) | Schon **lokal** aufgetreten und behoben; mit relativen nginx-Routen in AWS kein Thema. |
| **PR #38 vor CI-Ende gemergt** | Prozessfehler vor jeder Laufzeitumgebung; hilft nur Branch-Protection. |
| **Fehlender Test** (Coverage-Gate stoppte `1.5.1`/`1.5.2`) | Fehlt in jeder Umgebung; die Testtiefe legt 450-1 fest. |

#### Warum reicht lokal nicht?

Lokal laufen dieselben Artefakte, aber nicht dieselbe Plattform: kein Amazon Linux
2023, keine systemd-Sandbox, kein nginx-Routing für `/console/`, keine Security Group,
kein SSM, keine Lab-Credentials. Genau dort lagen die Fehler oben. Zudem sieht lokal
im Default nur die entwickelnde Person die App; eine geteilte lokale Demo
([webkonsole.md](webkonsole.md)) ersetzt keine produktionsnahe Abnahme.

#### Warum nicht auf prod testen?

- Ein Backend-Wechsel startet die Console neu und **trennt laufende Partien**
  ([deployment.md](deployment.md), Abschnitt 6).
- Fehler werden für Spielende sichtbar (`v1.5.1`); Rollback begrenzt, verhindert nicht.
- Mit späteren Daten (Rangliste, **K**) würden Testdaten echte Daten verfälschen.
- ttyd erlaubt höchstens vier Verbindungen; Tests belegen Plätze von Spielenden.

**Erlaubt auf prod** sind nur nicht verändernde Prüfungen: `GET` auf `/`,
`/version.txt`, `/backend-version.txt`, Header-Prüfung und eine kurze Console-Probe
nach dem Deploy. Das ist Smoke-Test/Monitoring, kein Test neuer Funktionen.

#### Wer arbeitet wo, und wer sieht Fehler?

| Umgebung | Wer arbeitet dort | Wer sieht Fehler |
|---|---|---|
| dev (lokal) | Entwickelnde Person | Nur sie: Stacktraces, Testausgaben |
| CI (keine Zielumgebung) | Automatisch bei Branch-Push und PRs nach `main`; für PRs nach `dev` zählt der Branch-Push-Lauf | Autor/Reviewer im GitHub-Lauf |
| staging | Team, Reviewer, Abnahme (450-1) | Team: Pipeline-Logs, Journal, Abnahmeprotokoll |
| prod | Spielende; Betreiber nur für Betrieb | Spielende **direkt** im Browser; Betreiber über Monitoring, Logs, Meldungen |

#### Komplexitätskosten mehrerer Umgebungen

1. **Budget:** zweite EC2 plus Elastic IP kostet auch ungenutzt Lab-Budget.
2. **Konfiguration:** eigene Environments, Variables, States, Ziel-IDs; nach jedem
   Wiederaufbau neu eintragen, mit Verwechslungsgefahr.
3. **Pipeline-Logik:** Zielwahl, Promotion, Sperren pro Ziel und ein Planer, der den
   Stand pro Ziel kennt; [plan-release-deploy.py](../scripts/plan-release-deploy.py)
   kennt nur eine Umgebung.
4. **Drift:** Weichen staging und prod ab (Patchstand, Pakete, nginx), gibt grünes
   staging falsche Sicherheit.
5. **Durchlaufzeit:** zusätzliches Gate, auch Hotfixes warten auf staging.

#### Wann reicht eine Umgebung?

Solange kein Betrieb für Spielende zugesagt ist, keine Daten verloren gehen können, ein
Rollback schnell und belegt ist und Ausfälle akzeptiert werden. So wurde die bestehende
Umgebung bis 324-1 als Lern- und Nachweisumgebung genutzt. Soll eine Version erst nach
Abnahme öffentlich werden, braucht es staging vor prod.

### Drei Gründe und ein Nachteil

**Drei Gründe für mehrere Umgebungen:**

1. **Produktionsnahe Fehler werden vor Spielenden sichtbar** (`v1.5.1`, systemd-Logging,
   Netlink: weder lokal noch in CI zeigbar).
2. **Freigabe wird prüfbar:** Befördert werden dieselben Asset-Bytes, die in staging
   abgenommen wurden; «was läuft wo, wer hat es freigegeben?» ist beantwortbar.
3. **Betriebsabläufe gefahrlos üben:** Rollback, Wiederaufbau nach `destroy`,
   Credential-Erneuerung und Hotfix auf staging proben.

**Ein Nachteil:** Kosten und Pflegeaufwand für ein kleines Spiel ohne Daten. Zudem
teilen im Learner Lab alle Umgebungen Konto und `LabRole`; die Trennung bleibt teilweise
organisatorisch.

---

## Teil 2: Umgebungsmatrix

Jede Zelle trägt ihren Status (**I**/**P**/**K**); «nicht nötig» ist **I**. staging ist
die heutige Lab-Umgebung nach Umbenennung in 324-2; prod ist **nicht vorhanden**.
Zielnamen überall: `staging` und `prod` (Environment, Instanz-Tag, Workflow-Eingabe).

| Kriterium | dev (lokal) | staging | prod |
|---|---|---|---|
| **Zweck** | **I** Entwickeln, Unit-/E2E-Tests | **P** Produktionsnaher Test und Abnahme des Kandidaten (heute **I** als einzige Lab-Umgebung) | **P** Betrieb nur mit freigegebenen Ständen |
| **Benutzende** | **I** Entwickelnde Person | **P** Team, Reviewer, Abnahme (450-1) | **P** Spielende; Betreiber für Betrieb |
| **Ort** | **I** Laptop/[Devcontainer](devcontainer.md), localhost | **I** EC2 im Learner Lab, eigene Elastic IP | **P** Eigene EC2 + Elastic IP aus demselben Blueprint |
| **Routing** *(Zusatzzeile)* | **I** Lokale Server, `config.js` mit localhost | **I** nginx, fünf Routen über HTTP/80 | **P** Identisch zu staging |
| **Artefakt** | **I** Lokaler Build oder Release-Assets | **I** Release-Assets mit Prüfsumme, auch gemischte Stände | **P** Byte-identisches, in staging abgenommenes Tupel; kein Build |
| **Auslöser** | **I** Manuell | **I** Automatisch nach `Release` (`workflow_run`), manuell per `workflow_dispatch` | **P** Nur manuell nach Gate 2, bestätigt (Gate 3) |
| **Debug / Log-Level** | **I** Volle Stacktraces, Testberichte | **I** nginx-`error_log` ins Journal (`error`), Access-Log flüchtig. **P** Mehr Diagnose nur intern (Journal, zeitweise `info`), nie im Browser oder per eigenem Build | **P** Keine Fehlerdetails oder Debug-Endpunkte im Browser; Logs nur für Betreiber. **K** Mehr Logs zeitlich begrenzt bei Incidents |
| **Daten / Backup (Ist)** | **I** Keine | **I** Kein Spielstand; Metadaten per Deploy neu erzeugbar; Host-Backups bei `destroy` verloren | **P** Wie staging, Tupel zusätzlich im Promotionsprotokoll |
| **Daten (hypothetisch: Rangliste)** | **K** Wegwerfdaten | **K** Synthetische/anonymisierte Daten, kein Backup; Migrationen zuerst hier | **K** Backup, geprobter Restore, RPO/RTO (siehe D); keine prod-Daten in staging ohne Anonymisierung |
| **Zugriff App** | **I** Nur lokal | **I** Öffentlich HTTP/80. **P** Auf Team/Reviewer beschränken, soweit im Lab machbar: IP-Freigabe in der Security Group oder Auth nur über TLS; nie Zugangsdaten über HTTP | **P** Öffentlich HTTP/80 |
| **Zugriff Logs / SSH / Credentials** | **I** Nicht nötig | **I** SSH nur Admin-/32, Pipeline über SSM | **P** Gleicher Aufbau, eigener SSH-Key, eigene Lab-Credentials im Environment `prod`, falls möglich; gemeinsame `LabRole` bleibt Restrisiko. **K** Rollen/Konten pro Umgebung |
| **Grösse** | **I** Lokaler Rechner | **I** `t3.micro`, max. 4 Console-Verbindungen | **P** Gleiche Klasse (Parität). **K** Grösser oder Load Balancer bei Last |
| **Abbau** | **I** Prozesse beenden | **P** Bei Nichtgebrauch `destroy` erlaubt; Wiederaufbau belegt (rund 3 Minuten, [deployment.md](deployment.md)) | **P** Kein Abbau ohne Entscheid; bei Lab-Ende Wiederaufbau aus IaC und Soll-Tupel |
| **Erkennung** | **I** `localhost`, Frontend-Version `dev` | **I** Eigene URL, beide Versionsdateien; kein Banner/Tag. **P** Banner aus Runtime-Config, Tag `Environment=staging` | **P** Eigene URL, kein Banner, Tag `Environment=prod` |
| **Monitoring** *(Zusatzzeile)* | **I** Nicht nötig | **I** Versions- und Console-Probe nur im Deploy. **P** Smoke nach jedem Deploy | **P** Smoke nach Promotion plus periodischer Check (geplanter Workflow) mit Meldung ans Team. **K** Metriken, Alerting |
| **Deployment-Sperre** *(Zusatzzeile)* | **I** Nicht nötig | **I** Concurrency-Gruppe `tictactest-learner-lab` (wartet) und Host-Dateilock | **P** Eigene Gruppe und Lock pro Ziel; bei Hotfix-Reservierung keine normalen staging-Deploys |
| **Konfiguration / Secrets** *(Zusatzzeile)* | **I** `config.js` im Repo | **I** Environment `learner-lab` (3 Secrets, 4 Variables, nur `main`). **P** Umbenennung in `staging` | **P** Eigenes Environment `prod`, Pflicht-Reviewer soweit verfügbar |

### Paritätsanalyse: Was ist zwischen staging und prod gleich, was nicht?

| Aspekt | Gleich / verschieden | Status |
|---|---|---|
| Asset-Bytes je Komponente | **Gleich:** prod erhält die in staging geprüften Dateien (gleiche SHA-256). Der *aktive* Stand darf zeitweise abweichen, solange staging den nächsten Kandidaten testet. | P |
| IaC-Blueprint | **Gleich:** dasselbe OpenTofu-Modul, nur Variablen verschieden | P |
| OS / Laufzeit | **Gleich:** AL2023, gepinnte Pakete, ttyd mit Prüfsumme, gleicher Patchstand bei Neuaufbau | I / P |
| nginx / systemd / Routing | **Gleich:** fünf Routen, gleiche Units und Härtung (Loopback-ttyd, Non-root, `NoNewPrivileges`) | I / P |
| TLS | **Gleich, falls eingeführt:** beide oder keine; heute keine | K |
| IDs, URL, Elastic IP, Security Group, State | **Verschieden:** eigene Ressourcen und getrennte OpenTofu-States | P |
| Zugriff auf die App | **Gleich:** Port-/Netzrollen (Ingress-Web, interne Loopback-Console, Admin-/32). **Verschieden:** separate Ressourcen/States und bewusst unterschiedliche Zulassung zur App (staging beschränkt, prod öffentlich) | P |
| Environment, Variables, Credentials | **Verschieden, im Lab begrenzt:** eigene Environments; gemeinsames Konto und `LabRole` bleiben Restrisiko, keine vollständige Vertrauenstrennung | P (Lab) / K (OIDC pro Konto) |
| Log-Level, Banner | **Verschieden:** nur über Konfiguration, nicht über Artefakte | P |
| Daten, Kapazität | **Verschieden:** siehe Matrix | K |

### Verwechslungen praktisch verhindern

| Massnahme | Wie | Status |
|---|---|---|
| Getrennte Hosts/URLs, Banner | Eigene Elastic IP pro Ziel. `/config.js` stammt aus der Infrastruktur und erhält in staging `environment: 'staging'`; das Frontend lernt das einmal per Release, danach bleiben die ZIPs identisch. | P |
| Keine AWS-Credentials in Prüfjobs | CI- und Release-Jobs nutzen kein Environment, nur `GITHUB_TOKEN` (**I**). `prod` nur im Promotion-Job, an `main` und Freigabe gebunden (**P**). | I / P |
| Fail-closed Target-Check | Heute vergleicht der SSM-`preflight` das STS-Konto mit der erwarteten Konto-ID und prüft, ob die konfigurierte Instanz in der konfigurierten Region bei SSM registriert **und** `Online` ist; **kein** EC2-Tag-Abgleich (**I**). Neu: Tag `Environment` muss exakt dem Environment-Namen entsprechen, sonst Abbruch ohne SSM-Befehl (**P**). | I / P |
| Abnahmezustand blockiert prod | Promotion verlangt «abgenommen» im Freigabeprotokoll; sonst Stopp, unabhängig davon, ob CI-Checks technisch «required» sind. | P |

---

## Teil 3: Abläufe und Versionsstände

Alle vier Szenarien sind **hypothetisch** und unabhängig von der echten Historie.
Zellen: **BE/FE**, also `1.3.0/1.2.0` = Backend 1.3.0, Frontend 1.2.0. «main» zeigt den
letzten relevanten Commit/Tag, «dev» den lokalen Arbeitsstand.

**Gates (gelten in allen Szenarien und in Teil 4):**

- **Gate 1 (vor staging):** zwei getrennte Teile. *Repo-Regel:* CI auf Branch-Push und
  PR grün vor dem Merge ([RELEASE.md](../RELEASE.md)); technisch nicht durchgehend
  erzwungen (vgl. PR #38). *Eingebaute Release-Checks* in
  [release.yml](../.github/workflows/release.yml): Tag = Version, Commit auf `main`,
  Changelog-Abschnitt, Tests, Build mit Coverage, JAR-Smoke; erst dann entsteht ein
  Release (**I**).
- **Gate 2 (staging-Abnahme):** technischer Deploy-Check plus ein **frisches**
  Testergebnis für genau das protokollierte Tupel; ältere Ergebnisse oder solche für
  andere Tupel zählen nicht. Tests und Entscheider legt 450-1 fest (**P**).
- **Gate 3 (prod-Promotion):** manuelle Auslösung für genau das freigegebene Tupel. Der
  Deploy prüft die geladenen Assets gegen die Digests der **Freigabe** (ein Vergleich
  mit der frisch geladenen `.sha256` wäre nur ein Selbstvergleich) und schreibt den
  Zielstatus erst nach bestandenem Healthcheck fort (**P**).

Ein **Ziel-Tupel** enthält pro Komponente Release-Tag, Release-Commit und SHA-256 der
Assets (Backend: JAR + Runtime-ZIP, Frontend: ZIP). Abgenommen wird das ganze Tupel.
Läuft eine Komponente mit diesen Digests schon, entfällt nur ihre Neuinstallation, nicht
die Prüfung. Der Release `v1.5.3` nur mit Doku liess beide Komponenten auf `1.5.2`
([deployment.md](deployment.md), Abschnitt 16): **Der veröffentlichte Tag ist nicht der
laufende Stand.**

**Prüffehler vor vs. nach Aktivierung:** Scheitert eine Prüfung vor der Aktivierung
(Target-Check, Digest), wird abgebrochen; es ist nichts zurückzusetzen. Scheitert der
Healthcheck nach der Aktivierung, setzt der Host automatisch zurück. Scheitert dieses
Zurücksetzen, gilt: **Stopp und Incident**, keine Wiederholung und keine Promotion, bis
der Host-Zustand geklärt ist.

### A: Normale Promotion `v1.2.0` → `v1.3.0` (beide Komponenten geändert)

| # | Schritt | main | dev (lokal) | staging | prod |
|---|---|---|---|---|---|
| 1 | Ausgang | `v1.2.0` | 1.2.0 | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 2 | Feature-Branch, Push → nur CI | `v1.2.0` | Feature | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 3 | PR → `dev` → PR nach `main` mit Version `1.3.0` und Changelog, Merge | Commit 1.3.0 | Feature | unverändert | unverändert |
| 4 | Tag `v1.3.0` → Gate 1 | `v1.3.0` | – | unverändert | unverändert |
| 4a | *Gate 1 rot:* kein Release; Fix per PR, Tag ohne Release darf neu gesetzt werden ([RELEASE.md](../RELEASE.md)) | `v1.3.0` (ohne Release) | Fix | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 5 | Release mit Assets und SHA-256 | `v1.3.0` | – | unverändert | unverändert |
| 6 | Auto-Deploy staging (App-Stand ändert sich), Healthcheck ok | `v1.3.0` | – | **1.3.0/1.3.0** | 1.2.0/1.2.0 |
| 6a | *Healthcheck rot:* automatisches Zurücksetzen, Lauf rot, kein Gate 2 | `v1.3.0` | – | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 7 | Gate 2 ok → Freigabeprotokoll: Tupel, Commits, drei Digests | `v1.3.0` | – | 1.3.0/1.3.0 ✔ | 1.2.0/1.2.0 |
| 7a | *Abgelehnt:* als «abgelehnt» protokolliert, Korrektur als `v1.3.1` | `v1.3.0` | Fix | 1.3.0/1.3.0 (Analyse) | 1.2.0/1.2.0 |
| 8 | Gate 3: dieselben Assets, gegen Freigabe-Digests geprüft | `v1.3.0` | – | 1.3.0/1.3.0 | **1.3.0/1.3.0** |
| 8a | *Digest falsch:* Abbruch vor Aktivierung, nichts zurückzusetzen | `v1.3.0` | – | 1.3.0/1.3.0 | 1.2.0/1.2.0 |
| 8b | *Healthcheck rot:* automatisches Zurücksetzen, Incident (scheitert es: Stopp) | `v1.3.0` | – | 1.3.0/1.3.0 | 1.2.0/1.2.0 |

### B: Gemischte Stände, abgelehnter Backend-Release und Nachholen

| # | Schritt | main | dev (lokal) | staging | prod |
|---|---|---|---|---|---|
| 1 | Ausgang | `v1.2.0` | 1.2.0 | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 2 | `v1.3.0` ändert nur Backend; Auto-Deploy wählt `backend` | `v1.3.0` | – | **1.3.0/1.2.0** | 1.2.0/1.2.0 |
| 3 | Gate 2 **abgelehnt**; staging explizit auf letztes freigegebenes Tupel | `v1.3.0` | Korrektur | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 4 | `v1.4.0`: Frontend-Feature **plus** korrigierte Backendänderung | `v1.4.0` | – | 1.2.0/1.2.0 | 1.2.0/1.2.0 |
| 5 | *Ist (**I**):* Planer vergleicht mit globalem Vorgänger `v1.3.0`; beide Pfade geändert → beide geplant. `check_running_base` ([plan-release-deploy.py](../scripts/plan-release-deploy.py), Z. 262–286) prüft nur nicht geplante Komponenten, der Backend-Rückstand blockiert also nicht | `v1.4.0` | – | **1.4.0/1.4.0** | 1.2.0/1.2.0 |
| 5a | *Variante:* ändern sich nur Frontendpfade, bliebe das Backend auf `1.2.0`; `check_running_base` bricht ab («missed an earlier release»). Kein automatisches Nachplanen, nur manueller Deploy beider Komponenten | `v1.4.0` | – | Abbruch oder manuell 1.4.0/1.4.0 | 1.2.0/1.2.0 |
| 6 | *Soll (**P**):* Vergleich **pro Komponente** gegen den belegten Zielstand (Version, Commit, Digest aus dem Zielmanifest) statt gegen den globalen Vorgänger | `v1.4.0` | – | 1.4.0/1.4.0 | 1.2.0/1.2.0 |
| 7 | Gate 2 ok → Tupel BE `v1.4.0` + FE `v1.4.0` freigegeben | `v1.4.0` | – | 1.4.0/1.4.0 ✔ | 1.2.0/1.2.0 |
| 8 | Gate 3: gleiche Regel gegen prod-Stand → beide Komponenten | `v1.4.0` | – | 1.4.0/1.4.0 | **1.4.0/1.4.0** |
| 8a | *Zielstand unbekannt* (Version unlesbar, Digest/Manifest passt nicht): **Stopp**; nur explizite Reinstallation eines bekannten Tupels | `v1.4.0` | – | – | unverändert |
| 9 | *Gemischtes Tupel:* `v1.4.1` ändert nur Backend → staging 1.4.1/1.4.0 abgenommen → prod erhält **genau** dieses Tupel; andere Kombinationen sind ungeprüft und verboten | `v1.4.1` | – | 1.4.1/1.4.0 | 1.4.1/1.4.0 |

**Regel aus B:** Befördert wird ein freigegebenes Tupel mit Hashes; es darf ein älteres
Frontend enthalten, nie eine ungeprüfte Mischung. «Zieltag gegen globalen Vorgänger» ist
bei zwei Umgebungen nicht verlässlich; der Ist-Planer fängt Lücken nur fail-closed ab.

### C: Hotfix für prod, während staging und main weiter sind

Ausgang: prod `1.2.0/1.2.0`, staging `1.3.0/1.3.0` in Abnahme, `main` mit unfertiger
1.4-Arbeit. In prod wird ein Fehler gemeldet, der seit `v1.2.0` besteht (nur Backend).
Ein Tag auf `main` brächte das nicht abgenommene `v1.3.0` und unfertiges 1.4 mit nach
prod.

| Vorgehen | Vorteile | Nachteile | Entscheid |
|---|---|---|---|
| **Isolierter Patch:** `hotfix/1.2.1` ab `v1.2.0`, Release `v1.2.1` | Minimale Änderung, schnell | Rückführung nach `main` nötig; Workflow verlangt heute main-Abstammung (H1) | **Gewählt** |
| **Fix-forward auf main** | Keine zweite Linie | Bringt ungeprüftes 1.3/1.4 nach prod oder wartet | Nur wenn main releasefähig |
| **Rollback, dann fix-forward** | Sehr schnell | Braucht nicht betroffenen, kompatiblen Vorgänger; hier keiner bekannt | Nicht geeignet |

| Hotfix-Testort | Plus | Minus |
|---|---|---|
| **staging reservieren** | Kein Aufbau, produktionsnah, budgetschonend | Unterbricht Abnahme von `v1.3.0`; vorheriges Tupel protokollieren |
| **Kurzlebige Hotfix-Umgebung** | staging ungestört | Kosten, Aufbauzeit, mehr Variables, neue Verwechslungsgefahr |

**Entscheid:** staging wird **reserviert**: vorheriges Tupel protokollieren, normale
staging-Deploys sperren, Hotfix **explizit** deployen. prod ist **nie** erster Testort.

**Ausgangspunkt bei gemischtem prod-Tupel:** Ist eine Komponente betroffen, startet der
Hotfix am prod-Tag dieser Komponente; die übrigen bleiben mit Tag und Digest im Tupel.
Sind **mehrere geänderte Komponenten aus unterschiedlichen Releases** betroffen, wird
**kein Tag willkürlich ausgewählt**: Zuerst wird eine gemeinsame, kompatible Basis
festgelegt oder es werden klar getrennte Patches pro Komponente erstellt; getestet und
abgenommen wird immer das ganze resultierende Tupel. In C ist die Basis für beide
Komponenten `v1.2.0`.

| # | Schritt | main | dev (lokal) | staging | prod |
|---|---|---|---|---|---|
| 1 | Fehlermeldung aus prod | `v1.3.0` + unfertiges 1.4 | 1.4 in Arbeit | 1.3.0/1.3.0 | 1.2.0/1.2.0 |
| 2 | Fehler am Tag `v1.2.0` nachstellen, `hotfix/1.2.1` ab `v1.2.0` | unverändert | `v1.2.0` | 1.3.0/1.3.0 | 1.2.0/1.2.0 |
| 3 | Commit «Fix + Regressionstest», dann Commit mit Version `1.2.1` und Changelog; PR, CI grün | unverändert | 1.2.1 | 1.3.0/1.3.0 | 1.2.0/1.2.0 |
| 4 | Tag `v1.2.1` auf Hotfix-Commit → Gate 1 mit Hotfix-Vertrauensprüfung (**P**) → Release | unverändert | – | 1.3.0/1.3.0 | 1.2.0/1.2.0 |
| 5 | staging reservieren, explizit BE `v1.2.1` + FE `v1.2.0` deployen | unverändert | – | **1.2.1/1.2.0** | 1.2.0/1.2.0 |
| 6 | Gate 2: Regressionstest, Smoke, kurze Abnahme | unverändert | – | 1.2.1/1.2.0 ✔ | 1.2.0/1.2.0 |
| 6a | *Abgelehnt:* `v1.2.1` protokolliert, neu `v1.2.2`, **kein** Umtaggen | unverändert | Fix | 1.2.1/1.2.0 (Analyse) | 1.2.0/1.2.0 |
| 7 | Gate 3: nur Backend wechselt, Healthcheck | unverändert | – | 1.2.1/1.2.0 | **1.2.1/1.2.0** |
| 7a | *Healthcheck rot:* automatisches Zurücksetzen, Incident (scheitert es: Stopp) | unverändert | – | 1.2.1/1.2.0 | 1.2.0/1.2.0 |
| 8 | staging bleibt auf Hotfix-Tupel. `v1.3.0` ist ohne Fix **nicht mehr freigabefähig** (Wiederherstellung nur zur Diagnose), nie umtaggen. Standard: weiter mit `v1.4.0` inkl. rückgeführtem Fix (Schritte 9–10). Ausdrückliche Alternative, falls die 1.3er-Linie gebraucht wird: Fix in einen eigenen Kandidaten `v1.3.1` übernehmen und diesen erneut testen | unverändert | – | 1.2.1/1.2.0 | 1.2.1/1.2.0 |
| 9 | Rückführung: nur «Fix + Regressionstest» per `git cherry-pick -x` in Branch ab `dev`, PR → `dev` → `main`; Version bleibt unberührt | Fix enthalten | 1.4 + Fix | 1.2.1/1.2.0 | 1.2.1/1.2.0 |
| 10 | `v1.4.0` (> 1.2.1) mit Fix → Ablauf A; Reservierung endet | `v1.4.0` | – | **1.4.0/1.4.0** | nach Gate 3 **1.4.0/1.4.0** |

Ohne Schritt 9 brächte `v1.4.0` den Fehler zurück (Regression). `git cherry-pick`
überträgt einen Commit als neuen Commit; `-x` vermerkt die Herkunft
([git-cherry-pick](https://git-scm.com/docs/git-cherry-pick)). Im Diagramm heisst
`hotfix/1.2.1` aus Syntaxgründen `Hotfix_1_2_1`:

```mermaid
gitGraph
  commit id: "Release 1.2.0" tag: "v1.2.0"
  branch Hotfix_1_2_1
  checkout main
  branch dev
  checkout dev
  commit id: "Feature 1.3"
  checkout main
  merge dev id: "Release 1.3.0" tag: "v1.3.0"
  checkout dev
  commit id: "1.4 Teil 1"
  checkout main
  merge dev id: "main 1.4 unfertig"
  checkout Hotfix_1_2_1
  commit id: "Fix + Regressionstest"
  commit id: "Version 1.2.1" tag: "v1.2.1"
  checkout dev
  cherry-pick id: "Fix + Regressionstest"
  commit id: "1.4 fertig"
  checkout main
  merge dev id: "Release 1.4.0" tag: "v1.4.0"
```

#### Hypothesen und Prüfpunkte für 324-3 (heutiger Workflow)

| # | Hypothese | Beleg im Code | Prüfpunkt / Entscheid 324-3 |
|---|---|---|---|
| H1 | Release-Workflow lehnt `v1.2.1` ab (nicht auf `main`) | [release.yml](../.github/workflows/release.yml): `git merge-base --is-ancestor "$GITHUB_SHA" origin/main` | In Wegwerf-Kopie bestätigen. Main-Regel **nicht** lockern, sondern geschützte Linie `hotfix/X.Y.Z` (PR-Pflicht) mit eigener Prüfung: Der Hotfix-Tag muss auf dem überprüften Commit des zugelassenen, geschützten Hotfix-Branches liegen. Ausgangs-Tag ist der im Incident-/Freigabeprotokoll konkret dokumentierte, freigegebene prod-Stand; geprüft werden die Abstammung von diesem Tag und der reviewte Patch |
| H2 | Version und Changelog passen nur, wenn der Hotfix-Commit `1.2.1`/`[1.2.1]` enthält | «Check release conditions» liest `build.gradle`/`CHANGELOG.md` des Tags | Hotfix-Commit trägt Version; main erhält sie beim Zurückführen **nicht** |
| H3 | Auch Deploy (auto und manuell) lehnt `v1.2.1` ab | `trusted_tag` (Z. 240–246) verlangt main-Abstammung | Gleiche Hotfix-Prüfung im Planer als expliziter Pfad mit Zielangabe |
| H4 | Ein Hotfix kann spätere Pläne für höhere Versionen scheitern lassen | `select_releases` (Z. 71–106) wählt den höchsten kleineren Release und verlangt dessen frühere Veröffentlichung; die main-Abstammung prüfen danach `trusted_tag`/`plan_release` (Z. 289–326) | Erscheint `v1.3.1` nach `v1.4.0`, scheitert ein Neuplan für `v1.4.0` an der Zeitfolge, sonst an der Abstammung. Ersatz: Vergleich pro Komponente gegen belegten Zielstand (B) |
| H5 | `check_running_base` lehnt neuere laufende Versionen ab | `parse_version(current) > parse_version(plan["tag"])` | Hotfix/Rollback als expliziter Tupel-Pfad |
| H6 | GitHub «latest» ist keine Umgebungsaussage | Hotfix kann als «latest» markiert werden ([GitHub Docs](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)) | «latest» und Default-Sortierung nie zur Auswahl nutzen |
| H7 | *Konditional:* **Wenn** Release-Workflow (H1) **und** Planer (H3) künftig Hotfix-Tags zulassen und **kein** expliziter Filter eingebaut wird, kann der Auto-Deploy (`workflow_run`) ein Hotfix-Release ungewollt nach staging bringen und den dortigen Stand überschreiben | `workflow_run` nach jedem erfolgreichen `Release` | Expliziter Filter: Auto-Deploy nur für normale main-Kandidaten; Hotfix nur über Reservierung und expliziten Deploy |

### D: Fehler nach prod-Promotion von `v1.4.0` — Rollback oder Hotfix

Separates Szenario: `v1.3.1` lief nachweislich gut auf prod; `v1.4.0` wurde normal
befördert, die technischen Checks waren grün; später wird ein fachlicher Fehler gemeldet.

**Rollback** ist schneller und meist risikoärmer, wenn ein kompatibler, nachweislich
nicht betroffener Vorgänger existiert. **Hotfix** ist nötig bei Daten-/Schema-
Inkompatibilität, Sicherheitsfehler im Vorgänger, ebenfalls betroffenem oder nicht mehr
verfügbarem/prüfbarem Vorgänger.

**Bei Datenmigration** (heute keine, **K** Rangliste) kein blindes Artefakt-Rollback:
Zuerst die **aktuellen** Daten sichern. Ein Restore auf einen alten Datenstand verliert
eventuell neuere Spielstände; er ist nur zulässig, wenn dieser Verlust akzeptabel ist
(festgelegtes **RPO**: höchstens akzeptierter Datenverlust als Zeitspanne; **RTO**:
höchstens akzeptierte Wiederherstellungsdauer) und die Wiederherstellung erprobt ist.
Sonst: Schreibpause und Fix-forward oder abwärtskompatible Migration (erst erweitern,
später bereinigen).

| # | Schritt | main | dev (lokal) | staging | prod |
|---|---|---|---|---|---|
| 1 | `v1.4.0` in staging abgenommen | `v1.4.0` | – | 1.4.0/1.4.0 | 1.3.1/1.3.1 |
| 2 | Promotion, Checks grün | `v1.4.0` | – | 1.4.0/1.4.0 | **1.4.0/1.4.0** |
| 3 | Incident: fachlicher Fehler | `v1.4.0` | Analyse | 1.4.0/1.4.0 | 1.4.0/1.4.0 |
| **R4** | **Weg R:** Incident-Rollback auf protokolliertes Tupel `v1.3.1`/`v1.3.1` | `v1.4.0` | – | 1.4.0/1.4.0 (Analyse) | **1.3.1/1.3.1** |
| R5 | Fix auf main → `v1.4.1` → Gate 2/3 | `v1.4.1` | Fix | 1.4.1/1.4.1 | **1.4.1/1.4.1** |
| **H4a** | **Weg H, main releasefähig** (Rollback unzulässig): Fix auf main → `v1.4.1` → staging | `v1.4.1` | Fix | **1.4.1/1.4.1** | 1.4.0/1.4.0 (Schaden begrenzen) |
| **H4b** | **Weg H, main nicht releasefähig:** wie C, `hotfix/1.4.1` ab `v1.4.0`, reserviertes staging | unverändert bis Rückführung | Fix | **1.4.1/1.4.1** | 1.4.0/1.4.0 (Schaden begrenzen) |
| H5 | Gate 2/3 für `v1.4.1`; bei H4b Rückführung wie C, Schritt 9 | `v1.4.1` bzw. Fix nach Rückführung | – | 1.4.1/1.4.1 | **1.4.1/1.4.1** |

**Zwei Arten von Rollback:**

| Art | Auslöser | Status |
|---|---|---|
| Automatisches Zurücksetzen im Deploy-Lauf | Healthcheck nach Aktivierung scheitert; Host stellt vorherigen Zustand her, Lauf rot | **I**, belegt mit `v1.5.1` (zurück auf `1.5.0`) |
| Manueller Incident-Rollback | Mensch entscheidet nach fachlichem Fehler | **I** als `workflow_dispatch` mit Tag (beide Komponenten, belegt mit `v1.3.0`); **P** als tupelbasierter Workflow |

**Tupelbasierter Incident-Rollback (P):** Eingabe Ziel und altes Tupel aus dem
Freigabeprotokoll (keine Vorwärtslogik, kein Build, kein Tag) → Target-Check und Sperre
→ Assets gegen protokollierte Digests prüfen, aktivieren → Versionen und Console-Probe
prüfen → Status protokollieren (wer, wann, Grund, Tupel vorher/nachher, Lauf-Link).
**Scheitert der Rollback:** Stopp, Incident, Host-Zustand (Zeiger, Versionen, Dienste)
klären; keine Erfolgsmeldung, keine Promotion.

---

## Teil 4: Verbindliche Projektregeln

Gültig ab 324-2/324-3 (**P**); heute schon Geltendes ist mit **I** markiert. Gates siehe
Teil 3.

### Branching und Tagging

1. Feature-Branch → PR nach `dev` → PR nach `main`; CI und Coverage-Gate grün
   (**I** als Repo-Regel, [RELEASE.md](../RELEASE.md)).
2. Normale Releases nur als Tag `vX.Y.Z` auf gemergtem `main`-Commit, passend zu
   `build.gradle` und Changelog (**I**).
3. Ein Tag mit veröffentlichtem Release wird **nie** verschoben oder gelöscht (**I**);
   Korrekturen bekommen eine neue Patchversion.
4. Hotfixes über geschützte, PR-pflichtige `hotfix/X.Y.Z` ab dem prod-Tag der
   betroffenen Komponente; bei mehreren Komponenten aus verschiedenen Releases gemäss
   C (gemeinsame Basis oder getrennte Patches, ganzes Tupel testen). Eigene
   Vertrauensprüfung (**P**). Fix per Cherry-pick mit Regressionstest über `dev` nach
   `main`, bevor der nächste Kandidat entsteht.

### Promotion

1. Ein Branch-Push löst nur CI aus, nie einen Cloud-Deploy (**I**).
2. Automatisch nach staging geplant wird nur ein **normaler Kandidat** (Release eines
   main-Tags), dessen **App-Stand sich im Ziel tatsächlich ändert** (Vergleich pro
   Komponente gegen den belegten Zielstand, **P**). Entscheidend ist dieser Vergleich,
   nicht ein pauschales Dateinamenmuster «nur Doku». Heute bleibt bei einem reinen
   Doku-Release der Stand unverändert (**I**, `v1.5.3`). Hotfixes und das Nachholen
   eines bereits abgenommenen Kandidaten laufen nur **explizit**.
3. Nach prod kommt nur ein abgenommenes Tupel mit Digests, manuell und mit Freigabe;
   keine neuen Artefakte, nie «latest».
4. Jeder Deploy: fail-closed Target-Check, Sperre, Digest-Prüfung vor Aktivierung,
   Healthcheck danach; Zielstatus nur nach bestandenem Healthcheck fortschreiben.
5. Unbekannter Zielstand → Abbruch; erlaubt ist nur eine explizite Reinstallation eines
   bekannten Tupels.

### Rollback-Regel

- Incident-Rollback nur auf ein früher abgenommenes und betriebenes Tupel, nur über den
  tupelbasierten Rollback-Workflow (D).
- Rollback bei kompatiblem, nicht betroffenem Vorgänger, sonst Hotfix (Kriterien in D).
- Scheitert ein Rollback oder das automatische Zurücksetzen: Stopp und Incident.
- Danach wird vorwärts behoben (neue Version), nie umgetaggt.

### Tests und Gates — Verweis auf 450-1

Welche Tests in Gate 1 bis 3 laufen, welche Quality Gates gelten und wer entscheidet,
legt **Auftrag 450-1** fest. [testkonzept.md](testkonzept.md) beschreibt heute
Teststufen und Coverage-Gate, **noch keine** Promotion-Gates für staging oder prod.

### Ablauf normale Promotion

```mermaid
flowchart TD
  D["dev lokal: Feature-Branch"] --> P["Push und PR in Integrationsbranch dev"]
  P --> CI{"CI grün?<br/>Repo-Regel"}
  CI -- nein --> D
  CI -- ja --> M["PR dev nach main mit Version + Changelog, Merge"]
  M --> T["Tag vX.Y.Z auf gemergten main-Commit"]
  T --> G1{"Gate 1: Release-Checks<br/>Tag = Version, main-Abstammung,<br/>Tests, Coverage, Smoke"}
  G1 -- rot --> D
  G1 -- grün --> R["GitHub Release:<br/>JAR, Frontend-ZIP, Runtime-ZIP + SHA-256"]
  R --> CH{"Normaler Kandidat mit<br/>geändertem App-Stand im Ziel?"}
  CH -- nein --> ND["Kein Auto-Deploy;<br/>Nachholen nur explizit"]
  CH -- ja --> S["staging: Target-Check, Lock,<br/>Plan pro Komponente, Prüfsummen"]
  S --> SPRE{"Prüfungen vor<br/>Aktivierung ok?"}
  SPRE -- nein --> SAB["Abbruch, nichts zurückzusetzen,<br/>Lauf rot"]
  SAB --> D
  SPRE -- ja --> SHC{"Healthcheck nach Aktivierung:<br/>Versionen + Console-Probe ok?"}
  SHC -- nein --> SRB{"Automatisches<br/>Zurücksetzen ok?"}
  SRB -- ja --> D
  SRB -- nein --> INC["Stopp, Incident,<br/>Host-Zustand klären"]
  SHC -- ja --> SOK["Zielstatus staging fortschreiben"]
  SOK --> G2{"Gate 2: frisches Testergebnis<br/>für dieses Tupel gemäss 450-1"}
  G2 -- abgelehnt --> X["Als abgelehnt protokolliert,<br/>prod unverändert"]
  X --> D
  G2 -- freigegeben --> F["Freigabeprotokoll:<br/>Ziel-Tupel, Commits, Digests"]
  F --> G3{"Gate 3: manuelle<br/>prod-Promotion bestätigt?"}
  G3 -- nein --> W["Wartet, prod unverändert"]
  G3 -- ja --> PD["prod: Target-Check, Lock,<br/>Digests gegen Freigabe prüfen"]
  PD --> PPRE{"Prüfungen vor<br/>Aktivierung ok?"}
  PPRE -- nein --> PAB["Abbruch, prod unverändert"]
  PPRE -- ja --> PHC{"Healthcheck nach<br/>Aktivierung ok?"}
  PHC -- nein --> PRB{"Automatisches<br/>Zurücksetzen ok?"}
  PRB -- ja --> PI["Lauf rot, Incident-Analyse,<br/>prod auf bisherigem Tupel"]
  PRB -- nein --> INC
  PHC -- ja --> OK["Zielstatus prod fortschreiben"]
```

### Ablauf Hotfix

```mermaid
flowchart TD
  E["Fehlermeldung aus prod"] --> A{"Kompatibler Vorgänger,<br/>nachweislich nicht betroffen?"}
  A -- ja --> RB["Incident-Rollback mit<br/>protokolliertem Tupel"]
  RB --> RBC{"Rollback-Prüfung ok?"}
  RBC -- nein --> INC["Stopp, Incident,<br/>Zustand klären, keine Promotion"]
  RBC -- ja --> FF["Fix vorwärts als neue Version über main"]
  A -- nein --> L["Fehler lokal am prod-Tag nachstellen"]
  L --> H["hotfix/X.Y.Z ab prod-Tag der betroffenen<br/>Komponente oder gemeinsamer Basis"]
  H --> FX["Fix + Regressionstest,<br/>Version + Changelog, PR, CI grün"]
  FX --> TG["Tag vX.Y.Z auf Hotfix-Commit"]
  TG --> G1{"Gate 1: Release-Checks<br/>mit Hotfix-Vertrauensprüfung"}
  G1 -- rot --> FX
  G1 -- grün --> RS["staging reservieren:<br/>Tupel protokollieren, Sperre setzen"]
  RS --> SD["Expliziter Deploy des<br/>Hotfix-Tupels nach staging"]
  SD --> G2{"Gate 2: frischer Regressionstest<br/>und Smoke für dieses Tupel ok?"}
  G2 -- nein --> NP2["Abgelehnt, neue Patchversion,<br/>kein Umtaggen"]
  NP2 --> FX
  G2 -- ja --> G3{"Gate 3: manuelle<br/>prod-Promotion bestätigt?"}
  G3 -- nein --> W["Wartet, prod unverändert"]
  G3 -- ja --> PD["prod: Target-Check, Lock,<br/>Digests gegen Freigabe prüfen"]
  PD --> PPRE{"Prüfungen vor<br/>Aktivierung ok?"}
  PPRE -- nein --> PAB["Abbruch, nichts zurückzusetzen,<br/>prod unverändert"]
  PPRE -- ja --> HP{"Healthcheck nach<br/>Aktivierung ok?"}
  HP -- nein --> PRB{"Automatisches<br/>Zurücksetzen ok?"}
  PRB -- nein --> INC
  PRB -- ja --> AN["Lauf rot, Incident-Analyse"]
  AN --> FX
  HP -- ja --> ST["Zielstatus prod fortschreiben"]
  ST --> BK["Cherry-pick nur Fix + Regressionstest<br/>über dev nach main, CI grün"]
  BK --> NK["Korrigierter Kandidat mit höherer Version:<br/>Reservierung endet, normale Promotion"]
```

---

## Teil 5: Umsetzung 324-2 — staging und prod als getrennte Roots

**Stand 2. Dezember 2026.** Grundlage: Auftrag 324-2, PDF Version
`261119-5779d277-DIRTY-8ccd6a0f` (19.11.2026, 5 Seiten). Dieser Teil beschreibt nur
tatsächlich ausgeführte und zurückgelesene Schritte. IPs der beiden Spielseiten sind
bewusst öffentlich; Konto-ID, Zugangsdaten, State-Inhalte und Instanz-IDs stehen hier
nicht.

**Kurz:** Die bisherige Lab-Umgebung ist jetzt **staging** (übernommen, nicht neu
gebaut), **prod** ist neu. Beide nutzen **dasselbe Modul**, haben aber **eigene Roots
und eigene States**. Ein `destroy` von staging hat prod nachweislich nicht berührt.
Diese Abgabe umfasst **Teilaufgaben 1–3**; die GitHub-Actions-Anbindung (Teil 4) fehlt
bewusst. Die Promotion nach prod (Gates 2/3) ist **nicht** Teil von 324-2, sondern 324-3.

Die öffentlichen Lab-URLs sind nur bei laufender Lab-Session erreichbar. Alle Belege
unten sind **historisch vom 2. Dezember 2026**; sie behaupten keinen heutigen Deploystatus.

### 5.1 Entscheid: Wie trennt man zwei Umgebungen in OpenTofu?

**Was:** Drei übliche Varianten, um dieselbe Infrastruktur zweimal zu betreiben.
**Warum wichtig:** Der State entscheidet, *welche* AWS-Objekte ein `plan`/`destroy`
betrifft. Wer zwei Umgebungen über denselben State führt, kann mit einem Befehl beide
treffen.

| Variante | Wie | State | Risiko bei Fehlbedienung |
|---|---|---|---|
| **Ein Root + zwei `.tfvars`** | `tofu apply -var-file=prod.tfvars` | **Ein** State, solange kein Backend-Wechsel passiert | `destroy` mit staging-tfvars zeigt auf **denselben** State und damit auch auf prod-Objekte; tfvars ändern nur Eingaben, nicht den State-Ort |
| **Ein Root + Workspaces** | `tofu workspace select prod` | Ein State **pro Workspace** | Getrennt, aber nur, wenn vorher der **richtige Workspace ausgewählt** ist; die Auswahl ist unsichtbarer Zustand im Verzeichnis |
| **Ein Modul + zwei kleine Roots** (gewählt) | `tofu -chdir=infra/envs/staging …` bzw. `…/envs/prod` | Ein lokaler State **pro Verzeichnis** | Das Verzeichnis steht im Befehl selbst; ein falsches `-chdir` ist aber weiterhin möglich |

**Wichtig – ehrlich gesagt:** **Keine** dieser Varianten schützt gegen einen `destroy`,
der tatsächlich im falschen Ziel ausgeführt wird. Gewählt wurde die Root-Variante, weil
das Ziel im Pfad sichtbar ist, jede Umgebung eigene Ressourcen-IDs, eigene EIP,
eigene Security Group und einen eigenen State-Lineage hat und weil sich kein
vergessener Workspace-Zustand einschleichen kann. Zusätzlich schützt bei prod nur der
AWS-Terminierungsschutz der EC2 (siehe 5.3) – nicht die übrigen prod-Ressourcen.

**Aufwand dieser Wahl:** einmalige Übernahme des bestehenden States (5.2), zwei
Verzeichnisse mit je `init`, Lockdatei und tfvars, doppelte Pflege der dünnen Root-Dateien.
Die eigentliche Infrastruktur steht nur einmal im Modul.

**Wie es aufgebaut ist:**

```text
infra/modules/tictactest/   EC2, Key-Pair, Security Group, EIP, EIP-Zuordnung, Bootstrap
infra/envs/staging/         Root staging: environment = "staging", moved.tf, eigener State
infra/envs/prod/            Root prod:    environment = "prod", eigener State
infra/retired-root.tf       sperrt die alte Root infra/ (siehe 5.2)
```

| Gehört der Umgebung (eigene Ressource, eigene ID) | Nur gelesen (`data`, geteilt, nie gelöscht) |
|---|---|
| EC2, SSH-Key-Pair, Security Group, Elastic IP, EIP-Zuordnung | Standard-VPC, Standard-Subnetz, AMI, `LabInstanceProfile`/`LabRole` |

### 5.2 Übernahme der bestehenden Umgebung als staging

**Was:** Die laufende Lab-Umgebung wurde **ohne Neuaufbau** in den Root
`infra/envs/staging` übernommen. Ihre Ressourcen hiessen vorher z. B.
`aws_instance.server`, jetzt `module.tictactest.aws_instance.server`.

**Warum nicht einfach neu bauen?** Gleiche Adresse und unterbrechungsfreier Betrieb.
Ohne Umbenennung im State hätte OpenTofu «alte Adresse löschen, neue Adresse erstellen»
geplant.

**`moved` gegenüber `tofu state mv`:**

| | `moved`-Block ([moved.tf](../infra/envs/staging/moved.tf)) | `tofu state mv` |
|---|---|---|
| Art | **Deklarativ**, im Code, versioniert und reviewbar | **Sofort und manuell** auf dem State |
| Sichtbar im Plan | Ja: «has moved to …», zusammen mit allen anderen Änderungen | Nein, wirkt vor dem Plan |
| Fehler | Plan zeigt sie vor dem Apply | Der State ist bereits verändert |

Gewählt: `moved`, fünf Blöcke für die fünf verwalteten Ressourcen. Datenquellen brauchen
kein `moved`; sie werden neu gelesen.

**Voraussetzungen und Regeln:**

1. **Sicherung vor Kopie:** Der alte State wurde vor dem Kopieren nach
   `infra/envs/staging/` ausserhalb von Git gesichert.
2. **Identischer Bootstrap:** Das Modul rendert dieselbe User Data wie die alte Root.
   Sonst hätte die Übernahme zusätzlich eine `user_data`-Änderung (Stop/Start) enthalten.
3. **Alte Root absichtlich gesperrt:** [retired-root.tf](../infra/retired-root.tf)
   verlangt eine unerfüllbare OpenTofu-Version. `init`/`plan`/`apply`/`destroy` direkt in
   `infra/` scheitern sofort. Ohne diese Sperre würde ein Plan dort gegen den alten State
   alle früheren Objekte als «löschen» vorschlagen.
4. **Keine alten State-Kopien weiterverwenden:** Die Sicherung ist ein datierter
   Nachweis, kein Arbeitsstand. Nie über einen gültigen State kopieren.

**Beleg (2. Dezember 2026, ursprüngliche Übernahme):**

| Prüfung | Ergebnis |
|---|---|
| Plan | **0 add, 4 change, 0 destroy**, dazu **5 moved** |
| Die 4 Änderungen | nur Tags `Name`/`Environment` an EIP, Security Group, SSH-Key-Pair und EC2 |
| EIP-Zuordnung | unter den 5 moved, ohne Änderung (nicht taggbar) |
| AWS-IDs | alle fünf unverändert |
| Spiel-URL | die ursprüngliche URL blieb gleich |
| Laufende Versionen | Backend/Frontend `1.5.2`/`1.5.2`, unverändert |

**Bewusst beibehalten:** Der `key_name` des Key-Pairs und der Name der Security Group
behalten bei staging den Legacy-Stamm. Beide Attribute sind in AWS unveränderlich
(*ForceNew*): Eine Umbenennung hätte Key-Pair bzw. Security Group und damit die EC2
ersetzt. Die Umgebung ist stattdessen an den `Name`-/`Environment`-Tags erkennbar.

**Systemdisk:** Beim ersten Übernahme-Apply wurde die Root-Disk bewusst **nicht**
getaggt, damit der Plan nur die vier Tag-Updates enthielt. Das Taggen folgte als eigener
Schritt am 2. Dezember 2026, auf dem **neu aufgebauten** staging (5.4) nach dem
`v1.5.3`-Rollout:

| Prüfung | Ergebnis |
|---|---|
| Separater staging-Plan | einziges Update **in-place** an `root_block_device.tags`/`tags_all` (`Environment=staging`, `Name`-Tag der Root-Disk); **kein Ersatz** |
| Apply und Rücklesen | Plan angewendet; Tags mit `aws ec2 describe-volumes` am Volume bestätigt |
| prod | Volume trägt `Environment=prod` seit der Erstellung (5.3) |
| Abschluss | `tofu plan -detailed-exitcode` auf **beiden** Roots mit Exit-Code **0** (keine Abweichung) |
| Zugang und Versionen | bisheriger privater Tunnel zeigt auf die neue staging-VM, deren ED25519-Hostschlüssel gegen AWS geprüft ist; beide Versionsrouten melden auf beiden Umgebungen `v1.5.3` |

### 5.3 prod neu aufgebaut

**Was:** Root `infra/envs/prod`, ohne `moved` und ohne State-Übernahme.
**Resultat:** **5 erstellt.**

| Eigenschaft | prod |
|---|---|
| SSH-Key-Pair | eigenes, getrennt von staging |
| Security Group | öffentlich nur TCP/80; **kein TCP/22-Ingress** |
| Instanz | gleiche Klasse wie staging: `t3.micro`, 8 GiB `gp3`, verschlüsselt |
| Adresse | eigene Elastic IP, öffentlich `184.192.63.67` |
| Terminierungsschutz | EC2 `disable_api_termination` gesetzt und über AWS zurückgelesen |
| Grösse | pro Root konfigurierbar (`instance_type`; prod lässt `t3.micro`–`t3.medium` zu) |

**Grenze des Terminierungsschutzes:** Er ist eine **AWS-Einstellung der EC2**, kein
OpenTofu-`prevent_destroy`. Er verhindert das Terminieren der Instanz über die API;
EIP, Security Group und Key-Pair schützt er **nicht**, und er hindert OpenTofu nicht
daran, einen Löschplan zu erstellen.

### 5.4 Belege für die Isolation

**Frage:** Kann man staging komplett abbauen, ohne dass prod etwas merkt?

| # | Schritt (2. Dezember 2026) | Ergebnis |
|---|---|---|
| 1 | Bereits veröffentlichten Release `v1.5.3` manuell über den bestehenden SSM-Weg auf **prod** deployt; kein `tofu`, keine Infrastrukturänderung | SSM-Befehl **21 s**; beide Versionsrouten melden `1.5.3` |
| 2 | **staging `destroy`**, 12:56:46–12:57:27 UTC | Exakt die **5 staging-IDs** gelöscht; IDs und State-Lineage von prod waren getrennt; staging-State danach leer; alte VM `terminated`, alte EIP nicht mehr vorhanden |
| 3 | staging-Wiederaufbau | **5 erstellt**, Infrastruktur um **12:57:58 UTC** fertig |
| 4 | prod-Probe während der staging-Arbeiten | **20 erfolgreiche Runden, keine fehlgeschlagene**; jede Runde: beide Versionsabfragen `1.5.3` und HTTP 200 für `/console/`; Abstand ungefähr 3 s, **nicht lückenlos garantiert**. prod-State unverändert |
| 5 | `v1.5.3` manuell über SSM auf das neue staging | Neue IP `184.193.60.208`; SSM **29 s**; beide Versionsrouten geprüft |

- Es wurde **kein neuer Tag und kein neuer Release** erstellt; zum Prüfzeitpunkt liefen
  beide Umgebungen mit denselben veröffentlichten Assets unter getrennten URLs.
- Der private Admin-Tunnel zu staging wurde auf die neue Adresse umgestellt, nachdem der
  neue SSH-Hostschlüssel gegen die AWS-Konsolenausgabe geprüft war.
- Die Deploys sind als manuelle SSM-Läufe belegt, nicht als automatische
  GitHub-Deployments (Variablen und tatsächlich geprüfte Punkte in
  [deployment.md](deployment.md#auftrag-324-2-bis-teilaufgabe-3)).

### 5.5 Was diese Abgabe nicht umsetzt

| Thema | Stand |
|---|---|
| GitHub-Actions-Neuverknüpfung mit staging/prod, Variable-Workflow, live Workflow-Nachweis | 324-2 **Teil 4**, nicht in dieser Abgabe; `deploy.yml` bleibt unverändert mit Environment `learner-lab` |
| prod-Deployjob, prod-Secrets, Promotion | **nicht vorhanden**, Auftrag 324-3 |
| Zugriffsbeschränkung staging, Banner | weiter **P** aus Teil 2 |

### 5.6 Merksätze

- **State vs. Cloud:** Der State ist OpenTofus Notizzettel, welche AWS-Objekte zu
  welcher Adresse gehören. Die Cloud ist die Wirklichkeit. Zwei Umgebungen brauchen zwei
  Notizzettel.
- **Plan vs. Apply:** `plan` zeigt, was passieren *würde*; erst `apply` ändert AWS. Ein
  guter Plan ist kein Beleg für ein Resultat.
- **Provision vs. Deploy:** `tofu apply` baut die Maschine; der manuelle SSM-Deploy
  wählt die App-Version darauf. Ein Release braucht kein Apply.
- **Variable vs. Secret:** Variablen sind lesbare Zielangaben (Region, Instanz-ID, URL)
  und kommen aus dem Root des Ziels; Secrets sind Zugangsdaten und werden nie ausgegeben.
- **Ziel im Pfad:** Wer staging meint, liest Outputs aus `infra/envs/staging`, wer prod
  meint, aus `infra/envs/prod`. Der SSM-Preflight auf diesem Branch prüft Konto und
  Instanz-ID, aber keinen Zielnamen.
- **Nachweis vs. Ist:** Ein belegter Deploy vom 2. Dezember sagt nichts darüber, was
  heute läuft; Lab-URLs antworten nur bei laufender Session.

---

## Quellen

- Auftrag 324-1: «Warum mehrere Umgebungen? – Umgebungskonzept für TicTacTest»,
  Berufsbildungsschule Winterthur, 19. November 2026, Version
  `261119-5779d277-DIRTY-8ccd6a0f`. Verwendet: S. 1 Ausgangslage, S. 2–3 Teil 1,
  S. 3–4 Teil 2, S. 5–6 Teil 3, S. 6–7 Teil 4/Checkliste.
- Repo: [deployment.md](deployment.md) (Auftrag 3, Abschnitt 16, «Defekter Release»,
  «Wiederaufbau nach destroy und apply»), [webkonsole.md](webkonsole.md),
  [testkonzept.md](testkonzept.md), [RELEASE.md](../RELEASE.md),
  [infra/README.md](../infra/README.md), [ci.yml](../.github/workflows/ci.yml),
  [release.yml](../.github/workflows/release.yml),
  [deploy.yml](../.github/workflows/deploy.yml),
  [plan-release-deploy.py](../scripts/plan-release-deploy.py) (Z. 71–106, 240–246,
  262–286, 289–326), [nginx.conf](../infra/bootstrap/nginx.conf),
  damals `infra/variables.tf` (heute [staging/variables.tf](../infra/envs/staging/variables.tf)),
  [install-runtime.sh](../infra/bootstrap/install-runtime.sh)
- [The Twelve-Factor App (de)](https://12factor.net/de/): III Konfiguration, X Dev-Prod-Vergleichbarkeit
- [git-cherry-pick](https://git-scm.com/docs/git-cherry-pick)
- [GitHub Docs: Managing releases in a repository](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)
- Auftrag 324-2, PDF Version `261119-5779d277-DIRTY-8ccd6a0f`, 19. November 2026, 5 Seiten
- [OpenTofu: Refactoring (`moved` blocks)](https://opentofu.org/docs/language/modules/develop/refactoring/)
- [OpenTofu: `tofu state mv`](https://opentofu.org/docs/cli/commands/state/mv/)
- [OpenTofu: Workspaces](https://opentofu.org/docs/language/state/workspaces/)
- [OpenTofu: `lifecycle` / `prevent_destroy`](https://opentofu.org/docs/language/meta-arguments/lifecycle/)
- [AWS EC2: Termination protection](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Using_ChangingDisableAPITermination.html)
- [GitHub Docs: Managing environments for deployment](https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-deployments/managing-environments-for-deployment)
