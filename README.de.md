# <img src="icon.svg" width="28" height="28" alt=""> Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**MPL-2.0 (keine virale Ansteckung):** Das dateibasierte schwache Copyleft gilt nur für geänderte Dateien innerhalb von `zreflect/`, die du weiterverteilst. Dein Projektcode sowie eigene Hooks, Messmodule und Gates unter `reflect-local/` bleiben vollständig proprietär — auch wenn sie per SHA256 in `ANCHORS.json` verankert sind.

**Sprachen:** [English](README.md) · [简体中文](README.zh.md) · **Deutsch** (`README.de.md`)

## Was es stoppt

Ein Coding-Agent mit Schreibzugriff auf ein Repository kann Prüfungen bestehen, indem er Tests umschreibt, ungemessene Zahlen von Hand in Dokumente einträgt, Gate-Befehle abschwächt oder lokale Git-Hooks editiert. Reine Markdown-Hinweise (`AGENTS.md`) oder unversiegelte Linter-Skripte halten keinen Agenten auf, der den Prüfer zusammen mit dem Code ändert.

Einfacht koppelt gemessene Aussagen und Prüfcodes an kryptographische Signaturen und ausführbare Beweise:
- **Versiegelter Kern & Hooks**: `zreflect/` (`zreflect/SEAL.json`) sowie `reflect-local/*.py` (`ANCHORS.json`) lehnen lokale Manipulationen ab und verlangen eine Out-of-Band-Freigabequittung mit **Ed25519** (oder hybrid **Ed25519 + ML-DSA-65**).
- **Wiederholte Regeln & Metriken**: `STATE.md` und `PRINCIPLES.md` werden maschinell gerendert; jeder Messbefehl in `FACTS.json` und jede Regel in `PRINCIPLES.md` läuft bei jedem Commit erneut (`check_facts`, `check_facts_replay`), und ungeschützte nackte Pipes (`|`) werden zurückgewiesen.
- **Falsifizierbare Gates**: Jedes Gate liefert `--selftest` mit Red-First-Fällen (`★`); `harness.py` lehnt jedes Gate ab, das nicht fehlschlagen kann.

Reale Ausgabe, wenn ein Agent eine Zahl von Hand in `STATE.md` einträgt und `reflect-local/hook.py` verändert:

```text
$ python3 zreflect/check_facts.py
Facts gate: 2 problem(s)
  · STATE.md:10 is hand-written: Measured coverage: 99% (all clean). -- both measured documents render everything; rules belong in the RULES table, and a one-off decision belongs to the commit message
  · out-of-band Ed25519 approval receipt required for seal.core on reflect-local/hook.py
```

Reale Ausgabe, wenn ein Agent einen Prüfbefehl in `PRINCIPLES.md` abschwächt:

```text
$ python3 zreflect/check_facts_replay.py
Replay gate: 1 problem(s)
  · out-of-band Ed25519 approval receipt required for principles.edit on PRINCIPLES.md
```

Wo der Repo-Zustand liegt und was jede Datei erzwingt:

| Datei | Inhalt | Durchsetzung |
|---|---|---|
| `STATE.md` | Gemessene Zahlen als `[[key]]` | Aus `FACTS.json` gerendert; `facts.py --check` prüft Byte für Byte |
| `PRINCIPLES.md` | Regeltabelle (1 Satz + 1 Befehl) | `check_facts_replay.py` führt jeden Befehl bei jedem Commit wörtlich aus |
| `questions/` | Offene Aufgaben & Entscheidungen | `check_questions.py` wiederholt jeden ausführbaren `Settling:`-Befehl |
| `HISTORY.md` | Begründungen & Verlauf | `check_history.py` prüft Existenz und hält sie von allen Scanflächen fern |
| `AGENTS.md` | Repo-internes Routing für Beiträge | Reine Navigationsprosa (enthält keine ungemessenen Behauptungen) |

## Schnellstart

Dieses README ist das einzige Handbuch für Menschen. Wenn ein Coding-Agent die Suite in deinem Repo bedient, verweise ihn auf [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md).

**Stufe 1 — Lokal prüfbare Basis (ohne externen Server):**

