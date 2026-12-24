import pathlib
import sys

sys.path.insert(0, "zreflect")
import impact

need_gates = ("zreflect/check_arch.py", "zreflect/check_contracts.py", "zreflect/check_deadcode.py")
need_examples = ("examples/check_arch/example.json", "examples/check_contracts/example.json", "examples/check_deadcode/example.json")
files_ok = all(pathlib.Path(p).is_file() for p in (*need_gates, *need_examples, "contracts/forbid-run-steps-timeout.yml"))
ruff_txt = pathlib.Path("ruff.toml").read_text(encoding="utf-8")
ruff_ok = "TID251" in ruff_txt and "TID253" in ruff_txt
rule_txt = pathlib.Path("contracts/forbid-run-steps-timeout.yml").read_text(encoding="utf-8")
rule_ok = "run_steps" in rule_txt and "timeout" in rule_txt
fake_gates = [
    {"file": "zreflect/check_arch.py", "knobs": ("REFLECT_ARCH_CONFIG",), "scopes": ("*.py", ".importlinter")},
    {"file": "zreflect/check_contracts.py", "knobs": ("REFLECT_CONTRACTS", "REFLECT_CONTRACTS_ENGINE"), "scopes": ("*.py",)},
    {"file": "zreflect/check_deadcode.py", "knobs": ("REFLECT_DEADCODE", "REFLECT_DEADCODE_BASE"), "scopes": ("*.py",)},
]
readme_skip = not impact.affected_plan(["README.md"], fake_gates)["selected"]
contract_hit = [g["file"] for g in impact.affected_plan(["contracts/forbid-run-steps-timeout.yml"], fake_gates)["selected"]] == ["zreflect/check_contracts.py"]
sys.exit(0 if files_ok and ruff_ok and rule_ok and readme_skip and contract_hit else 1)
