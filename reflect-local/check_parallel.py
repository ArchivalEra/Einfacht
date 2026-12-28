#!/usr/bin/env python3
"""Parallel safety gate: orchestrator gates and callers must explicitly declare parallel=False."""
from __future__ import annotations

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import doc  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import steps as steps_mod  # noqa: E402

_ORCH_CALL_NAMES = frozenset({"run_owners", "pool_map"})
_HARNESS_ORCH_FLAGS = frozenset({"--lang-smoke", "--lang-smoke-all", "--selftest"})


def _is_orchestrator_ast(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError):
        return False
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if doc._is_test_or_main(node):
            continue
        if isinstance(node, ast.Call):
            fn = node.func
            name = getattr(fn, "id", "") or getattr(fn, "attr", "")
            if name in _ORCH_CALL_NAMES:
                return True
        stack.extend(ast.iter_child_nodes(node))
    return False


def _discover_orchestrators(root):
    errs = [str(p) for p in knobs.config_problems(root)]
    orchs: list[dict[str, object]] = []
    seen_files: set[str] = set()
    for entries in knobs.gates_map(root).values():
        for st in entries:
            rel = knobs.step_script_path(st)
            if not rel:
                continue
            full = os.path.join(root, rel)
            if _is_orchestrator_ast(full):
                orchs.append({
                    "file": rel,
                    "parallel": st.get("parallel") if isinstance(st.get("parallel"), bool) else None,
                })
                seen_files.add(os.path.basename(rel))
    return orchs, seen_files, errs


def _is_harness_orch(rest):
    return (not rest) or any(a.startswith("--run") or a in _HARNESS_ORCH_FLAGS for a in rest)


def _argv_orch_hit(argv, orch_names):
    for i, raw in enumerate(argv):
        tok = str(raw).replace("\\", "/")
        base = os.path.basename(tok)
        if base == "harness.py":
            if _is_harness_orch([str(x) for x in argv[i + 1 :]]):
                return "harness.py"
            continue
        if base in orch_names:
            return base
    return None


def _steps_orch_hit(steps, orch_names, root):
    steps_file = knobs.get("REFLECT_STEPS", root)
    fields, cfg_errs = steps_mod.load_config(root=root, steps_file=steps_file)
    if cfg_errs or fields is None:
        return None, ["; ".join(cfg_errs) or "invalid steps.json"]
    errs = list(steps_mod.step_shape_problems(steps, root=root, config=fields, steps_file=steps_file))
    hit = None
    for st in steps:
        if not isinstance(st, dict) or not isinstance(st.get("argv"), list):
            continue
        hook_argvs, hook_errs = steps_mod.step_hook_argvs(st, config=fields, steps_file=steps_file)
        errs.extend(hook_errs)
        if hit is None:
            for argv in (st["argv"], *hook_argvs):
                found = _argv_orch_hit(argv, orch_names)
                if found:
                    hit = found
                    break
    return hit, errs


def _entry_orch_hit(entry, orch_names, root):
    if "steps" not in entry:
        return None, []
    raw_steps = entry.get("steps")
    if not isinstance(raw_steps, list):
        return None, [f"malformed steps (expected list, got {type(raw_steps).__name__})"]
    return _steps_orch_hit(raw_steps, orch_names, root)


def _check_entries(entries, orch_names, label, root):
    out: list[str] = []
    for key, raw in sorted(entries.items()):
        entry = raw if isinstance(raw, dict) else {"value": raw}
        if "parallel" in entry and not isinstance(entry["parallel"], bool):
            out.append(f"parallel.non_bool: {label}:{key} ({entry['parallel']!r})")
            continue
        hit, step_errs = _entry_orch_hit(entry, orch_names, root)
        for err in step_errs:
            out.append(f"parallel.steps_error: {label}:{key} ({err})")
        if hit and entry.get("parallel") is not False:
            out.append(f"parallel.entry_calls_orchestrator_not_serial: {label}:{key} -> {hit}")
    return out


def _load_facts_dict(root):
    p = knobs.repo_path("REFLECT_FACTS", root)
    if not p or not os.path.isfile(p):
        return {}, []
    data, err = knobs.load_json_dict(p)
    if err is not None or data is None:
        return {}, [f"parallel.facts_unreadable: {p} ({err})"]
    if "facts" in data and not isinstance(data.get("facts"), dict):
        return {}, [f"parallel.facts_unreadable: {p} (invalid structure)"]
    facts = data.get("facts") if "facts" in data else None
    return (facts if isinstance(facts, dict) else {}), []


def _check_orchestrator_gates(orchs):
    return [
        f"parallel.orchestrator_not_serial: {g['file']} (parallel={g.get('parallel')!r})"
        for g in orchs
        if g.get("parallel") is not False
    ]


def problems(root=None, *, orchestrators=None, rules=None, facts=None):
    """Return parallel-safety problems for orchestrator gates, rules, and facts."""
    base = root or knobs.repo_root()
    disc_errs: list[str] = []
    if orchestrators is None:
        orchs, orch_names, disc_errs = _discover_orchestrators(base)
    else:
        orchs = list(orchestrators)
        orch_names = {os.path.basename(g["file"]) for g in orchs}
    probs = [str(p) for p in knobs.config_problems(base)] + list(disc_errs)
    probs += _check_orchestrator_gates(orchs)
    rule_map = doc.facts_of_rules(base) if rules is None else rules
    probs += _check_entries(rule_map, orch_names, "rules", base)
    if facts is None:
        fact_map, fact_errs = _load_facts_dict(base)
        probs += fact_errs
    else:
        fact_map = facts
    probs += _check_entries(fact_map, orch_names, "facts", base)
    return probs


