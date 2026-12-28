# <img src=".github/banner.svg" alt="Einfacht: eine Terminal-Sitzung mit drei realen rc=1-Abbrüchen und ihren Korrekturen — check_facts (unbelegte Zahl in STATE.md, behoben per Ledger-Zitat), check_secrets (geleakter AWS-Zugriffsschlüssel, behoben per Löschen der Datei) und trust.py --verify-seal (veränderte versiegelte Kerndatei, behoben per git restore); jeder erneute Lauf endet mit rc=0.">

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**Sprachen:** [English](README.md) · [简体中文](README.zh.md) · **Deutsch** (`README.de.md`) — per `check_readme_sync.py` strukturell verzahnt. Wer eine Datei ändert, ändert alle drei, sonst meldet sich die CI sofort.

Coding-Agents behaupten gern „alle Prüfungen bestanden“ und „Zahlen aktualisiert“. Einfacht hört auf, ihnen — oder sich selbst — aufs Wort zu glauben. Es trennt **gemessene Fakten**, **unveränderliche Regeln** und **offene Arbeit**, läuft aus einem SHA256-versiegelten Kern (`zreflect/SEAL.json`, `ANCHORS.json`) und lässt jedes Tor zuerst beweisen, dass es wirklich fehlschlagen kann, bevor man ihm ein Bestehen abnimmt (`harness.py`). Wenn du je einen „behobenen“ Bug wiedergefunden oder Doku-Zahlen vom Vormonat gesehen hast: komm rein.

| Datei | Inhalt | Durchsetzung |
|---|---|---|
| `FACTS.json` (optional) | Messwerte (`[[key]]`) | JSON-Einzelquelle (`value` + `steps`); von `check_facts_replay.py` wiederholt |
| `reflect-local/principles.json` | Lokale Regeln + `zreflect/doc.py` `RULES` | JSON-Einzelquelle; `check_facts_replay.py` führt strukturierte `steps` bei jedem Commit aus |
| `questions/` | Offene Arbeit (JSON-Kopf ab Byte 0 + `steps`/`argv`) | Schließt erst, wenn `check_questions.py` unter `shell=False` `rc=0` sieht — „Close“ klicken beweist nichts |
| `HISTORY.md` | Hintergrund & Post-Mortems | Die einzige Datei, in der Prosa erlaubt ist; von allen Scanflächen ausgeschlossen |

## 📘 Zentrales Handbuch & austauschbare Freigaben

Die Kernprüfungen brauchen nur Python 3.11+ und die Standardbibliothek. Setup-Befehle und CLI-Regeln werden hier absichtlich **nicht** wiederholt — ein zweites Handbuch veraltet immer. Das eine lebende Handbuch, das wir für Mensch und Coding-Agent aktuell halten, ist [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md): dort stehen `REFLECT_PARALLEL`, schlüssellose Rolling-OIDC-Upgrades auf `main` (`gh attestation verify` gegen `upstream_workflow`, ohne manuelle GitHub Releases) und Out-of-Band-Freigaben. Willst du dein eigenes Einfacht? Einfach forken, anpassen und auf das eigene `main` pushen — OIDC testiert deine eigenen Releases automatisch, ganz ohne zentrale Release-Schlüssel. Auf einen Fork wechseln, downgraden oder jederzeit zurück zum Upstream geht über ein signiertes `suite.switch`.

Auch die Freigabe-Signatur ist kein Zwangspaket. Du kannst eigene Signier-Queues, Hardware-Key-Prüfungen oder beliebige Workflows direkt gegen [zreflect/trust.py](zreflect/trust.py) und [zreflect/trust_core.py](zreflect/trust_core.py) bauen. [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) ist nur eine optionale Referenzimplementierung (Ed25519 + ML-DSA-65; unter POSIX als `root`, unter Windows als `SYSTEM`/Administrator mit `icacls`-NTFS-ACLs). Die optionale Vertrauensprüfung nutzt unverändertes, nicht mitgeliefertes `cryptography` (optional: `ruff`, `mypy`).

## 🧱 Minimale `steps`: explizites `raw -> result`

Kein YAML-Konkurrent und keine Workflow-DSL — nur ein einfaches JSON-Step-Format für `FACTS.json`, `principles.json` und `questions/`, das einen rohen Befehlsaufruf explizit in ein Exit-Code-Urteil übersetzt. Jeder Step kennt nur **zwei Schlüssel**:

```json
[
  { "argv": ["python3", "scripts/check.py"] },
  { "argv": ["node", "scripts/smoke.mjs"] },
  { "argv": ["grep", "-q", "TODO", "src/main.rs"], "rc": 1 }
]
```

