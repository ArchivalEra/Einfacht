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

# 92: Pure single-step `zreflect/steps.py` lifecycle and removal of hidden run cache

## Decision
- Move the entire single-step execution lifecycle (`steps.json` reading/validation, step syntax validation, `python`/`python3`/`{python}` mapping, `subprocess.Popen(shell=False)`, timeout, process-tree kill, `EINFACHT_REPLAY_DEPTH`, and parameterized `has_suite_ancestor` / `trusted_replay_depth`) into pure rank-0 `zreflect/steps.py` (stdlib only, zero suite imports, replaceable by Go/C).
- Flatten `steps.json` to `{"fields": {"<name>": [{"argv": [...], "rc": 0?}, ...]}}` with `before`-only AND-skip semantics: all attached fields matching (`rc == 0`) skips `execute`; the first failure/timeout short-circuits remaining fields, emits `<name>!=0` / `<name>=timeout` to `stderr`, and runs `execute` with `EINFACHT_STEP` removed.
- Delete `after`, `exec_result()`, `EINFACHT_STEP_CTX` temp files, and the hidden command/step run cache (`with_run_cache`, `_run_argv_cached`, `_run_inproc_script`, `run_cmd`, `run_cmd_cached`, `cache_stats`, `_cache_active`, `_sealed_files`); move `inproc_memo` scope directly into `trust.py`.
- Preserve entry-level `parallel` (`run_owners`, `pool_map`, `REFLECT_PARALLEL`) outside `steps.py`.
