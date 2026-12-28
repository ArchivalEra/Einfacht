import pathlib
import sys

sys.path.insert(0,'zreflect')
import gate
import steps

cfr = pathlib.Path("zreflect/check_facts_replay.py").read_text(encoding="utf-8")
no_pipe = "_PIPE_QUOTED_RE" not in cfr and "_PIPE_GUARD_RE" not in cfr
no_cal = "calibrate" not in cfr
keep_str = callable(getattr(steps, "run_step", None)) and not hasattr(gate, "run_cmd")
sys.exit(0 if no_pipe and no_cal and keep_str else 1)
