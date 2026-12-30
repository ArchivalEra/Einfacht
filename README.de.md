# <img src=".github/banner.svg" alt="Einfacht-Wortmarke über einem minimalen Terminal, das echte aufgezeichnete pre-commit-Befehle und Originalausgaben dieses Repositories einzeln abspielt und sanft in den nächsten Befehl überblendet.">

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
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

## 🚀 Installation

Erfordert Python 3.11+ (nur Standardbibliothek für Kernprüfungen). Im Root des Ziel-Repositories ausführen:

```bash
# 1. Versiegelten Kern aus deinem Einfacht-Checkout kopieren
cp -r /path/to/Einfacht/zreflect .

# 2. Grundkonfiguration und questions/ anlegen (überschreibt nichts)
python3 zreflect/facts.py --init

# 3. Optionales pre-commit-Template kopieren und nach eigener Wahl einbinden
#    (.git/hooks/pre-commit, husky, lefthook oder pre-commit)
mkdir -p reflect-local && cp zreflect/hook.py.tmpl reflect-local/hook.py
# z. B.: printf '#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/reflect-local/hook.py"\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
```

Optional:
- **Vertrauen & Freigaben**: `pip install cryptography` und dann `python3 zreflect/trust.py --init --pub /path/to/signing_pub.pem`
- **Maschinenlesbare JSON-Exporte**: `python3 zreflect/facts.py show --json` gibt `{"facts": {...}, "rules": {...}}` aus und `python3 zreflect/harness.py --gates --json` die flache, geordnete `REFLECT_GATES`-Liste für eigene Consumer-Ansichten.
- **Spätere Aktualisierung**: Es gibt kein Upgrade-Subsystem. Prüfe zuerst die GitHub-OIDC-Herkunft mit `python3 zreflect/trust.py --verify-attest /path/to/Einfacht` (`gh` CLI erforderlich), kopiere das neue `zreflect/`-Verzeichnis über das alte, führe die Gates aus und gebe die Änderung an `zreflect/SEAL.json` (`file.edit`) frei, falls Anker aktiv sind.

## 📘 Zentrales Handbuch & austauschbare Freigaben

Die Kernprüfungen brauchen nur Python 3.11+ und die Standardbibliothek. CLI-Regeln und Betriebsdetails werden hier absichtlich **nicht** wiederholt — ein zweites Handbuch veraltet immer. Das eine lebende Handbuch, das wir für Mensch und Coding-Agent aktuell halten, ist [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md): dort stehen `continue`-Steuerung, Kopieren-statt-Upgrade und Out-of-Band-Freigaben (`file.edit` für verankerte Dateien inkl. `zreflect/SEAL.json`, owner-only `key.rotate` für Signaturschlüssel). Willst du dein eigenes Einfacht? Einfach forken, anpassen und `zreflect/` in dein Repo kopieren.

Auch die Freigabe-Signatur ist kein Zwangspaket. Du kannst eigene Signier-Queues, Hardware-Key-Prüfungen oder beliebige Workflows direkt gegen [zreflect/trust.py](zreflect/trust.py) und [zreflect/trust_core.py](zreflect/trust_core.py) bauen. [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) ist nur eine optionale Referenzimplementierung (Ed25519 + ML-DSA-65; unter POSIX als `root`, unter Windows als `SYSTEM`/Administrator mit `icacls`-NTFS-ACLs). Die optionale Vertrauensprüfung nutzt unverändertes, nicht mitgeliefertes `cryptography` (optional: `ruff`, `mypy`).

## 🧱 Minimale `steps`: explizites `raw -> result`

Kein YAML-Konkurrent und keine Workflow-DSL — nur ein einfaches JSON-Step-Format für `FACTS.json`, `principles.json` und `questions/`, das einen rohen Befehlsaufruf explizit in ein Exit-Code-Urteil übersetzt. Jeder Step kennt nur **drei Schlüssel**:

```json
[
  { "argv": ["python3", "scripts/check.py"] },
  { "argv": ["node", "scripts/smoke.mjs"] },
  { "argv": ["grep", "-q", "TODO", "src/main.rs"], "rc": 1 }
]
```

- **`argv`** (Pflicht): Argumentliste für jedes beliebige ausführbare Programm (keine Allowlist — `python3`, `bash`, `node`, `cargo`, `uv`, `zig` usw.). `python3` / `python` nutzen automatisch den aktuellen Interpreter (`sys.executable`); `"{python}"` wird weiterhin als Alias akzeptiert.
- **`rc`** (optional, `0..255`, Standard `0`): erwarteter Exit-Code — Steps laufen in **strikter Deklarationsreihenfolge** und brechen bei der ersten Abweichung ab.
- **`continue`** (optionales striktes JSON-Boolean, Standard `false`): `"continue": true` startet den Step sofort in einer lokalen `pending`-Liste und läuft weiter; jeder normale Step (`false`/weggelassen) wirkt als natürliche Barriere und wartet zuerst auf alle vorherigen `pending`-Steps (kein globales Budget, keine Umsortierung).
- **Standardmäßig keine Zusatzschlüssel**: Unbekannte Felder werden laut abgelehnt. Ein optionales repo-weites `steps.json` (`{"fields": {"<name>": [{"argv": [...], "rc": 0?}]}}`, in `ANCHORS.json` verankert, ohne Verschachtelung und ohne `after`) hängt synchrone Vorab-Wächter über `zreflect/steps.py` (`run_step`, `run_steps_diag`, `run_steps_serial`) an: Jeder Wächter erhält das vollständige validierte Step-JSON (mit `rc` Standard `0`) in `EINFACHT_STEP`, ohne dass der Kern Feldwerte interpretiert; liefern **alle** angehängten Felder `0`, wird `execute` übersprungen; der erste Fehler/Timeout/Abbruch schließt übrige Felder kurz, schreibt `<field>!=0` / `<field>=timeout` / `<field>=error` nach `stderr` und führt `execute` ohne `EINFACHT_STEP` aus (ohne versteckten Lauf-Cache). Umgebungsvariablen, Textabgleiche oder Verzweigungen gehören in ein Skript, das per `argv` aufgerufen wird.

