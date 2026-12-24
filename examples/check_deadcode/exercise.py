import os
import subprocess
import sys

env = dict(os.environ, REFLECT_LANG="")
p_off = subprocess.run([sys.executable, "zreflect/check_deadcode.py"], env=env, capture_output=True, text=True)
assert p_off.returncode == 0 and "OFF:" in (p_off.stdout + p_off.stderr) and "deadcode.off_unset" in (p_off.stdout + p_off.stderr)
p_st = subprocess.run([sys.executable, "zreflect/check_deadcode.py", "--selftest"], env=env, capture_output=True, text=True)
assert p_st.returncode == 0
print("check_deadcode example ok")
