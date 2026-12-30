# <img src=".github/banner.svg" alt="Einfacht wordmark above a minimal terminal replaying real captured pre-commit commands and verbatim stdout from this repository, one command at a time, fading cleanly into the next.">

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**Languages:** **English** (`README.md`) · [简体中文](README.zh.md) · [Deutsch](README.de.md) — structurally pinned together by `check_readme_sync.py`. Touch one, update all three, or CI complains immediately.

Coding agents love saying "all checks passed" and "numbers updated." Einfacht is what happens when you stop taking their word for it — or your own. It separates **what is measured**, **what must stay true**, and **what is still open**, runs checks from a SHA256-sealed core (`zreflect/SEAL.json`, `ANCHORS.json`), and makes every gate prove it can actually fail before trusting it when it passes (`harness.py`). If you have ever found a "fixed" bug still broken, or watched a doc quote numbers from last month, pull up a chair.

| File | Holds | Enforced by |
|---|---|---|
| `FACTS.json` (optional) | Measured values (`[[key]]`) | JSON single source (`value` + `steps`); replayed by `check_facts_replay.py` |
| `reflect-local/principles.json` | Local rules + `zreflect/doc.py` `RULES` | JSON single source; `check_facts_replay.py` re-runs structured `steps` on every commit |
| `questions/` | Open work (byte-0 JSON header + `steps`/`argv`) | Closes only when `check_questions.py` gets `rc=0` under `shell=False` — clicking Close proves nothing |
| `HISTORY.md` | Design notes & post-mortems | The one file allowed to tell stories; kept outside every scanned surface |

## 🚀 Install

Requires Python 3.11+ (stdlib only for core checks). Run from your target repository root:

```bash
# 1. Copy the sealed suite from your Einfacht checkout
cp -r /path/to/Einfacht/zreflect .

# 2. Scaffold config and questions/ (never overwrites existing files)
python3 zreflect/facts.py --init

# 3. Copy the optional pre-commit template and wire it however you prefer
#    (.git/hooks/pre-commit, husky, lefthook, or pre-commit)
mkdir -p reflect-local && cp zreflect/hook.py.tmpl reflect-local/hook.py
# e.g.: printf '#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/reflect-local/hook.py"\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
```

Optional:
- **Trust & approvals**: `pip install cryptography` then `python3 zreflect/trust.py --init --pub /path/to/signing_pub.pem`
- **Machine-readable JSON exports**: `python3 zreflect/facts.py show --json` emits `{"facts": {...}, "rules": {...}}` and `python3 zreflect/harness.py --gates --json` emits the flat ordered `REFLECT_GATES` list for custom consumer-side views.
- **Updating later**: there is no upgrade subsystem. Verify GitHub OIDC provenance with `python3 zreflect/trust.py --verify-attest /path/to/Einfacht` (requires `gh` CLI), copy the new `zreflect/` directory over the old one, run your gates, and approve the `zreflect/SEAL.json` change (`file.edit`) if anchors are enabled.

## 📘 Single manual & pluggable trust

Core checks run on Python 3.11+ with the standard library alone. CLI rules and operational details are intentionally **not** copied into this README — a second manual always rots. The one living manual we keep up to date for both humans and coding agents is [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md): start there for `continue` step scheduling, copy-to-update semantics, and out-of-band approval loops (`file.edit` for anchored files including `zreflect/SEAL.json`, owner-only `key.rotate` for signing keys). Want your own Einfacht? Fork it, tweak it, and copy `zreflect/` into your repo.

Approval signing is also pluggable, not welded to one backend. You can build your own signing queues, hardware-key gates, or custom workflows directly against [zreflect/trust.py](zreflect/trust.py) and [zreflect/trust_core.py](zreflect/trust_core.py). [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) is just one optional reference implementation (Ed25519 + ML-DSA-65; `root` on POSIX, `SYSTEM` / Administrator with `icacls` NTFS ACLs on Windows). Opt-in trust verification uses unmodified, unbundled `cryptography` (optional static checks: `ruff`, `mypy`).

## 🧱 Minimal `steps`: explicit `raw -> result`

Not a YAML rival and not a workflow DSL — just a small JSON step format used by `FACTS.json`, `principles.json`, and `questions/` to turn a raw command invocation into an explicit exit-code verdict. Each step takes only **three keys**:

```json
[
  { "argv": ["python3", "scripts/check.py"] },
  { "argv": ["node", "scripts/smoke.mjs"] },
  { "argv": ["grep", "-q", "TODO", "src/main.rs"], "rc": 1 }
]
```

- **`argv`** (required): direct argument array for any executable (no allowlist — `python3`, `bash`, `node`, `cargo`, `uv`, `zig`, etc.). `python3` / `python` automatically use the current interpreter (`sys.executable`); `"{python}"` is still accepted as an alias.
- **`rc`** (optional, `0..255`, default `0`): the expected exit code — steps run in **strict declaration order** and stop on the first mismatch.
- **`continue`** (optional strict JSON bool, default `false`): `"continue": true` spawns the step immediately into a caller-local `pending` list and moves to the next step; any ordinary step (`false`/omitted) acts as a natural barrier joining prior `pending` in declaration order (zero global concurrency budget, zero reordering).
- **No extra keys by default**: unknown fields are rejected loudly. Optional repo-level `steps.json` (`{"fields": {"<name>": [{"argv": [...], "rc": 0?}]}}` — anchored in `ANCHORS.json`, no nesting, no `after`) attaches synchronous `before` guards executed via `zreflect/steps.py` (`run_step`, `run_steps_diag`, `run_steps_serial`): each guard receives the full validated step JSON (with `rc` defaulted to `0`) in `EINFACHT_STEP`, and the kernel never interprets custom field values. If **all** attached fields return `0`, `execute` is skipped; the first failure/timeout/error short-circuits remaining fields, logs `<field>!=0` / `<field>=timeout` / `<field>=error` to `stderr`, and runs `execute` with `EINFACHT_STEP` removed (no hidden run cache). Need env vars, string matching, or branching? Put it in a script and call it via `argv`.

## 🏗️ Locked rank-0 foundation

Two stdlib-only, zero-suite-import rank-0 modules form the locked base layer:

| Module | Scope | Contract |
|---|---|---|
| [zreflect/knobs.py](zreflect/knobs.py) | Repo-level config & gate orchestration | Single `REGISTRY` (`file`, `list`, `dir`, `path`, `number`, `positive_int`, `bool`, `map`, `value`), `knobs.json` resolution with env bans (`RUNTIME_ENV_KNOBS = {"REFLECT_LANG"}`), flat `REFLECT_GATES` with `continue`, `positive_number`, `get_list`, `get_optional`, and `dir_name` |
| [zreflect/steps.py](zreflect/steps.py) | Step-level runner | Stateless `{argv, rc?, continue?}` and flat `steps.json` AND-skip interpreter with caller-owned `SingleFlight`, `run_step`, `run_steps_diag`, and `run_steps_serial` (zero module-global mutable state, `Popen(shell=False)`, timeout, process-tree kill, kernel depth guard, no temp files, no hidden run cache) |

## 🧭 Evolution

Earlier design notes (including the `2026-09-26` `Octave-Full-Wasm` origin) live in [HISTORY.md](HISTORY.md). Here is what actually happened in this repository's git log:

| Dates | Stage | What happened |
|---|---|---|
| `2026-09-27`–`2026-10-01` | Birth & rename (`v0.1.0` → `Einfacht`) | Split out of `Octave-Full-Wasm`'s local fact script as `zcode-reflect` `v0.1.0`. Established `FACTS.json` / `STATE.md`, runnable questions, fail-first selftests, and renamed to `Einfacht` with trilingual README sync. |
| `2026-10-02`–`2026-11-17` | Expansion & self-inflicted comedy | Added pluggable gates, AST discovery, `ruff`/`mypy` CI, runnable `examples/`, and `HISTORY.md`. Along the way, caught our own flagship `check_i18n` gate quietly doing nothing, a `replay: false` exemption with zero users, a mandatory `why` field nobody read, and a macOS `env -0` silent drop. |
| `2026-11-18` | Spring cleaning | Deleted shell shims, env scripts, fragmented language shards, and single-use micro-modules in one sweep; folded packs into 3 single files (`en`/`zh`/`de`), trimmed `SKILL.md`, and relicensed MIT → MPL-2.0. |
| `2026-11-19`–`2026-11-20` | Hardening & scoped runs | Closed loophole audits, added `impact.py` scoped selection, and landed Trust v1 offline Ed25519 approval checks. |
| `2026-11-21`–`2026-12-06` | Trust v2, retirements & keyless OIDC | Split pure algebra (`trust_core.py`) from adapters (`trust.py`), moved reference signing out to `Einfacht-Approver`, abolished `wontfix`, retired `check_right.py` 5 days after adding it, replaced v1 release signatures with GitHub Actions OIDC attestations (`attest-suite.yml`), locked a one-way layer DAG with 6 AST rules, and cut 58 unused i18n keys. |
| `2026-12-18`–`2026-12-25` | `shell=False`, pluggable gates & parallel CI | Added `--auto` polling and `macos-latest` CI; migrated questions, rules, and facts to byte-0 JSON headers and shared `gate.run_steps` (`shell=False`); added pluggable `check_arch`, `check_contracts`, and `check_deadcode` gates; unified parallel runs behind explicit `REFLECT_PARALLEL` in `knobs.json`, split `gates.yml` into 3 parallel jobs, and gated OIDC attestations on passing `gates` + `readme-sync`. |
| `2026-12-26` | Pruning & optional parallel knob | Retired 12 wrapper/theater gates (Q88) and switched `REFLECT_PARALLEL` to an optional strict JSON bool (defaults to `false` when omitted). |
| `2026-12-27` | `file.edit`, frozen `steps` & JSON-only state | Consolidated the control plane into `knobs.json`, elevated `suite.switch` to owner-only, collapsed non-owner approval actions into `file.edit` (keeping legacy verification aliases), froze `steps` at `[{argv, rc?}]` without `contains`/`not_contains`/`env` or an `argv[0]` allowlist, migrated `{python}` to `python3`, stripped dead/timestamp fields, and retired rendered `STATE.md`/`PRINCIPLES.md` views in favor of `FACTS.json` + `reflect-local/principles.json`. |
| `2026-12-28` | One-day demolition: retired `impact`, `gate`, `registry`, `meta` | Locked `knobs.py` and standalone `steps.py` (`run_step`/`run_steps_serial`, flat AND-skip `steps.json`, single-flight dedup, no run cache, Q92), deleted `impact.py`, `gate.py`, and `registry.py` (into `i18n.py`, `steps.py`, and `harness.py`), then also retired `meta.py` (briefly extracted as Q93), `GATE`/`MODULE` dicts, and `REFLECT_PHASES` — moving gate orchestration into `knobs.json` (`REFLECT_GATES`, `steps` syntax) and trimming `harness.py` from 1,072 to [[harness_lines]] lines. |
| `2026-12-29`–`2026-12-30` | Unfreezing, deleting the upgrade subsystem & repo-wide dedup | Moved `ruff.toml` to `reflect-local/ruff.toml`; moved `hook.py` into `zreflect/` and deleted it 4h04m33s later along with `--chain`/`--uninstall` (restoring `hook.py.tmpl` → `reflect-local/hook.py`); added and removed `check_cache.py` / `steps.json` the same day; added `REFLECT_MAX_DEPTH` and `act` failure logs in `check_act.py`; removed the upgrade/compat/`suite.switch` subsystem (`--upgrade`, `--migrate`, `RETIRED_REGISTRY`, `verify_upgrade.py`), keeping only keyless OIDC attestation (`attest-suite.yml` + hardened `--verify-attest`) alongside copy-to-update + approval (`file.edit` / `key.rotate`); rewrote `check_duplicate.py` (zero `parallel` semantics) to scan all repo `steps` blocks; and archived superseded/duplicate tickets into `HISTORY.md` (57 → 13 questions); fixed `--verify-attest` to match `gh attestation verify --format json` lowercase/URI certificate fields; and added `facts.py show --json` and `harness.py --gates --json` exports. |

## 🗂️ Repository map

- **Single living manual**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **Measured state, rules & open work**: [FACTS.json](FACTS.json) · [reflect-local/principles.json](reflect-local/principles.json) · [questions/](questions/)
- **Background & repo notes (not operator docs)**: [HISTORY.md](HISTORY.md) · [AGENTS.md](AGENTS.md)
- **Want to send a PR?** No `CONTRIBUTING.md` yet — issues, bug reports, and small sharp patches are welcome all the same. Add your commit email to `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) in the same PR so the repo stops treating you like a stranger (local to this repo; omitted from consumer installs). [secrets.json](secrets.json) lists scan paths and exemption reasons only — no credentials.

## ⚖️ License

[MPL-2.0](LICENSE)