- **`argv`** (Pflicht): Argumentliste für jedes beliebige ausführbare Programm (keine Allowlist — `python3`, `bash`, `node`, `cargo`, `uv`, `zig` usw.). `python3` / `python` nutzen automatisch den aktuellen Interpreter (`sys.executable`) — ganz ohne `{}`-Platzhalter.
- **`rc`** (optional, `0..255`, Standard `0`): erwarteter Exit-Code — Steps laufen **strikt seriell** und brechen bei der ersten Abweichung ab.
- **Standardmäßig keine Zusatzschlüssel**: Unbekannte Felder werden laut abgelehnt. Ein optionales repo-weites `steps.json` (`{"fields": {"<name>": [{"argv": [...], "rc": 0?}]}}`, in `ANCHORS.json` verankert, ohne Verschachtelung und ohne `after`) hängt serielle Vorab-Wächter über `zreflect/steps.py` (`run_step`, `run_steps_serial`) an: Jeder Wächter erhält `EINFACHT_STEP`; liefern **alle** angehängten Felder `0`, wird `execute` übersprungen; der erste Fehler/Timeout/Abbruch schließt übrige Felder kurz, schreibt `<field>!=0` / `<field>=timeout` / `<field>=error` nach `stderr` und führt `execute` ohne `EINFACHT_STEP` aus (ohne versteckten Lauf-Cache). Umgebungsvariablen, Textabgleiche oder Verzweigungen gehören in ein Skript, das per `argv` aufgerufen wird.

## 🏗️ Festgezogenes Rank-0-Fundament

Drei reine Rank-0-Module ohne Suite-Imports bilden nur mit der Standardbibliothek die festgezogene Basisschicht:

| Modul | Ebene | Vertrag |
|---|---|---|
| [zreflect/knobs.py](zreflect/knobs.py) | Repo-Konfiguration | Einzelnes `REGISTRY` (`file`, `list`, `dir`, `path`, `number`, `bool`, `value`), `knobs.json`-Auflösung mit Env-Verboten (`RUNTIME_ENV_KNOBS = {"REFLECT_LANG"}`), strikt booleschem `REFLECT_PARALLEL`, `positive_number`, `get_list`, `get_optional`, `dir_name` und `REFLECT_PHASES` |
| [zreflect/meta.py](zreflect/meta.py) | Eintrags-AST | Einziger Literal-Dict-Parser, Validator und Verzeichnis-Entdecker für `GATE = {...}` und `MODULE = {"selftest": bool}` (`parse_file`, `is_gate_file`, `discover_dir`, `discover_all`) |
| [zreflect/steps.py](zreflect/steps.py) | Einzelschritt-Runner | Reiner Interpreter für `{argv, rc?}` und flaches AND-Skip-`steps.json` mit `run_step` und `run_steps_serial` (`Popen(shell=False)`, Timeout, Prozessbaum-Abbruch, Tiefenschutz, ohne versteckten Lauf-Cache) |

## 🧭 Entwicklungspfad

Frühere Notizen (inklusive der Vorgeschichte ab `2026-09-26` in `Octave-Full-Wasm`) stehen in [HISTORY.md](HISTORY.md). Hier ist, was tatsächlich im Git-Verlauf dieses Repositories passiert ist:

