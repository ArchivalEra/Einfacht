#!/usr/bin/env python3
"""Step-control & duplicate-gate safety check for flat `REFLECT_GATES`, strict booleans, and step shapes."""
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

_ORCH_CALL_NAMES = frozenset({"run_owners"})
_BOOL_FLAGS = ("continue",)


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


def _check_flag_bools(mapping, prefix):
    return [
        f"parallel.non_bool: {prefix}.{flag} ({mapping[flag]!r})"
        for flag in _BOOL_FLAGS
        if flag in mapping and not isinstance(mapping[flag], bool)
    ]


def _discover_orchestrators(root):
    errs: list[str] = []
    orchs: list[dict[str, object]] = []
    seen_files: set[str] = set()
    for idx, st in enumerate(knobs.gate_list(root), 1):
        if not isinstance(st, dict):
            errs.append(f"parallel.steps_error: gate[{idx}] (not_object)")
            continue
        rel = knobs.step_script_path(st)
        errs.extend(_check_flag_bools(st, f"gate:{rel or idx}"))
        if not rel:
            continue
        full = os.path.join(root, rel)
        if _is_orchestrator_ast(full):
            orch_entry: dict[str, object] = {"file": rel}
            if isinstance(st.get("continue"), bool):
                orch_entry["continue"] = st["continue"]
            orchs.append(orch_entry)
            seen_files.add(os.path.basename(rel))
    return orchs, seen_files, errs


def _hook_shape_errors(raw_steps, fields, steps_file):
    errs: list[str] = []
    for st in raw_steps:
        if not isinstance(st, dict) or not isinstance(st.get("argv"), list):
            continue
        _, hook_errs = steps_mod.step_hook_argvs(st, config=fields, steps_file=steps_file)
        errs.extend(hook_errs)
    return errs


def _check_steps_shape(raw_steps, label, key, root):
    if not isinstance(raw_steps, list):
        return [f"parallel.steps_error: {label}:{key} (expected list, got {type(raw_steps).__name__})"]
    out = [
        err
        for idx, st in enumerate(raw_steps, 1)
        if isinstance(st, dict)
        for err in _check_flag_bools(st, f"{label}:{key}[{idx}]")
    ]
    steps_file = knobs.get("REFLECT_STEPS", root)
    fields, cfg_errs = steps_mod.load_config(root=root, steps_file=steps_file)
    if cfg_errs or fields is None:
        return [*out, f"parallel.steps_error: {label}:{key} ({'; '.join(cfg_errs) or 'invalid steps.json'})"]
    raw_errs = list(steps_mod.step_shape_problems(raw_steps, root=root, config=fields, steps_file=steps_file))
    raw_errs.extend(_hook_shape_errors(raw_steps, fields, steps_file))
    out.extend(f"parallel.steps_error: {label}:{key} ({err})" for err in raw_errs)
    return out


def _check_entries(entries, label, root):
    out: list[str] = []
    for key, raw in sorted(entries.items()):
        entry = raw if isinstance(raw, dict) else {"value": raw}
        flag_errs = _check_flag_bools(entry, f"{label}:{key}")
        if flag_errs:
            out.extend(flag_errs)
            continue
        if "steps" in entry:
            out.extend(_check_steps_shape(entry.get("steps"), label, key, root))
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


def _check_orchestrator_bools(orchs):
    out: list[str] = []
    for g in orchs:
        out.extend(_check_flag_bools(g, f"orchestrator:{g.get('file', '?')}"))
    return out


_PY_TOKENS = frozenset({"python", "python3", "{python}"})


def _norm_gate_argv(st):
    argv = st.get("argv") if isinstance(st, dict) else None
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        return None
    head = "<python>" if argv[0] in _PY_TOKENS else argv[0]
    return (head, *argv[1:], st.get("rc", 0))


def _duplicate_gate_problems(root):
    seen: dict[tuple[object, ...], int] = {}
    out: list[str] = []
    for idx, st in enumerate(knobs.gate_list(root), 1):
        key = _norm_gate_argv(st)
        if key is None:
            continue
        if key in seen:
            out.append(f"duplicate.gate_argv: gate[{idx}] duplicates gate[{seen[key]}] ({' '.join(st['argv'])})")
        else:
            seen[key] = idx
    return out


def problems(root=None, *, orchestrators=None, rules=None, facts=None):
    """Return duplicate-gate, strict-bool, and step-shape problems across gates, rules, and facts."""
    base = root or knobs.repo_root()
    disc_errs: list[str] = []
    if orchestrators is None:
        orchs, _orch_names, disc_errs = _discover_orchestrators(base)
    else:
        orchs = list(orchestrators)
    probs = [str(p) for p in knobs.config_problems(base)] + list(disc_errs) + _duplicate_gate_problems(base)
    probs += _check_orchestrator_bools(orchs)
    rule_map = doc.facts_of_rules(base) if rules is None else rules
    probs += _check_entries(rule_map, "rules", base)
    if facts is None:
        fact_map, fact_errs = _load_facts_dict(base)
        probs += fact_errs
    else:
        fact_map = facts
    probs += _check_entries(fact_map, "facts", base)
    return probs


