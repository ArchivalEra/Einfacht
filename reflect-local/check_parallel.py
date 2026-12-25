#!/usr/bin/env python3
"""Parallel safety gate: orchestrator gates and callers must explicitly declare parallel=False."""
from __future__ import annotations

import ast
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import doc  # noqa: E402
import gate  # noqa: E402
import knobs  # noqa: E402
import registry  # noqa: E402
from gate import finish, main_selftest_or, meta  # noqa: E402

_ORCH_CALL_NAMES = frozenset({"run_owners"})


def _is_test_or_main(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return node.name.startswith(("_case", "_selftest")) or node.name.endswith(("_case", "_cases"))
    if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
        txt = ast.unparse(node.test)
        return "__name__" in txt and ("'__main__'" in txt or '"__main__"' in txt)
    return False


def _is_orchestrator_ast(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError):
        return False
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if _is_test_or_main(node):
            continue
        if isinstance(node, ast.Call):
            fn = node.func
            name = getattr(fn, "id", "") or getattr(fn, "attr", "")
            if name in _ORCH_CALL_NAMES:
                return True
        stack.extend(ast.iter_child_nodes(node))
    return False


def _discover_orchestrators(root):
    gs, _missing = registry.gates(os.path.join(root, "zreflect"))
    orchs = [g for g in gs if _is_orchestrator_ast(os.path.join(root, g["file"]))]
    return orchs, {os.path.basename(g["file"]) for g in orchs}


def _argv_orch_hit(argv, orch_names):
    for i, raw in enumerate(argv):
        tok = str(raw).replace("\\", "/")
        if tok.endswith("registry.py"):
            rest = [str(x) for x in argv[i + 1 :]]
            if "--run" in rest:
                return "registry.py --run"
            if "--enforce" in rest:
                idx = rest.index("--enforce")
                tgt = rest[idx + 1] if idx + 1 < len(rest) else ""
                if os.path.basename(tgt) in orch_names:
                    return f"registry.py --enforce {os.path.basename(tgt)}"
            continue
        base = os.path.basename(tok)
        if base in orch_names:
            return base
    return None


def _entry_orch_hit(entry, orch_names):
    if "steps" in entry and isinstance(entry.get("steps"), list):
        for st in entry["steps"]:
            if isinstance(st, dict) and isinstance(st.get("argv"), list):
                hit = _argv_orch_hit(st["argv"], orch_names)
                if hit:
                    return hit
        return None
    cmd = str(entry.get("cmd") or "").strip()
    if cmd:
        return _argv_orch_hit(cmd.split(), orch_names)
    return None


def _check_entries(entries, orch_names, label):
    out: list[str] = []
    for key, raw in sorted(entries.items()):
        entry = raw if isinstance(raw, dict) else {"value": raw}
        if "parallel" in entry and not isinstance(entry["parallel"], bool):
            out.append(f"parallel.non_bool: {label}:{key} ({entry['parallel']!r})")
            continue
        hit = _entry_orch_hit(entry, orch_names)
        if hit and entry.get("parallel") is not False:
            out.append(f"parallel.entry_calls_orchestrator_not_serial: {label}:{key} -> {hit}")
    return out


def _load_facts_dict(root):
    p = knobs.repo_path("REFLECT_FACTS", root)
    if not p or not os.path.isfile(p):
        return {}
    try:
        data = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    facts = data.get("facts") if isinstance(data, dict) else None
    return facts if isinstance(facts, dict) else {}


def _check_orchestrator_gates(orchs):
    return [
        f"parallel.orchestrator_not_serial: {g['file']} (parallel={g.get('parallel')!r})"
        for g in orchs
        if g.get("parallel") is not False
    ]


def problems(root=None, *, orchestrators=None, rules=None, facts=None):
    """Return parallel-safety problems for orchestrator gates, rules, and facts."""
    base = root or gate.GATE_REPO
    if orchestrators is None:
        orchs, orch_names = _discover_orchestrators(base)
    else:
        orchs = list(orchestrators)
        orch_names = {os.path.basename(g["file"]) for g in orchs}
    probs = [str(p) for p in knobs.config_problems(base)]
    probs += _check_orchestrator_gates(orchs)
    rule_map = doc.facts_of_rules(base) if rules is None else rules
    probs += _check_entries(rule_map, orch_names, "rules")
    fact_map = _load_facts_dict(base) if facts is None else facts
    probs += _check_entries(fact_map, orch_names, "facts")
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
        "principle.leaf": {"steps": [{"argv": ["{python}", "zreflect/registry.py", "--enforce", "check_i18n.py"]}]},
    }
    return problems(gate.GATE_REPO, orchestrators=ok_g, rules=leaf_rule, facts={}) == []


def _selftest_detects_caller_and_non_bool():
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    bad_rule = {
        "principle.bad": {"steps": [{"argv": ["{python}", "zreflect/registry.py", "--enforce", "check_questions.py"]}]},
    }
    p1 = problems(gate.GATE_REPO, orchestrators=orchs, rules=bad_rule, facts={})
    if not any("parallel.entry_calls_orchestrator_not_serial" in p for p in p1):
        return False
    ok_rule = {
        "principle.ok": {
            "parallel": False,
            "steps": [{"argv": ["{python}", "zreflect/registry.py", "--enforce", "check_questions.py"]}],
        },
    }
    if problems(gate.GATE_REPO, orchestrators=orchs, rules=ok_rule, facts={}):
        return False
    bad_fact = {"f": {"value": "1", "steps": [{"argv": ["{python}", "-V"]}], "parallel": "false"}}
    p2 = problems(gate.GATE_REPO, orchestrators=orchs, rules={}, facts=bad_fact)
    return any("parallel.non_bool" in p for p in p2)


def _selftest_real_repo_ast():
    orchs, names = _discover_orchestrators(gate.GATE_REPO)
    return (
        {"check_facts_replay.py", "check_questions.py"} <= names
        and "check_i18n.py" not in names
        and all(g.get("parallel") is False for g in orchs)
        and problems(gate.GATE_REPO) == []
    )


def _cases():
    return [
        ("★ parallel.orchestrator_must_be_serial_leaf_ok", _selftest_detects_orchestrator_and_leaf),
        ("★ parallel.caller_and_non_bool_rejected", _selftest_detects_caller_and_non_bool),
        ("parallel.real_repo_clean_and_ast_accurate", _selftest_real_repo_ast),
    ]


GATE = meta(
    "Parallel safety gate",
    "orchestrator gates and entries invoking them must explicitly declare parallel=False",
    knobs=("REFLECT_FACTS", "REFLECT_LOCAL_DIR"),
    scopes=("zreflect/doc.py", "FACTS.json", "reflect-local/principles.json"),
)

if __name__ == "__main__":
    raise SystemExit(main_selftest_or(sys.argv[1:], "Parallel safety gate", _cases, run))
