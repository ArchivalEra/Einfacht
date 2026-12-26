```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q20.py"
        ]
      }
    ],
    "on_zero": "core OFF/SKIP/WARN boundaries hold without retired gate references",
    "on_nonzero": "OFF/SKIP/WARN boundary regression"
  }
}
```

# 20: 收口核心闸门 `OFF:` / `SKIP:` / `WARN:` 边界

**What to build:** 保持核心闸门（`check_facts`、`check_facts_replay`、`check_questions`、`check_secrets`）不可被 `knobs.json` `REFLECT_OFF_GATES` 静默关闭（本仓当前仅允许 `doctor.py` 处于 `OFF` 列表），`REFLECT_PARALLEL` 保持严格布尔值，且 `gate.py` 不吞掉 `stderr` 中的 `SKIP:`。

> 说明：原题单引用的 `check_ab`、`check_pins`、`check_locks` 已在 Q88 退役；各核心闸门 `--selftest` 由 `harness.py` 统一强制覆盖，此处不再重复复读。

**Blocked by:** None
