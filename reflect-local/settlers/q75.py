import os
import pathlib
import sys
from unittest.mock import patch

sys.path.insert(0, "zreflect")
import trust

has_fn = callable(getattr(trust, "default_system_pub_dir", None))
with patch.object(os, "name", "nt"), patch.dict(os.environ, {"ProgramData": "C:/ProgramData"}):
    ok_win = has_fn and "ProgramData" in str(trust.default_system_pub_dir())
env_root = os.environ.get("EINFACHT_APPROVER_ROOT", "").strip()
cands = [pathlib.Path(p) / "approver/cli.py" for p in (env_root, "../Einfacht-approve-individual") if p]
app_cli = next((x for x in cands if x.is_file()), None)
if app_cli is None:
    print("SKIP: companion approver repo not found (set EINFACHT_APPROVER_ROOT); approver check not covered")
    sys.exit(0 if has_fn and ok_win else 1)
ok_app = (
    "ProgramData" in app_cli.read_text(encoding="utf-8")
    and "S-1-5-32-544" in (app_cli.parent / "crypto.py").read_text(encoding="utf-8")
)
sys.exit(0 if has_fn and ok_win and ok_app else 1)
