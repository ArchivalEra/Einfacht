import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, "zreflect")
import steps  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    subprocess.run(["git", "init", "-q", d], check=True, timeout=30)
    subprocess.run(["git", "-C", d, "config", "user.email", "ext@example.com"], check=True, timeout=30)
    subprocess.run(["git", "-C", d, "config", "user.name", "Ext"], check=True, timeout=30)
    (pathlib.Path(d) / "a.txt").write_text("x", encoding="utf-8")
    subprocess.run(["git", "-C", d, "add", "a.txt"], check=True, timeout=30)
    subprocess.run(["git", "-C", d, "commit", "-q", "-m", "pr"], check=True, timeout=30)
    mod = pathlib.Path("reflect-local/authors.py").read_text(encoding="utf-8").replace(
        '"noreply@github.com",', '"noreply@github.com", "ext@example.com",'
    )
    tmp_a = pathlib.Path(d) / "authors.py"
    tmp_a.write_text(mod, encoding="utf-8")
    rc_bad, _ = steps.run_step({"argv": ["{python}", "reflect-local/authors.py", d]}, timeout=30)
    rc_ok, _ = steps.run_step({"argv": ["{python}", str(tmp_a), d]}, timeout=30)
docs_ok = all(
    "reflect-local/authors.py" in pathlib.Path(f).read_text(encoding="utf-8")
    for f in ("README.md", "README.zh.md", "README.de.md")
)
sys.exit(0 if rc_bad == 1 and rc_ok == 0 and docs_ok else 1)