def run(argv):
    _ = argv
    probs = problems(knobs.repo_root())
    return i18n.finish("Parallel safety gate", probs, "parallel_safety=ok")


def _selftest_detects_orchestrator_and_leaf():
    base = knobs.repo_root()
    orch = [{"file": "zreflect/check_questions.py", "parallel": None}]
    bad_g = problems(base, orchestrators=orch, rules={}, facts={})
    if not any("parallel.orchestrator_not_serial" in p for p in bad_g):
        return False
    ok_g = [{"file": "zreflect/check_questions.py", "parallel": False}]
    if problems(base, orchestrators=ok_g, rules={}, facts={}):
        return False
    leaf_rule = {
        "principle.leaf": {"steps": [{"argv": ["{python}", "zreflect/check_i18n.py"]}]},
    }
    return problems(base, orchestrators=ok_g, rules=leaf_rule, facts={}) == []


def _selftest_detects_caller_and_non_bool():
    base = knobs.repo_root()
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_rule = {
        "principle.bad": {"steps": [{"argv": ["{python}", "zreflect/harness.py", "--run-all"]}]},
    }
    p1 = problems(base, orchestrators=orchs, rules=bad_rule, facts={})
    if not any("parallel.entry_calls_orchestrator_not_serial" in p for p in p1):
        return False
    ok_rule = {
        "principle.ok": {
            "parallel": False,
            "steps": [{"argv": ["{python}", "zreflect/harness.py", "--run-all"]}],
        },
    }
    if problems(base, orchestrators=orchs, rules=ok_rule, facts={}):
        return False
    bad_fact = {"f": {"value": "1", "steps": [{"argv": ["{python}", "-V"]}], "parallel": "false"}}
    p2 = problems(base, orchestrators=orchs, rules={}, facts=bad_fact)
    return any("parallel.non_bool" in p for p in p2)


def _selftest_malformed_steps_reported():
    base = knobs.repo_root()
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_rules = {
        "principle.nonlist": {"steps": "not-a-list"},
        "principle.baditem": {"steps": ["not-a-dict"]},
    }
    probs = problems(base, orchestrators=orchs, rules=bad_rules, facts={})
    return (
        any("principle.nonlist" in p and "parallel.steps_error" in p for p in probs)
        and any("principle.baditem" in p and "parallel.steps_error" in p for p in probs)
    )


def _selftest_real_repo_ast():
    base = knobs.repo_root()
    orchs, names, errs = _discover_orchestrators(base)
    return (
        {"check_facts_replay.py", "check_questions.py"} <= names
        and "check_i18n.py" not in names
        and not errs
        and all(g.get("parallel") is False for g in orchs)
        and problems(base) == []
    )


def _selftest_local_orch_corrupt_facts_and_steps():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "zreflect"))
        os.makedirs(os.path.join(td, "reflect-local"))
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write(
                '{"REFLECT_PARALLEL": false, "REFLECT_GATES": {"commit": ['
                '{"argv": ["{python}", "reflect-local/check_local_orch.py"]},'
                '{"argv": ["{python}", "reflect-local/check_pool_orch.py"]}'
                ']}}\n'
            )
        with open(os.path.join(td, "FACTS.json"), "w", encoding="utf-8") as fh:
            fh.write("{bad json")
        with open(os.path.join(td, "reflect-local", "check_local_orch.py"), "w", encoding="utf-8") as fh:
            fh.write(
                "import steps\n"
                "def run(_a): return steps.run_owners([], lambda x: x)\n"
            )
        with open(os.path.join(td, "reflect-local", "check_pool_orch.py"), "w", encoding="utf-8") as fh:
            fh.write(
                "import steps\n"
                "def run(_a): return steps.pool_map([], lambda x: x)\n"
            )
        probs = problems(td, rules={})
        if not any("check_local_orch.py" in p and "parallel.orchestrator_not_serial" in p for p in probs):
            return False
        if not any("check_pool_orch.py" in p and "parallel.orchestrator_not_serial" in p for p in probs):
            return False
        if not any("parallel.facts_unreadable" in p for p in probs):
            return False
    base = knobs.repo_root()
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_fact = {"q": {"value": "1", "steps": [{"argv": ["{python}", "zreflect/check_questions.py"]}]}}
    ok_fact = {
        "q": {
            "value": "1",
            "parallel": False,
            "steps": [{"argv": ["{python}", "zreflect/check_questions.py"]}],
        }
    }
    p_bad = problems(base, orchestrators=orchs, rules={}, facts=bad_fact)
    p_ok = problems(base, orchestrators=orchs, rules={}, facts=ok_fact)
    return (any("parallel.entry_calls_orchestrator_not_serial" in p for p in p_bad)
            and p_ok == [])


def _cases():
    return [
        ("★ parallel.orchestrator_must_be_serial_leaf_ok", _selftest_detects_orchestrator_and_leaf),
        ("★ parallel.caller_and_non_bool_rejected", _selftest_detects_caller_and_non_bool),
        ("★ parallel.malformed_steps_reported", _selftest_malformed_steps_reported),
        ("★ parallel.local_orch_corrupt_facts_and_steps", _selftest_local_orch_corrupt_facts_and_steps),
        ("parallel.real_repo_clean_and_ast_accurate", _selftest_real_repo_ast),
    ]


if __name__ == "__main__":
    raise SystemExit(i18n.main_selftest_or(sys.argv[1:], "Parallel safety gate", _cases, run))
