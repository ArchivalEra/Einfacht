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

**Languages:** **English** (`README.md`) · [简体中文](README.zh.md) · [Deutsch](README.de.md) — kept in structural sync by `check_readme_sync.py` (live `readme-sync` badge above).

Einfacht splits repository claims into **state** (`STATE.md`), **principles** (`PRINCIPLES.md`), and **settling questions** (`questions/` — closed only when structured `settling` `steps`/`argv` in a byte-0 JSON header return `rc=0` under `shell=False`, never by clicking Close on an issue). Checks run from a SHA256-sealed core (`zreflect/SEAL.json`, `ANCHORS.json`) with `--selftest` red-first gates (`harness.py`), so an agent with write access cannot pass by hand-typing numbers, weakening checks, or editing local git hooks.

| File | Holds | Enforced by |
|---|---|---|
| `STATE.md` | Measured counts (`[[key]]`) | Rendered from `FACTS.json` (schema 2 `steps`); `facts.py --check` compares bytes |
| `PRINCIPLES.md` | Rules table (1 sentence + display-only summary) | `check_facts_replay.py` executes structured `steps` via `run_steps` on commit |
| `questions/` | Open work (byte-0 JSON header + `steps`/`argv`) | `check_questions.py` re-runs `steps` (`shell=False`) to settle |
| `HISTORY.md` | Design rationale & prose | Kept strictly outside every scanned surface |

## Single-source manual & setup

Human readers and coding agents share one single-origin manual — [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) (no duplicate CLI prose maintained here; see [AGENTS.md](AGENTS.md) for bootstrap and knob registry). Read it directly for every failure-delta rule and approval loop: `REFLECT_PARALLEL`, OIDC suite upgrades (`--upgrade` via `gh attestation verify` against `upstream_workflow` — rolling trunk on `main`, where every OIDC-attested commit is directly verifiable and upgradable with no manual GitHub Releases; owner-signed `suite.switch` for downgrades or cross-distro switches), and `--auto` / `--submit` / `--sync` out-of-band approvals.

For out-of-band signing, run [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) as `root` on POSIX or as `SYSTEM` / Administrator on Windows with `%ProgramData%\einfacht-approver\{config,state}` isolated via `icacls` **NTFS** ACLs (`--harden-win-acl`); runtime third-party dependency is unmodified, unbundled `cryptography` (optional static checks: `ruff`, `mypy`).

## Evolution (2026-09-26 to 2026-12-24)

Born on `2026-09-26` as an internal "fact system" inside `Octave-Full-Wasm`, split out into a standalone repository on `2026-09-27` (`zcode-reflect` `v0.1.0`), then pushed through structural sprawl ("infinite rot") back to strict, machine-enforced module boundaries and keyless OIDC releases (full background in [HISTORY.md](HISTORY.md)):

| Window | Milestone | Outcome |
|---|---|---|
| `2026-09-26`–`2026-10-01` | Fact System -> Standalone (`v0.1.0` -> `Einfacht`) | Started as `Octave-Full-Wasm`'s local fact system (`2026-09-26`), split into a standalone repo (`2026-09-27`, `v0.1.0`), established `FACTS.json` / `STATE.md`, `Settling:` questions, red-first `--selftest` harness, and trilingual README sync (`2026-10-01`). |
| `2026-10-02`–`2026-11-20` | Rapid growth & sprawl | Pluggable gates, hooks, Trust v1 helpers, and fragmented packs introduced circular imports, wrapper seams, and slow multi-minute commits. |
| `2026-10-07`–`2026-12-02` | Deepening & pruning | Removed shell shims, fragmented packs, and micro-modules (`criteria`, `ledger`, `living`, `runner`, `machine`, `echoes`); consolidated `knobs.REGISTRY`, AST gate discovery, `impact.py` scopes, `check_layers` (`2026-12-02`), `check_explain`, and [`SKILL.md`](skills/einfacht/SKILL.md). |
| `2026-11-21`–`2026-12-02` | Trust v2 & OIDC release | Isolated pure algebra (`trust_core.py`) from adapters (`trust.py`), moved out-of-band signing (Ed25519 + ML-DSA-65) to `Einfacht-Approver`, and enabled keyless GitHub Actions OIDC releases (`attest-suite.yml`, `--upgrade`, `suite.switch`). |
| `2026-12-03` | Strict layer DAG & fast CI | Enforced one-way tiers (`knobs < i18n < gate < trust_core/impact < doc < trust/next < registry < facts < harness/examples`) with 6 AST principles in [`PRINCIPLES.md`](PRINCIPLES.md), archived obsolete milestones, and cut CI to ~4m on Linux / ~7m on Windows. |
| `2026-12-23`–`2026-12-24` | Structured headers & `run_steps` (Q82–Q83) | Migrated all questions to byte-0 fenced JSON headers, moved `Rule`, `principles.json`, and `FACTS.json` (schema 2 + `calibrate`) onto shared `gate.run_steps` (`argv`, `shell=False`), extracted long inline checks into `reflect-local/settlers/`, removed `_PIPE_*` regex guards, and kept format-branched dual-read for unmigrated consumers (retirement tracked in Q84). |
| `2026-12-25` | Unified parallel pool & parallel CI (Q86) | Added mandatory strict JSON boolean `REFLECT_PARALLEL` in `knobs.json` (env forbidden, `--init` defaults to `false`), single `Local > Global` owner-level pool with sequential intra-owner `steps`, thread-isolated `i18n.bind()` / `_INPROC_DEPTH`, `reflect-local/check_parallel.py`, and 3-job parallel CI (`gates` / `examples` / `harness` + concurrent `en`/`zh`/`de` smoke). |

## Repository map

- **Live docs & tasks**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Single-origin operator spec**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **Examples**: [examples/README.md](examples/README.md)
- **External PRs**: Add your commit email to `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) (repo-local; omitted from consumer installs); [secrets.json](secrets.json) lists scan paths/allowlists only, zero credentials.

## License

[MPL-2.0](LICENSE)
