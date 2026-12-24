```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q52.py"
        ]
      }
    ],
    "on_zero": "suite.switch action contract is defined",
    "on_nonzero": "suite.switch contract not yet implemented"
  }
}
```

# 52: 定义不可委派的套件切版回执契约（`suite.switch`）

**What to build:** 在 `zreflect/trust_core.py` 中定义 `SUITE_SWITCH_ACTION = "suite.switch"` 与规范摘要函数 `suite_switch_digest(upstream_repo, suite_seq, tree_sha256)`，用于精确绑定切换前后的 `(upstream_repo, suite_seq, suite_tree_sha256)`；并在 `_verify_envelope_meta` 中拒绝携带 `delegation_id` 的 `suite.switch` 回执（与 `key.rotate`、`suite.release` 同级禁委派）。

**Blocked by:** None
