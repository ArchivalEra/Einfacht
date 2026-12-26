```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q42.py"
        ]
      }
    ],
    "on_zero": "retained R-01/R-08/R-10/R-11 contracts hold without redundant selftest/ruff reruns",
    "on_nonzero": "Q42 retained contract regression"
  }
}
```

# 42: 整改清单保留项契约（R-01 / R-08 / R-10 / R-11）

**What to build:** 保留已落地代码整改项的最小行为契约（去掉与 CI `ruff`、`harness.py` 重复的 `--selftest` 及已退役 `check_world.py` 引用）：
1. **R-01**：`zreflect/trust.py` 保留 `_cmd_keygen` 密钥生成入口。
2. **R-08**：`zreflect/check_facts_replay.py` 保留结构化 `_replay_steps` 重放入口（`shell=False` 消除裸管道静默漂移）。
3. **R-10**：`zreflect/trust.py` 保留 `_run_upgrade` 与 `_rollback_upgrade` 原子升级/回滚。
4. **R-11**：`ruff.toml` `target-version` 与 `.github/workflows/gates.yml` 保持 Python `3.11` 最低兼容声明。

> 说明：R-09 中涉及的 `check_world.py` 已在 Q88 退役；`doctor.py` 的 `--probe` 仪式字段已在 Q90 精简。

**Blocked by:** None
