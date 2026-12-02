# 64: 将 `--upgrade`、`verify_suite_switch` 与本地验签切换至 v2 `SUITE.sig.jsonl`

**What to build:** 更新 `zreflect/trust.py` 的 `--upgrade`、`--check-upgrade`、`build_requests`、`verify_suite_switch`、`_try_suite_sig_lock` 与 `_verified_suite_principles_md`：升级或切版时通过 `verify_gh_attestation` 联网（或经测试/传入 bundle）验证目标 `zreflect/SEAL.json` 后将已验证的证明落盘为 `zreflect/SUITE.sig.jsonl`；同步迁移 `ANCHORS.json` 中的 `(upstream_repo, upstream_workflow, upstream_ref)` 并继续由本地 `approver_pub` 签批 `suite.switch`。

**Blocked by:** Q61, Q62

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,sys; t=pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8'); sys.exit(0 if 'SUITE.sig.jsonl' in t and 'verify_suite_attestation' in t and 'verify_gh_attestation' in t else 1)" -- rc=0 => upgrade, suite switch, and verification flows in trust.py use v2 SUITE.sig.jsonl attestation; rc!=0 => trust.py not yet switched to v2 attestation
