---
name: einfacht
description: >
  Failure-delta cheatsheet for repos with `zreflect/` (Einfacht or consumers).
  Invoke manually (`/einfacht`) on `approval.*`, `seal.*`, `guard.*`, or
  `knobs.*` errors, `zreflect/` upgrades, `REFLECT_PARALLEL` changes, or
  `FACTS.json` / `questions/` edits.
disable-model-invocation: true
---

# Einfacht

`approver` + `zreflect/trust.py` + git hooks enforce boundaries mechanically. See `AGENTS.md` for bootstrap, knob registry, and document layout.

## Standing Rules (Failure Delta)

- **Do NOT hand-run `registry.py --run`** before committing: `git commit` runs it via `reflect-local/hook.py`. Invoke a single `check_*.py` only when diagnosing a hook failure.
- **Never hand-edit `ANCHORS.json`, `FACTS.json`, or `<!-- AUTO:* -->`**:
  - `ANCHORS.json` is written only by `trust.py` (`--init` / `--migrate` / `--upgrade` / `--sync` / `--auto`).
  - On `guard.refuse_changed`: run `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` if keys changed), then `python3 zreflect/facts.py --render-doc`.
  - Migrate legacy `cmd`/`calibrate` ledgers with `python3 zreflect/facts.py --migrate-steps`.
- **Never hand-copy `zreflect/` to upgrade**: run `python3 zreflect/trust.py --upgrade <path-to-Einfacht>` (or `--check-upgrade <path>`). Downgrades and upstream switches require non-delegable `suite.switch`.
- **`REFLECT_PARALLEL` traps (single `Local > Global` rule)**:
  - Mandatory native JSON `true` | `false` in `knobs.json` (`--init` writes `false`). **Unlike other knobs, `os.environ["REFLECT_PARALLEL"]` is `FATAL`.**
  - After upgrading an old consumer via `trust.py --upgrade`, the next gate/commit call `FATAL`s until `knobs.json` adds `"REFLECT_PARALLEL": true | false`.
  - Setting `true` applies to **all owners, including custom `reflect-local/check_*.py` gates**; opt out stateful owners with JSON `parallel: false` (or Python `meta(..., parallel=False)`). Intra-owner `steps` always run sequentially.
  - Orchestrator gates (calling `run_owners`) and any `RULES`/`FACTS.json` entry invoking them **must** declare `parallel=False` / `"parallel": false` (enforced by `reflect-local/check_parallel.py`) to avoid fork storms and isolated subprocess caches.
  - Keep types native: JSON uses lowercase `true`/`false` (never `"True"`/`"False"` strings); legacy `**Parallel:**` rejects mixed case; Python `meta(...)` uses `True`/`False`.
- **`local_scripts` trap**: every new or edited `reflect-local/settlers/q*.py` needs a `seal.core` receipt.
- **Interpreter / `ruff` trap**: after switching or removing a system Python, re-run `python3 reflect-local/hook.py --chain`. Resolved questions calling `python3 -m ruff` require `python3-ruff` in that interpreter.
- **Exit codes**: `rc=0` with `OFF:` is **never** a pass; `rc=1` = fail or pending `--submit`; `rc=2` = `FATAL:`.

## Out-of-Band Approvals

Prefer `--auto` over manual `--submit` + waiting + `--sync`:

```bash
python3 zreflect/trust.py --auto        # submit, poll until pending_count == 0 (default/min 120s), sync
python3 zreflect/trust.py --auto 180    # >= 120s (< 120, non-int, or missing pending_count -> rc=2)
# >100 items: batches cap at 100 — re-run --auto until rc=0
```

Manual 2-step: `python3 zreflect/trust.py --submit` (`rc=1` while pending is normal, not an error) → user approves out-of-band → `python3 zreflect/trust.py --sync`.
