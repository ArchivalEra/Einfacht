import json
import pathlib
import sys

sys.path.insert(0,'zreflect')
import gate

cfr=pathlib.Path('zreflect/check_facts_replay.py').read_text(encoding='utf-8')
no_pipe='_PIPE_QUOTED_RE' not in cfr and '_PIPE_GUARD_RE' not in cfr
facts=json.loads(pathlib.Path('FACTS.json').read_text(encoding='utf-8')).get('facts',{})
ok_f=bool(facts) and all(isinstance(v,dict) and isinstance(v.get('steps'),list) and ('calibrate' not in v or isinstance(v.get('calibrate_steps'),list)) for v in facts.values())
keep_str=all(callable(getattr(gate,n,None)) for n in ('run_cmd','_python_of','_windows_argv'))
sys.exit(0 if no_pipe and ok_f and keep_str else 1)
