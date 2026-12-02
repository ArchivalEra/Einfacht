# <img src="icon.svg" width="28" height="28" alt=""> Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**MPL-2.0 (no viral copyleft):** File-level weak copyleft applies only to modified files inside `zreflect/` that you redistribute. Your project code and custom `reflect-local/` hooks, measures, and gates stay proprietary even when SHA256-anchored in `ANCHORS.json`.

**Languages:** **English** (`README.md`, default) · [简体中文](README.zh.md) · [Deutsch](README.de.md)

## What it stops

A coding agent with write access to a repository can pass checks by rewriting tests, hand-typing unmeasured numbers into docs, weakening a gate command, or editing local git hooks. Markdown rules (`AGENTS.md`) and unsealed lint scripts cannot stop an agent that edits the checker alongside the code.

Einfacht binds measured claims and verification code to cryptographic checks and runnable proofs:
- **Sealed core & hooks**: `zreflect/` (`zreflect/SEAL.json`) plus `reflect-local/*.py` (`ANCHORS.json`) reject tampering locally and require an out-of-band **Ed25519** (or hybrid **Ed25519 + ML-DSA-65**) approval receipt.
- **Re-executed rules & metrics**: `STATE.md` and `PRINCIPLES.md` are machine-rendered; every metric command in `FACTS.json` and every rule command in `PRINCIPLES.md` re-runs on commit (`check_facts`, `check_facts_replay`), rejecting unprotected bare pipes (`|`).
- **Falsifiable gates**: Every gate ships `--selftest` with red-first cases (`★`), and `harness.py` rejects any gate that cannot fail.

Real output when an agent hand-writes a metric in `STATE.md` and alters `reflect-local/hook.py`:

```text
$ python3 zreflect/check_facts.py
Facts gate: 2 problem(s)
  · STATE.md:10 is hand-written: Measured coverage: 99% (all clean). -- both measured documents render everything; rules belong in the RULES table, and a one-off decision belongs to the commit message
  · out-of-band Ed25519 approval receipt required for seal.core on reflect-local/hook.py
```

Real output when an agent weakens a judging command in `PRINCIPLES.md`:

```text
$ python3 zreflect/check_facts_replay.py
Replay gate: 1 problem(s)
  · out-of-band Ed25519 approval receipt required for principles.edit on PRINCIPLES.md
```

Where repo memory lives (and what enforces each file):

| File | Holds | Enforced by |
|---|---|---|
| `STATE.md` | Measured counts as `[[key]]` | Rendered from `FACTS.json`; `facts.py --check` compares byte-for-byte |
| `PRINCIPLES.md` | Rules table (1 sentence + 1 command) | `check_facts_replay.py` executes every command verbatim on commit |
| `questions/` | Unresolved tasks & open decisions | `check_questions.py` replays each runnable `Settling:` command |
| `HISTORY.md` | Prose rationale & history | `check_history.py` verifies it exists and stays off all scan surfaces |
| `AGENTS.md` | Repo-local routing for contributors | Prose map only (never carries unmeasured assertions) |

## Quickstart

This README is the human manual. If a coding agent operates the suite in your repository, point it to [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md).

**Level 1 — Local verifiable baseline (no external server):**

```bash
cp -r <suite>/zreflect <suite>/ruff.toml <your-repo>/
cd <your-repo>
python3 zreflect/facts.py --init        # skeleton docs, ANCHORS.json & clean reflect-local/hook.py (never overwrites)
python3 zreflect/facts.py               # first measurement -> FACTS.json
python3 zreflect/facts.py --render-doc  # render STATE.md and PRINCIPLES.md
python3 reflect-local/hook.py --chain   # chain into existing .git/hooks/
python3 zreflect/registry.py --run commit
```

Project-specific knobs (custom collector `REFLECT_MEASURE_MODULE`, README roster, off-gates) go in an optional `knobs.json` at the repo root:

```json
{
  "REFLECT_MEASURE_MODULE": "measure_app"
}
```

Project-specific gates (`check_*.py` with `GATE = meta(..., scopes=...)`) and collectors (`measure_*.py`) belong in `reflect-local/`.

**Level 2 — Full out-of-band approval (`Einfacht-Approver` + key rotation):**

`zreflect/trust.py` ships with a host-default `PINNED_APPROVER_PUB`. External adopters must deploy the companion out-of-band control plane at [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) (MPL-2.0; planned transfer to `ArchivalEra/Einfacht-Approver`) and generate their own keypair (`--keygen`, or `--keygen --pq` for Ed25519 + ML-DSA-65):

```bash
python3 zreflect/trust.py --keygen /etc/einfacht-approver
# 1) keep signing_key.pem owner-only and out-of-band on the approver host
# 2) expose signing_pub.pem read-only at /etc/einfacht-approver/signing_pub.pem (POSIX)
#    or %ProgramData%\einfacht-approver\signing_pub.pem (Windows) or via EINFACHT_APPROVER_PUB
python3 zreflect/trust.py --init        # if initializing a repo without facts.py --init
```

