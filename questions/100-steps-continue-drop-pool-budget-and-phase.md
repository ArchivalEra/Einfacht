```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/steps.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 100: Replace `parallel`/magic `phase`/`_POOL_SEM` with `continue: true`, flat `REFLECT_GATES`, and opt-in `steps.json` `cache` example

**Context:** Design convergence after Q94-Q99:
- `steps.run_owners()` currently reorders all `parallel: false` entries ahead of parallel entries, violating declaration order.
- `_POOL_BUDGET` / `_POOL_SEM` is an import-time global snapshot that fails across subprocesses, risks re-entrant deadlock, and blocks explicit async steps.
- `REFLECT_GATES` magic phase keys (`"changed"`, `"upgrade"`, `"commit"`, `"start-of-work"`) form a hidden second knob system; `harness.py --run-all` only skips `"changed"`, so `"upgrade"` would wrongly run during commits.
- `"parallel"` is stripped by `harness.py` instead of being a first-class step control-flow signal.

**What to build:**
1. **Step-level `"continue": true` (declaration order, zero reordering):**
   - Optional strict JSON boolean `"continue"` on a step (defaults to `false`).
   - `"continue": true` spawns immediately into a caller-local `pending` list and proceeds to the next step.
   - Any ordinary step (`false`/omitted) acts as a natural barrier: joins all prior `pending` handles first (in declaration order), then runs itself and waits.
   - End of list joins remaining `pending` handles.
   - Buffer `(rc, out)` keyed by original index so emitted output order is deterministic.
   - Orthogonal to `steps.json` `AND-skip` guards; support `fail_fast=True` (evidence chains) and `fail_fast=False` (harness reporting).
2. **Delete rotting global concurrency budget & reordering:**
   - Remove `_POOL_BUDGET`, `_POOL_SEM`, and `run_owners()`'s `serial_idx`-before-`par_idx` reordering from `zreflect/steps.py`.
   - Remove `harness.py` stripping `"parallel"` and evaluate retiring `REFLECT_PARALLEL`.
   - Document caller-side explicit fan-out limiting only if ever needed (no hidden import-time constant).
3. **Collapse magic `phase` keys into one flat `REFLECT_GATES` list:**
   - Remove `CHANGED_PHASE = "changed"`, `phases()`, and `gate_entries()`.
   - `REFLECT_GATES` becomes a single ordered flat list of `steps`; stage-conditional skipping (commit vs changed vs upgrade vs post-commit) moves to `steps.json` guard fields.
   - Fix the latent `REFLECT_GATES["upgrade"]` commit-run bug and `zreflect/hook.py`'s hardcoded `REFLECT_READMES` special case.
4. **Opt-in `steps.json` `cache` example (outside `steps.py` kernel, respecting Q92):**
   - Add an optional repo-local example (`steps.json` field `"cache"` + `reflect-local/check_cache.py`), NOT a built-in cache inside `steps.py`.
   - Key must include `(HEAD, staged/worktree diff digest, argv, rc)` so edits within the same commit never produce false greens.
   - Atomic write (`temp` + `os.replace`) only on `rc == 0`; miss/in-progress/failure falls through cleanly (never caches failure, safe under concurrency).
   - Document explicitly that a `before`-only cache guard executes a failing command twice (probe miss + fallthrough `execute`), so apply only to idempotent checks.

**Verification criteria:**
- Declaration order test proves `s1(continue), s2(continue), s3(barrier), s4` never runs `s3` before `s1`/`s2` finish and never reorders results.
- Re-entrant nested step invocation cannot deadlock (no global semaphore).
- `REFLECT_GATES` flat list runs cleanly in `harness.py`; upgrade-only steps never run on commit.
- `check_cache` example tests: cache miss runs once on success and hits on repeat; cache miss never caches failure; same-commit file edit invalidates cache key; concurrent misses remain race-free.

**Blocked by:** None (layer cleanly after committing Q94-Q99 approvals `#1076`-`#1088`)

## Resolution
- Landed items 1-3: strict-bool `"continue": true` in declaration order, flat `REFLECT_GATES` list, and removal of `_POOL_BUDGET` / `_POOL_SEM` / `CHANGED_PHASE`.
- Dropped item 4: `steps.json` and `reflect-local/check_cache.py` were intentionally removed after review (not needed alongside `continue` and `check_duplicate.py`).
