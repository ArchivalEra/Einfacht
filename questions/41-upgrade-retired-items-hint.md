```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "-m",
          "ruff",
          "check",
          "zreflect/trust.py"
        ]
      }
    ],
    "on_zero": "retired-items check in cmd_upgrade passes static lint",
    "on_nonzero": "Q41 regression"
  }
}
```

# 41: `--upgrade` 对退役门禁与旋钮/载体的冲突提示及旧版边界

**What to build:** 在 `zreflect/trust.py` 的 `_prepare_upgrade` 中加入 `_check_retired_suite_items`，当消费仓存在新版本已退役的 `check_*.py` 门禁或 `knobs.json` 中存在已退役的 `REFLECT_*` 旋钮/载体时，主动 `fatal` 并给出迁移到 `reflect-local/` 或清理后重试的实时机器提示。

**Blocked by:** None



## 边界说明（为什么旧版消费仓首次升级仍看不到此提示）

- `--upgrade <src>` 严格保持单一语义：只在消费仓本地执行，`zreflect/trust.py` 由消费仓自身提供，`<src>` 只作为上游只读源（避免从上游脚本直接写入消费仓带来的侵入性与双语义风险）。
- 因此，**尚未升级到包含本特性版本的旧消费仓**在执行 `--upgrade` 时，运行的仍是本地旧版 `trust.py`：若此前上游已退役某些门禁/旋钮（如 `check_retractions` / `REFLECT_RETRACTIONS`、`check_instruments`），旧版不会触发此实时提示，需先在消费仓手动清理退役旋钮/载体后再完成该次 `--upgrade`。
- 升级到包含本特性的版本之后，后续再遇到上游退役套件时，消费仓本地 `--upgrade` 会主动拦截并打印明确的迁移/删除指引。
