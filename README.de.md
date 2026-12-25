# Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**Sprachen:** [English](README.md) · [简体中文](README.zh.md) · **Deutsch** (`README.de.md`) — strukturell gegen Drift erzwungen durch `check_readme_sync.py` (Live-Badge `readme-sync` oben).

Einfacht trennt Repository-Aussagen in **Zustand** (`STATE.md`), **Prinzipien** (`PRINCIPLES.md`) und **abrechenbare Fragen** (`questions/` — eine Aufgabe schließt erst, wenn strukturierte `settling`-`steps`/`argv` im JSON-Kopf ab Byte 0 unter `shell=False` `rc=0` liefern, nicht per Klick auf „Close“). Alle Prüfungen laufen aus einem SHA256-versiegelten Kern (`zreflect/SEAL.json`, `ANCHORS.json`) mit Red-First-Selbsttests (`harness.py`), sodass ein schreibberechtigter Agent weder Zahlen erfinden noch Prüfungen oder lokale Git-Hooks manipulieren kann.

| Datei | Inhalt | Durchsetzung |
|---|---|---|
| `STATE.md` | Gemessene Zahlen (`[[key]]`) | Aus `FACTS.json` (Schema 2 `steps`) gerendert; `facts.py --check` prüft Bytes |
| `PRINCIPLES.md` | Regeltabelle (1 Satz + Anzeigezusammenfassung) | `check_facts_replay.py` führt strukturierte `steps` per `run_steps` beim Commit aus |
| `questions/` | Offene Arbeit (JSON-Kopf ab Byte 0 + `steps`/`argv`) | `check_questions.py` führt `steps` (`shell=False`) zur Abrechnung aus |
| `HISTORY.md` | Hintergrund & Prosa | Strikt von allen Scanflächen ausgeschlossen |

## Zentrale Betriebsanleitung & Einrichtung

Mensch und Coding-Agent teilen sich genau eine Quelle — [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) (keine doppelte CLI-Prosa im README; Bootstrap und Knob-Register stehen in [AGENTS.md](AGENTS.md)). Dort stehen alle Failure-Delta-Regeln und Freigabeschleifen: `REFLECT_PARALLEL`, OIDC-Upgrades (`--upgrade` per `gh attestation verify` gegen `upstream_workflow` — Rolling Trunk auf `main`, bei dem jeder OIDC-testierte Commit direkt prüf- und upgradebar ist, ganz ohne manuelle GitHub Releases; Downgrades/Quellwechsel per signiertem `suite.switch`) und Out-of-Band-Freigaben (`--auto` / `--submit` / `--sync`).

Für Out-of-Band-Signaturen läuft [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) unter POSIX als `root` bzw. unter Windows als `SYSTEM`/Administrator mit `%ProgramData%\einfacht-approver\{config,state}`, abgesichert über `icacls` **NTFS**-ACLs (`--harden-win-acl`); einzige Laufzeitabhängigkeit ist unverändertes, nicht mitgeliefertes `cryptography` (optional: `ruff`, `mypy`).

## Entwicklungspfad (2026-09-26 bis 2026-12-24)

Am `2026-09-26` noch als hausinternes „Faktensystem“ in `Octave-Full-Wasm` begonnen, am `2026-09-27` zur eigenständigen Pflege ausgegliedert (`zcode-reflect` `v0.1.0`), danach über strukturelle Aufblähung („unendliche Fäulnis“) hin zu strikt getrennten Modulgrenzen, schneller Ausführung und schlüssellosen OIDC-Releases gereift (Hintergründe in [HISTORY.md](HISTORY.md)):

| Zeitraum | Meilenstein | Ergebnis |
|---|---|---|
| `2026-09-26`–`2026-10-01` | Faktensystem -> Eigenständig (`v0.1.0` -> `Einfacht`) | Start am `2026-09-26` als `Octave-Full-Wasm`-Faktensystem, Ausgliederung am `2026-09-27` (`v0.1.0`); Trennung von Fakten (`FACTS.json` / `STATE.md`), `Settling:`-Aufgaben, Red-First-`--selftest`-Harness und dreisprachige README-Prüfung (`2026-10-01`). |
| `2026-10-02`–`2026-11-20` | Schnelles Wachstum & Drift | Plug-in-Tore, Hook-Shims, Trust v1 und fragmentierte Sprachpakete führten zu Zyklen, Durchreich-Schichten und langsamen Commits. |
| `2026-10-07`–`2026-12-02` | Vertiefung & Bereinigung | Shell-Shims, Paket-Fragmente und Kleinstmodule (`criteria`, `ledger`, `living`, `runner`, `machine`, `echoes`) entfernt; Bündelung auf `knobs.REGISTRY`, AST-Erkennung, `impact.py`, `check_layers` (`2026-12-02`), `check_explain` und [`SKILL.md`](skills/einfacht/SKILL.md). |
| `2026-11-21`–`2026-12-02` | Trust v2 & OIDC-Release | Reine Verifikationsalgebra (`trust_core.py`) von Adaptern (`trust.py`) getrennt, Ed25519 + ML-DSA-65 an `Einfacht-Approver` ausgelagert und Upstream-Releases auf GitHub Actions OIDC (`attest-suite.yml`, `--upgrade`, `suite.switch`) umgestellt. |
| `2026-12-03` | Strikter Schichten-DAG & CI | Einweg-Hierarchie (`knobs < i18n < gate < trust_core/impact < doc < trust/next < registry < facts < harness/examples`) über 6 AST-Regeln in [`PRINCIPLES.md`](PRINCIPLES.md) festgezogen, veraltete Meilensteine archiviert; CI auf ~4 Min. (Linux) / ~7 Min. (Windows) beschleunigt. |
| `2026-12-23`–`2026-12-24` | Strukturierte Header & `run_steps` (Q82–Q83) | Alle Fragen auf JSON-Header ab Byte 0 umgestellt, `Rule`, `principles.json` und `FACTS.json` (Schema 2 + `calibrate`) auf das gemeinsame `gate.run_steps` (`argv`, `shell=False`) migriert, lange Inline-Checks nach `reflect-local/settlers/` ausgelagert, `_PIPE_*`-Regex-Wächter entfernt und formatgetrenntes Dual-Read für nicht migrierte Konsumenten beibehalten (Rückbau in Q84). |
| `2026-12-25` | Einheitlicher Parallel-Pool & CI (Q86) | Pflicht-JSON-Boolean `REFLECT_PARALLEL` in `knobs.json` (Env verboten, `--init` Standard `false`), einheitliche `Local > Global`-Regel pro Eigentümer bei seriellen `steps`, thread-isoliertes `i18n.bind()` / `_INPROC_DEPTH`, `reflect-local/check_parallel.py` sowie 3 parallele CI-Jobs (`gates` / `examples` / `harness` + paralleles `en`/`zh`/`de`-Smoke). |

## Repository-Karte

- **Lebende Dokumente & Aufgaben**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Single-Origin-Spezifikation**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **Beispiele**: [examples/README.md](examples/README.md)
- **Externe PRs**: Autor-E-Mail im selben PR in `ALLOW` unter [reflect-local/authors.py](reflect-local/authors.py) ergänzen (nur repo-lokal, nicht im Consumer-Install); [secrets.json](secrets.json) enthält nur Scan-Pfade/Ausnahmen, keine Zugangsdaten.

## Lizenz

[MPL-2.0](LICENSE)
