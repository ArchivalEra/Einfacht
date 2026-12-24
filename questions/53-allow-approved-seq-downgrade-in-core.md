```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q53.py"
        ]
      }
    ],
    "on_zero": "migrate_anchors permits authorized non-monotonic suite_seq switches (19 -> 2)",
    "on_nonzero": "monotonic suite_seq constraint still blocks switching"
  }
}
```

# 53: 允许经 `suite.switch` 授权的非单调 `suite_seq` 迁移与锚点校验

**What to build:** 解除 `zreflect/trust_core.py`（`migrate_anchors(..., allow_switch=False)`、`_anchors_seq_probs`、`eval_anchors_integrity`）对 `suite_seq` 单调递增的死锁：当具备由旧 `HEAD:ANCHORS.json["approver_pub"]`（及旧 `pq_pub`）签批的合法 `suite.switch` 回执（或显式 `allow_switch=True` 迁移调用）时，允许任意升降级（如 `seq=19 -> seq=2`、`seq=2 -> seq=3`）；未经授权的 `suite_seq` 下降仍保持拒绝（`approval.receipt_required` / `trust.suite_downgrade`）。

**Blocked by:** Q52
