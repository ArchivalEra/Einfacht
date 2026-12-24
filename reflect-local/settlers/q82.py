import json
import pathlib
import sys

sys.path.insert(0,'zreflect')
import doc
import gate

has_rs=callable(getattr(gate,'run_steps',None))
fence=chr(96)*3
nl=chr(10)
qfs=sorted(pathlib.Path('questions').glob('*.md'))
dec=json.JSONDecoder()
ok_q=bool(qfs)
ok_q=ok_q and all(t.startswith(fence+'json'+nl) and (lambda v,e: isinstance(v,dict) and 'status' in v and 'settling' in v and t[e:].startswith(nl+fence))(*dec.raw_decode(t,8)) for t in (p.read_text(encoding='utf-8') for p in qfs))
rfields=set(getattr(doc.Rule,'_fields',()))
ok_r=bool(rfields & {'steps','argv'})
sys.exit(0 if has_rs and ok_q and ok_r else 1)
