import ast
import os
import sys

files=['zreflect/doc.py','zreflect/next.py','zreflect/trust.py']
imps=lambda p:{n.split('.')[0] for node in ast.walk(ast.parse(open(p,encoding='utf-8').read())) for n in ([a.name for a in node.names] if isinstance(node,ast.Import) else ([node.module] if isinstance(node,ast.ImportFrom) and node.module else []))}
no_cq=all('check_questions' not in imps(f) for f in files)
tc=open('zreflect/trust_core.py',encoding='utf-8').read()
no_dup='_SETTLING_HDR_RE' not in tc and 'strip_status_settling' not in tc
no_ret=all('check_retractions' not in open(os.path.join('zreflect',f),encoding='utf-8').read() for f in os.listdir('zreflect') if f.endswith('.py'))
cs=open('zreflect/check_stale.py',encoding='utf-8').read()
cfr=open('zreflect/check_facts_replay.py',encoding='utf-8').read()
st=open('zreflect/steps.py',encoding='utf-8').read()
ok=no_cq and no_dup and no_ret and 'HIST_SECS =' not in cs and 'check_replay_depth' in cfr and 'trusted_replay_depth' in st
sys.exit(0 if ok else 1)
