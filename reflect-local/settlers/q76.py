import os
import pathlib
import sys

cands=[pathlib.Path(p)/'.github/workflows/ci.yml' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]
wf=next((x for x in cands if x.is_file()),None)
has_app_root=any((pathlib.Path(p)/'approver/cli.py').is_file() for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p)
txt=wf.read_text(encoding='utf-8') if wf else ''
ok=(True if not has_app_root else bool(wf and 'windows-latest' in txt and 'ubuntu-latest' in txt and 'EINFACHT_ROOT' in txt and 'unittest' in txt))
sys.exit(0 if ok else 1)
