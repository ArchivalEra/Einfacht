#!/usr/bin/env python3
"""Repo-wide `steps` block discovery, shape check, and duplicate `(argv, rc)` gate."""
from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import doc  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import steps as steps_mod  # noqa: E402

_SKIP_DIRS = frozenset({".git", "__pycache__", ".mypy_cache", ".ruff_cache", ".venv", "node_modules"})
_PY_TOKENS = frozenset({"python", "python3", "{python}"})


def _norm_step(st):
    argv = st.get("argv") if isinstance(st, dict) else None
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
        return None
    rc = st.get("rc", 0)
    if isinstance(rc, bool) or not isinstance(rc, int) or not (0 <= rc <= 255):
        return None
    head = "<python>" if argv[0] in _PY_TOKENS else argv[0]
    return (head, *argv[1:], rc)


def _walk_json_steps(obj, owner, out):
    if isinstance(obj, dict):
        label = str(obj["id"]) if isinstance(obj.get("id"), str) and obj["id"] else None
        cur = f"{owner}:{label}" if (label and not owner.endswith(f":{label}")) else owner
        for key, val in sorted(obj.items()):
            child = f"{cur}:{key}" if cur else str(key)
            if key == "steps" and isinstance(val, list):
                out.append((child, val))
            else:
                _walk_json_steps(val, child, out)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj, 1):
            _walk_json_steps(item, f"{owner}[{idx}]", out)


def _is_history_path(rel, base):
    hist = knobs.get_optional("REFLECT_HISTORY", base)
    if not hist:
        return False
    norm_hist = hist.replace("\\", "/").strip("/")
    return rel == norm_hist or rel.startswith(norm_hist + "/")


def _iter_repo_files(base):
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fname in sorted(filenames):
            full = os.path.join(dirpath, fname)
            if os.path.islink(full):
                continue
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            if not _is_history_path(rel, base) and fname.endswith((".json", ".md")):
                yield rel, full


def _rel_or_none(path, base):
    if not path:
        return None
    try:
        return os.path.relpath(path, base).replace(os.sep, "/")
    except ValueError:
        return None


def _core_json_rels(base):
    rels = {knobs.CONFIG_NAME}
    for key in ("REFLECT_FACTS", "REFLECT_PRINCIPLES", "REFLECT_STEPS"):
        rel = _rel_or_none(knobs.repo_path(key, base), base)
        if rel:
            rels.add(rel)
    return rels


def _extract_json_blocks(rel, data, steps_rel, blocks):
    if isinstance(data, dict) and rel == knobs.CONFIG_NAME and isinstance(data.get(knobs.GATES_KNOB), list):
        blocks.append((f"{rel}:{knobs.GATES_KNOB}", data[knobs.GATES_KNOB]))
    if isinstance(data, dict) and rel == steps_rel and isinstance(data.get("fields"), dict):
        for fname, fsteps in sorted(data["fields"].items()):
            if isinstance(fsteps, list):
                blocks.append((f"{rel}:fields:{fname}", fsteps))
        return
    _walk_json_steps(data, rel, blocks)


