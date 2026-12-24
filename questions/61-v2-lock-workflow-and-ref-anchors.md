```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q61.py"
        ]
      }
    ],
    "on_zero": "suite_switch_digest and anchor locks cover upstream_workflow and upstream_ref",
    "on_nonzero": "static contract fields not yet bound in switch digest"
  }
}
```

# 61: 锁死 v2 `upstream_workflow` / `upstream_ref` 锚点并扩展 `suite.switch` 摘要

**What to build:** 在 `zreflect/trust_core.py` 中将 `upstream_workflow` 与 `upstream_ref` 纳入 `suite_switch_digest`、`anchors_key_digest`、`migrate_anchors(..., allow_switch=...)` 与 `eval_anchors_integrity` 的篡改锁定边界；未经 `suite.switch` 回执签批不得在工作树中私自改写 `upstream_repo`、`upstream_workflow` 或 `upstream_ref`。

**Blocked by:** Q60
