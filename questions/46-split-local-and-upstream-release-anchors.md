```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q46.py"
        ]
      }
    ],
    "on_zero": "upstream static contract (upstream_repo/workflow/ref) is modeled and tamper-locked independently of local approver_pub",
    "on_nonzero": "upstream anchor lock missing"
  }
}
```

# 46: 拆分本仓审批公钥与上游发行根锚点（`upstream_release_pub` / `upstream_repo`）

**What to build:** 在 `ANCHORS.json`、`zreflect/trust_core.py` 与 `zreflect/trust.py` 中拆清两套公钥与发行源语义，防止外部消费仓用 `--keygen` 换钥后无法 `--upgrade`，并让社区 Fork / 多发行版可独立签发 `SUITE.sig`：
1. `ANCHORS.json` 保留 `approver_pub` / `pq_pub` 专管本仓回执（`seal.core` / `gate.off` / `principles.*` / `question.*`），新增 `upstream_repo`（默认 `TRUSTED_UPSTREAM_REPO`）、`upstream_release_pub`（默认 `PINNED_APPROVER_PUB`）与可选 `upstream_pq_pub` 专管上游 `SUITE.sig` 验签。
2. `trust.py` 的 `_check_upgrade_lock`、`_try_suite_sig_lock`、`verify_problems` 与 `_verified_suite_principles_md` 改为读取 `upstream_release_pub` / `upstream_pq_pub` / `upstream_repo`（缺失时安全回落默认上游根，不再误用消费仓本地 `approver_pub`）；`--release` 优先目标为 `SEAL.json["upstream_repo"]` 或 `ANCHORS.json["repo"]`。
3. `trust_core.eval_anchors_integrity` 锁死 `upstream_repo`、`upstream_release_pub` 与 `upstream_pq_pub`，拒绝工作树私自篡改；`--init` / `--migrate` / `--upgrade` 兼容补全字段。

**Blocked by:** None
