# TicTacToe

Ein kleines TicTacToe-Spiel in Java mit einem menschlichen Spieler (`HumanPlayer`) und einem Computer-Spieler (`PerfectPlayer`), der nie verliert. Der einfache `GreedyPlayer` (belegt stets das erste freie Feld) bleibt für Tests erhalten.

## Web-App

| Umgebung | Adresse | Zweck |
|---|---|---|
| **prod** | <http://184.192.63.67/> | Öffentliche Spielseite |
| **staging** | <http://184.193.60.208/> | Test- und Abnahmeumgebung |

Beide liegen im AWS Learner Lab, nur über HTTP (kein TLS). Die öffentlichen Lab-URLs
sind nur bei laufender Lab-Session erreichbar. Die Nachweise (beide Umgebungen auf
`v1.5.3`) sind historisch vom 2. Dezember 2026, keine Aussage über den heutigen
Deploystatus. Nach einem Wiederaufbau ändern sich die Adressen; massgeblich sind dann die
OpenTofu-Outputs des jeweiligen Roots. Hintergrund:
[docs/environments.md](docs/environments.md#teil-5-umsetzung-324-2--staging-und-prod-als-getrennte-roots).

**Abgabe 324-2:** Diese Fassung umfasst die Teilaufgaben 1–3 (staging übernommen, prod
aufgebaut, getrennte States, manuelle SSM-Deploys). Die GitHub-Actions-Anbindung an
staging/prod (Teil 4) ist nicht enthalten; `deploy.yml` nutzt unverändert `learner-lab`.

## Dokumentation

| Thema | Dokument |
|---|---|
| Auftrag 324: Umgebungskonzept (324-1) und Umsetzung staging/prod (324-2, Teilaufgaben 1–3) | [docs/environments.md](docs/environments.md), [docs/deployment.md](docs/deployment.md#auftrag-324-2-bis-teilaufgabe-3), [infra/README.md](infra/README.md) |
| Auftrag 1: Web-Konsole, Frontend, Versionsabfrage | [docs/webkonsole.md](docs/webkonsole.md) |
| Auftrag 2: Infrastruktur mit OpenTofu, manuelles Deployment, Robustheit | [infra/README.md](infra/README.md), [docs/deployment.md](docs/deployment.md) |
| Auftrag 3: Secrets-Konzept, automatisches Deployment, Nachweise, Promotion | [docs/deployment.md](docs/deployment.md#auftrag-3-deployment-konzept--freigegeben-24-november-2026) |
| Release-Prozess und Änderungen | [RELEASE.md](RELEASE.md), [CHANGELOG.md](CHANGELOG.md) |
| Tests | [docs/testkonzept.md](docs/testkonzept.md), [docs/tests.md](docs/tests.md) |

### Merksätze (Infrastruktur)

- **State vs. Cloud:** Der State ist OpenTofus Liste «diese Adresse = dieses AWS-Objekt»;
  die Cloud ist die Wirklichkeit. Getrennte Umgebungen brauchen getrennte States.
- **Plan vs. Apply:** `plan` zeigt, was passieren würde; erst `apply` ändert etwas.
- **Provision vs. Deploy:** `tofu apply` baut die Maschine, der (hier manuelle)
  SSM-Deploy wählt die App-Version darauf. Ein neuer Release braucht kein Apply.
- **Variable vs. Secret:** Variablen sind lesbare Zielangaben (Region, Instanz-ID, URL)
  aus dem Root des Ziels, Secrets sind Zugangsdaten und werden nie ausgegeben.
- **Ziel im Pfad:** Werte für staging kommen aus `infra/envs/staging`, für prod aus
  `infra/envs/prod`.
- **Nachweis vs. Ist:** Ein belegter Deploy ist ein Zeitpunkt, kein Dauerzustand.

## Voraussetzungen

- JDK 25 (wird über den Gradle-Toolchain-Mechanismus bei Bedarf automatisch bezogen)

## Dev Container einrichten

Die Entwicklungsumgebung ist ein fertig gebautes Image aus der GitHub Container Registry
(`ghcr.io/philderks/tictactest-devcontainer`): Alpine mit JDK 25, Gradle und einem Benutzer
mit UID:GID 1000:1000. Dieselbe Version wird auch von der CI/CD-Pipeline verwendet.

1. [VS Code](https://code.visualstudio.com/) und die Erweiterung [Dev Containers](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers) installieren (Docker muss lokal laufen).
2. Einmalig an der Registry anmelden (das Package ist privat, Token-Scope `read:packages`):

   ```bash
   echo "$GITHUB_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
   ```

3. Repository in VS Code öffnen und über die Befehlspalette **Dev Containers: Reopen in Container** ausführen.
4. Das freigegebene Image wird automatisch gezogen, VS Code ist danach startklar.

Nach einem `git pull` mit aktualisierter DevContainer-Version bietet VS Code den Rebuild
automatisch an. Versionierung, Freigabeprozess und Continuous Deployment des Containers
sind in [docs/devcontainer.md](docs/devcontainer.md) beschrieben.

Alternativ mit [GitHub Codespaces](https://github.com/features/codespaces) direkt im Browser starten: **Code → Create codespace on main**.

## Spielen

Das fertige JAR der neuesten Version liegt unter [Releases](https://github.com/philderks/450-tictactest-mvk/releases/latest):

```bash
java -jar tictactest-<version>.jar
```

### Im Browser spielen (lokaler Versuch)

Das unveränderte Release-Jar läuft über `ttyd` in einer Web-Konsole. Das statische
Frontend in [`frontend/`](frontend/) bettet sie ein und zeigt Backend- und
Frontend-Version an; es benötigt weder Framework noch Build-Schritt.

Startbefehle, `config.js` und die CORS-Freigabe für getrennte Ports sind in
[docs/webkonsole.md](docs/webkonsole.md#teil-3--statisches-frontend) beschrieben.
Das automatische Deployment auf AWS aus Auftrag 3 beschreibt [docs/deployment.md](docs/deployment.md#15-deployworkflow-deployyml--24-november-2026);
staging/prod mit manuellen SSM-Deploys (324-2 bis Teilaufgabe 3) steht im
[Abschnitt 324-2](docs/deployment.md#auftrag-324-2-bis-teilaufgabe-3).

## Build

```bash
./gradlew build
java -jar build/libs/tictactest-<version>.jar
```

## Tests

```bash
./gradlew test
```

Die Tests sind nach dem Given-When-Then-Muster in [docs/tests.md](docs/tests.md) dokumentiert.

## CI

Bei jedem Push/Pull-Request auf `main` führt die GitHub-Actions-Pipeline ([.github/workflows/ci.yml](.github/workflows/ci.yml)) automatisch Tests, Coverage-Prüfung und Build aus – im selben DevContainer-Image wie lokal. Ein Pull Request wird zusätzlich vom [Coverage Gate](.github/workflows/coverage-gate.yml) gegen `main` geprüft.

Der DevContainer selbst wird über den Git-Commit-Hash versioniert, mit dem Merge nach `main` freigegeben und per automatischem Pull Request ausgerollt – siehe [docs/devcontainer.md](docs/devcontainer.md).

## Release

Ein Release entsteht nur durch einen bewusst gesetzten Tag `vX.Y.Z` auf `main`. Der Workflow [release.yml](.github/workflows/release.yml) testet, baut und veröffentlicht das JAR sowie ab 1.1.0 versionierte Frontend- und Runtime-Archive, jeweils mit SHA-256-Prüfsumme. Das Runtime-Archiv enthält die Anleitung zum Start ohne Git-Checkout. Ablauf, Versionierungsregeln und Voraussetzungen: [RELEASE.md](RELEASE.md). Änderungen pro Version: [CHANGELOG.md](CHANGELOG.md).
