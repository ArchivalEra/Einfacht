# 66: 配套审批服务端清理已退役的 v1 `suite.release` 动作

**What to build:** 在 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与相关测试）中清理已转交 GitHub OIDC 的 v1 `suite.release` 相关动作文案与残留引用，保持本地本仓高危不可委派动作（`key.rotate` 与 `suite.switch`）的 `NON_DELEGABLE_ACTIONS` 拦截及 Web/CLI 展示完好，并全绿通过 `ruff`、`mypy` 与 `unittest`。

**Blocked by:** Q65

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,sys; s=pathlib.Path('/mnt/hdd/t3code-projects/Einfacht-approve-individual/approver/store.py').read_text(encoding='utf-8'); sys.exit(0 if 'suite.switch' in s and 'key.rotate' in s and 'suite.release' not in s else 1)" -- rc=0 => approver store drops retired suite.release while retaining key.rotate and suite.switch guards; rc!=0 => v1 suite.release still active in approver store
