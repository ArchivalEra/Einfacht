```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/knobs.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 93: Extract pure `zreflect/meta.py` literal-dict declaration contract from `registry.py` (superseded)

## Decision
- Historical: originally extracted pure rank-0 `zreflect/meta.py` as the literal-dict parser for `GATE = {...}` and `MODULE = {"selftest": bool}`.
- Superseded: `zreflect/meta.py` and `GATE`/`MODULE` declarations were subsequently retired; phase and gate orchestration now lives in `knobs.json` (`REFLECT_GATES`) using `steps` syntax while `zreflect/steps.py` remains a pure single-step interpreter.
