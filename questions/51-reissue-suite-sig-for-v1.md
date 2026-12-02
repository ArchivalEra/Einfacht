# 51: 正式发版前重签 `zreflect/SEAL.json` 与配套 `zreflect/SUITE.sig`

**What to build:** 消除当前 `zreflect/SUITE.sig`（仍签名 `suite_seq=24` / `1f4553cf...`）与最新 `zreflect/SEAL.json`（`suite_seq=24` / `06fe8a33...`）的摘要脱节问题，确保消费仓 `trust.py --upgrade` 与 `_check_upgrade_lock` 验签一致通过：在 Q46 与 Q48 完成后，按递增 `suite_seq` 重封 `zreflect/SEAL.json` 并执行 `python3 zreflect/trust.py --release` 签发最新 `zreflect/SUITE.sig`。

**Blocked by:** Q46, Q48

**Status:** ready-for-human

**Settling:** python3 -c "import json,sys; sys.path.insert(0,'zreflect'); import trust,trust_core; seal=json.load(open('zreflect/SEAL.json',encoding='utf-8')); sig=json.load(open('zreflect/SUITE.sig',encoding='utf-8')); anc=json.load(open('ANCHORS.json',encoding='utf-8')); pub=anc.get('upstream_release_pub') or anc.get('approver_pub'); pq=anc.get('upstream_pq_pub') or anc.get('pq_pub'); sys.exit(1 if trust_core.verify_suite_sig(seal, sig, pub_b64=pub, pq_pub=pq, verify_sig_fn=trust.verify_signature) else 0)" -- rc=0 => SUITE.sig cleanly verifies current SEAL.json; rc!=0 => SUITE.sig stale relative to SEAL.json
