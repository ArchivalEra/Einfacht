```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q63.py"
        ]
      }
    ],
    "on_zero": "attest-suite.yml exists with OIDC provenance permissions and no pull_request trigger",
    "on_nonzero": "OIDC attestation workflow missing or unsafe"
  }
}
```

# 63: 新增 `.github/workflows/attest-suite.yml` GitHub OIDC 自动发版证明工作流

**What to build:** 新增 `.github/workflows/attest-suite.yml`，仅在 `push` 到 `main`（满足 Beta 每日高频迭代，无需不可变 Release）或 `v*` 标签时触发，**严禁配置 `pull_request` 触发器**；以最小权限（`id-token: write`、`attestations: write`、`contents: read`）先校验 `zreflect/registry.py --verify-seal`，再使用 `actions/attest-build-provenance` 为 `zreflect/SEAL.json` 生成 OIDC 证明且不回写循环提交到 `main`。

**Blocked by:** Q60
