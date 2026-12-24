```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q76.py"
        ]
      }
    ],
    "on_zero": "Einfacht-approve-individual ships Ubuntu+Windows CI running full tests and EINFACHT_ROOT integration",
    "on_nonzero": "Windows Approver CI workflow missing or incomplete"
  }
}
```

# 76: 在 GitHub Actions `windows-latest` 实跑 Einfacht-Approver 与双仓联调 CI

**What to build:** 为 `Einfacht-approve-individual` 新增 `.github/workflows/ci.yml`，在 `[ubuntu-latest, windows-latest] × Python ["3.11", "3.12", "3.13"]` 矩阵上实际验证 Windows 端行为（解决“只能靠真 Windows CI 实证”的缺口）：运行 `ruff check .`、`mypy approver`、`python -m unittest discover -s tests`，同时检出 `ArchivalEra/Einfacht` 并设置 `EINFACHT_ROOT` 强制实跑 `test_einfacht_integration.py`（不再因缺少兄弟仓而 skip），并在 `windows-latest` 上新增实机 `icacls` NTFS ACL 隔离与进程权限验证用例。本悬案**必须等 `windows-latest` CI 实跑全绿并核对 run 链接后**方可置为 `resolved`。

**Blocked by:** Q75
