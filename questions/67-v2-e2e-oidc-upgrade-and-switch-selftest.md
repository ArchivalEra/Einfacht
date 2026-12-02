# 67: 重构 v2 OIDC 升级与跨分支/三发行版切换端到端自检并适配示范仓

**What to build:** 将 `zreflect/trust_core.py`、`zreflect/trust.py` 中的全部自检（含三发行版 `ArchivalEra/Einfacht(refs/heads/main)` ↔ `distro/a` ↔ `distro/b` 切换与降级、未托管自建 runner 拒签、`workflow/ref/digest` 篡改拦截）切换为 v2 `verify_suite_attestation` 离线测试桩，并同步更新 `examples/trust/` 与 `harness.py` 确保全程不连外网也可通过四语言全量自证。

**Blocked by:** Q65

**Status:** resolved

**Settling:** python3 zreflect/trust_core.py --selftest && python3 zreflect/trust.py --selftest && python3 -c "import sys; sys.path.insert(0,'zreflect'); import trust; sys.exit(0 if any('oidc' in n or 'attest' in n for n,_ in trust._cases()) else 1)" -- rc=0 => v2 OIDC attestation selftests pass cleanly; rc!=0 => v2 OIDC selftest missing or failing
