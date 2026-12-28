"""Q88 settler: verify 12 retired gates/knobs/i18n orphans removed and core kept clean."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "zreflect"))
import doc  # noqa: E402
import knobs  # noqa: E402
import registry  # noqa: E402
import trust_core  # noqa: E402

RETIRED_PATHS = (
    "zreflect/check_contracts.py",
    "contracts",
    "examples/check_contracts",
    "zreflect/check_deadcode.py",
    "examples/check_deadcode",
    "zreflect/check_arch.py",
    "examples/check_arch",
    "zreflect/check_lint.py",
    "examples/check_lint",
    "reflect-local/check_skill_sync.py",
    "examples/check_skill_sync",
    "zreflect/check_world.py",
    "examples/check_world",
    "zreflect/check_pins.py",
    "examples/check_pins",
    "zreflect/check_invariants.py",
    "examples/check_invariants",
    "zreflect/check_ab.py",
    "examples/check_ab",
    "zreflect/check_locks.py",
    "examples/check_locks",
    "zreflect/check_explain.py",
    "examples/check_explain",
    "zreflect/check_layers.py",
    "examples/check_layers",
)

RETIRED_KNOBS = (
    "REFLECT_CONTRACTS",
    "REFLECT_CONTRACTS_ENGINE",
    "REFLECT_DEADCODE",
    "REFLECT_DEADCODE_BASE",
    "REFLECT_ARCH_CONFIG",
    "REFLECT_LINT_CONFIG",
    "REFLECT_WORLD",
    "REFLECT_WORLD_LINE",
    "REFLECT_PINS",
    "REFLECT_INVARIANTS",
    "REFLECT_AB",
    "REFLECT_LOCKS",
    "REFLECT_COMMENTS",
    "REFLECT_LAYERS_ROOT",
)


def _run_ok(*args):
    return subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    ).returncode == 0


def main():
    paths_gone = all(not (ROOT / p).exists() for p in RETIRED_PATHS)
    knobs_cfg = json.loads((ROOT / "knobs.json").read_text(encoding="utf-8"))
    raw_off = knobs_cfg.get("REFLECT_OFF_GATES", "")
    off_set = (
        {pathlib.Path(x.strip()).name for x in raw_off if isinstance(x, str) and x.strip()}
        if isinstance(raw_off, list)
        else {pathlib.Path(x.strip()).name for x in str(raw_off).split(",") if x.strip()}
    )
    local_dir = str(ROOT / knobs.dir_name("REFLECT_LOCAL_DIR", str(ROOT)))
    core_required = {
        pathlib.Path(g["file"]).name
        for g in registry.gates(str(ROOT / "zreflect"), local_dir=local_dir)[0]
        if not g.get("optional")
    } | {
        "check_facts.py",
        "check_facts_replay.py",
        "check_questions.py",
        "check_secrets.py",
    }
    off_ok = not (core_required & off_set)
    no_retired_knobs = (
        not (set(RETIRED_KNOBS) & set(knobs.REGISTRY))
        and not (set(RETIRED_KNOBS) & set(trust_core.POLICY_KNOBS))
        and not (set(RETIRED_KNOBS) & set(knobs_cfg))
    )
    rules_ids = {r.id for r in doc.RULES}
    rules_ok = not ({"no_middle_layers", "comments_earn_their_place"} & rules_ids)
    principles = json.loads((ROOT / "reflect-local/principles.json").read_text(encoding="utf-8"))
    principles_ok = all(item.get("id") != "sig_updates_skill" for item in principles)
    kept_ok = (ROOT / "zreflect/next.py").is_file()
    checks_ok = all(_run_ok(*cmd) for cmd in (
        ("zreflect/next.py", "--selftest"),
        ("zreflect/check_i18n.py",),
        ("reflect-local/settlers/q85.py",),
        ("reflect-local/settlers/q70.py",),
    ))
    ok = paths_gone and off_ok and no_retired_knobs and rules_ok and principles_ok and kept_ok and checks_ok
    if not ok:
        print(
            f"q88 fail: paths_gone={paths_gone} off_ok={off_ok} "
            f"no_retired_knobs={no_retired_knobs} rules_ok={rules_ok} "
            f"principles_ok={principles_ok} kept_ok={kept_ok} checks_ok={checks_ok}",
            file=sys.stderr,
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
