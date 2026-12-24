```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q47.py"
        ]
      }
    ],
    "on_zero": "signed key.rotate receipt contract is implemented and enforced",
    "on_nonzero": "key rotation receipt not implemented"
  }
}
```

# 47: 支持旧公钥授权的签名密钥轮换回执（`key.rotate`）

**What to build:** 为消费仓及主仓提供无需 `--no-verify` 的正规换钥通道：新增 `key.rotate` 动作（支持轮换 `approver_pub` / `pq_pub` 或变更绑定的 `upstream_repo` / `upstream_release_pub` / `upstream_pq_pub`）。`trust_core.eval_anchors_integrity` 在变更发生时不再无条件报 `approval.anchors_broken`，而是校验存在由 `HEAD:ANCHORS.json` 中**旧 `approver_pub`（及旧 `pq_pub`）** 签批的 `key.rotate` 回执（且目标哈希精确绑定新锚点密钥摘要）；`trust.py --submit` 与 `--sync` 打通请求与同步流转，并在必要时于配套审批端禁止对 `key.rotate` 下发 `delegate_30m`。

**Blocked by:** Q46
