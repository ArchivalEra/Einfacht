# <img src="icon.svg" width="28" height="28" alt=""> Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**Sprachen:** [English](README.md) · [简体中文](README.zh.md) · **Deutsch** (`README.de.md`) — strukturell gegen Drift erzwungen durch `check_readme_sync.py` (Live-Badge `readme-sync` oben).

Einfacht trennt Repository-Aussagen in **Zustand** (`STATE.md`), **Prinzipien** (`PRINCIPLES.md`) und **abrechenbare Fragen** (`questions/` — eine Aufgabe schließt erst, wenn ihr ausführbarer `Settling:`-Befehl `rc=0` liefert, nicht per Klick auf „Close“). Alle Prüfungen laufen aus einem SHA256-versiegelten Kern (`zreflect/SEAL.json`, `ANCHORS.json`) mit Red-First-Selbsttests (`harness.py`), sodass ein schreibberechtigter Agent weder Zahlen erfinden noch Prüfungen oder lokale Git-Hooks manipulieren kann.

| Datei | Inhalt | Durchsetzung |
|---|---|---|
| `STATE.md` | Gemessene Zahlen (`[[key]]`) | Aus `FACTS.json` gerendert; `facts.py --check` prüft Bytes |
| `PRINCIPLES.md` | Regeltabelle (1 Satz + 1 Befehl) | `check_facts_replay.py` führt jeden Befehl beim Commit aus |
| `questions/` | Offene Arbeit mit `Settling:`-Befehl | `check_questions.py` wiederholt den Befehl zur Abrechnung |
| `HISTORY.md` | Hintergrund & Prosa | Strikt von allen Scanflächen ausgeschlossen |

## Zentrale Betriebsanleitung & Einrichtung

Mensch und Coding-Agent teilen sich genau eine Quelle — [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) (keine doppelte CLI-Prosa im README). Dort steht exakt, was ein Agent tun darf: Initialisierung (`facts.py --init`), `knobs.json`, OIDC-Upgrades (`--upgrade` per `gh attestation verify` gegen `upstream_workflow` sowie signiertes `suite.switch` für Downgrades/Quellwechsel) und die Out-of-Band-Freigabe (`--submit` / `--sync`).

Für Out-of-Band-Signaturen läuft [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) (geplanter Umzug nach `ArchivalEra/Einfacht-Approver`) unter POSIX als `root` bzw. unter Windows als `SYSTEM`/Administrator mit `%ProgramData%\einfacht-approver\{config,state}`, abgesichert über `icacls` **NTFS**-ACLs (`--harden-win-acl`); einzige Laufzeitabhängigkeit ist unverändertes, nicht mitgeliefertes `cryptography` (optional: `ruff`, `mypy`).

## Repository-Karte

- **Lebende Dokumente & Aufgaben**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Single-Origin-Spezifikation**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **Beispiele**: [examples/README.md](examples/README.md) · **i18n**: [docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **Externe PRs**: Autor-E-Mail im selben PR in `ALLOW` unter [reflect-local/authors.py](reflect-local/authors.py) ergänzen (nur repo-lokal, nicht im Consumer-Install); [secrets.json](secrets.json) enthält nur Scan-Pfade/Ausnahmen, keine Zugangsdaten.

## Lizenz

[MPL-2.0](LICENSE)
