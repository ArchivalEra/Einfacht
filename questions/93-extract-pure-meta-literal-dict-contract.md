```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/meta.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 93: Extract pure `zreflect/meta.py` literal-dict declaration contract from `registry.py`

## Decision
- Introduce pure rank-0 `zreflect/meta.py` (stdlib only: `ast`, `os`, `sys`) as the sole parser, validator, and directory discoverer for `GATE = {...}` and `MODULE = {"selftest": bool}` literal dicts.
- Retire `gate.meta()`, `gate.module_meta()`, dead `name_dependent`, prose `name`/`desc` keys (derived from filename stem and first non-empty module docstring line), and prose `off_reason` (replaced by strict bool `optional`).
- Decouple `registry.py` (phases, reconciliation, rendering, CLI), `trust.py` (`meta.is_gate_file`), and `reflect-local/check_parallel.py` (`meta.discover_dir`) from call-syntax AST parsing and private helpers.
