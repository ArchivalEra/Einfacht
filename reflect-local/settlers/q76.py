import os
import pathlib
import sys

env_root = os.environ.get("EINFACHT_APPROVER_ROOT", "").strip()
cands = [pathlib.Path(p) for p in (env_root, "../Einfacht-approve-individual") if p]
root = next((x for x in cands if (x / "approver/cli.py").is_file()), None)
if root is None:
    print("FAIL: companion approver repo not found (set EINFACHT_APPROVER_ROOT); cannot verify companion CI")
    sys.exit(1)
wf = root / ".github/workflows/ci.yml"
if not wf.is_file():
    print(f"FAIL: missing {wf}")
    sys.exit(1)
txt = wf.read_text(encoding="utf-8")
req = ("windows-latest", "ubuntu-latest", "EINFACHT_ROOT", "unittest")
missing = [tok for tok in req if tok not in txt]
if missing:
    print(f"FAIL: missing required tokens in {wf}: {', '.join(missing)}")
    sys.exit(1)
sys.exit(0)
