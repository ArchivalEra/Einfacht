---
name: einfacht
description: >
  Failure-delta cheatsheet for `zreflect/` repos. Invoke (`/einfacht`) on
  `approval.*`, `seal.*`, `guard.*`, `knobs.*`, `trust.py --upgrade`,
  `REFLECT_PARALLEL`, `FACTS.json`, or `questions/`.
disable-model-invocation: true
---

# Einfacht Failure Delta

Standing rules & single origins: `AGENTS.md`. Only non-obvious traps live here.

- **`guard.refuse_changed`**: `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` if keys dropped).
- **`suite.switch`**: downgrades and upstream switches require non-delegable `suite.switch`.
- **`REFLECT_PARALLEL`**: optional strict native JSON `true` or `false` in `knobs.json` (defaults to `false` when omitted; setting it in `os.environ` is `FATAL`).
- **Orchestrators**: gates calling `run_owners` (and entries invoking them) need `"parallel": false` on their `REFLECT_GATES` / `principles.json` / `questions/*.md` entry.
- **Python / `ruff`**: after switching/removing Python, re-run `python3 zreflect/hook.py --chain`; `ruff` must live in that interpreter.
- **Exit codes**: `rc=0` with `OFF:` is not a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.
- **OIDC provenance**: `--upgrade` verifies the new suite via `gh attestation verify` against `upstream_workflow`, `upstream_ref`, and `--deny-self-hosted-runners` (requires `gh` CLI + `cryptography`).
- **Upgrades**: check first with `python3 zreflect/trust.py --check-upgrade <new> --repo <dst>`. Prefer the caller's `python3 zreflect/trust.py --upgrade <new> --repo <dst>` (verifies OIDC provenance before supervised two-phase handoff); running `<new>/zreflect/trust.py --upgrade <new> --repo <dst>` directly requires out-of-band `gh attestation verify` first. Retired `REFLECT_*` knobs warn via `RETIRED_REGISTRY`, never auto-deleted.
- **Approvals**: `python3 zreflect/trust.py --auto [sec]` (default/min `120`s; cap 100/batch — re-run until `rc=0`). Fallback: `--submit` (`rc=1` pending is normal) → approve → `--sync`.
