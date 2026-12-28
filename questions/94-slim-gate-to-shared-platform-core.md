```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/gate.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 94: Strip `zreflect/gate.py` down to its shared platform core

## Decision
- Remove dead `require_nonempty`, move `run_phase`/`default_runner` to `registry.py`, `timeout_with_status`/`default_timeout`/`quote` to `check_facts_replay.py`, `exit_code_of` to `check_facts.py`, `raises` to `facts.py`, and inline the 5-line streaming SHA-256 fallback in `trust.py` (respecting `q80.py`).
- Retain `zreflect/gate.py` strictly for genuinely shared platform primitives: `GATE_REPO`/path roots, `guard_nonempty`, `off`, `fatal`, `fatal_exit`, `py_sources`, `load_gate_spec`/`run_spec_gate`, `finish`, `pool_map`/`run_owners`, and `activate_or_fatal`/`selftest`/`main_selftest_or`.
