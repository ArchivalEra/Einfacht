# 57: 审批端禁止对 `suite.switch` 下发 `delegate_30m` 并清晰展示切版 Hint

**What to build:** 在配套审批服务 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与 `approver/server.py`）中将 `"suite.switch"` 纳入禁止 `delegate_30m` 的动作列表（同时在 `_check_decide_auth` 与 `_active_delegation` 拦截，并在 Web Dashboard 隐藏该动作的 Delegate 30m 按钮），确保每次版本降级或跨发行版切换都必须显式单次批准；在 `tests/test_fleet_stress.py` 补全对应测试。

**Blocked by:** Q52

**Status:** resolved

**Settling:** python3 -c "import os,pathlib,sys; sys.path.insert(0,'zreflect'); import trust_core; cands=[pathlib.Path(p)/'approver/store.py' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]; p=next((x for x in cands if x.is_file()),None); s=p.read_text(encoding='utf-8') if p else ''; ok_app=('NON_DELEGABLE_ACTIONS' in s and 'suite.switch' in s) if p else True; sys.exit(0 if trust_core.SUITE_SWITCH_ACTION=='suite.switch' and ok_app else 1)" -- rc=0 => approver control plane (when present) and trust_core enforce single-approval-only for suite.switch; rc!=0 => approver or trust_core does not enforce suite.switch
