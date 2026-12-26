"""Q90 settler: verify slimmed gates, clean --init secrets, retired-leftover removal, and single-source docs."""
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, "zreflect")
import check_history  # noqa: E402
import check_secrets  # noqa: E402
import check_snapshots  # noqa: E402
import check_stale  # noqa: E402
import doctor  # noqa: E402
import facts  # noqa: E402
import i18n  # noqa: E402
import impact  # noqa: E402
import next as next_mod  # noqa: E402
import trust_core  # noqa: E402


def _slimmed_gates_ok():
    doc_txt = pathlib.Path("zreflect/doctor.py").read_text(encoding="utf-8")
    hist_txt = pathlib.Path("zreflect/check_history.py").read_text(encoding="utf-8")
    stale_txt = pathlib.Path("zreflect/check_stale.py").read_text(encoding="utf-8")
    snap_ok = (
        callable(getattr(check_snapshots, "direct_environ_problems", None))
        and [p.code for p in check_snapshots.direct_environ_problems(
            [("zreflect/bad.py", 'import os\nX = os.environ.get("REFLECT_FACTS")\n')])]
        == ["snapshot.direct_environ"]
    )
    return (
        not hasattr(doctor, "classify_probe_result")
        and not hasattr(doctor, "probe_report")
        and not hasattr(doctor, "PROBE_STATES")
        and "--probe" not in doc_txt
        and doctor._docker_shape_problems({"kind": "docker", "container": "c"}) == []
        and not hasattr(check_history, "_content_problems")
        and "REFLECT_HISTORY_MODE" not in hist_txt
        and "REFLECT_HISTORY_MODE" not in check_history.GATE.get("knobs", ())
        and not hasattr(check_stale, "_has_dated_record")
        and not hasattr(check_stale, "_has_ledger_citation")
        and not hasattr(check_stale, "_is_sourced")
        and "--list" not in stale_txt
        and tuple(check_stale.GATE.get("scopes", ())) != ("*",)
        and snap_ok
        and callable(getattr(next_mod, "collect", None))
        and callable(getattr(impact, "affected_plan", None))
    )


def _init_and_leftovers_ok():
    with tempfile.TemporaryDirectory() as td:
        sk = facts._init_skeleton(td, "STATE.md")
    sec_init = json.loads(sk["secrets.json"])
    init_clean = sec_init.get("allow") == []
    self_findings, _err = check_secrets._scan_file(".", "zreflect/check_secrets.py", {"scanned": 0, "binary": 0, "symlinks": 0})
    tc_txt = pathlib.Path("zreflect/trust_core.py").read_text(encoding="utf-8")
    tr_txt = pathlib.Path("zreflect/trust.py").read_text(encoding="utf-8")
    row_kinds = {r.kind for r in i18n.ROWS}
    migrated, mig_probs = trust_core.migrate_anchors(
        {"schema": 1, "repo": "org/r", "approver_pub": "pub", "suite_seq": 1,
         "custom_scripts": {"a.py": "deadbeef"}, "principles": {"doc_py_sha256": "abc"}},
        suite_seq=1,
        suite_tree_sha="0" * 64,
    )
    mig_ok = (
        not mig_probs
        and isinstance(migrated, dict)
        and "local_scripts" in migrated
        and "a.py" in migrated["local_scripts"]
        and "custom_scripts" not in migrated
        and "doc_py_sha256" not in (migrated.get("principles") or {})
    )
    return (
        init_clean
        and self_findings == []
        and "right.json" not in tc_txt
        and "check_right.py" not in tr_txt
        and trust_core._local_map({"custom_scripts": {"a.py": "x"}}) is None
        and mig_ok
        and "note" not in row_kinds
    )


def _docs_ok():
    agents = pathlib.Path("AGENTS.md").read_text(encoding="utf-8")
    skill = pathlib.Path("skills/einfacht/SKILL.md").read_text(encoding="utf-8")
    history = pathlib.Path("HISTORY.md").read_text(encoding="utf-8")
    ex_readme = pathlib.Path("examples/README.md").read_text(encoding="utf-8")
    gitignore = pathlib.Path(".gitignore").read_text(encoding="utf-8")
    agents_lines = agents.splitlines()
    return (
        len(agents_lines) <= 50
        and "zreflect/doc.py" in agents
        and "registry.py --gates" in agents
        and "knobs.py --list" in agents
        and "README.md" in agents
        and "Do **not** hand-run `registry.py --run commit`" in agents
        and "disable-model-invocation: true" in skill
        and "Do NOT hand-run `registry.py --run`" not in skill
        and "einfacht-lock.sh" not in agents
        and "github-ArchivalEra" not in agents
        and "wo-u" not in agents
        and "This repo's operator policy" not in agents
        and "check_lint" not in agents
        and "2026-12-06 to 2026-12-26" in history
        and "Q88" in history
        and "declared-gate coverage only" in ex_readme
        and "!/CODEOWNERS" in gitignore.splitlines()
        and pathlib.Path("zreflect/hook.py.tmpl").is_file()
    )


ok = _slimmed_gates_ok() and _init_and_leftovers_ok() and _docs_ok()
sys.exit(0 if ok else 1)
