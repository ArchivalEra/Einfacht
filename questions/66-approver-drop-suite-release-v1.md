# 66: 配套审批服务端清理已退役的 v1 `suite.release` 动作

**What to build:** 在 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与相关测试）中清理已转交 GitHub OIDC 的 v1 `suite.release` 相关动作文案与残留引用，保持本地本仓高危不可委派动作（`key.rotate` 与 `suite.switch`）的 `NON_DELEGABLE_ACTIONS` 拦截及 Web/CLI 展示完好，并全绿通过 `ruff`、`mypy` 与 `unittest`。

**Blocked by:** Q65

**Status:** resolved

**Settling:** python3 -c "import os,pathlib,sys; sys.path.insert(0,'zreflect'); import trust_core; cands=[pathlib.Path(p)/'approver/store.py' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]; p=next((x for x in cands if x.is_file()),None); s=p.read_text(encoding='utf-8') if p else ''; ok_app=('suite.switch' in s and 'key.rotate' in s and 'suite.release' not in s) if p else True; ok_core='suite.release' not in pathlib.Path('zreflect/trust_core.py').read_text(encoding='utf-8') and 'suite.release' not in pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8'); sys.exit(0 if trust_core.SUITE_SWITCH_ACTION=='suite.switch' and ok_app and ok_core else 1)" -- rc=0 => approver store (when present) and core drop retired suite.release while retaining key.rotate and suite.switch guards; rc!=0 => v1 suite.release still active
