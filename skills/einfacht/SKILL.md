---
name: einfacht
description: >
  Failure-delta cheatsheet for repos with `zreflect/` (Einfacht itself or
  consumers). Invoke manually (`/einfacht`) when hitting `approval.*`, `seal.*`,
  or `guard.*` errors, upgrading `zreflect/`, or managing `FACTS.json` / `questions/`.
disable-model-invocation: true
---

# Einfacht

`approver` + `zreflect/trust.py` + git hooks enforce boundaries mechanically. Do not waste turns restating rules or hand-running checks the commit hook already runs.

## Standing Rules (Failure Delta)

- **Do NOT hand-run `registry.py`** (`--run commit` / `--run start-of-work`): `git commit` already runs them via `reflect-local/hook.py`. Only invoke a specific `check_*.py` or `registry.py` when diagnosing a hook failure.
- **Never hand-edit `ANCHORS.json`, `FACTS.json`, or `<!-- AUTO:* -->`**:
  - `ANCHORS.json` is written only by `trust.py` (`--init` / `--migrate` / `--upgrade` / `--sync` / `--auto`).
  - On `guard.refuse_changed`, run `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` if keys changed), then `python3 zreflect/facts.py --render-doc`.
  - `FACTS.json` schema 2 uses `steps`/`calibrate_steps`; migrate legacy `cmd`/`calibrate` ledgers via `python3 zreflect/facts.py --migrate-steps`.
- **Never hand-copy `zreflect/` to upgrade**: run `python3 zreflect/trust.py --upgrade <path-to-Einfacht>` (or `--check-upgrade <path>`; downgrades or cross-branch/upstream switches require non-delegable `suite.switch`).
- **Consumer extensions go in `reflect-local/`** (or `REFLECT_LOCAL_DIR`): `measure_*.py` (return structured `steps`/`calibrate_steps`; legacy `cmd`/`calibrate` warns), custom `check_*.py`, `principles.json` (use `steps`; legacy `"cmd"` stays dual-read for unmigrated consumers until Q84; `PRINCIPLES.md` table column is display-only), `settlers/`, `hook.py`.
- **Interpreter / `ruff` pitfalls**: after switching/removing a system Python, re-run `python3 reflect-local/hook.py --chain` so `.git/hooks/pre-commit` targets the live interpreter. `check_lint.py` falls back to `ruff` on `PATH`, but resolved questions calling `python3 -m ruff` require `python3-ruff` in that Python environment.
- **`OFF:` is never a pass** (`rc=0` with `OFF:` means disabled; `rc=1` = criterion fail or `--submit` pending; `rc=2` = `FATAL:`).

## Out-of-Band Approvals

Prefer `--auto` over manual `--submit` + waiting for the user + `--sync`:

```bash
python3 zreflect/trust.py --auto        # submit, poll until pending_count == 0 (default/min 120s), then sync uninterrupted
python3 zreflect/trust.py --auto 180    # custom wait (>= 120s; < 120 or non-int -> rc=2; missing pending_count -> rc=2)
# >100 items: batches cap at 100 — re-run --auto until rc=0
```

Manual 2-step (when not waiting in-command):
```bash
python3 zreflect/trust.py --submit      # rc=1 while pending is normal, not an error
# user approves out-of-band
python3 zreflect/trust.py --sync        # pull receipts -> .git/einfacht-receipt.json & update ANCHORS.json
```

## Quick Commands

- **Bootstrap new repo**: `cp -r <suite>/zreflect <suite>/ruff.toml <repo>/ && python3 zreflect/facts.py --init && python3 zreflect/facts.py && python3 zreflect/facts.py --render-doc && python3 reflect-local/hook.py --chain`
- **Knobs**: `os.environ > knobs.json > REGISTRY` (`knobs.py --list`). `knobs.json` rejects `""` except `"REFLECT_READMES": ""`.
- **Questions (`questions/NN-slug.md`)**: byte-0 ```` ```json ```` fenced header with `"status"` in `{ready-for-agent, ready-for-human, resolved}` (never delete to close) and `"settling"` (`{"kind":"command","steps":[{"argv":["{python}",...]}],"on_zero":"...","on_nonzero":"..."}` with `shell=False`, optional `rc`/`contains`/`not_contains`/`env`; or `{"kind":"none"}`). Keep short `argv` inline; put long multi-line checks in `reflect-local/settlers/q*.py` (tracked in `local_scripts` — each new/edited script needs a `seal.core` receipt). Legacy `**Status:**` / `**Settling:**` files stay dual-read only for unmigrated consumers.
- **Language**: prefix `REFLECT_LANG=en|zh|de` for human-readable `--help` / `--list`.
