"""Q42 settler: verify retained R-01/R-08/R-10/R-11 contracts behaviorally without full selftests."""
import inspect
import pathlib
import sys
import tempfile
import tomllib

sys.path.insert(0, "zreflect")
import steps  # noqa: E402
import trust  # noqa: E402


def _check_run_steps_serial() -> bool:
    rc_empty, _ = steps.run_steps_serial([])
    if rc_empty != 2:
        return False
    with tempfile.TemporaryDirectory() as td:
        seq = [
            {"argv": ["{python}", "-c", "open('seq.txt','w').write('ok')"]},
            {"argv": ["{python}", "-c", "print(open('seq.txt').read())"]},
        ]
        rc_ok, out_ok = steps.run_steps_serial(seq, cwd=td, root=td)
        if rc_ok != 0 or out_ok.strip() != "ok":
            return False
        fail_seq = [
            {"argv": ["{python}", "-c", "import sys; print('first'); sys.exit(7)"]},
            {"argv": ["{python}", "-c", "open('after.txt','w').write('bad')"]},
        ]
        rc_fail, out_fail = steps.run_steps_serial(fail_seq, cwd=td, root=td)
        if rc_fail != 7 or out_fail.strip() != "first" or pathlib.Path(td, "after.txt").exists():
            return False
    return True


def _check_upgrade_rollback() -> bool:
    if "run_upgrade_tx(" not in inspect.getsource(trust._run_upgrade):
        return False
    if trust.default_upgrade_ports(".")["rollback"] is not trust._fs_restore_tx:
        return False
    rolled: list[str] = []
    ports = {
        "read_snapshot": lambda _s, _d: {
            "seal_data": None, "src_files": {}, "src_gates": set(), "dst_gates": set(),
            "unsafe": [], "head_anc": {}, "dst_anc": {}, "dst_knobs": {}, "src_registry": None,
            "off_gates": [], "hook_rel": "reflect-local/hook.py", "cur_hook_sha": None,
            "receipt": None, "bundle_data": None,
        },
        "backup": lambda _d: {"tok": 1},
        "swap_and_refresh": lambda _s, _d, _t: 1,
        "measure_post": lambda _d, _p: {},
        "write_anchors_atomic": lambda _d, _a: None,
        "verify_post": lambda _d, _a: [],
        "rollback": lambda _d, _t: rolled.append("rolled"),
        "cleanup": lambda _t: None,
        "verify_sig": lambda *_a, **_k: False,
        "verify_attest": lambda *_a, **_k: False,
        "repo_id": lambda _d: "org/repo",
    }
    orig = trust.trust_core.plan_upgrade
    trust.trust_core.plan_upgrade = lambda *_a, **_k: {
        "compat": {}, "blocking_errors": [], "seal_data": {}, "base_anchors": {},
        "migrated_anchors": {}, "pre_hook_clean": False, "hook_rel": "reflect-local/hook.py",
    }
    try:
        res = trust.run_upgrade_tx("src", "dst", ports=ports)
    finally:
        trust.trust_core.plan_upgrade = orig
    return (not res["ok"]) and rolled == ["rolled"]


def main() -> int:
    ruff_cfg = tomllib.loads(pathlib.Path("reflect-local/ruff.toml").read_text(encoding="utf-8"))
    gates_yml = pathlib.Path(".github/workflows/gates.yml").read_text(encoding="utf-8")
    ok_r01 = "argv" in inspect.signature(trust._cmd_keygen).parameters
    ok_r08 = _check_run_steps_serial()
    ok_r10 = _check_upgrade_rollback()
    ok_r11 = ruff_cfg.get("target-version") == "py311" and 'python: ["3.11"]' in gates_yml
    return 0 if (ok_r01 and ok_r08 and ok_r10 and ok_r11) else 1


if __name__ == "__main__":
    raise SystemExit(main())
