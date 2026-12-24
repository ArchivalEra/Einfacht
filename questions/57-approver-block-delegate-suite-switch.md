```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q57.py"
        ]
      }
    ],
    "on_zero": "approver control plane (when present) and trust_core enforce single-approval-only for suite.switch",
    "on_nonzero": "approver or trust_core does not enforce suite.switch"
  }
}
```

# 57: 审批端禁止对 `suite.switch` 下发 `delegate_30m` 并清晰展示切版 Hint

**What to build:** 在配套审批服务 `/mnt/hdd/t3code-projects/Einfacht-approve-individual`（`approver/store.py` 与 `approver/server.py`）中将 `"suite.switch"` 纳入禁止 `delegate_30m` 的动作列表（同时在 `_check_decide_auth` 与 `_active_delegation` 拦截，并在 Web Dashboard 隐藏该动作的 Delegate 30m 按钮），确保每次版本降级或跨发行版切换都必须显式单次批准；在 `tests/test_fleet_stress.py` 补全对应测试。

**Blocked by:** Q52
