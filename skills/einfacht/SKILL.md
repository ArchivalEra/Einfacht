---
name: einfacht
description: >
  Failure-delta cheatsheet for `zreflect/` repos. Invoke (`/einfacht`) on
  `approval.*`, `seal.*`, `guard.*`, `knobs.*`, `FACTS.json`, or `questions/`.
disable-model-invocation: true
---

# Einfacht Failure Delta

Standing rules & single origins: `AGENTS.md`. Only non-obvious traps live here.

- **`guard.refuse_changed`**: `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` if keys dropped).
- **Approval actions**: `file.edit` covers all anchored files (including `zreflect/SEAL.json`); only `key.rotate` is non-delegable (owner-only).
- **`REFLECT_GATES` & `continue`**: flat ordered `steps` list (`argv`, optional `rc`, optional strict-bool `continue`). `"continue": true` spawns into a caller-local `pending` list and proceeds immediately; ordinary steps (`false`/omitted) act as natural barriers joining prior `pending` in declaration order. Zero global concurrency budget; unknown knobs fail loudly with `knobs.phantom_token`.
- **Hook template**: no `zreflect/hook.py`, `--chain`, or `--uninstall`. Copy `zreflect/hook.py.tmpl` to `<REFLECT_LOCAL_DIR>/hook.py` to own your `start -> run -> finally` commit lifecycle (never overwritten when replacing `zreflect/`) and wire it directly via `.git/hooks/pre-commit`, husky, lefthook, or pre-commit.
- **Python / `ruff`**: ensure `ruff` lives in the interpreter running `pre-commit` / `harness.py`.
- **Exit codes**: `rc=0` with `OFF:` is not a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.
- **Updating `zreflect/`**: no upgrade subsystem (`--upgrade`, `--migrate`, `suite.switch`, `RETIRED_REGISTRY` are removed). Verify provenance with `python3 zreflect/trust.py --verify-attest <dir>` (`gh` CLI; defaults to `ArchivalEra/Einfacht` `refs/heads/main`, `--deny-self-hosted-runners`), replace `zreflect/` directly, run gates, fix any loud schema/knob errors, and approve `zreflect/SEAL.json` (`file.edit`) if anchored.
- **Approvals**: `python3 zreflect/trust.py --auto [sec]` (default/min `120`s; cap 100/batch — re-run until `rc=0`). Fallback: `--submit` (`rc=1` pending is normal) → approve → `--sync`.
