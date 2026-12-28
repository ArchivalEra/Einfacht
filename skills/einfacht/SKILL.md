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
- **Orchestrators**: gates calling `run_owners` (and entries invoking them) need `"parallel": false` on their `REFLECT_GATES` / `principles.json` / `questions/*.md` entry.
- **Python / `ruff`**: after switching/removing Python, re-run `python3 reflect-local/hook.py --chain`; `ruff` must live in that interpreter.
- **Exit codes**: `rc=0` with `OFF:` is not a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.
- **Upgrades**: run `python3 <new>/zreflect/trust.py --upgrade <new> --repo <dst>` (not the old copy); retired `REFLECT_*` knobs are marked only, never auto-deleted.
- **Approvals**: `python3 zreflect/trust.py --auto [sec]` (default/min `120`s; cap 100/batch — re-run until `rc=0`). Fallback: `--submit` (`rc=1` pending is normal) → approve → `--sync`.