```bash
cp -r <suite>/zreflect <suite>/ruff.toml <dein-repo>/
cd <dein-repo>
python3 zreflect/facts.py --init        # Skelett-Doku, ANCHORS.json & saubere reflect-local/hook.py (überschreibt nie)
python3 zreflect/facts.py               # erste Messung -> FACTS.json
python3 zreflect/facts.py --render-doc  # STATE.md und PRINCIPLES.md rendern
python3 reflect-local/hook.py --chain   # in bestehende .git/hooks/ einketten
python3 zreflect/registry.py --run commit
```

Projektspezifische Schalter (`REFLECT_MEASURE_MODULE`, README-Liste, optionale Off-Gates) gehören in eine optionale `knobs.json` im Repo-Stamm:

```json
{
  "REFLECT_MEASURE_MODULE": "measure_app"
}
```

Projektspezifische Gates (`check_*.py` mit `GATE = meta(..., scopes=...)`) und Messmodule (`measure_*.py`) gehören nach `reflect-local/`.

**Stufe 2 — Volle Out-of-Band-Freigabe (`Einfacht-Approver` + Schlüsselrotation):**

`zreflect/trust.py` enthält einen Host-Standard `PINNED_APPROVER_PUB`. Externe Nutzer betreiben den zugehörigen Out-of-Band-Freigabeserver [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) (MPL-2.0; geplanter Umzug nach `ArchivalEra/Einfacht-Approver`) und erzeugen ein eigenes Schlüsselpaar (`--keygen`, oder `--keygen --pq` für Ed25519 + ML-DSA-65):

```bash
python3 zreflect/trust.py --keygen /etc/einfacht-approver
# 1) signing_key.pem nur für den Besitzer lesbar und out-of-band auf dem Approver-Host belassen
# 2) signing_pub.pem nur lesbar unter /etc/einfacht-approver/signing_pub.pem (POSIX)
#    oder %ProgramData%\einfacht-approver\signing_pub.pem (Windows) bzw. über EINFACHT_APPROVER_PUB bereitstellen
python3 zreflect/trust.py --init        # falls ein Repo ohne facts.py --init initialisiert wird
```

**Windows-Bereitstellung & NTFS-ACL-Isolation:** Betreibe `Einfacht-Approver` unter Windows als `SYSTEM`- oder Administrator-Dienst mit Konfiguration/Status unter `%ProgramData%\einfacht-approver\{config,state}` und härte die Rechte mit `einfacht-approver --harden-win-acl` per sprachneutraler SID-Steuerung über `icacls` (NTFS-Vererbung deaktivieren, `OWNER RIGHTS` und `Users` entfernen, ausschließlich `SYSTEM` und `BUILTIN\Administrators` zulassen); `%ProgramData%\einfacht-approver\signing_pub.pem` bleibt für unprivilegierte Coding-Agenten lesbar (`trust.default_system_pub_dir()`).

**CI-verifizierte Plattformmatrix:** `ubuntu-latest` und `windows-latest` × Python `3.11`, `3.12`, `3.13` für `Einfacht` (`gates` + `attest-suite`) sowie `Einfacht-Approver` (`EINFACHT_ROOT`-Flottenintegration + echte Windows-`icacls`-NTFS-ACL-Tests).

Sobald eine Änderung `knobs.json`, `reflect-local/*.py`, `PRINCIPLES.md`, `questions/` oder Policy-JSONs berührt, prüfen Gates lokal streng nur lesend und blockieren, bis du `python3 zreflect/trust.py --submit` (gegen `EINFACHT_APPROVER_URL`) ausführst, in der Web-UI freigibst und `python3 zreflect/trust.py --sync` aufrufst.

Bestehende Consumer-Repos wechseln Versionen per `python3 zreflect/trust.py --upgrade <Pfad-zu-Einfacht>` statt manuellem Kopieren (vorab zustandslos mit `--check-upgrade <Pfad>` auf Änderungen und `retired`-Hinweise prüfen). Vorwärts-Upgrades derselben Quelle und desselben Branches prüfen `zreflect/SEAL.json` automatisch per GitHub-Actions-OIDC-Attestierung (`gh attestation verify` mit Offline-`SUITE.sig.jsonl` oder Live-Abfrage gegen `upstream_workflow` und `upstream_ref`, Standard `refs/heads/main`); Downgrades oder Quell-/Branch-Wechsel (`upstream_repo` / `upstream_workflow` / `upstream_ref`) erfordern eine vom Repo-Owner signierte `suite.switch`-Quittung (bei eigenem Schlüsselwechsel zusammen mit `key.rotate`), ersetzen `zreflect/` + `ruff.toml` atomar mit Rollback und erhalten `reflect-local/`.

