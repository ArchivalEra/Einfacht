import os
import pathlib
import sys

sys.path.insert(0,'zreflect')
import trust_core

cands=[pathlib.Path(p)/'approver/store.py' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]
p=next((x for x in cands if x.is_file()),None)
s=p.read_text(encoding='utf-8') if p else ''
ok_app=('NON_DELEGABLE_ACTIONS' in s and 'suite.switch' in s) if p else True
sys.exit(0 if trust_core.SUITE_SWITCH_ACTION=='suite.switch' and ok_app else 1)
