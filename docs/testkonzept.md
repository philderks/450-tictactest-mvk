# Testkonzept · TicTacTest

| Version | Datum | Änderung |
|---|---|---|
| 1.0 | 24.11.2026 | [Ausgangsstand](https://github.com/philderks/450-tictactest-mvk/blob/f022f95/docs/testkonzept.md): lokale Tests, CI und TZ-01 bis TZ-05. |
| 2.0 | 16.12.2026 | 450-1/2 und 324-3: Testverteilung, Gates, Abnahme, Betrieb und Kapazität. |

[Umgebungsmatrix und Abläufe](environments.md) · [Gates](#quality-gates-und-abnahme-324-3) · [Protokolle](abnahme/) · [Betriebsnachweise](deployment.md#nachweise-324-3)

Dieses Dokument beschreibt die Teststrategie für TicTacTest: Testziele, Stufen, Werkzeuge, Grenzen und Erfolgskriterien. Aktuelle Einzeltests und Messwerte sind in [tests.md](tests.md) und [ist-situation.md](ist-situation.md) dokumentiert.

## Ziel

Die Kernlogik des Spiels (Gewinnerkennung und Spielablauf) soll zuverlässig durch automatisierte Tests abgesichert sein, sodass Änderungen (z.B. neue Spieler-Strategien) mit Vertrauen vorgenommen werden können. Die CI-Pipeline ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) prüft Branch-Pushes und Pull Requests nach `main`; reine Markdown-/Doku-Änderungen, `gh-pages` und Pushes auf `hotfix/**` sind von der regulären Push-CI ausgenommen. Hotfix-Tags durchlaufen die Release-Prüfungen.

| Testziel | Nachweis / Erfolgskriterium |
|---|---|
| TZ-01 Gewinnlogik und Regeln | Alle acht Gewinnlinien, Negativfälle, Unentschieden und ungültige Spielerzüge in Unit-/Integrationstests. |
| TZ-02 Strategien | Greedy-Verhalten im Spiel, PerfectPlayer (gewinnt/blockiert/verliert nie), sowie legale Züge und unverändertes Brett mit jqwik. |
| TZ-03 Konsolenverhalten | Block, O-Sieg und Draw via `main()` gegen den `PerfectPlayer` (seit 1.5.0, X kann nicht mehr gewinnen), ungültige/böswillige Eingaben und EOF mit zeitbegrenzten E2E-Tests. |
| TZ-04 Automatisierte Qualitätskontrolle | Unit- und E2E-Tests grün, mindestens 90 % **Branch Coverage** im JaCoCo-Gate; PIT-Report vorhanden (derzeit kein PIT-Gate). |
| TZ-05 Nachvollziehbarkeit | JUnit-/E2E-, JaCoCo- und PIT-Reports im CI-Lauf; Soll/Ist der E2E-Fälle dokumentiert. |

## Werkzeuge

- **JUnit Jupiter 6.1.3** als Test-Framework, inkl. `@ParameterizedTest`/`@MethodSource`; **AssertJ 3.27.7** für Assertions.
- **JUnit Pioneer 2.3.0** für `@StdIo` und **jqwik 1.10.2** für Property-Tests.
- **JaCoCo 0.8.16** erzeugt HTML/XML/CSV und erzwingt bei `check` mindestens 90 % Branch Coverage der regulären `test`-Suite; **PIT 1.30.1** erstellt einen Mutationsbericht ohne Mindestwert.
- Ausführung mit dem Gradle-Wrapper und **Java 25**: `./gradlew test` für Unit-/Integrationstests (inkl. jqwik); `./gradlew e2eTest` für Konsolen-E2E-Tests; `./gradlew check` führt beide und das JaCoCo-Gate aus; `./gradlew pitest` läuft separat. Die E2E-Source-Set-Tests erhöhen nicht automatisch die JaCoCo-/PIT-Messwerte der regulären Suite.

## Aufbau / Teststufen

Die Teststufen sind Unit-Tests für Logik und Strategien, Integrationstests für `play(...)` und separate E2E-Tests über `main(...)`.

### 1. Unit-Tests für reine Logik

Betrifft `TicTacToeMain.isWin(...)`: eine reine, zustandslose Funktion ohne Seiteneffekte – ideal für isolierte Unit-Tests.

- Alle 8 Gewinnlinien (3 Reihen, 3 Spalten, 2 Diagonalen) werden parametrisiert abgedeckt (`isWin_detectsAllWinningLines`).
- Negativfälle: volles Brett ohne Gewinner (Unentschieden-Board), falsche Farbe gewinnt nicht.
- `toBoard(String)` baut und validiert lesbare neunstellige X/O/`.`-Testbretter; die acht Gewinnlinien werden nur einmal über `@MethodSource` geprüft.

### 2. Unit-Tests für Spieler-Strategien

Betrifft Implementierungen von `TicTacToePlayer`: `GreedyPlayer` wird im vollständigen Spiel sowie beim vollen Brett geprüft; `PerfectPlayer` wird auf sofortigen Sieg, Block, nie verlorene Spiele, legales Feld und unverändertes Eingabebrett geprüft. Der jqwik-Property-Test erzeugt 100 Zugfolgen für erreichbare, noch nicht abgeschlossene Stellungen. Die umgekehrte Farbauswahl (`Stone.opponent()`) hat zwei eigene Tests.

### 3. Integrationstests für den Spielablauf

Betrifft `TicTacToeMain.play(...)`: orchestriert zwei Spieler über mehrere Runden und kombiniert Spielerlogik + Gewinnerkennung. Hier wird das Zusammenspiel getestet, nicht mehr die Einzelteile isoliert.

Abgedeckt:
- Deterministischer Spielverlauf zwischen zwei `GreedyPlayer`n endet mit erwartetem Sieger.
- Guard-Klausel: dieselbe Spielerinstanz für beide Seiten wirft `IllegalArgumentException`.

Abgedeckt sind auch ein Unentschieden (`play()` liefert `null`) und ein fehlerhafter Spielerzug (`IllegalStateException`).

### 4. End-to-End-Tests für den Konsoleneinstieg

[`TicTacToeE2ETest`](../src/e2eTest/java/ch/bbw/m450/tictactoe/TicTacToeE2ETest.java) ruft mit JUnit Pioneer `@StdIo` tatsächlich `main()` auf: Eingabe über `System.in`, Ausgabe bis zum Spielresultat über `StdOut`. Der Computer (`PerfectPlayer`) spielt optimal und verliert nie; die Partien sind deterministisch. Jeder Test hat ein JUnit-Timeout von 5 Sekunden in einem separaten Thread; dadurch kann ein hängender Build abgebrochen werden. Die Suite läuft isoliert über `./gradlew e2eTest`, als Teil von `check` und explizit in [CI](../.github/workflows/ci.yml) mit eigenem JUnit-Report-Artefakt. Testumgebung: Java 25, Gradle-Wrapper und JUnit 6/Pioneer 2.3.0.

| Testziel / Eingabe des Menschen (X) | Erwartetes Verhalten | Tatsächlich nach dem Fix (`e2eTest`) |
|---|---|---|
| E2E-01 `0,3,6` | Der Computer blockt das Gewinnfeld 6 | Feld 6 wird als belegt abgewiesen, kein Sieg |
| E2E-02 `0,1,3` | O gewinnt | Drei X-Aufforderungen, `winner is: CIRCLE` |
| E2E-03 `0,1,6,5,8` | Volles Spiel endet unentschieden | Fünf X-Aufforderungen, Schlussbrett und `it's a draw!` |
| E2E-04 `abc,0,1,3` | Text wird zurückgewiesen; nach neuer Eingabe geht das Spiel weiter | `Invalid input`, anschliessend O-Sieg |
| E2E-05 `99,0,0,1,3` | Zahl ausserhalb des Brettes und belegtes Feld werden zurückgewiesen | Zwei Rückfragen, anschliessend O-Sieg |
| E2E-06 Steuerzeichen, `-1`, überlaufende Zahl, `0,1,3` | Böswillige/fehlerhafte Eingaben verursachen weder ungefangene Ausnahme noch Endlosschleife | Drei Zurückweisungen, anschliessend O-Sieg innerhalb von 5 s |
| E2E-07 `abc`, Leerzeile, Leerzeichen, dann EOF | Endliche Folge ungültiger Eingaben darf nach EOF nicht endlos weiterlaufen | Drei Zurückweisungen, `Input ended. Game stopped.` innerhalb von 5 s |
| E2E-08 EOF vor dem ersten Zug | Kein Hängen oder Stacktrace ohne Eingabe | `Input ended. Game stopped.` innerhalb von 5 s |

**Gefundene Fehler und test-first-Behebung:** Zunächst wurde der Fall E2E-04 geschrieben und **vor der Auslagerung in den eigenen Source-Set** gezielt über `./gradlew test --tests '*TicTacToeE2ETest.invalidTextIsRejectedAndPlayerCanFinishGame'` ausgeführt: **rot** mit `NumberFormatException` in `HumanPlayer.play`. Erst danach wurde das Einlesen so geändert, dass Text zurückgewiesen und nochmals gefragt wird: derselbe Test **grün**. Analog war E2E-05 vor seiner Behebung rot (`IllegalStateException` bei `99`); ein EOF-Reproduktionstest war vor EOF-Behandlung rot (`NoSuchElementException`). Die aktuelle Suite läuft über `./gradlew e2eTest`. Die Spiellogik prüft weiterhin ungültige Züge anderer Spieler und kann dort `IllegalStateException` werfen. Ein unbegrenzt langer *laufender* Eingabestrom ist kein automatischer Abbruchgrund; die Timeout-Tests sichern den Testlauf ab, nicht einen generellen Schutz gegen alle denkbaren DoS-Angriffe.

**Erfolgskriterium:** Alle acht E2E-Tests und `./gradlew check` sind grün; kein Test überschreitet das Timeout. Die E2E-Tests werden separat von den Unit-Tests gezählt. Ein veröffentlichtes Release-JAR ist durch diese Tests nicht nachträglich geändert; beim nächsten Release laufen sie durch `build` mit. Der [CI-Lauf für `fbb7102`](https://github.com/philderks/450-tictactest-mvk/actions/runs/40367789784) hat beide Teststufen, JaCoCo, PIT, Build und Artefakt-Uploads erfolgreich ausgeführt. Lokal wurden nach der Testüberarbeitung auf `dev` 28 reguläre Tests, 8 E2E-Tests, 105/110 abgedeckte Branches (95,45 %) und 71/87 getötete Mutationen (82 %) gemessen. Messwerte sind Momentaufnahmen und nach Änderungen erneut zu prüfen.

## Grenzen und Risiken

- Der JaCoCo-Gate prüft Branches **nur** der regulären Tests; die eigene E2E-Suite wird separat ausgeführt. PIT hat kein Mindestziel; der aktuelle Wert liegt unter 90 %. Ausgabepfade und Grenzfälle können trotz grüner Tests überlebende Mutanten enthalten.
- Die Tests simulieren Konsoleneingaben und decken endliche fehlerhafte Folgen und EOF ab, aber keinen unbegrenzt weiterlaufenden Eingabestrom, extrem lange Eingabezeilen, Betriebssystem-/Terminalverhalten oder jede mögliche DoS-Variante. Timeout schützt die Testausführung, nicht alle realen Anwendungen.
- SonarLint wurde nicht ausgeführt; es gibt weder einen konfigurierten Scanner noch einen Analysebericht, daher sind null Warnungen nicht nachgewiesen. Die stabilen Versionen der in `build.gradle` deklarierten Test-/Coverage-/Mutationstools wurden am 26.10.2026 gegen Maven Central bzw. das Gradle Plugin Portal geprüft und JaCoCo auf 0.8.16 angehoben; zukünftige Releases sind dadurch nicht automatisch abgedeckt. Der GitHub-Ruleset erzwingt derzeit keine erfolgreichen CI-Checks vor dem Merge und erlaubt einen Rollen-Bypass; die Testpipeline ist deshalb kein garantierter Schutz für `main`. Näheres in [ist-situation.md](ist-situation.md).

## Namenskonvention & Dokumentation

- Testmethoden folgen dem Schema `methodeUnterTest_erwartetesVerhalten` (z.B. `isWin_returnsNoWinnerForDrawBoard`).
- Unit-/Integrationstests werden nach dem **Given-When-Then**-Muster in [docs/tests.md](tests.md) dokumentiert; die E2E-Fälle mit Erwartung und tatsächlichem Verhalten stehen in der Tabelle oben:
  - **Given**: Ausgangszustand
  - **When**: ausgeführte Aktion
  - **Then**: erwartetes Ergebnis

## Vorgehen bei neuen Features

1. Neue reine Logik (analog zu `isWin`) → Unit-Test mit Fixtures/parametrisierten Fällen.
2. Neue Spieler-Strategie → Unit-Test für deren `play(...)`-Verhalten isoliert.
3. Änderungen am Spielablauf (`play()`) → Integrationstest, der das Zusammenspiel mehrerer Spieler prüft.
4. Neue oder geänderte Konsolenabläufe → E2E-Test über `main()` ergänzen, erwartetes und tatsächliches Verhalten in der Tabelle nachführen.

## Quality Gates und Abnahme (324-3)

### Welche Tests gehören wohin?

| Ort | Tests, Werkzeug und Verantwortung | Bewusst nicht | Daten |
|---|---|---|---|
| Lokal/dev | Entwickler: JUnit, Pioneer, jqwik, Gradle, Node und Python automatisch; Bedienung im Browser manuell | Kein AWS-Zugriff nötig: schnell und reproduzierbar bleiben | Erfundene Bretter, Eingabefolgen und lokale Wegwerfstände |
| CI | Actions: Unit, Integration, CLI-E2E, JaCoCo, PIT, Web- und Deploymenttests; Autor beurteilt überlebende Mutanten | Keine Live-Partie oder Abnahme: Build hat keine Zielumgebung | Deterministische Fixtures, generierte Bretter, temporäre Dateien; keine echten Spielerdaten |
| staging | Actions: Smoke, Konfigurationsprüfung; QA spielt die Abnahmesuite im Browser, PO beurteilt Bedienung | Keine weitere Übersetzung der App, keine Last während der Abnahme: wir prüfen die ausgelieferten Dateien | Nur synthetische Partien, auch künftig keine echten Ranglisten oder Kopien von Produktivdaten; Teststände danach löschen |
| prod | Actions/Betrieb: kurze Smoke-Probe und lesende Umgebungsprüfung, Versions- und Hashvergleich | Keine Funktions-, Negativ- oder Lastspiele: Ressourcen gehören den Spielenden | Keine Testzüge oder persistenten Testdaten. Bei späterer Speicherung schon beim Verbindungsaufbau nur noch einen separaten lesenden Healthcheck nutzen. |

Die CLI sieht weder einen vom Proxy verschluckten WebSocket-Upgrade noch eine noch auf prod zeigende staging-Konsole. Sie bemerkt auch keine versteckte Versionsanzeige durch CSS und keine fehlende Umgebungskennzeichnung. Diese Fehler treten erst im Zusammenspiel von Browser, Server und Zielkonfiguration auf.

### Prüfbare Betriebsziele

| Ziel | Kriterium / Test |
|---|---|
| TZ-S01 | Konsole liefert HTML (200); die separate WebSocket-Probe erreicht den ersten Spielprompt ohne Zug. |
| TZ-S02 | Frontend lädt; beide sichtbaren Versionswerte und beide HTTP-Versionsdateien entsprechen dem geplanten Paar. |
| TZ-U01 | iframe und Direktlink zeigen auf `/console/` desselben Ursprungs, die Backend-Anfrage bleibt lokal; keine fremde Anfrage. |
| TZ-U02 | Das Wort STAGING steht genau auf staging im sichtbaren Seitentext. |
| TZ-U03 | Nur prod: vom Runner ist innerhalb von 3 s keine TCP-Verbindung auf Port 22 möglich. |
| TZ-U04 | Nur prod: keine Debugmarker, internen Pfade, Loopback-Adressen oder Java-Fehler gemäss Matrix in Oberfläche und Browserkonsole. |
| TZ-A01 | Anleitung, Rollen und Feldnummern entsprechen dem Spiel, erste Partie ohne Zusatzwissen möglich. |
| TZ-A02 | Eingaben erreichen die JVM, ungültige Züge ändern das Brett nicht, der Spielausgang ist richtig. |
| TZ-P01 | Nur die akzeptierten Bytes und Versionen erreichen prod; Rückkehr zum freigegebenen Paar ist möglich. |

[JUnit-Quellen](../src/environmentTest/java/ch/bbw/m450/tictactoe/) · [Workflow](../.github/workflows/deploy.yml). Mit Java 25 und Chrome (`CHROME` optional als ausführbarer Pfad) gegen die konfigurierte Umgebung:

```bash
export TICTACTEST_ENVIRONMENT=staging   # oder prod
export TICTACTEST_FRONTEND_URL="$(tofu -chdir=infra/envs/$TICTACTEST_ENVIRONMENT output -raw frontend_url)"
./gradlew environmentTest
# Für beide Tasks EXPECTED_BACKEND und EXPECTED_FRONTEND laut Deploymentplan exportieren:
./gradlew smokeTest environmentTest
```

`test` und `check` starten keine Netztests. Jeder Test hat 15 s, das Öffnen maximal 35 s. Kein Cache für entfernten Zustand. JUnit-Assumptions überspringen U03/U04 auf staging. Die Browserprüfung blockiert das Laden des iframe und fremde Zugriffe; die getrennte Smoke-Probe belegt kurz einen JVM-Platz. Ein Timeout kann auch einen Netzausfall bedeuten, kein Beweis für die gesamte Firewall. Von aussen sieht man weder IAM-Rechte noch Plattenzustand, private Listener oder alle Logausgaben: OpenTofu-Plan und Security Groups prüfen, über SSM Dienste, Ressourcen und Journale kontrollieren. Keine Portöffnung für einen Negativtest.

**Gegenprobe, 16.12.2026:** Die unveränderte Seite ohne Hinweis bewusst als staging geprüft (lokaler nginx mit Release-Dateien sowie AWS vor der Korrektur). Nur `stagingLabel` / TZ-U02 rot: erwartet `true`, erhalten `false`. Auszug aus dem lokalen AWS-Testreport vom 16.12., 07:11:09 UTC: `tests="4" skipped="2" failures="1" errors="0"`, `TZ-U02: Staging-Hinweis genau auf staging sichtbar` → `AssertionFailedError: expected: <true> but was: <false>`. Nach Einblenden am Proxy ohne Neubau: staging 2 bestanden, 2 übersprungen; prod 4 bestanden. Die je zwei Smoke-Tests waren grün. Damit ist insbesondere ein fehlendes Label kein Versionsfehler.

### Entscheidungstabelle

A = automatisch, M = menschlich. Jede Zeile ist eine notwendige Bedingung. Bei Rot wird der nächste Schritt gesperrt; niemand darf ein rotes technisches Gate überstimmen. Infrastrukturfehler beheben und denselben unveränderten Stand neu prüfen, Produktfehler in einer neuen Version beheben. Für reine Dokumentation ohne CI kontrolliert der Reviewer Links, Inhalt und Diff.

| Übergang / Ziel | Messbares Kriterium | Wer und Nachweis | Umsetzung in der Pipeline |
|---|---|---|---|
| Commit → main · TZ-01–05 | Build erfolgreich, 0 Testfehler, Branch Coverage ≥ 90 %, PIT-Bericht vorhanden | A: CI-Logs, JaCoCo und PIT; M: Reviewer beurteilt ungetestete Risiken im PR, weil Abdeckung keine Korrektheit beweist | `CI / build`, `web-checks`, Gradle `check`; PIT ohne Mindestscore. Grüne Checks vor Merge organisatorisch prüfen. |
| main → Release (G1) · TZ-04/05, P01 | Tag = Projektversion, nichtleerer Changelog, Commit auf main bzw. geprüfte Patch-Ausnahme, Build inkl. Tests grün | A: Release-Log, Assets und Commit; M: Autor vergleicht Änderungsumfang im Diff, fachliche Absicht ist nicht aus Dateinamen ableitbar | `Release / release`, `promotion.py release`; bei Fehler kein neues Deployment |
| Release → staging · TZ-P01 | Publizierter Tag und SHA stimmen, Zielkonto, Instanz, IP, Umgebung und SSM passen | A: `gate`, `deploy`, `report.json` | `workflow_run` nur nach Erfolg, `preflight`, Hashprüfung vor Aktivierung; falsches Ziel → Abbruch |
| staging → prod (G2, Verifikation) · TZ-S01/02, U01/02, P01 | Erfolgreicher staging-Lauf mit passendem Tag, Commits, Versionspaar und SHA-256 aller drei Assets; alle anwendbaren Tests grün | A: Run, `environment-staging` und `junit-staging` | `deploy` prüft Smoke vor Umgebung; `gate` prüft erfolgreichen Lauf und zugehörigen Report, nochmals vor Auslieferung |
| staging → prod (G2, Verifikation) · TZ-A01/02, 01/03 | Alle verpflichtenden Abnahmefälle bestanden, keine kritischen oder hohen Befunde, Patch zusätzlich mit vorher rotem Test | M: QA vergleicht reale Darstellung und Eingabe mit Soll, ordnet Auswirkungen im Protokoll ein | Inhalt und Schwere organisatorisch; `gate` verlangt eindeutig positiven Entscheid und Run-ID aus `docs/abnahme/vX.Y.Z.md` |
| staging → prod (G3, Validierung) · TZ-A01 | Keine ungeklärte Bedienhürde; PO akzeptiert Anleitung und verbleibende Risiken nach Sichtung der Rückmeldungen | M: PO im Protokoll; nachvollziehbare Zahlen allein beweisen keine Verständlichkeit | Organisatorisch vor dem Review; bei Zweifel Ablehnung statt Freigabe |
| staging → prod (G3, Verifikation) · TZ-05, P01 | Belege aktuell, Ziel und Tag korrekt, genau dieser Lauf genehmigt | M: Betrieb prüft Zeitfenster, Vorfälle und Belege in der Summary; nur der Mensch kennt aktuelle Nutzung und Änderungsstopp | Environment `prod`, Required Reviewer, kein Admin-Bypass; Gültigkeit organisatorisch |
| Nach prod inkl. Rollback · TZ-S01/02, U01–04, P01 | Beide Smokes und vier U-Tests bestanden, aktive Dateien stimmen | A: `deploy`, JUnit und `environment-prod`; M: Betrieb bewertet Störung anhand Logs | Host prüft Aktivierung, externer Fehler macht Job rot → Betrieb stoppt weitere Promotionen und entscheidet über Rückkehr |
| Hotfix · TZ-03/04, P01 | Nur Fix, Test und Metadaten gegen laufende prod-Basis; Regression vor Fix rot, danach grün | A: Release und Deploy; M: Entwickler prüft Vorher/Nachher am Fehler, da grün allein die Testwirkung nicht beweist | Herkunft, Patchnummer, Pfade, Testlauf und Basis technisch; Red-Nachweis im Protokoll. G1–G3 bleiben bestehen. |
| Rollback · TZ-P01, S01/02 | Früher akzeptiertes, in prod erfolgreich betriebenes Paar, keine bekannte Sperre | M: Betrieb wählt anhand vorheriger prod-Reports, weil ein alter Erfolg neue Risiken nicht ausschliesst | Derselbe manuelle `Deploy` mit G2/G3, Hashprüfung und Nachtests; Einsatzhistorie organisatorisch |

### Fehler, Freigabe und Verantwortung

| Klasse | Beispiel | Entscheidung |
|---|---|---|
| Kritisch | Fremdes Backend oder kein Spielstart | Sperren; in prod sofort Rückkehr prüfen. |
| Hoch | Legende 1–9 statt 0–8, falscher Sieger | Sperren, korrigieren und neu abnehmen. |
| Mittel | Hilfetext abgeschnitten, Anleitung separat erreichbar | Nur mit dokumentiertem Workaround, Verantwortlichem und Termin, wenn kein Pflichtfall scheitert. |
| Gering | Eingefügte Zahl mit Leerzeichen abgewiesen, einzelne Ziffer funktioniert | Im Protokoll erfassen, Korrektur einplanen. |

**Teammodell (sechs Personen):** Drei Entwickler bauen und prüfen sich gegenseitig. Eine unabhängige QA-Person spielt die Suite. Der Product Owner entscheidet über Nutzen und Restfehler. Eine Betriebsperson erteilt die technische Freigabe, nie die erstellende oder abnehmende Person. Der PO prüft eine neue Anleitung 15 Minuten mit einer Erstpartie. Drei externe Beta-Spielende versuchen je 10 Minuten ohne Hilfe ihr erstes Spiel; QA erfasst pro Version Startprobleme und Zitate anonymisiert im Issue und verlinkt es im Protokoll. Bei verwirrender Bedienung trotz grüner Automatik stoppt der PO die Freigabe bis zur Klärung und erneuten Validierung. Das ist ein Konzept, keine behauptete Beta-Studie.

**Einzelprojekt:** Der Inhaber `philderks` trägt alle Rollen und entscheidet in GitHub. Browserdurchläufe mit Assistenz liefern reproduzierbare Beobachtungen, aber weder unabhängige Abnahme noch einen Nutzertest. Eigene Erwartungen können Fehler verdecken. Dagegen helfen vorab definierte Sollwerte, Gegenproben und zeitlich getrenntes Review. Vor Freigabe Protokoll, Rückmeldungen, Testergebnisse, Hashes und offene Mängel lesen. Zustimmung gilt für genau einen Lauf; innerhalb von 72 Stunden nach Abnahme starten. Danach oder bei relevanter Konfigurationsänderung gleiches Paar neu auf staging prüfen und positiven Nachweis aktualisieren. Sobald abgelehnt, bleibt der Tag gesperrt; keine Umdeutung des Entscheids, auch nicht per manuellem Deploy. Änderungen am Protokoll sind über Git nachvollziehbar; der Inhaber mit Schreibrechten ist eine Vertrauensgrenze.

**Rückkehr:** Bei Ausfall, falscher Zuordnung oder schwerer Regression stoppt der Betrieb die Auslieferung. Ein interner Aktivierungsfehler darf unmittelbar die vorherige Installation wiederherstellen. Bei einem externen Fehler verlangt auch ein manueller Rollback das Review und gültige Belege. Keine abgelehnte, unbekannte oder inzwischen unsichere Version. Danach Prüfungen wie bei prod, zusätzlich den ursprünglichen Fehler kontrollieren; bei weiterem Fehler keine blinden Wiederholungen, Logs sichern und Ursache beheben.

### Abnahmesuite auf staging

Die drei Kernfälle überprüfen die Brücke zwischen Browser und Java statt alle Gewinnlinien zu wiederholen. Bei veränderter Eingabe kommen die beiden Randfälle hinzu. Frische Sitzung pro unabhängiger Partie, ausschliesslich auf staging.

| Fall / Ziel | Aktion und Soll | Warum |
|---|---|---|
| TC-A01 · TZ-A01/S02 | Seite öffnen, Rollen und Versionspaar lesen: Mensch X/CROSS beginnt, Rechner O/CIRCLE, passende Versionen. | Fachlich verständliche Zuordnung statt blossem HTTP 200. |
| TC-A02 · TZ-A01 | Legende Zeile für Zeile mit dem Prompt vergleichen: 0–2, 3–5, 6–8. | Verhindert falsche Orientierung trotz funktionierender JVM. |
| TC-A03 · TZ-A02/03 | Terminal fokussieren, 0, 1, 3 je mit Enter: Züge sichtbar, CIRCLE gewinnt. | Prüft Fokus, Übertragung und Ende der echten Partie. |
| TC-A04 · TZ-A02 | Zuerst 9: verständlicher Hinweis, Brett leer, danach legaler Zug möglich. | Fehlerbehandlung darf keine Sackgasse sein. |
| TC-A05 · TZ-A02 | Im frischen Spiel ` 4 ` mit Randabständen einfügen: X in der Mitte ohne zweite Eingabe. | Regression des Hotfixes; Pflicht ab Patch. |

**Nacharbeit:** [v1.7.0](abnahme/v1.7.0.md) wurde trotz grüner Automatik abgelehnt. Zuerst schlug `the field legend matches the zero-based Java prompt` gegen 1–9 fehl (1 von 6 rot), dann bestanden mit 0–8 alle sechs [Frontendtests](../scripts/tests/frontend.test.cjs). [v1.8.0](abnahme/v1.8.0.md) prüft die Korrektur. Protokolle stehen je Tag im [Abnahmeordner](abnahme/), nicht in einer überschreibbaren Latest-Datei.

**Reflexion:** Bei der Wiederholung am 16.12. mit Backend 1.8.0 und Frontend 1.10.0 dauerten Navigation, Abruf der Legende und die echte Folge 9, 0, 1, 3 in Chromium 2447 ms. Die vollständige [Patch-Suite](abnahme/v1.8.1.md) mit zwei frischen Sitzungen dauerte von 07:28:57 bis 07:29:03 UTC, rund sechs Sekunden. Das ist nur der maschinelle Teil. Für die ursprüngliche menschliche Sichtung und Dokumentation wurde keine Zeit gestoppt; die Wartezeit bis zum Review ist keine Testdauer. Zahlen, Fehlermeldung und Ergebnis sind automatisierbar. Ob ein neuer Spieler weiss, wohin er klicken soll, braucht einen unvoreingenommenen Menschen, idealerweise nicht den Autor. [Nachweis der Nachtests auf prod](https://github.com/philderks/450-tictactest-mvk/actions/runs/49745680918). Auf prod bleiben selbst kurze Verbindungen ein Risiko (JVM-Slot, CPU, Fehlalarme); keine Testspiele, Schreibzugriffe oder parallelen Lastproben.

### Kapazität · Planung, kein Lasttest

Ziel für eine kleine Demo: Drei gleichzeitige Partien (zwei Lernende und Lehrperson), 95. Perzentil vom Öffnen bis zum ersten bedienbaren Prompt höchstens 3 s. Am 16.12. meldete `/proc/meminfo` auf prod 934968 KiB gesamt und 647892 KiB verfügbar. Mit 128 MiB Reserve sowie pro JVM 64 MiB Heap-Limit und geschätzten weiteren 64 MiB für native Speicherbereiche, Threads und Konsole ergibt sich `floor((647892/1024 − 128) / 128) = 3`. Das ttyd-Limit von vier ist kein Leistungsnachweis. Zur Kalibrierung RSS/PSS mit `ps` und `smaps_rollup`, verfügbaren Speicher, CPU und JVM-Anzahl über SSM vergleichen.

Nur auf isoliertem staging: Ein externer [Playwright-Client](https://playwright.dev/java/docs/api/class-browsercontext) öffnet getrennte Browserkontexte, erfasst Prompt und Antwort auf Zug 0 je Sitzung. Jede Minute von einer auf drei Verbindungen erhöhen, zehn Minuten halten, beendete Partien bis zu mindestens 30 Starts ersetzen. Erfolg: p95 ≤ 3 s, keine Abbrüche, keine falschen Antworten, Reserve bleibt erhalten. Bei OOM, Dienstausfall, unter 128 MiB verfügbar oder zwei aufeinanderfolgenden Timeouts nach 10 s abbrechen. Kleinere staging-Instanzen zeigen Engpässe und Trends, beweisen aber keine prod-Kapazität. Bei Überlast drohen abgelehnte Verbindungen, langsame Starts und Prozessabbrüche; besser vor JVM-Start begrenzen, laufende Partien schützen und mit verständlichem Hinweis zum späteren Versuch auffordern.
