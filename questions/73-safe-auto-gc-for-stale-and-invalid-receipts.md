```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q73.py"
        ]
      }
    ],
    "on_zero": "gc_receipts prunes retired suite.release, wrong-repo, and revoked receipts automatically",
    "on_nonzero": "dead or revoked receipts remain stuck in local bundle"
  }
}
```

# 73: 升级本地默认回执缓存自动 GC（清理废弃动作、确定性验签失败、吊销与重复项，保护 PR 基线）

**What to build:** 升级 `zreflect/trust.py` 的 `gc_receipts` / `_filter_gc_receipts`（以及 `.git/einfacht-receipt.json` 缓存生命周期管理），同时严守零 fallback 与 PR 校验不破坏红线：（1）作用域仅限默认本地缓存 `_default_receipt_path(base)` 且仅在 `--sync` 时执行，绝不在只读门禁、`--submit` 报错前或显式 `EINFACHT_APPROVAL_RECEIPT` 文件上静音修改；（2）安全清理：跨库（`repo != rname`）、已过期（`exp <= now`）、已退役/未知 action（如当前滞留在 `.git/einfacht-receipt.json` 中 2099 年才过期的 15 条 `suite.release`）、命中共用 `revoked_ids`（取自 `HEAD` 与工作区 `ANCHORS.json`）的回执、同时用 `HEAD` 与工作区两套公钥均明确判定 `"signature_invalid"` 的坏签名回执（严禁在 `"crypto_unavailable"` 时误删，也不删密钥轮换过渡回执），以及同一 `(repo, action, target, prev_sha256, target_sha256)` 的旧重复项（仅保留最新有效一条）；（3）PR 基线保护：仅当 `HEAD` 相对上游基线（如 `@{upstream}` / `origin/main`）无未合并锚点差时才清理已入 `HEAD` 的回执，防止在本地 PR 分支 commit 后过早删掉 `verify_pr_base` 所需回执；服务端 `approver/store.py` 维持不跨分支自动作废已批准行与永不清理 `denied` / `revocations`。

**Blocked by:** Q72
