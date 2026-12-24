```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q75.py"
        ]
      }
    ],
    "on_zero": "trust.py and approver support Windows ProgramData paths and SID-based NTFS ACL isolation cleanly",
    "on_nonzero": "POSIX-only /etc or /var/lib defaults remain unadapted for Windows"
  }
}
```

# 75: Windows 端 Approver 系统路径适配与管理员 / NTFS ACL 权限隔离

**What to build:** 补齐 Windows 下控制面隔离机制，与 Linux `root + /var/lib + /etc` 模型同构：（1）`zreflect/trust.py` 增加跨平台系统公钥目录辅助（`os.name == "nt"` 时默认解析 `%ProgramData%\einfacht-approver` 下的 `signing_pub.pem` / `pq_signing_pub.pem`，POSIX 保持 `/etc/einfacht-approver/...`，保留环境变量显式覆写，并在 `trust._cases()` 新增 `windows_system_pub_paths` 自测）；（2）伴生仓 `Einfacht-approve-individual`（`approver/cli.py`、`approver/crypto.py`、`approver/store.py`）在 `os.name == "nt"` 时把默认配置与状态目录切到 `%ProgramData%\einfacht-approver\{config,state}`，并提供基于语言中立 SID（`*S-1-5-18` `SYSTEM` 与 `*S-1-5-32-544` `BUILTIN\Administrators`）的 `icacls` NTFS ACL 隔离命令/辅助及权限校验（不依赖无效的 NTFS `chmod(0o600)`），明确标注需以管理员/`SYSTEM` 运行 Approver、标准用户运行 Agent。

**Blocked by:** None
