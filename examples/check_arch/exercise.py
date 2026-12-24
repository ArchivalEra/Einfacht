import os
import subprocess
import sys

env = dict(os.environ, REFLECT_LANG="")
p_off = subprocess.run([sys.executable, "zreflect/check_arch.py"], env=env, capture_output=True, text=True)
assert p_off.returncode == 0 and "OFF:" in (p_off.stdout + p_off.stderr) and "arch.off_config" in (p_off.stdout + p_off.stderr)
p_bad = subprocess.run([sys.executable, "zreflect/check_arch.py"], env=dict(env, REFLECT_ARCH_CONFIG="missing.importlinter"), capture_output=True, text=True)
assert p_bad.returncode == 2 and "arch.config_missing" in (p_bad.stdout + p_bad.stderr)
p_st = subprocess.run([sys.executable, "zreflect/check_arch.py", "--selftest"], env=env, capture_output=True, text=True)
assert p_st.returncode == 0
print("check_arch example ok")
