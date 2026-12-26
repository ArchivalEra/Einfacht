---
name: einfacht
description: >
  Failure-delta cheatsheet for repos with `zreflect/`. Invoke manually
  (`/einfacht`) on `approval.*`, `seal.*`, `guard.*`, or `knobs.*` errors,
  `trust.py --upgrade` issues, `REFLECT_PARALLEL` failures, or `FACTS.json` /
  `questions/` edits.
disable-model-invocation: true
---

# Einfacht Failure Delta

See `AGENTS.md` for standing rules and single-origin pointers. Only non-obvious traps live here.

## Traps & Exact Recoveries

- **`guard.refuse_changed`**: run `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` if keys changed), then `python3 zreflect/facts.py --render-doc`.
- **Legacy `cmd`/`calibrate` ledger**: migrate via `python3 zreflect/facts.py --migrate-steps`.
- **`--upgrade` / `suite.switch`**: `REFLECT_PARALLEL` defaults to `false` if omitted (only invalid non-bool or `os.environ` values are `FATAL`). Downgrades and upstream switches require non-delegable `suite.switch`.
- **`REFLECT_PARALLEL` casing & orchestrators**: JSON uses lowercase `true`/`false` (strings rejected), Python `meta(...)` uses `True`/`False`. Orchestrator gates (calling `run_owners`) and any rule/fact invoking them must declare `parallel=False` / `"parallel": false`.
- **Interpreter / `ruff` trap**: after switching or removing Python, re-run `python3 reflect-local/hook.py --chain`. Resolved questions invoking `python3 -m ruff` require `ruff` in that interpreter.
- **Exit codes**: `rc=0` with `OFF:` is **never** a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.

## Out-of-Band Approvals

```bash
python3 zreflect/trust.py --auto        # submit, poll until pending_count == 0 (default/min 120s), sync
python3 zreflect/trust.py --auto 180    # < 120, non-int, or missing pending_count -> rc=2
# >100 items: batches cap at 100 — re-run --auto until rc=0
```

Manual fallback: `--submit` (`rc=1` while pending is normal) → approve out-of-band → `--sync`.
