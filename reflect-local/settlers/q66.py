import pathlib
import sys

sys.path.insert(0, "zreflect")
import trust_core

ok_core = (
    trust_core.SUITE_SWITCH_ACTION == "suite.switch"
    and "suite.release" not in pathlib.Path("zreflect/trust_core.py").read_text(encoding="utf-8")
    and "suite.release" not in pathlib.Path("zreflect/trust.py").read_text(encoding="utf-8")
)
sys.exit(0 if ok_core else 1)