| Datum | Phase | Was passiert ist |
|---|---|---|
| `2026-09-27`–`2026-10-01` | Start & Umbenennung (`v0.1.0` → `Einfacht`) | Aus `Octave-Full-Wasm`s lokalem Faktenskript als `zcode-reflect` `v0.1.0` ausgegliedert; `FACTS.json` / `STATE.md`, ausführbare Fragen und Fail-First-Selbsttests aufgebaut, dann zu `Einfacht` mit dreisprachigem README-Abgleich umbenannt. |
| `2026-10-02`–`2026-11-17` | Wachstum & Eigentore | Plug-in-Tore, AST-Erkennung, `ruff`/`mypy`-CI, ausführbare `examples/` und `HISTORY.md` ergänzt. Nebenbei die eigenen Fehler erwischt: ein Vorzeigetor `check_i18n`, das still nie lief, eine `replay: false`-Ausnahme ohne einzigen Nutzer, ein Pflichtfeld `why`, das niemand las, und ein still verschlucktes `env -0` unter macOS. |
| `2026-11-18` | Frühjahrsputz | Shell-Shims, Env-Skripte, Sprachpaket-Fragmente und Kleinstmodule in einem Rutsch entfernt; Sprachpakete auf 3 Einzeldateien (`en`/`zh`/`de`) gebündelt, `SKILL.md` gekürzt und von MIT auf MPL-2.0 umgestellt. |
| `2026-11-19`–`2026-11-20` | Härtung & Scope-Läufe | Lücken-Audits geschlossen, `impact.py`-Auswahl ergänzt und Trust v1 mit Offline-Ed25519-Freigabeprüfung eingeführt. |
| `2026-11-21`–`2026-12-06` | Trust v2, Rückbauten & OIDC | Reine Algebra (`trust_core.py`) von Adaptern (`trust.py`) getrennt, Referenz-Signaturbackend nach `Einfacht-Approver` ausgelagert, `wontfix` abgeschafft, `check_right.py` nach 5 Tagen wieder entfernt, alte Release-Signaturen durch GitHub-Actions-OIDC-Atteste (`attest-suite.yml`) ersetzt, einen Einweg-Schichten-DAG mit 6 AST-Regeln festgezogen und 58 ungenutzte i18n-Keys gelöscht. |
| `2026-12-18`–`2026-12-25` | `shell=False`, Plug-in-Tore & parallele CI | `--auto`-Polling und `macos-latest`-CI ergänzt; Fragen, Regeln und Fakten auf JSON-Header ab Byte 0 und gemeinsames `gate.run_steps` (`shell=False`) umgestellt; `check_arch`, `check_contracts` und `check_deadcode` als Plug-in-Tore ergänzt; Parallelität hinter explizitem `REFLECT_PARALLEL` in `knobs.json` gebündelt, `gates.yml` in 3 parallele Jobs geteilt und OIDC-Atteste an grünes `gates` + `readme-sync` gekoppelt. |
| `2026-12-26` | Rückbau & optionaler Parallel-Schalter | 12 Wrapper-/Theater-Tore zurückgebaut (Q88) und `REFLECT_PARALLEL` auf optionales striktes JSON-Bool umgestellt (Standard `false`, falls weggelassen). |
| `2026-12-27` | `file.edit`, eingefrorene `steps` & reines JSON | Steuerung in `knobs.json` gebündelt, `suite.switch` auf owner-only angehoben, normale Freigaben zu `file.edit` vereint (alte Namen bleiben prüfbar), `steps` auf `[{argv, rc?}]` ohne `contains`/`not_contains`/`env` und Allowlist eingefroren, `{python}` auf `python3` umgestellt, tote Zeitstempel entfernt und gerenderte `STATE.md`/`PRINCIPLES.md`-Ansichten zugunsten von JSON-Einzelquellen abgeschafft. |
| `2026-12-28` | Rank-0-Trio festgezogen & `gate.py` verschlankt | Das Rank-0-Fundament ohne Suite-Imports festgezogen: `zreflect/knobs.py` (`REGISTRY`, `knobs.json`, Env-Verbote, `positive_number`, `get_list`, `get_optional`, `dir_name`, `REFLECT_PHASES`), `zreflect/meta.py` (Literal-Dict-Erkennung für `GATE`/`MODULE`, ohne `name_dependent`, `name`/`desc` und Prosa-`off_reason`, Q93) sowie `zreflect/steps.py` (`run_step`/`run_steps_serial`, flaches AND-Skip-`steps.json`, `EINFACHT_STEP`, `stderr`-Grund, `Popen`/Timeout/Prozessbaum/Tiefe, ohne Lauf-Cache, Q92); `zreflect/gate.py` von 1.392 Zeilen auf seinen gemeinsamen Plattformkern geschrumpft, bei beibehaltener Eintrags-Parallelität (Q94; anschließend samt `registry.py` in `i18n.py`, `steps.py` und `harness.py` überführt). |

## 🗂️ Repository-Karte

- **Einziges lebendes Handbuch**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **Zustand, Regeln & offene Arbeit**: [FACTS.json](FACTS.json) · [reflect-local/principles.json](reflect-local/principles.json) · [questions/](questions/)
- **Hintergrund & Repo-Notizen (kein Handbuch)**: [HISTORY.md](HISTORY.md) · [AGENTS.md](AGENTS.md)
- **PR schicken?** Es gibt noch keine `CONTRIBUTING.md` — Issues, Bugreports und kleine, präzise Patches sind trotzdem willkommen. Ergänze deine Commit-E-Mail im selben PR in `ALLOW` unter [reflect-local/authors.py](reflect-local/authors.py), damit dich das Repo nicht für einen Fremden hält (nur repo-lokal, nicht im Consumer-Install). [secrets.json](secrets.json) enthält nur Scan-Pfade und Ausnahmen — keine Zugangsdaten.

## ⚖️ Lizenz

[MPL-2.0](LICENSE)
