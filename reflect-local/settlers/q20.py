"""Q20 settler: core gates cannot silently downgrade via OFF/SKIP/WARN or knobs.json."""
import json
import pathlib
import sys

sys.path.insert(0, "zreflect")
import harness  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402

CORE_REQUIRED = frozenset({
    "check_facts.py",
    "check_facts_replay.py",
    "check_questions.py",
    "check_secrets.py",
})


def main() -> int:
    cfg = json.loads(pathlib.Path("knobs.json").read_text(encoding="utf-8"))
    off_set = {pathlib.Path(x).name for x in knobs.get_list("REFLECT_OFF_GATES")}
    off_ok = not (CORE_REQUIRED & off_set)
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
