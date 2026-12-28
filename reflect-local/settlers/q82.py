import json
import pathlib
import sys

sys.path.insert(0,'zreflect')
import doc
import steps

has_rs = callable(getattr(steps, "run_step", None))
fence=chr(96)*3
nl=chr(10)
qfs=sorted(pathlib.Path('questions').glob('*.md'))
dec=json.JSONDecoder()
ok_q=bool(qfs)
ok_q=ok_q and all(t.startswith(fence+'json'+nl) and (lambda pair: isinstance(pair[0],dict) and 'status' in pair[0] and 'settling' in pair[0] and t[pair[1]:].startswith(nl+fence))(dec.raw_decode(t,8)) for t in (p.read_text(encoding='utf-8') for p in qfs))
rfields=set(getattr(doc.Rule,'_fields',()))
ok_r=bool(rfields & {'steps','argv'})
sys.exit(0 if has_rs and ok_q and ok_r else 1)
