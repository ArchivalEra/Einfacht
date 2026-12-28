"""Q20 settler: core gates cannot silently downgrade via OFF/SKIP/WARN or knobs.json."""
import json
import pathlib
import sys

sys.path.insert(0, "zreflect")
import harness  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402


def main() -> int:
    cfg = json.loads(pathlib.Path("knobs.json").read_text(encoding="utf-8"))
    off_set = {pathlib.Path(x).name for x in knobs.get_list("REFLECT_OFF_GATES")}
    local_name = knobs.dir_name("REFLECT_LOCAL_DIR")
    local_dir = pathlib.Path(local_name)
    gs = meta.discover_all(
        "zreflect",
        str(local_dir) if local_dir.is_dir() else None,
        local_prefix=local_name,
    )["gs"]
    core_required = {
        pathlib.Path(g["file"]).name
        for g in gs
        if not g.get("optional")
    }
    off_ok = not (core_required & off_set)
    ph = harness.run_phase(
        "commit",
        ["s.py"],
        runner=lambda _f: (0, "ok line\nSKIP: hidden on stderr\n"),
        default_parallel=False,
    )
    no_skip_downgrade = ph["skipped"] == 1 and ph["ran"] == 0 and ph["skip_list"] == ["s.py"]
    parallel_ok = isinstance(cfg.get("REFLECT_PARALLEL"), bool)
    harness_ok = callable(getattr(harness, "run_phase", None)) and callable(getattr(i18n, "off", None))
    knobs_ok = knobs.REGISTRY.get("REFLECT_PARALLEL") is not None
    return 0 if (off_ok and no_skip_downgrade and parallel_ok and harness_ok and knobs_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