## 🏗️ Festgezogenes Rank-0-Fundament

Zwei reine Rank-0-Module ohne Suite-Imports bilden nur mit der Standardbibliothek die festgezogene Basisschicht:

| Modul | Ebene | Vertrag |
|---|---|---|
| [zreflect/knobs.py](zreflect/knobs.py) | Repo-Konfiguration & Gate-Orchestrierung | Einzelnes `REGISTRY` (`file`, `list`, `dir`, `path`, `number`, `positive_int`, `bool`, `map`, `value`), `knobs.json`-Auflösung mit Env-Verboten (`RUNTIME_ENV_KNOBS = {"REFLECT_LANG"}`), flaches `REFLECT_GATES` mit `continue`, `positive_number`, `get_list`, `get_optional` und `dir_name` |
| [zreflect/steps.py](zreflect/steps.py) | Einzelschritt-Runner | Zustandsloser Interpreter für `{argv, rc?, continue?}` und flaches AND-Skip-`steps.json` mit aufruferseitigem `SingleFlight`, `run_step`, `run_steps_diag` und `run_steps_serial` (kein globaler veränderlicher Zustand, `Popen(shell=False)`, Timeout, Prozessbaum-Abbruch, Kern-Tiefenschutz, keine temporären Dateien, ohne versteckten Lauf-Cache) |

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
| `2026-12-28` | Ein-Tages-Rückbau: `impact`, `gate`, `registry`, `meta` raus | `knobs.py` und eigenständiges `steps.py` (`run_step`/`run_steps_serial`, flaches AND-Skip-`steps.json`, Single-Flight-Dedup, ohne Lauf-Cache, Q92) festgezogen, `impact.py`, `gate.py` und `registry.py` entfernt (in `i18n.py`, `steps.py` und `harness.py` überführt) und anschließend das kurz zuvor extrahierte `meta.py` (Q93) samt `GATE`/`MODULE`-Dicts und `REFLECT_PHASES` ebenfalls zurückgebaut — Gate-Orchestrierung liegt jetzt in `knobs.json` (`REFLECT_GATES`, `steps`-Syntax), `harness.py` von 1.072 auf [[harness_lines]] Zeilen geschrumpft. |
| `2026-12-29`–`2026-12-30` | Eingefroren, Upgrade-System entfernt & Repo-Dedup | `ruff.toml` nach `reflect-local/ruff.toml` verschoben; `hook.py` nach `zreflect/` verlegt und 4h04m33s später samt `--chain`/`--uninstall` entfernt (`hook.py.tmpl` → `reflect-local/hook.py` wiederhergestellt); `check_cache.py` / `steps.json` am selben Tag ergänzt und wieder gelöscht; `REFLECT_MAX_DEPTH` und `act`-Fehlerprotokolle in `check_act.py` ergänzt; das Upgrade-/Kompatibilitäts-/`suite.switch`-Subsystem (`--upgrade`, `--migrate`, `RETIRED_REGISTRY`, `verify_upgrade.py`) entfernt und nur die schlüssellose OIDC-Attestierung (`attest-suite.yml` + gehärtetes `--verify-attest`) für Kopieren + Freigabe (`file.edit` / `key.rotate`) behalten; `check_duplicate.py` (ohne `parallel`-Semantik) auf repo-weite `steps`-Erkennung neu geschrieben und überholte/doppelte Tickets nach `HISTORY.md` archiviert (57 → 13 Fragen); `--verify-attest` an die Kleinschreibungs-/URI-Zertifikatsfelder von `gh attestation verify --format json` angepasst; sowie `facts.py show --json` und `harness.py --gates --json` ergänzt. |

## 🗂️ Repository-Karte

- **Einziges lebendes Handbuch**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **Zustand, Regeln & offene Arbeit**: [FACTS.json](FACTS.json) · [reflect-local/principles.json](reflect-local/principles.json) · [questions/](questions/)
- **Hintergrund & Repo-Notizen (kein Handbuch)**: [HISTORY.md](HISTORY.md) · [AGENTS.md](AGENTS.md)
- **PR schicken?** Es gibt noch keine `CONTRIBUTING.md` — Issues, Bugreports und kleine, präzise Patches sind trotzdem willkommen. Ergänze deine Commit-E-Mail im selben PR in `ALLOW` unter [reflect-local/authors.py](reflect-local/authors.py), damit dich das Repo nicht für einen Fremden hält (nur repo-lokal, nicht im Consumer-Install). [secrets.json](secrets.json) enthält nur Scan-Pfade und Ausnahmen — keine Zugangsdaten.

## ⚖️ Lizenz

[MPL-2.0](LICENSE)
