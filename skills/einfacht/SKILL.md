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
- **`REFLECT_GATES` & `continue`**: flat ordered `steps` list (`argv`, optional `rc`, optional strict-bool `continue`). `"continue": true` spawns into a caller-local `pending` list and proceeds immediately; ordinary steps (`false`/omitted) act as natural barriers joining prior `pending` in declaration order. Zero global concurrency budget; `REFLECT_PARALLEL` is retired (warns via `RETIRED_REGISTRY`).
- **`steps.json` user-space example**: `reflect-local/check_cache.py` demonstrates an opt-in `"cache"` `before` guard checking `cache is True` (NOT official `steps` semantics; failing commands run twice on miss, so use only on idempotent checks).
- **Hook template**: no `zreflect/hook.py`, `--chain`, or `--uninstall`. Copy `zreflect/hook.py.tmpl` to `<REFLECT_LOCAL_DIR>/hook.py` to own your `start -> run -> finally` commit lifecycle (never overwritten on upgrade) and wire it directly via `.git/hooks/pre-commit`, husky, lefthook, or pre-commit.
- **Python / `ruff`**: ensure `ruff` lives in the interpreter running `pre-commit` / `harness.py`.
- **Exit codes**: `rc=0` with `OFF:` is not a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.
- **OIDC provenance**: `--upgrade` verifies the new suite via `gh attestation verify` against `upstream_workflow`, `upstream_ref`, and `--deny-self-hosted-runners` (requires `gh` CLI + `cryptography`).
- **Upgrades**: check first with `python3 zreflect/trust.py --check-upgrade <new> --repo <dst>`. Prefer the caller's `python3 zreflect/trust.py --upgrade <new> --repo <dst>` (verifies OIDC provenance before supervised two-phase handoff); running `<new>/zreflect/trust.py --upgrade <new> --repo <dst>` directly requires out-of-band `gh attestation verify` first. Retired `REFLECT_*` knobs warn via `RETIRED_REGISTRY`, never auto-deleted.
- **Approvals**: `python3 zreflect/trust.py --auto [sec]` (default/min `120`s; cap 100/batch — re-run until `rc=0`). Fallback: `--submit` (`rc=1` pending is normal) → approve → `--sync`.
