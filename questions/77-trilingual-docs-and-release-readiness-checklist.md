```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q77.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_readme_sync.py"
        ]
      }
    ],
    "on_zero": "trilingual READMEs document verified Windows NTFS/ProgramData Approver deployment in sync",
    "on_nonzero": "trilingual Windows deployment docs not yet added"
  }
}
```

# 77: 补全 Windows 管理员部署三语文档与首版正式发布终检

**What to build:** 在 Q75 实现落地且 Q76 真在 GitHub Actions `windows-latest` 跑绿之后，在 `Einfacht-approve-individual/README.md` 与本仓三语 README（`README.md`、`README.zh.md`、`README.de.md`）补充 Windows 下 `SYSTEM` / 管理员服务 + `icacls` NTFS ACL 隔离说明与双平台支持矩阵，并在三语 README 同步后完成最终全量发布门禁核验（`registry --run commit --all`、`start-of-work --all`、`examples --all`、`harness.py`、`facts --check`），随后准备主干推送与首版 Release Tag（先推 `main` 产主干 OIDC 证明，再打 `v*` tag）。

**Blocked by:** Q75, Q76