def _scan_json_file(rel, full, core_rels, steps_rel, blocks, errs):
    try:
        with open(full, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        if rel in core_rels:
            errs.append(f"duplicate.unreadable: {rel} ({exc})")
        return
    if not isinstance(data, (dict, list)):
        if rel in core_rels:
            errs.append(f"duplicate.unreadable: {rel} (expected JSON object or list)")
        return
    _extract_json_blocks(rel, data, steps_rel, blocks)


def _scan_md_header(rel, full, blocks):
    try:
        with open(full, encoding="utf-8") as fh:
            txt = fh.read()
    except (OSError, UnicodeDecodeError):
        return
    if not txt.startswith(doc.JSON_HDR_OPEN):
        return
    meta, _body, err = doc.parse_question_record(txt)
    if not err and isinstance(meta, dict):
        _walk_json_steps(meta, rel, blocks)


def _append_rule_blocks(base, prin_rel, rules, blocks):
    if rules is not None:
        for key, raw in sorted(rules.items()):
            if isinstance(raw, dict) and "steps" in raw:
                blocks.append((f"rules:{key}:steps", raw["steps"]))
        return
    has_prin = bool(prin_rel and os.path.isfile(os.path.join(base, prin_rel)))
    seen_ids = set()
    if has_prin and prin_rel is not None:
        seen_ids = {b[0].rsplit(":", 2)[-2] for b in blocks if b[0].startswith(prin_rel)}
    for r in doc.RULES:
        if r.steps and r.id not in seen_ids:
            blocks.append((f"rules:{r.id}:steps", list(r.steps)))


def _append_fact_blocks(facts, blocks):
    if facts is None:
        return
    for key, raw in sorted(facts.items()):
        if isinstance(raw, dict) and "steps" in raw:
            blocks.append((f"facts:{key}:steps", raw["steps"]))


def discover_steps_blocks(root=None, *, rules=None, facts=None):
    """Discover all `steps` blocks across repo JSON files, byte-0 JSON Markdown headers, and `doc.RULES`."""
    base = root or knobs.repo_root()
    blocks: list[tuple[str, list]] = []
    errs: list[str] = []
    core_rels = _core_json_rels(base)
    facts_rel = _rel_or_none(knobs.repo_path("REFLECT_FACTS", base), base)
    prin_rel = _rel_or_none(knobs.repo_path("REFLECT_PRINCIPLES", base), base)
    steps_rel = _rel_or_none(knobs.repo_path("REFLECT_STEPS", base), base)
    for rel, full in _iter_repo_files(base):
        if (facts is not None and rel == facts_rel) or (rules is not None and rel == prin_rel):
            continue
        if rel.endswith(".json"):
            _scan_json_file(rel, full, core_rels, steps_rel, blocks, errs)
        else:
            _scan_md_header(rel, full, blocks)
    _append_rule_blocks(base, prin_rel, rules, blocks)
    _append_fact_blocks(facts, blocks)
    return blocks, errs


def _check_block_shape(owner, raw_steps, base, fields, steps_file):
    if not isinstance(raw_steps, list):
        return [f"duplicate.steps_error: {owner} (expected list, got {type(raw_steps).__name__})"]
    errs = list(steps_mod.step_shape_problems(raw_steps, root=base, config=fields, steps_file=steps_file))
    for st in raw_steps:
        if isinstance(st, dict) and isinstance(st.get("argv"), list):
            _, hook_errs = steps_mod.step_hook_argvs(st, config=fields, steps_file=steps_file)
            errs.extend(hook_errs)
    return [f"duplicate.steps_error: {owner} ({err})" for err in errs]


def _check_duplicates(blocks):
    seen: dict[tuple[object, ...], str] = {}
    out: list[str] = []
    for owner, raw_steps in blocks:
        if not isinstance(raw_steps, list):
            continue
        for idx, st in enumerate(raw_steps, 1):
            key = _norm_step(st)
            if key is None:
                continue
            loc = f"{owner}[{idx}]"
            if key in seen:
                cmd = " ".join(st["argv"])
                rc = st.get("rc", 0)
                rc_note = f" (rc={rc})" if rc != 0 else ""
                out.append(f"duplicate.step_argv: {loc} duplicates {seen[key]} ({cmd}{rc_note})")
            else:
                seen[key] = loc
    return out


def problems(root=None, *, rules=None, facts=None):
    """Return unreadable-config, step-shape, and duplicate `(argv, rc)` problems across all repo `steps` blocks."""
    base = root or knobs.repo_root()
    probs = [str(p) for p in knobs.config_problems(base)]
    blocks, scan_errs = discover_steps_blocks(base, rules=rules, facts=facts)
    probs.extend(scan_errs)
    steps_file = knobs.get("REFLECT_STEPS", base)
    fields, cfg_errs = steps_mod.load_config(root=base, steps_file=steps_file)
    if cfg_errs or fields is None:
        probs.append(f"duplicate.steps_error: {steps_file} ({'; '.join(cfg_errs) or 'invalid steps.json'})")
    else:
        for owner, raw_steps in blocks:
            probs.extend(_check_block_shape(owner, raw_steps, base, fields, steps_file))
    probs.extend(_check_duplicates(blocks))
    return probs


def run(argv):
    _ = argv
    probs = problems(knobs.repo_root())
    return i18n.finish("Duplicate steps gate", probs, "duplicate_steps=ok")


def _selftest_discovers_across_repo():
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "custom"))
        os.makedirs(os.path.join(td, "notes"))
        os.makedirs(os.path.join(td, "reflect-local"))
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            json.dump({"REFLECT_GATES": [{"argv": ["python3", "zreflect/check_a.py"]}]}, fh)
        with open(os.path.join(td, "reflect-local", "principles.json"), "w", encoding="utf-8") as fh:
            json.dump([{"id": "p1", "steps": [{"argv": ["python3", "zreflect/check_p.py"]}]}], fh)
        with open(os.path.join(td, "custom", "extra.json"), "w", encoding="utf-8") as fh:
            json.dump({"steps": [{"argv": ["{python}", "zreflect/check_a.py"], "continue": True}]}, fh)
        with open(os.path.join(td, "notes", "item.md"), "w", encoding="utf-8") as fh:
            fh.write('```json\n{"steps": [{"argv": ["python", "zreflect/check_a.py"]}]}\n```\n# note\n')
        probs = problems(td, facts={})
        dups = [p for p in probs if p.startswith("duplicate.step_argv:")]
        unreadable = [p for p in probs if p.startswith("duplicate.unreadable:")]
        return len(dups) == 2 and not unreadable


