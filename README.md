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

**Languages:** **English** (`README.md`) · [简体中文](README.zh.md) · [Deutsch](README.de.md) — kept in structural sync by `check_readme_sync.py` (live `readme-sync` badge above).

Einfacht splits repository claims into **state** (`STATE.md`), **principles** (`PRINCIPLES.md`), and **settling questions** (`questions/` — closed only when an executable `Settling:` command returns `rc=0`, never by clicking Close on an issue). Checks run from a SHA256-sealed core (`zreflect/SEAL.json`, `ANCHORS.json`) with `--selftest` red-first gates (`harness.py`), so an agent with write access cannot pass by hand-typing numbers, weakening checks, or editing local git hooks.

| File | Holds | Enforced by |
|---|---|---|
| `STATE.md` | Measured counts (`[[key]]`) | Rendered from `FACTS.json`; `facts.py --check` compares bytes |
| `PRINCIPLES.md` | Rules table (1 sentence + 1 command) | `check_facts_replay.py` executes every command on commit |
| `questions/` | Open work with a `Settling:` command | `check_questions.py` re-runs the command to settle |
| `HISTORY.md` | Design rationale & prose | Kept strictly outside every scanned surface |

## Single-source manual & setup

Human readers and coding agents share one single-origin manual — [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) (no duplicate CLI prose maintained here). Read it directly to see every rule an agent must follow: consumer bootstrap (`facts.py --init`), `knobs.json`, OIDC suite upgrades (`--upgrade` via `gh attestation verify` against `upstream_workflow`, plus owner-signed `suite.switch` for downgrades or cross-distro switches), and the `--submit` / `--sync` out-of-band approval loop.

For out-of-band signing, run [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) (planned transfer to `ArchivalEra/Einfacht-Approver`) as `root` on POSIX or as `SYSTEM` / Administrator on Windows with `%ProgramData%\einfacht-approver\{config,state}` isolated via `icacls` **NTFS** ACLs (`--harden-win-acl`); runtime third-party dependency is unmodified, unbundled `cryptography` (optional static checks: `ruff`, `mypy`).

## Repository map

- **Live docs & tasks**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Single-origin operator spec**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **Examples**: [examples/README.md](examples/README.md) · **i18n**: [docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **External PRs**: Add your commit email to `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) (repo-local; omitted from consumer installs); [secrets.json](secrets.json) lists scan paths/allowlists only, zero credentials.

## License

[MPL-2.0](LICENSE)