def run(argv):
    _ = argv
    probs = problems(knobs.repo_root())
    return i18n.finish("Step-control & duplicate gate", probs, "duplicate_and_safety=ok")


def _selftest_orchestrators_and_continue_ok():
    base = knobs.repo_root()
    orchs = [
        {"file": "zreflect/check_questions.py"},
        {"file": "zreflect/check_facts_replay.py", "continue": True},
    ]
    rule = {
        "principle.leaf": {"steps": [{"argv": ["{python}", "zreflect/check_i18n.py"]}]},
        "principle.cont": {
            "continue": False,
            "steps": [{"argv": ["{python}", "zreflect/harness.py", "--run-all"], "continue": True}],
        },
    }
    return problems(base, orchestrators=orchs, rules=rule, facts={}) == []


def _selftest_non_bool_rejected():
    base = knobs.repo_root()
    p_orch = problems(base, orchestrators=[{"file": "zreflect/check_questions.py", "continue": "yes"}], rules={}, facts={})
    p_rule = problems(base, orchestrators=[], rules={"r": {"continue": 1, "steps": [{"argv": ["{python}", "-V"]}]}}, facts={})
    p_step = problems(base, orchestrators=[], rules={"r": {"steps": [{"argv": ["{python}", "-V"], "continue": "true"}]}}, facts={})
    p_fact = problems(base, orchestrators=[], rules={}, facts={"f": {"value": "1", "steps": [{"argv": ["{python}", "-V"]}], "continue": "false"}})
    return all(any("parallel.non_bool" in p for p in probs) for probs in (p_orch, p_rule, p_step, p_fact))


def _selftest_malformed_steps_reported():
    base = knobs.repo_root()
    bad_rules = {
        "principle.nonlist": {"steps": "not-a-list"},
        "principle.baditem": {"steps": ["not-a-dict"]},
    }
    probs = problems(base, orchestrators=[], rules=bad_rules, facts={})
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
        and all(g.get("continue") in (None, True, False) for g in orchs)
        and problems(base) == []
    )


def _selftest_local_flat_gates_and_corrupt_facts():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "zreflect"))
        os.makedirs(os.path.join(td, "reflect-local"))
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write(
                '{"REFLECT_GATES": ['
                '{"argv": ["{python}", "reflect-local/check_local_orch.py"]},'
                '{"argv": ["{python}", "reflect-local/check_pool_orch.py"], "continue": true}'
                ']}\n'
            )
        with open(os.path.join(td, "FACTS.json"), "w", encoding="utf-8") as fh:
            fh.write("{bad json")
        with open(os.path.join(td, "reflect-local", "check_local_orch.py"), "w", encoding="utf-8") as fh:
            fh.write("import steps\ndef run(_a): return steps.run_owners([], lambda x: x)\n")
        with open(os.path.join(td, "reflect-local", "check_pool_orch.py"), "w", encoding="utf-8") as fh:
            fh.write("import steps\ndef run(_a): return steps.run_owners([], lambda x: x)\n")
        _orchs, names, disc_errs = _discover_orchestrators(td)
        probs = problems(td, rules={})
        if disc_errs or not ({"check_local_orch.py", "check_pool_orch.py"} <= names):
            return False
        if not any("parallel.facts_unreadable" in p for p in probs):
            return False
    return True


def _selftest_duplicate_gate_rejected():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "zreflect"))
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write(
                '{"REFLECT_GATES": ['
                '{"argv": ["{python}", "zreflect/check_i18n.py"]},'
                '{"argv": ["python3", "zreflect/check_i18n.py"], "continue": true}'
                ']}\n'
            )
        probs = problems(td, orchestrators=[], rules={}, facts={})
        return any("duplicate.gate_argv" in p for p in probs)


def _cases():
    return [
        ("★ parallel.orchestrators_and_continue_ok", _selftest_orchestrators_and_continue_ok),
        ("★ parallel.non_bool_rejected", _selftest_non_bool_rejected),
        ("★ parallel.malformed_steps_reported", _selftest_malformed_steps_reported),
        ("★ parallel.local_flat_gates_and_corrupt_facts", _selftest_local_flat_gates_and_corrupt_facts),
        ("★ duplicate.gate_argv_rejected", _selftest_duplicate_gate_rejected),
        ("parallel.real_repo_clean_and_ast_accurate", _selftest_real_repo_ast),
    ]


if __name__ == "__main__":
    raise SystemExit(i18n.main_selftest_or(sys.argv[1:], "Step-control & duplicate gate", _cases, run))
