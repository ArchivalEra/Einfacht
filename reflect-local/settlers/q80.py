import pathlib
import sys

sys.path.insert(0, "zreflect")
import doc  # noqa: E402

hk = pathlib.Path("reflect-local/hook.py").read_text(encoding="utf-8")
d_src = pathlib.Path("zreflect/doc.py").read_text(encoding="utf-8")
f_src = pathlib.Path("zreflect/facts.py").read_text(encoding="utf-8")
h_src = pathlib.Path("zreflect/harness.py").read_text(encoding="utf-8")
t_src = pathlib.Path("zreflect/trust.py").read_text(encoding="utf-8")
tc_src = pathlib.Path("zreflect/trust_core.py").read_text(encoding="utf-8")
ok = (
    "GATE =" not in hk
    and not doc.boundary_problems("gate_and_module_disjoint")
    and "def enforced_by(" not in d_src
    and "fixture_env" not in f_src
    and "FIXTURE_RENAMES" not in h_src
    and "ed25519_verify" not in t_src
    and "def sha256_file(" not in t_src
    and "def select_receipt(" not in tc_src
)
sys.exit(0 if ok else 1)
