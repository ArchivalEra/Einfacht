# 51: 正式发版前重签 `zreflect/SEAL.json` 与配套 `zreflect/SUITE.sig`

**What to build:** 消除当前 `zreflect/SUITE.sig`（仍签名 `suite_seq=24` / `1f4553cf...`）与最新 `zreflect/SEAL.json`（`suite_seq=24` / `06fe8a33...`）的摘要脱节问题，确保消费仓 `trust.py --upgrade` 与 `_check_upgrade_lock` 验签一致通过：在 Q46 与 Q48 完成后，按递增 `suite_seq` 重封 `zreflect/SEAL.json` 并执行 `python3 zreflect/trust.py --release` 签发最新 `zreflect/SUITE.sig`。

**Blocked by:** Q46, Q48

**Status:** resolved

**Settling:** python3 -c "import pathlib,sys; sys.path.insert(0,'zreflect'); import trust_core; att=pathlib.Path('.github/workflows/attest-suite.yml').is_file(); legacy=pathlib.Path('zreflect/SUITE.sig').exists(); ok=att and not legacy and callable(getattr(trust_core,'verify_suite_attestation',None)) and not hasattr(trust_core,'verify_suite_sig'); sys.exit(0 if ok else 1)" -- rc=0 => v1 SUITE.sig reissue superseded by v2 OIDC attest-suite.yml and verify_suite_attestation; rc!=0 => legacy SUITE.sig or v1 verify_suite_sig still present or attest-suite.yml missing
