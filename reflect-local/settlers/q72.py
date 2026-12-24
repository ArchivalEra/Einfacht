import datetime
import sys

sys.path.insert(0,'zreflect')
import trust_core

pub='dGVzdC1wdWI='
exp=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=1)).isoformat()
bad={'action':'question.modify','repo':'o/r','target':'questions/1.md','prev_sha256':'p_old','target_sha256':'t1','expires_at':exp,'id':'r1','sig':'bad'}
good={'action':'question.modify','repo':'o/r','target':'questions/1.md','prev_sha256':'p_cur','target_sha256':'t1','expires_at':exp,'id':'r2','sig':'ok'}
fn=lambda _b,s,_p:(s=='ok',None)
probs=trust_core.verify_receipt({'receipts':[bad,good]},repo_name='o/r',action='question.modify',target='questions/1.md',prev_sha256='p_cur',target_sha256='t1',pub_b64=pub,verify_sig_fn=fn)
sys.exit(0 if probs==[] else 1)
