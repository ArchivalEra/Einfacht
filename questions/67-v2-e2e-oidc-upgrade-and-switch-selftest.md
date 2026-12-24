```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "zreflect/trust_core.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/trust.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q67.py"
        ]
      }
    ],
    "on_zero": "v2 OIDC attestation selftests pass cleanly",
    "on_nonzero": "v2 OIDC selftest missing or failing"
  }
}
```

# 67: 重构 v2 OIDC 升级与跨分支/三发行版切换端到端自检并适配示范仓

**What to build:** 将 `zreflect/trust_core.py`、`zreflect/trust.py` 中的全部自检（含三发行版 `ArchivalEra/Einfacht(refs/heads/main)` ↔ `distro/a` ↔ `distro/b` 切换与降级、未托管自建 runner 拒签、`workflow/ref/digest` 篡改拦截）切换为 v2 `verify_suite_attestation` 离线测试桩，并同步更新 `examples/trust/` 与 `harness.py` 确保全程不连外网也可通过四语言全量自证。

**Blocked by:** Q65
