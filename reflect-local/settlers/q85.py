"""Q85 settler (updated per Q88/Q89): wrapper gates retired, ruff TID251/TID253 actively configured."""
import pathlib
import sys
import tomllib

retired = (
    "zreflect/check_arch.py",
    "zreflect/check_contracts.py",
    "zreflect/check_deadcode.py",
    "examples/check_arch/example.json",
    "examples/check_contracts/example.json",
    "examples/check_deadcode/example.json",
    "contracts/forbid-run-steps-timeout.yml",
)
retired_gone = all(not pathlib.Path(p).exists() for p in retired)
cfg = tomllib.loads(pathlib.Path("reflect-local/ruff.toml").read_text(encoding="utf-8"))
select = cfg.get("lint", {}).get("select", [])
tidy = cfg.get("lint", {}).get("flake8-tidy-imports", {})
ruff_ok = (
    "TID251" in select
    and "TID253" in select
    and bool(tidy.get("banned-api"))
    and bool(tidy.get("banned-module-level-imports"))
)
sys.exit(0 if retired_gone and ruff_ok else 1)
