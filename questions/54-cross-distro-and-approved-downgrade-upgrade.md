```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q54.py"
        ]
      }
    ],
    "on_zero": "trust.py supports approved arbitrary-direction downgrade and cross-distro suite switching",
    "on_nonzero": "trust.py still hard-blocks seq decreases"
  }
}
```

# 54: 消费仓凭 Owner 批准随意升降级与跨发行版切换（同源顺向继续自动放行）

**What to build:** 更新 `zreflect/trust.py`（`_check_upgrade_lock`、`_prepare_upgrade`、`_verify_anchor_lock`、`build_requests`、`_sync_settled`、`_is_receipt_landed` 与 `verify_suite_switch`），实现：
1. 同上游且 `new_seq >= old_seq` 时仍只靠 `SUITE.sig` 自动升级（免点批）；
2. 同上游降级（如 `sig19 -> sig2`）或跨发行版切换（官方 `sig19` ↔ 版 A `sig2` ↔ 版 B `sig3`）不再无条件报错，只要目标 `SUITE.sig` 验签通过且具备消费仓 `approver_pub`（及 `pq_pub`）签批的 `suite.switch` 回执（若同时更换 `upstream_*` 则协同 `key.rotate` 校验）即允许切换，零升级历史存储；
3. 未经批准的本地降级/篡改继续失败（`approval.receipt_required` / `--verify-pr-base` 拒绝）。

**Blocked by:** Q52, Q53
