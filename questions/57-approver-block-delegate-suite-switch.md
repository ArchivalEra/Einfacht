# 57: 审批端禁止对 `suite.switch` 下发 `delegate_30m` 并清晰展示切版 Hint

**What to build:** 在配套审批服务 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与 `approver/server.py`）中将 `"suite.switch"` 纳入禁止 `delegate_30m` 的动作列表（同时在 `_check_decide_auth` 与 `_active_delegation` 拦截，并在 Web Dashboard 隐藏该动作的 Delegate 30m 按钮），确保每次版本降级或跨发行版切换都必须显式单次批准；在 `tests/test_fleet_stress.py` 补全对应测试。

**Blocked by:** Q52

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,sys; s=pathlib.Path('/mnt/hdd/t3code-projects/Einfacht-approve-individual/approver/store.py').read_text(); sys.exit(0 if 'suite.switch' in s else 1)" -- rc=0 => approver control plane enforces single-approval-only for suite.switch; rc!=0 => approver does not yet restrict delegate_30m on suite.switch
