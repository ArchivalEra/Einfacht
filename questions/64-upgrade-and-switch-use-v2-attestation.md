```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q64.py"
        ]
      }
    ],
    "on_zero": "upgrade, suite switch, and verification flows in trust.py use v2 SUITE.sig.jsonl attestation",
    "on_nonzero": "trust.py not yet switched to v2 attestation"
  }
}
```

# 64: 将 `--upgrade`、`verify_suite_switch` 与本地验签切换至 v2 `SUITE.sig.jsonl`

**What to build:** 更新 `zreflect/trust.py` 的 `--upgrade`、`--check-upgrade`、`build_requests`、`verify_suite_switch`、`_try_suite_sig_lock` 与 `_verified_suite_principles_md`：升级或切版时通过 `verify_gh_attestation` 联网（或经测试/传入 bundle）验证目标 `zreflect/SEAL.json` 后将已验证的证明落盘为 `zreflect/SUITE.sig.jsonl`；同步迁移 `ANCHORS.json` 中的 `(upstream_repo, upstream_workflow, upstream_ref)` 并继续由本地 `approver_pub` 签批 `suite.switch`。

**Blocked by:** Q61, Q62