def _selftest_distinct_rc_and_history_ignored():
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            json.dump({"REFLECT_GATES": [
                {"argv": ["python3", "scripts/probe.py"], "rc": 0},
                {"argv": ["python3", "scripts/probe.py"], "rc": 1},
            ]}, fh)
        with open(os.path.join(td, "HISTORY.md"), "w", encoding="utf-8") as fh:
            fh.write('```json\n{"steps": [{"argv": ["python3", "scripts/probe.py"]}]}\n```\n')
        return problems(td, rules={}, facts={}) == []


def _selftest_non_bool_and_corrupt_json():
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_GATES": [{"argv": ["{python}", "a.py"], "continue": "bad"}]}\n')
        with open(os.path.join(td, "FACTS.json"), "w", encoding="utf-8") as fh:
            fh.write("{bad json")
        probs = problems(td, rules={})
        return (
            any("continue" in p or "config_invalid_value" in p for p in probs)
            and any(p.startswith("duplicate.unreadable:") and "FACTS.json" in p for p in probs)
        )


def _selftest_malformed_steps_reported():
    with tempfile.TemporaryDirectory() as td:
        probs = problems(td, rules={
            "bad.nonlist": {"steps": "not-a-list"},
            "bad.item": {"steps": ["not-a-dict"]},
        }, facts={})
        return (
            any("bad.nonlist" in p and "duplicate.steps_error:" in p for p in probs)
            and any("bad.item" in p and "duplicate.steps_error:" in p for p in probs)
        )


def _selftest_no_parallel_tokens():
    mod = sys.modules[__name__]
    return all(
        not hasattr(mod, name)
        for name in ("_ORCH_CALL_NAMES", "_is_orchestrator_ast", "_discover_orchestrators", "_check_orchestrator_bools")
    )


def _cases():
    return [
        ("★ duplicate.discovers_across_repo", _selftest_discovers_across_repo),
        ("★ duplicate.distinct_rc_and_history_ignored", _selftest_distinct_rc_and_history_ignored),
        ("★ duplicate.non_bool_and_corrupt_json", _selftest_non_bool_and_corrupt_json),
        ("★ duplicate.malformed_steps_reported", _selftest_malformed_steps_reported),
        ("duplicate.no_parallel_tokens", _selftest_no_parallel_tokens),
    ]


if __name__ == "__main__":
    raise SystemExit(i18n.main_selftest_or(sys.argv[1:], "Duplicate steps gate", _cases, run))
