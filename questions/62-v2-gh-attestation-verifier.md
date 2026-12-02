# 62: 实现基于 `gh attestation verify` 的 v2 上游证明验证口与测试桩接口

**What to build:** 在 `zreflect/trust_core.py` 新增纯核心端口 `verify_suite_attestation(seal_data, contract, *, bundle_data=None, verify_attest_fn=None)`（校验 SLSA Provenance 主体哈希严格匹配 `SEAL.json` 及静态契约 `(repo, workflow, ref)`），并在 `zreflect/trust.py` 实现 `verify_gh_attestation(seal_path, *, repo, workflow, source_ref, bundle_path=None)`，调用 `gh attestation verify` 强制 `--repo`、`--signer-workflow`、`--source-ref`、`--deny-self-hosted-runners` 与 `--format json`（支持传 `--bundle` 离线复验或省略以联网向 GitHub API 实时校验）。

**Blocked by:** Q60

**Status:** ready-for-agent

**Settling:** python3 -c "import inspect,sys; sys.path.insert(0,'zreflect'); import trust,trust_core; fn=getattr(trust,'verify_gh_attestation',None); core=getattr(trust_core,'verify_suite_attestation',None); sys.exit(0 if callable(core) and callable(fn) and {'repo','workflow','source_ref','bundle_path'}.issubset(inspect.signature(fn).parameters) else 1)" -- rc=0 => verify_suite_attestation and verify_gh_attestation adapter exist with full contract parameters; rc!=0 => v2 gh attestation verifier missing