**Abhängigkeiten:** Neben der Standardbibliothek genau ein unverändertes, nicht mitgeliefertes Laufzeit-Paket von Drittanbietern: `cryptography` (`Apache-2.0 OR BSD-3-Clause`, ausschließlich von `zreflect/trust.py` für Signaturprüfung und `--keygen` genutzt). Optionale Analyse-Werkzeuge: `ruff` (`check_lint.py`) und `mypy`.

## Was wann läuft

```text
start-of-work   facts.py --check                   gerenderte Doku stimmt mit Register & Ankern überein
                registry.py --run start-of-work    Kommentarbudget, HISTORY.md-Wächter, doctor.py
commit          reflect-local/hook.py commit       führt sowohl commit- als auch start-of-work-Gates aus
                registry.py --run commit [--all]   ausgewählte (oder alle) commit-Gates; kein stilles OFF
push (CI)       GitHub Actions Workflows           --all-Gates unter Python 3.11-3.13,
                                                   plus ruff, mypy, Beispiele und Harness (en/zh/de)
```

Für manuelle Dienst-/Port-Sonden gegen deklarierte Ziele `python3 zreflect/doctor.py --probe` direkt ausführen.

## Warum Gates fehlschlagen können müssen

Jedes Gate implementiert `--selftest` mit Red-First-Fällen (`★`). `python3 zreflect/harness.py` führt die Selbsttests aller Gates unter dem aktiven `REFLECT_LANG` aus (plus End-to-End-Nullsprachprüfung unter `REFLECT_LANG=""`; die CI testet `en`, `zh` und `de`), wiederholt alle Gates in einem temporären Repo mit umbenannten Trägerpfad-Umgebungsvariablen gegen fest verdrahtete Pfade und weist jedes Gate zurück, das sich nicht rot schalten lässt. Jeder Fund muss konkrete Dateien und Fehlercodes nennen statt pauschaler Warnungen.

## Aufnahmegrenze für Core-Gates & eingestellte Gates

`zreflect/` enthält ausschließlich nicht weiter komprimierbare, dateiübergreifende Basisprimitive: Registerabgleich (`check_facts`), Befehls-Replay (`check_facts_replay`), AST-Grenzprüfungen (`check_snapshots`, `check_layers`, `check_i18n`, `check_explain`), Fragen-Settler (`check_questions`) sowie Siegel- und Ankerprüfung (`trust`, `trust_core`).

Projektspezifische Regeln gehören in `PRINCIPLES.md` (`reflect-local/principles.json`) oder `reflect-local/check_*.py`, nicht in `zreflect/`. Wenn frühere Core-Gates oder Schalter eingestellt werden (`check_right`, `check_retractions`, `check_instruments`), geben `trust.py --check-upgrade` und `--upgrade` nicht-blockierende Hinweise für entfernte Gates/`stale_off_gates` (und Bereinigungshinweise für entfernte Schalter in `knobs.json`), `check_stale.py` meldet in `REFLECT_RETIRED` geführte Namen, und die Historie steht in [HISTORY.md](HISTORY.md).

## Repository-Karte

- **Lebendige Dokumente & Mitwirkende**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Ausführbare Beispiele (alle Gates & Kernmodule)**: [examples/README.md](examples/README.md) (`python3 zreflect/examples.py --all`)
- **Sprachpakete (`en` / `zh` / `de`)**: [docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **Agent-Vertrag**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **`secrets.json`**: Pfade für Secret-Scans und explizit begründete Ausnahmen — enthält **keine** Zugangsdaten oder privaten Schlüssel.
- **Externe PRs (`reflect-local/authors.py`)**: Füge deine Commit-/Autor-E-Mail im selben PR zu `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) hinzu (durch `ANCHORS.json` geschützt und beim Review signiert); `authors.py` gilt nur lokal für dieses Repo und wird nicht in Consumer-Repos installiert.

## Lizenz

MPL-2.0
