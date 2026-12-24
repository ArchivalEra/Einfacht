```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q66.py"
        ]
      }
    ],
    "on_zero": "approver store (when present) and core drop retired suite.release while retaining key.rotate and suite.switch guards",
    "on_nonzero": "v1 suite.release still active"
  }
}
```

# 66: 配套审批服务端清理已退役的 v1 `suite.release` 动作

**What to build:** 在 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与相关测试）中清理已转交 GitHub OIDC 的 v1 `suite.release` 相关动作文案与残留引用，保持本地本仓高危不可委派动作（`key.rotate` 与 `suite.switch`）的 `NON_DELEGABLE_ACTIONS` 拦截及 Web/CLI 展示完好，并全绿通过 `ruff`、`mypy` 与 `unittest`。

**Blocked by:** Q65