**Windows deployment & NTFS ACL isolation:** On Windows, run `Einfacht-Approver` as a `SYSTEM` or Administrator service with config/state under `%ProgramData%\einfacht-approver\{config,state}`, and run `einfacht-approver --harden-win-acl` to enforce language-neutral `icacls` NTFS ACL isolation (`SYSTEM` + `BUILTIN\Administrators` SIDs only, stripping inheritance, `OWNER RIGHTS`, and `Users`) while keeping `%ProgramData%\einfacht-approver\signing_pub.pem` read-only for unprivileged coding agents (`trust.default_system_pub_dir()`).

**Platform support matrix (CI-verified):** `ubuntu-latest` and `windows-latest` × Python `3.11`, `3.12`, `3.13` across both `Einfacht` (`gates` + `attest-suite`) and `Einfacht-Approver` (`EINFACHT_ROOT` fleet integration + live Windows `icacls` NTFS ACL tests).

When a change touches `knobs.json`, `reflect-local/*.py`, `PRINCIPLES.md`, `questions/`, or policy JSONs, gates stay strictly read-only and fail locally until you run `python3 zreflect/trust.py --submit` (against `EINFACHT_APPROVER_URL`), approve in the Approver Web UI, and run `python3 zreflect/trust.py --sync`.

Existing consumer repos switch versions via `python3 zreflect/trust.py --upgrade <path-to-Einfacht>` (preview diffs and retired items first with `--check-upgrade <path>` — stateless live inspection with zero history tables). Same-upstream forward upgrades verify `zreflect/SEAL.json` automatically via GitHub Actions OIDC attestation (`gh attestation verify`, using offline `SUITE.sig.jsonl` or live GitHub lookup against `upstream_workflow` and `upstream_ref`, default `refs/heads/main`); downgrades or cross-origin/cross-branch switches (`upstream_repo` / `upstream_workflow` / `upstream_ref` changes) require an owner-signed `suite.switch` receipt (plus `key.rotate` if local approver keys change), then atomically swap `zreflect/` + `ruff.toml` with rollback and preserve `reflect-local/`.

**Dependencies:** Standard library plus one unmodified, unbundled runtime third-party package: `cryptography` (`Apache-2.0 OR BSD-3-Clause`, used only by `zreflect/trust.py` for signature verification and `--keygen`). Optional static-check tools: `ruff` (`check_lint.py`) and `mypy`.

## What runs, and when

```text
start-of-work   facts.py --check                   rendered docs match ledger & anchors
                registry.py --run start-of-work    comment budget, HISTORY.md guard, doctor.py
commit          reflect-local/hook.py commit       runs both commit & start-of-work gates
                registry.py --run commit [--all]   impact-selected (or all) commit gates; no silent OFF
push (CI)       GitHub Actions workflows           --all gates across Python 3.11-3.13,
                                                   ruff, mypy, examples, and harness (en/zh/de)
```

For manual service/port probing against declared targets, run `python3 zreflect/doctor.py --probe` directly.

## Why gates must be able to fail

Every gate implements `--selftest` with red-first assertions (`★`). `python3 zreflect/harness.py` executes every gate's selftest under the active `REFLECT_LANG` (plus a zero-language probe under `REFLECT_LANG=""`; CI runs across `en`, `zh`, and `de`), re-runs all gates in a temporary repo with carrier path environment variables overridden to non-default names to reject hardcoded paths, and fails any gate that cannot be forced red. Every finding must pinpoint exact files and failure codes rather than printing generic summaries.

## Core gate scope and retirements

`zreflect/` keeps only incompressible cross-file primitives: ledger reconciliation (`check_facts`), command replay (`check_facts_replay`), AST static boundaries (`check_snapshots`, `check_layers`, `check_i18n`, `check_explain`), question settlers (`check_questions`), and seal/anchor verification (`trust`, `trust_core`).

Project-specific rules belong in `PRINCIPLES.md` (`reflect-local/principles.json`) or `reflect-local/check_*.py`, not in `zreflect/`. When upstream core gates or knobs are retired (`check_right`, `check_retractions`, `check_instruments`), `trust.py --check-upgrade` and `--upgrade` surface non-blocking compatibility hints for removed gates/`stale_off_gates` (and cleanup hints for retired keys in `knobs.json`), `check_stale.py` flags any name configured in `REFLECT_RETIRED`, and rule history lives in [HISTORY.md](HISTORY.md).

## Repository map

- **Human & contributor references**: [STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **Runnable examples (every gate & core module)**: [examples/README.md](examples/README.md) (`python3 zreflect/examples.py --all`)
- **Language packs (`en` / `zh` / `de`)**: [docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **Agent contract**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **`secrets.json`**: Plain-text secret-scan paths and explicit allowlist justifications — contains **no** credentials or private keys.
- **External PRs (`reflect-local/authors.py`)**: Add your commit/author email to `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) in the same PR (protected by `ANCHORS.json`, signed by a maintainer on review); `authors.py` is repo-local and omitted from consumer installs.

## License

MPL-2.0
