import ast
import os
import sys

hk=open('reflect-local/hook.py',encoding='utf-8').read()
both=[f for f in os.listdir('zreflect') if f.endswith('.py') and {'GATE','MODULE'}<={t.id for s in ast.parse(open(os.path.join('zreflect',f),encoding='utf-8').read()).body if isinstance(s,ast.Assign) for t in s.targets if isinstance(t,ast.Name)}]
d_src=open('zreflect/doc.py',encoding='utf-8').read()
f_src=open('zreflect/facts.py',encoding='utf-8').read()
r_src=open('zreflect/registry.py',encoding='utf-8').read()
t_src=open('zreflect/trust.py',encoding='utf-8').read()
tc_src=open('zreflect/trust_core.py',encoding='utf-8').read()
ok=('GATE =' not in hk and not both and 'def enforced_by(' not in d_src and 'fixture_env' not in f_src and 'FIXTURE_RENAMES' not in r_src and 'ed25519_verify' not in t_src and 'def sha256_file(' not in t_src and 'def select_receipt(' not in tc_src)
sys.exit(0 if ok else 1)
