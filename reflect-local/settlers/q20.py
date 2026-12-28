"""Q20 settler: core gates cannot silently downgrade via OFF/SKIP/WARN or knobs.json."""
import json
import pathlib
import sys

sys.path.insert(0, "zreflect")
import gate  # noqa: E402
import knobs  # noqa: E402
import registry  # noqa: E402


def main() -> int:
    cfg = json.loads(pathlib.Path("knobs.json").read_text(encoding="utf-8"))
    raw_off = cfg.get("REFLECT_OFF_GATES", "")
    off_set = (
        {pathlib.Path(x.strip()).name for x in raw_off if isinstance(x, str) and x.strip()}
        if isinstance(raw_off, list)
        else {pathlib.Path(x.strip()).name for x in str(raw_off).split(",") if x.strip()}
    )
    core_required = {
        pathlib.Path(g["file"]).name
        for g in registry.gates()[0]
        if not g.get("optional")
    } | {
        "check_facts.py",
        "check_facts_replay.py",
        "check_questions.py",
        "check_secrets.py",
    }
    off_ok = not (core_required & off_set)
    ph = registry.run_phase(
        "commit",
        ["s.py"],
        runner=lambda _f: (0, "ok line\nSKIP: hidden on stderr\n"),
        default_parallel=False,
    )
    no_skip_downgrade = ph["skipped"] == 1 and ph["ran"] == 0 and ph["skip_list"] == ["s.py"]
    parallel_ok = isinstance(cfg.get("REFLECT_PARALLEL"), bool)
    registry_ok = callable(getattr(registry, "run_phase", None)) and callable(getattr(registry, "gates", None)) and callable(getattr(gate, "off", None))
    knobs_ok = knobs.REGISTRY.get("REFLECT_PARALLEL") is not None
    return 0 if (off_ok and no_skip_downgrade and parallel_ok and registry_ok and knobs_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
