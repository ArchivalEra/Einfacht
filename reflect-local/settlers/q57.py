import os
import pathlib
import sys

sys.path.insert(0, "zreflect")
import trust_core

env_root = os.environ.get("EINFACHT_APPROVER_ROOT", "").strip()
cands = [pathlib.Path(p) / "approver/store.py" for p in (env_root, "../Einfacht-approve-individual") if p]
p = next((x for x in cands if x.is_file()), None)
ok_core = trust_core.SUITE_SWITCH_ACTION == "suite.switch"
if p is None:
    print("SKIP: companion approver repo not found (set EINFACHT_APPROVER_ROOT); approver check not covered")
    sys.exit(0 if ok_core else 1)
s = p.read_text(encoding="utf-8")
ok_app = "NON_DELEGABLE_ACTIONS" in s and "suite.switch" in s
sys.exit(0 if ok_core and ok_app else 1)
