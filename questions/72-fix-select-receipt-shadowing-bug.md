# 72: 修复 select_receipt 仅按首条三元组命中导致的回执遮蔽漏洞

**What to build:** 修复 `zreflect/trust_core.py` 中 `select_receipt(receipt, *, action, target, target_sha256)` 与 `verify_receipt` 的候选挑选逻辑：当前 `select_receipt` 只按 `(action, target, target_sha256)` 返回列表中第一条命中项，忽略 `repo`、`prev_sha256`、`expires_at`、`revoked_ids` 与签名有效性，且 `len(items) == 1` 时无条件返回 `items[0]`；当 `.git/einfacht-receipt.json` 中靠前位置存在同目标但旧 `prev_sha256` / 错 `repo` / 已过期 / 已吊销 / 签名无效的回执时，会直接遮蔽排在后面的合法回执。改造后应按 `(repo, action, target, prev_sha256, target_sha256)` 过滤，在多条候选中优先选出未吊销、未过期且通过验签的回执，同时保持严格 fail-closed（绝不因跳过无效项而放宽验签，所有候选都不满足时仍返回对应错误或 `approval.receipt_required`）。

**Blocked by:** None

**Status:** ready-for-agent

**Settling:** python3 -c "import datetime,sys; sys.path.insert(0,'zreflect'); import trust_core; pub='dGVzdC1wdWI='; exp=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=1)).isoformat(); bad={'action':'question.modify','repo':'o/r','target':'questions/1.md','prev_sha256':'p_old','target_sha256':'t1','expires_at':exp,'id':'r1','sig':'bad'}; good={'action':'question.modify','repo':'o/r','target':'questions/1.md','prev_sha256':'p_cur','target_sha256':'t1','expires_at':exp,'id':'r2','sig':'ok'}; fn=lambda _b,s,_p:(s=='ok',None); probs=trust_core.verify_receipt({'receipts':[bad,good]},repo_name='o/r',action='question.modify',target='questions/1.md',prev_sha256='p_cur',target_sha256='t1',pub_b64=pub,verify_sig_fn=fn); sys.exit(0 if probs==[] else 1)" -- rc=0 => select_receipt skips mismatched prev_sha256 or invalid candidates so valid receipt later in bundle succeeds; rc!=0 => earlier stale or bad receipt shadows valid receipt
