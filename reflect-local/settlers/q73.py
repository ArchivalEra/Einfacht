import datetime
import json
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0,'zreflect')
import trust

fut=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=30)).isoformat()
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['git','init','-q',d],check=True)
    bp=pathlib.Path(d)/'.git'/'einfacht-receipt.json'
    anc={'repo':'o/r','approver_pub':'pub','revoked_ids':['rev1'],'questions':{'questions/1.md':{'sha256':'t1'}}}
    (pathlib.Path(d)/'ANCHORS.json').write_text(json.dumps(anc),encoding='utf-8')
    bp.write_text(json.dumps({'receipts':[{'action':'suite.release','repo':'o/r','target':'zreflect/SEAL.json','prev_sha256':'a','target_sha256':'b','expires_at':4102444800,'id':'old'},{'action':'question.modify','repo':'other/repo','target':'questions/1.md','prev_sha256':'a','target_sha256':'b','expires_at':fut,'id':'wrongrepo'},{'action':'question.modify','repo':'o/r','target':'questions/1.md','prev_sha256':'a','target_sha256':'b','expires_at':fut,'id':'rev1','sig':'s'}]}),encoding='utf-8')
    trust.gc_receipts(d)
    left=json.loads(bp.read_text(encoding='utf-8'))['receipts']
sys.exit(0 if left==[] else 1)
