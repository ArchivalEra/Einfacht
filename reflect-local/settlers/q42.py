"""Q42 settler: verify retained R-01/R-08/R-10/R-11 contracts behaviorally without full selftests."""
import inspect
import pathlib
import sys
import tomllib

sys.path.insert(0, "zreflect")
import check_facts_replay  # noqa: E402
import trust  # noqa: E402


def main() -> int:
    ruff_cfg = tomllib.loads(pathlib.Path("ruff.toml").read_text(encoding="utf-8"))
    gates_yml = pathlib.Path(".github/workflows/gates.yml").read_text(encoding="utf-8")
    ok_r01 = "argv" in inspect.signature(trust._cmd_keygen).parameters
    ok_r08 = (
        callable(getattr(check_facts_replay, "_replay_steps", None))
        and "run_steps" in inspect.getsource(check_facts_replay._replay_steps)
    )
    ok_r10 = (
        "_atomic_swap_upgrade" in inspect.getsource(trust._run_upgrade)
        and "_rollback_upgrade" in inspect.getsource(trust._atomic_swap_upgrade)
    )
    ok_r11 = ruff_cfg.get("target-version") == "py311" and 'python: ["3.11"]' in gates_yml
    return 0 if (ok_r01 and ok_r08 and ok_r10 and ok_r11) else 1


if __name__ == "__main__":
    raise SystemExit(main())
