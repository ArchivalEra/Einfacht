"""Q89 settler: verify RULES decoupling, core_sealed removal, slimmed examples/harness, and active TID251/TID253."""
import os
import pathlib
import sys
import tempfile
import tomllib

sys.path.insert(0, "zreflect")
import check_facts_replay  # noqa: E402
import check_i18n  # noqa: E402
import doc  # noqa: E402
import harness  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import registry  # noqa: E402


def _rules_ok():
    ids = {r.id for r in doc.RULES}
    removed = {
        "number_once", "zero_language", "three_readmes", "snapshot_hygiene",
        "no_retired_names", "open_questions_settle", "machine_rows",
        "style_is_not_a_rule", "core_sealed",
        "pure_knobs_config", "pure_gate_platform",
        "dag_no_upward_imports", "layer_dag_acyclic",
    }
    needed = {"module_boundaries", "hook_not_a_gate", "gate_and_module_disjoint"}
    return not (ids & removed) and needed <= ids and not pathlib.Path("FACTS.json").exists()


def _boundaries_catch_violations():
    if doc.boundary_problems("module_boundaries"):
        return False
    with tempfile.TemporaryDirectory() as rt:
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        pathlib.Path(zd, "knobs.py").write_text("import ast\n", encoding="utf-8")
        pathlib.Path(zd, "doctor.py").write_text("import check_facts\n", encoding="utf-8")
        pathlib.Path(zd, "trust.py").write_text("import facts\n", encoding="utf-8")
        bad = set(doc.boundary_problems("module_boundaries", root=rt))
    return {"knobs.py:ast", "doctor.py:check_facts", "trust->facts"} <= bad


def _slim_and_config_ok():
    removed_examples = ("doc", "examples", "gate", "harness", "trust", "trust_core")
    shell_gone = all(not pathlib.Path("examples", n).exists() for n in removed_examples)
    replay_led = {"facts": {"n": {"value": 1, "steps": [{"argv": ["c"]}]}}}
    rule_entries = doc.facts_of_rules()
    local_ids = {f"principle.{r.id}" for r in doc.local_rules()}
    replay_res = check_facts_replay.replay_all(
        replay_led,
        runner=lambda _c: (0, "1"),
        include_principles=True,
    )
    replay_ok = (
        "scopes" not in check_facts_replay.GATE
        and not replay_res["problems"]
        and replay_res["ok"] == 1 + len(rule_entries)
        and bool(local_ids)
        and local_ids <= set(rule_entries)
    )
    i18n_ok = check_i18n.DEFAULT_ROOTS == ("zreflect",) and not hasattr(check_i18n, "PROSE_EXEMPT")
    sharp_ok = all(bool(r.grammar) for r in i18n.ROWS)
    reg_ok = not hasattr(registry, "enforced_by")
    knobs_ok = not hasattr(knobs, "_Semantic")
    harness_ok = not hasattr(harness, "run_configurable") and not hasattr(harness, "run_zero_language")
    ex_mods_ok = not pathlib.Path("zreflect/examples.py").exists() and not pathlib.Path("examples").exists()
    return shell_gone and replay_ok and i18n_ok and sharp_ok and reg_ok and knobs_ok and harness_ok and ex_mods_ok


def _ruff_tidy_ok():
    cfg = tomllib.loads(pathlib.Path("ruff.toml").read_text(encoding="utf-8"))
    select = cfg.get("lint", {}).get("select", [])
    ignores = set(cfg.get("lint", {}).get("ignore", []))
    tidy = cfg.get("lint", {}).get("flake8-tidy-imports", {})
    dead_gone = not ({"ARG005", "S603", "S607", "S103", "S310", "RUF001"} & ignores)
    return (
        "TID251" in select
        and "TID253" in select
        and bool(tidy.get("banned-api"))
        and bool(tidy.get("banned-module-level-imports"))
        and dead_gone
    )


ok = _rules_ok() and _boundaries_catch_violations() and _slim_and_config_ok() and _ruff_tidy_ok()
sys.exit(0 if ok else 1)
