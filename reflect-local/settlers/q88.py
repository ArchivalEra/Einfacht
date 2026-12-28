"""Q88 settler: verify 12 retired gates/knobs/i18n orphans removed and core kept clean."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "zreflect"))
import doc  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402
import steps  # noqa: E402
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
    rc, _ = steps.run_step(
        {"argv": ["{python}", *args]},
        timeout=60,
        cwd=ROOT,
        root=str(ROOT),
    )
    return rc == 0


def main():
    paths_gone = all(not (ROOT / p).exists() for p in RETIRED_PATHS)
    knobs_cfg = json.loads((ROOT / "knobs.json").read_text(encoding="utf-8"))
    off_set = {pathlib.Path(x).name for x in knobs.get_list("REFLECT_OFF_GATES", str(ROOT))}
    local_name = knobs.dir_name("REFLECT_LOCAL_DIR", str(ROOT))
    local_dir = ROOT / local_name
    gs = meta.discover_all(
        str(ROOT / "zreflect"),
        str(local_dir) if local_dir.is_dir() else None,
        local_prefix=local_name,
    )["gs"]
    core_required = {
        pathlib.Path(g["file"]).name
        for g in gs
        if not g.get("optional")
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
