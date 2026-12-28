# <img src=".github/banner.svg" alt="Einfacht: a terminal session with three real rc=1 rejections and their fixes: check_facts (unsourced number in STATE.md, fixed by citing a ledger key), check_secrets (leaked AWS access key, fixed by removing the file), and trust.py --verify-seal (tampered sealed core file, fixed by git restore); each re-run returns rc=0.">

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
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

## 📘 Single manual & pluggable trust

Core checks run on Python 3.11+ with the standard library alone. Setup commands and CLI rules are intentionally **not** copied into this README — a second manual always rots. The one living manual we keep up to date for both humans and coding agents is [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md): start there for `REFLECT_PARALLEL`, rolling keyless OIDC upgrades from `main` (`gh attestation verify` against `upstream_workflow`, with no manual GitHub Releases), and out-of-band approval loops. Want your own Einfacht? Fork it, tweak it, push to your fork's `main`, and OIDC attests your releases automatically — no gatekept release keys required. Consumers can switch to a fork, downgrade, or switch right back upstream anytime with owner-signed `suite.switch`.

Approval signing is also pluggable, not welded to one backend. You can build your own signing queues, hardware-key gates, or custom workflows directly against [zreflect/trust.py](zreflect/trust.py) and [zreflect/trust_core.py](zreflect/trust_core.py). [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) is just one optional reference implementation (Ed25519 + ML-DSA-65; `root` on POSIX, `SYSTEM` / Administrator with `icacls` NTFS ACLs on Windows). Opt-in trust verification uses unmodified, unbundled `cryptography` (optional static checks: `ruff`, `mypy`).

## 🧱 Minimal `steps`: explicit `raw -> result`

Not a YAML rival and not a workflow DSL — just a small JSON step format used by `FACTS.json`, `principles.json`, and `questions/` to turn a raw command invocation into an explicit exit-code verdict. Each step takes only **two keys**:

```json
[
  { "argv": ["python3", "scripts/check.py"] },
  { "argv": ["node", "scripts/smoke.mjs"] },
  { "argv": ["grep", "-q", "TODO", "src/main.rs"], "rc": 1 }
]
```

- **`argv`** (required): direct argument array for any executable (no allowlist — `python3`, `bash`, `node`, `cargo`, `uv`, `zig`, etc.). `python3` / `python` automatically use the current interpreter (`sys.executable`) — no `{}` placeholder syntax needed.
- **`rc`** (optional, `0..255`, default `0`): the expected exit code — steps run **strictly serially** and stop on the first mismatch.
- **No extra keys by default**: unknown fields are rejected loudly. Optional repo-level `steps.json` (`{"fields": {"<name>": [{"argv": [...], "rc": 0?}]}}` — anchored in `ANCHORS.json`, no nesting, no `after`) attaches serial per-step guards executed via `zreflect/steps.py` (`run_step`, `run_steps_serial`): each guard receives `EINFACHT_STEP`, and if **all** attached fields return `0`, `execute` is skipped; the first failure/timeout/error short-circuits remaining fields, logs `<field>!=0` / `<field>=timeout` / `<field>=error` to `stderr`, and runs `execute` with `EINFACHT_STEP` removed (no hidden run cache). Need env vars, string matching, or branching? Put it in a script and call it via `argv`.

## 🏗️ Locked rank-0 foundation

Three stdlib-only, zero-suite-import rank-0 modules form the locked base layer:

| Module | Scope | Contract |
|---|---|---|
| [zreflect/knobs.py](zreflect/knobs.py) | Repo-level config | Single `REGISTRY` (`file`, `list`, `dir`, `path`, `number`, `bool`, `value`), `knobs.json` resolution with env bans (`RUNTIME_ENV_KNOBS = {"REFLECT_LANG"}`), strict-bool `REFLECT_PARALLEL`, `positive_number`, `get_list`, `get_optional`, `dir_name`, and `REFLECT_PHASES` |
| [zreflect/meta.py](zreflect/meta.py) | Entry-level AST | Sole literal-dict parser, validator, and directory discoverer for `GATE = {...}` and `MODULE = {"selftest": bool}` (`parse_file`, `is_gate_file`, `discover_dir`, `discover_all`) |
| [zreflect/steps.py](zreflect/steps.py) | Step-level runner | Pure `{argv, rc?}` and flat `steps.json` AND-skip interpreter exposing `run_step` and `run_steps_serial` (`Popen(shell=False)`, timeout, process-tree kill, depth guard, no hidden run cache) |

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
| `2026-12-28` | Locked rank-0 trio & slimmed `gate.py` | Locked the zero-suite-import rank-0 foundation: `zreflect/knobs.py` (`REGISTRY`, `knobs.json`, env bans, `positive_number`, `get_list`, `get_optional`, `dir_name`, `REFLECT_PHASES`), `zreflect/meta.py` (literal-dict `GATE`/`MODULE` discovery dropping `name_dependent`, `name`/`desc`, and prose `off_reason`, Q93), and `zreflect/steps.py` (`run_step`/`run_steps_serial`, flat AND-skip `steps.json`, `EINFACHT_STEP`, `stderr` tags, `Popen`/timeout/kill-tree/depth, no run cache, Q92); trimmed `zreflect/gate.py` from 1,392 lines to its shared platform core while preserving entry-level `parallel` (Q94; subsequently retired along with `registry.py` into `i18n.py`, `steps.py`, and `harness.py`). |

## 🗂️ Repository map

- **Single living manual**: [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **Measured state, rules & open work**: [FACTS.json](FACTS.json) · [reflect-local/principles.json](reflect-local/principles.json) · [questions/](questions/)
- **Background & repo notes (not operator docs)**: [HISTORY.md](HISTORY.md) · [AGENTS.md](AGENTS.md)
- **Want to send a PR?** No `CONTRIBUTING.md` yet — issues, bug reports, and small sharp patches are welcome all the same. Add your commit email to `ALLOW` in [reflect-local/authors.py](reflect-local/authors.py) in the same PR so the repo stops treating you like a stranger (local to this repo; omitted from consumer installs). [secrets.json](secrets.json) lists scan paths and exemption reasons only — no credentials.

## ⚖️ License

[MPL-2.0](LICENSE)
