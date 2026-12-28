import pathlib
import sys

sys.path.insert(0, "zreflect")
import steps  # noqa: E402

cfr = pathlib.Path("zreflect/check_facts_replay.py").read_text(encoding="utf-8")
no_pipe = "_PIPE_QUOTED_RE" not in cfr and "_PIPE_GUARD_RE" not in cfr
no_cal = "calibrate" not in cfr
keep_str = not hasattr(steps, "run_cmd") and callable(getattr(steps, "run_step", None))
sys.exit(0 if no_pipe and no_cal and keep_str else 1)
