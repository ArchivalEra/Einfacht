```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q68.py"
        ]
      }
    ],
    "on_zero": "trilingual READMEs and SKILL.md document v2 OIDC contract cleanly",
    "on_nonzero": "docs still mention retired v1 release flow or lack v2 OIDC docs"
  }
}
```

# 68: 同步更新 i18n 语言包、三语 README 与 `SKILL.md` 至 v2 OIDC 契约

**What to build:** 更新 `zreflect/lang/{en,zh,de}.json`、`README.md`、`README.zh.md`、`README.de.md` 与 `skills/einfacht/SKILL.md`：清除 v1 `upstream_release_pub`、`--release` 与旧版 `SUITE.sig` 说明，补充 GitHub Actions OIDC 发版契约（`upstream_workflow`、`upstream_ref` 默认 `refs/heads/main`、`gh attestation verify`、`SUITE.sig.jsonl` 以及跨源/跨分支 `suite.switch` 操作流程）。

**Blocked by:** Q65, Q67
