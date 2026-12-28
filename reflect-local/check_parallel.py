#!/usr/bin/env python3
"""Parallel safety gate: orchestrator gates and callers must explicitly declare parallel=False."""
from __future__ import annotations

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import doc  # noqa: E402
import gate  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402
import steps as steps_mod  # noqa: E402
from gate import finish, main_selftest_or  # noqa: E402

_ORCH_CALL_NAMES = frozenset({"run_owners"})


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
    ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR", root)
    ldir = os.path.join(root, ldir_name)
    res = meta.discover_all(
        os.path.join(root, "zreflect"),
        ldir if os.path.isdir(ldir) else None,
        local_prefix=ldir_name,
    )
    gs = list(res["gs"])
    errs = list(res.get("errors") or ())
    orchs = [g for g in gs if _is_orchestrator_ast(os.path.join(root, g["file"]))]
    return orchs, {os.path.basename(g["file"]) for g in orchs}, errs


def _argv_orch_hit(argv, orch_names):
    for i, raw in enumerate(argv):
        tok = str(raw).replace("\\", "/")
        if tok.endswith("registry.py"):
            rest = [str(x) for x in argv[i + 1 :]]
            if "--run" in rest:
                return "registry.py --run"
            continue
        base = os.path.basename(tok)
        if base in orch_names:
            return base
    return None


def _steps_orch_hit(steps, orch_names, root):
    fields, cfg_errs = steps_mod.load_config(root=root)
    if cfg_errs or fields is None:
        return None, "; ".join(cfg_errs) or "invalid steps.json"
    for st in steps:
        if not isinstance(st, dict) or not isinstance(st.get("argv"), list):
            continue
        hook_argvs, _ = steps_mod.step_hook_argvs(st, config=fields)
        for argv in (st["argv"], *hook_argvs):
            hit = _argv_orch_hit(argv, orch_names)
            if hit:
                return hit, None
    return None, None


def _entry_orch_hit(entry, orch_names, root):
    if "steps" in entry and isinstance(entry.get("steps"), list):
        return _steps_orch_hit(entry["steps"], orch_names, root)
    return None, None


def _check_entries(entries, orch_names, label, root):
    out: list[str] = []
    for key, raw in sorted(entries.items()):
        entry = raw if isinstance(raw, dict) else {"value": raw}
        if "parallel" in entry and not isinstance(entry["parallel"], bool):
            out.append(f"parallel.non_bool: {label}:{key} ({entry['parallel']!r})")
            continue
        hit, cfg_err = _entry_orch_hit(entry, orch_names, root)
        if cfg_err:
            out.append(f"parallel.steps_config_error: {label}:{key} ({cfg_err})")
        elif hit and entry.get("parallel") is not False:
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
    base = root or gate.GATE_REPO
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
    probs = problems(gate.GATE_REPO)
    return finish("Parallel safety gate", probs, "parallel_safety=ok")


def _selftest_detects_orchestrator_and_leaf():
    orch = [{"file": "zreflect/check_questions.py", "parallel": None}]
    bad_g = problems(gate.GATE_REPO, orchestrators=orch, rules={}, facts={})
    if not any("parallel.orchestrator_not_serial" in p for p in bad_g):
        return False
    ok_g = [{"file": "zreflect/check_questions.py", "parallel": False}]
    if problems(gate.GATE_REPO, orchestrators=ok_g, rules={}, facts={}):
        return False
    leaf_rule = {
        "principle.leaf": {"steps": [{"argv": ["{python}", "zreflect/check_i18n.py"]}]},
    }
    return problems(gate.GATE_REPO, orchestrators=ok_g, rules=leaf_rule, facts={}) == []


def _selftest_detects_caller_and_non_bool():
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_rule = {
        "principle.bad": {"steps": [{"argv": ["{python}", "zreflect/registry.py", "--run", "commit"]}]},
    }
    p1 = problems(gate.GATE_REPO, orchestrators=orchs, rules=bad_rule, facts={})
    if not any("parallel.entry_calls_orchestrator_not_serial" in p for p in p1):
        return False
    ok_rule = {
        "principle.ok": {
            "parallel": False,
            "steps": [{"argv": ["{python}", "zreflect/registry.py", "--run", "commit"]}],
        },
    }
    if problems(gate.GATE_REPO, orchestrators=orchs, rules=ok_rule, facts={}):
        return False
    bad_fact = {"f": {"value": "1", "steps": [{"argv": ["{python}", "-V"]}], "parallel": "false"}}
    p2 = problems(gate.GATE_REPO, orchestrators=orchs, rules={}, facts=bad_fact)
    return any("parallel.non_bool" in p for p in p2)


def _selftest_real_repo_ast():
    orchs, names, errs = _discover_orchestrators(gate.GATE_REPO)
    return (
        {"check_facts_replay.py", "check_questions.py"} <= names
        and "check_i18n.py" not in names
        and not errs
        and all(g.get("parallel") is False for g in orchs)
        and problems(gate.GATE_REPO) == []
    )


def _selftest_local_orch_corrupt_facts_and_steps():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "zreflect"))
        os.makedirs(os.path.join(td, "reflect-local"))
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PARALLEL": false}\n')
        with open(os.path.join(td, "FACTS.json"), "w", encoding="utf-8") as fh:
            fh.write("{bad json")
        with open(os.path.join(td, "reflect-local", "check_local_orch.py"), "w", encoding="utf-8") as fh:
            fh.write(
                "import gate\n"
                "def run(_a): return gate.run_owners([], lambda x: x)\n"
                "GATE = {}\n"
            )
        probs = problems(td, rules={})
        if not any("check_local_orch.py" in p and "parallel.orchestrator_not_serial" in p for p in probs):
            return False
        if not any("parallel.facts_unreadable" in p for p in probs):
            return False
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_fact = {"q": {"value": "1", "steps": [{"argv": ["{python}", "zreflect/check_questions.py"]}]}}
    ok_fact = {
        "q": {
            "value": "1",
            "parallel": False,
            "steps": [{"argv": ["{python}", "zreflect/check_questions.py"]}],
        }
    }
    p_bad = problems(gate.GATE_REPO, orchestrators=orchs, rules={}, facts=bad_fact)
    p_ok = problems(gate.GATE_REPO, orchestrators=orchs, rules={}, facts=ok_fact)
    return (any("parallel.entry_calls_orchestrator_not_serial" in p for p in p_bad)
            and p_ok == [])


def _cases():
    return [
        ("★ parallel.orchestrator_must_be_serial_leaf_ok", _selftest_detects_orchestrator_and_leaf),
        ("★ parallel.caller_and_non_bool_rejected", _selftest_detects_caller_and_non_bool),
        ("★ parallel.local_orch_corrupt_facts_and_steps", _selftest_local_orch_corrupt_facts_and_steps),
        ("parallel.real_repo_clean_and_ast_accurate", _selftest_real_repo_ast),
    ]


GATE = {
    "knobs": ("REFLECT_FACTS", "REFLECT_LOCAL_DIR"),
    "scopes": ("zreflect/doc.py", "FACTS.json", "reflect-local/principles.json"),
}

if __name__ == "__main__":
    raise SystemExit(main_selftest_or(sys.argv[1:], "Parallel safety gate", _cases, run))
