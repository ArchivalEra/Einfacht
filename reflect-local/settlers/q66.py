import os
import pathlib
import sys

sys.path.insert(0,'zreflect')
import trust_core

cands=[pathlib.Path(p)/'approver/store.py' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]
p=next((x for x in cands if x.is_file()),None)
s=p.read_text(encoding='utf-8') if p else ''
ok_app=('suite.switch' in s and 'key.rotate' in s and 'suite.release' not in s) if p else True
ok_core='suite.release' not in pathlib.Path('zreflect/trust_core.py').read_text(encoding='utf-8') and 'suite.release' not in pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8')
sys.exit(0 if trust_core.SUITE_SWITCH_ACTION=='suite.switch' and ok_app and ok_core else 1)
