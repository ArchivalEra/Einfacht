#!/usr/bin/env python3
"""Pure rank-0 AST declaration parser and directory discovery for `GATE` and `MODULE`."""
from __future__ import annotations

import ast
import os
import sys

MODULE = {"selftest": True, "layer": 0}

_GATE_KEYS = frozenset({
    "runs_at", "knobs", "optional", "parallel",
    "orchestrator", "reentrant", "changed_hook",
})
_MODULE_KEYS = frozenset({"selftest", "lang_invariant", "layer"})
_FORBIDDEN_IMPORTS = frozenset({
    "gate", "knobs", "i18n", "registry", "trust", "trust_core",
    "doc", "facts", "harness", "next", "steps", "runpy", "threading",
})


def _stem_and_desc(rel: str, tree: ast.Module) -> tuple[str, str]:
    stem = os.path.splitext(os.path.basename(rel))[0]
    doc = ast.get_docstring(tree) or ""
    first = next((line.strip() for line in doc.splitlines() if line.strip()), "")
    return stem, first


def _eval_literal_dict(node: ast.expr, attr: str) -> tuple[dict[str, object] | None, str | None]:
    if not isinstance(node, ast.Dict):
        return None, f"{attr} must be a literal dict"
    keys: list[str] = []
    seen: set[str] = set()
    for key_node in node.keys:
        if not (isinstance(key_node, ast.Constant) and isinstance(key_node.value, str)):
            return None, f"{attr} keys must be literal strings"
        if key_node.value in seen:
            return None, f"{attr} has duplicate key {key_node.value!r}"
        seen.add(key_node.value)
        keys.append(key_node.value)
    try:
        data = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return None, f"{attr} values must be Python literals"
    if not isinstance(data, dict):
        return None, f"{attr} must be a literal dict"
    return {k: data[k] for k in keys}, None


def _parse_str_seq(val: object, key: str) -> tuple[tuple[str, ...] | None, str | None]:
    if not isinstance(val, (tuple, list)):
        return None, f"GATE.{key} must be a tuple or list of non-empty strings"
    items: list[str] = []
    for item in val:
        if not isinstance(item, str) or not item.strip():
            return None, f"GATE.{key} entries must be non-empty strings"
        items.append(item)
    return tuple(items), None


def _check_keys(data: dict[str, object], allowed: frozenset[str], attr: str) -> str | None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        return f"{attr} has unknown keys: {', '.join(unknown)}"
    return None


def _parse_optional_bool(data: dict[str, object], key: str, default: bool) -> tuple[bool | None, str | None]:
    val = data.get(key, default)
    if not isinstance(val, bool):
        return None, f"{key} must be a strict bool"
    return val, None


def _parse_optional_layer(data: dict[str, object]) -> tuple[int | None, str | None]:
    if "layer" not in data:
        return None, None
    val = data["layer"]
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        return None, "MODULE.layer must be a non-negative int"
    return val, None


def _parse_gate_bools(data: dict[str, object]) -> tuple[dict[str, bool] | None, str | None]:
    out: dict[str, bool] = {}
    for key in ("optional", "orchestrator", "reentrant", "changed_hook"):
        val, err = _parse_optional_bool(data, key, False)
        if err or val is None:
            return None, f"GATE.{err}"
        out[key] = val
    return out, None


def _validate_gate(
    data: dict[str, object],
    rel: str,
    stem: str,
    desc: str,
) -> tuple[dict[str, object] | None, str | None]:
    err = _check_keys(data, _GATE_KEYS, "GATE")
    if err:
        return None, err
    runs_at = data.get("runs_at", "commit")
    if not isinstance(runs_at, str) or not runs_at.strip():
        return None, "GATE.runs_at must be a non-empty string"
    knobs_val, err = _parse_str_seq(data.get("knobs", ()), "knobs")
    if err:
        return None, err
    flags, err = _parse_gate_bools(data)
    if err or flags is None:
        return None, err
    parallel = data.get("parallel")
    if parallel is not None and not isinstance(parallel, bool):
        return None, "GATE.parallel must be a strict bool or None"
    return {
        "file": rel,
        "name": stem,
        "desc": desc,
        "runs_at": runs_at,
        "knobs": knobs_val,
        "parallel": parallel,
        **flags,
    }, None


def _validate_module(
    data: dict[str, object],
    rel: str,
    stem: str,
    desc: str,
) -> tuple[dict[str, object] | None, str | None]:
    err = _check_keys(data, _MODULE_KEYS, "MODULE")
    if err:
        return None, err
    selftest, err = _parse_optional_bool(data, "selftest", True)
    if err:
        return None, f"MODULE.{err}"
    if selftest is not True:
        return None, "MODULE.selftest must be True"
    lang_inv, err = _parse_optional_bool(data, "lang_invariant", False)
    if err:
        return None, f"MODULE.{err}"
    layer, err = _parse_optional_layer(data)
    if err:
        return None, err
    return {
        "file": rel,
        "name": stem,
        "desc": desc,
        "selftest": True,
        "lang_invariant": lang_inv,
        "layer": layer,
    }, None


def _decl_match(node: ast.stmt, attr: str) -> tuple[ast.expr | None, str | None]:
    if isinstance(node, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == attr for t in node.targets
    ):
        if len(node.targets) != 1:
            return None, f"{attr} must be a single-target assignment"
        return node.value, None
    if (
        isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == attr
    ):
        return None, f"{attr} must be a plain literal dict assignment"
    return None, None


def _find_decl_value(tree: ast.Module, attr: str) -> tuple[ast.expr | None, str | None]:
    found: list[ast.expr] = []
    for node in tree.body:
        val, err = _decl_match(node, attr)
        if err:
            return None, err
        if val is not None:
            found.append(val)
    if not found:
        return None, None
    if len(found) > 1:
        return None, f"duplicate {attr} declaration"
    return found[0], None


def _parse_decl(
    tree: ast.Module,
    attr: str,
    rel: str,
    stem: str,
    desc: str,
) -> tuple[dict[str, object] | None, str | None]:
    val_node, err = _find_decl_value(tree, attr)
    if err or val_node is None:
        return None, err
    data, err = _eval_literal_dict(val_node, attr)
    if err or data is None:
        return None, err
    if attr == "GATE":
        return _validate_gate(data, rel, stem, desc)
    return _validate_module(data, rel, stem, desc)


def _parse_file_diag(
    path: str,
    rel: str,
) -> tuple[dict[str, object] | None, dict[str, object] | None, ast.Module | None, list[str]]:
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, ValueError) as exc:
        return None, None, None, [f"{rel}: {type(exc).__name__}: {exc}"]
    stem, desc = _stem_and_desc(rel, tree)
    errors: list[str] = []
    gate_decl, g_err = _parse_decl(tree, "GATE", rel, stem, desc)
    if g_err:
        errors.append(f"{rel}: {g_err}")
    mod_decl, m_err = _parse_decl(tree, "MODULE", rel, stem, desc)
    if m_err:
        errors.append(f"{rel}: {m_err}")
    return gate_decl, mod_decl, tree, errors


def _expr_has_selftest_flag(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Constant) and expr.value == "--selftest":
        return True
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return any(isinstance(elt, ast.Constant) and elt.value == "--selftest" for elt in expr.elts)
    return False


def _is_selftest_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name):
        return func.id in ("main_selftest_or", "_selftest")
    if isinstance(func, ast.Attribute):
        return func.attr in ("main_selftest_or", "_selftest")
    return False


def has_selftest_ast(tree: ast.Module | None) -> bool:
    """Return True when `tree` dispatches `--selftest` via a compare branch or calls `main_selftest_or`/`_selftest`."""
    if tree is None:
        return False
    for node in ast.walk(tree):
        if _is_selftest_call(node):
            return True
        if isinstance(node, ast.Compare) and (
            _expr_has_selftest_flag(node.left)
            or any(_expr_has_selftest_flag(comp) for comp in node.comparators)
        ):
            return True
    return False


def parse_file(
    path: str,
    rel: str,
) -> tuple[dict[str, object] | None, dict[str, object] | None, ast.Module | None]:
    """Parse `GATE` and `MODULE` literal dicts from `path`; return `(gate_decl, mod_decl, tree)`."""
    gate_decl, mod_decl, tree, _errors = _parse_file_diag(path, rel)
    return gate_decl, mod_decl, tree


def top_decl_names(path: str) -> set[str]:
    """Return top-level `Assign`/`AnnAssign` variable target names declared in `path`."""
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return set()
    out: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            out.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            out.add(stmt.target.id)
    return out


def file_has_selftest(path: str) -> bool:
    """Return True when `path` parses as Python and exposes a `--selftest` dispatch."""
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return False
    return has_selftest_ast(tree)


def is_gate_file(path: str) -> bool:
    """Return True when `path` declares a valid top-level literal `GATE = {...}` dict."""
    gate_decl, _mod_decl, _tree = parse_file(path, os.path.basename(path))
    return gate_decl is not None


def is_gate_candidate(
    filename: str,
    *,
    extra_gates: set[str] | frozenset[str] | tuple[str, ...] = (),
) -> bool:
    """Return True when `filename` matches gate naming conventions or `extra_gates`."""
    base = os.path.basename(filename)
    return (
        (base.startswith("check_") and base.endswith(".py"))
        or base == "doctor.py"
        or base in extra_gates
    )


def discover_plugins(local_dir: str, local_prefix: str | None = None) -> list[str]:
    """Discover non-gate `.py` scripts in `local_dir` exposing `--selftest`."""
    if not os.path.isdir(local_dir):
        return []
    prefix = (
        local_prefix
        if local_prefix is not None
        else os.path.basename(os.path.normpath(local_dir))
    )
    try:
        names = sorted(os.listdir(local_dir))
    except OSError:
        return []
    out: list[str] = []
    for fn in names:
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        rel = f"{prefix}/{fn}"
        g_decl, _m_decl, tree, _errs = _parse_file_diag(os.path.join(local_dir, fn), rel)
        if g_decl is None and has_selftest_ast(tree):
            out.append(rel)
    return out


def _record_module(
    m_decl: dict[str, object] | None,
    g_decl: dict[str, object] | None,
    rel: str,
    tree: ast.Module | None,
    res: dict[str, list],
) -> None:
    if m_decl is not None:
        res["mods"].append(m_decl)
        target = "st_ok" if has_selftest_ast(tree) else "st_miss"
        res[target].append(rel)
    elif g_decl is None:
        res["undecl"].append(rel)


def _is_exempt_module(
    fn: str,
    exempt_modules: set[str] | frozenset[str] | tuple[str, ...],
) -> bool:
    return fn in exempt_modules or os.path.splitext(fn)[0] in exempt_modules


def discover_dir(
    dir_path: str,
    prefix: str,
    *,
    check_modules: bool = False,
    exempt_modules: set[str] | frozenset[str] | tuple[str, ...] = (),
    extra_gates: set[str] | frozenset[str] | tuple[str, ...] = (),
) -> dict[str, list]:
    """Discover gates and modules under `dir_path`, sorted deterministically by filename.

    Returns dict with keys `gs`, `missing`, `mods`, `st_ok`, `st_miss`, `undecl`, and `errors`.
    Files not ending in `.py` or equal to `__init__.py` are skipped.
    Invalid `GATE` / `MODULE` declarations fail closed (omitted from `gs`/`mods`) and record
    diagnostics in `errors`; gate candidates without a valid `GATE` land in `missing`.
    """
    res: dict[str, list] = {
        "gs": [],
        "missing": [],
        "mods": [],
        "st_ok": [],
        "st_miss": [],
        "undecl": [],
        "errors": [],
    }
    try:
        names = sorted(os.listdir(dir_path))
    except OSError:
        return res
    for fn in names:
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        rel = f"{prefix}/{fn}"
        g_decl, m_decl, tree, errors = _parse_file_diag(os.path.join(dir_path, fn), rel)
        res["errors"].extend(errors)
        if g_decl is not None:
            res["gs"].append(g_decl)
        elif is_gate_candidate(fn, extra_gates=extra_gates):
            res["missing"].append(rel)
        if check_modules and not _is_exempt_module(fn, exempt_modules):
            _record_module(m_decl, g_decl, rel, tree, res)
    return res


def discover_all(
    zdir: str,
    local_dir: str | None = None,
    local_prefix: str | None = None,
    *,
    exempt_modules: set[str] | frozenset[str] | tuple[str, ...] = (),
    extra_gates: set[str] | frozenset[str] | tuple[str, ...] = (),
) -> dict[str, list]:
    """Combine `discover_dir(zdir, 'zreflect', check_modules=True)` with optional `local_dir`."""
    res = discover_dir(
        zdir,
        "zreflect",
        check_modules=True,
        exempt_modules=exempt_modules,
        extra_gates=extra_gates,
    )
    if local_dir is not None and os.path.isdir(local_dir):
        eff_prefix = (
            local_prefix
            if local_prefix is not None
            else os.path.basename(os.path.normpath(local_dir))
        )
        local_res = discover_dir(
            local_dir,
            eff_prefix,
            check_modules=False,
            extra_gates=extra_gates,
        )
        res["gs"].extend(local_res["gs"])
        res["missing"].extend(local_res["missing"])
        res["errors"].extend(local_res["errors"])
    return res


def _write(base: str, name: str, text: str) -> str:
    path = os.path.join(base, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _test_valid_gates(tmp: str) -> bool:
    p_min = _write(tmp, "check_min.py", '"""\n  Minimal gate doc  \n\nBody.\n"""\nGATE = {}\n')
    g_min, m_min, _ = parse_file(p_min, "zreflect/check_min.py")
    p_full = _write(
        tmp,
        "check_full.py",
        'GATE = {"runs_at": "start-of-work", "knobs": ["K"], '
        '"optional": True, "parallel": False, '
        '"orchestrator": True, "reentrant": True, "changed_hook": True}\n',
    )
    g_full, _, _ = parse_file(p_full, "zreflect/check_full.py")
    return (
        m_min is None
        and g_min == {
            "file": "zreflect/check_min.py",
            "name": "check_min",
            "desc": "Minimal gate doc",
            "runs_at": "commit",
            "knobs": (),
            "optional": False,
            "parallel": None,
            "orchestrator": False,
            "reentrant": False,
            "changed_hook": False,
        }
        and g_full == {
            "file": "zreflect/check_full.py",
            "name": "check_full",
            "desc": "",
            "runs_at": "start-of-work",
            "knobs": ("K",),
            "optional": True,
            "parallel": False,
            "orchestrator": True,
            "reentrant": True,
            "changed_hook": True,
        }
    )


def _test_invalid_gates(tmp: str) -> bool:
    bad_sources = [
        'GATE = meta("a", "b")\n',
        'GATE = {"off_reason": "legacy"}\n',
        'GATE = {"name_dependent": True}\n',
        'GATE = {"name": "override"}\n',
        'GATE = {"desc": "override"}\n',
        'GATE = {"parallel": "true"}\n',
        'GATE = {"optional": 1}\n',
        'GATE = {"orchestrator": "yes"}\n',
        'GATE = {"reentrant": 1}\n',
        'GATE = {"changed_hook": None}\n',
        'GATE = {"runs_at": ""}\n',
        'GATE = {"runs_at": "   "}\n',
        'GATE = {"knobs": "K"}\n',
        'GATE = {"knobs": [""]}\n',
        'GATE = {"knobs": [1]}\n',
        'GATE = {"scopes": [1]}\n',
        'GATE = {"optional": FLAG}\n',
        'GATE = {"optional": True, "optional": False}\n',
        "GATE = {}\nGATE = {}\n",
        "GATE: dict = {}\n",
    ]
    for idx, src in enumerate(bad_sources):
        path = _write(tmp, f"check_bad_{idx}.py", src)
        g_decl, _, _, errs = _parse_file_diag(path, f"zreflect/check_bad_{idx}.py")
        if g_decl is not None or not errs:
            return False
    return True


def _test_module_decls(tmp: str) -> bool:
    p_ok = _write(
        tmp,
        "mod_ok.py",
        '"""Mod desc."""\nMODULE = {"selftest": True, "lang_invariant": True, "layer": 0}\n',
    )
    p_def = _write(tmp, "mod_def.py", "MODULE = {}\n")
    _, m_ok, _ = parse_file(p_ok, "zreflect/mod_ok.py")
    _, m_def, _ = parse_file(p_def, "zreflect/mod_def.py")
    bad_mods = [
        'MODULE = module_meta("a", "b")\n',
        'MODULE = {"name": "x"}\n',
        'MODULE = {"selftest": 1}\n',
        'MODULE = {"selftest": "true"}\n',
        'MODULE = {"selftest": False}\n',
        'MODULE = {"lang_invariant": "yes"}\n',
        'MODULE = {"layer": True}\n',
        'MODULE = {"layer": -1}\n',
        'MODULE = {"layer": "0"}\n',
        'MODULE = {"layer": None}\n',
    ]
    bad_ok = all(
        parse_file(_write(tmp, f"m_bad_{i}.py", src), f"zreflect/m_bad_{i}.py")[1] is None
        for i, src in enumerate(bad_mods)
    )
    return (
        m_ok == {
            "file": "zreflect/mod_ok.py",
            "name": "mod_ok",
            "desc": "Mod desc.",
            "selftest": True,
            "lang_invariant": True,
            "layer": 0,
        }
        and m_def == {
            "file": "zreflect/mod_def.py",
            "name": "mod_def",
            "desc": "",
            "selftest": True,
            "lang_invariant": False,
            "layer": None,
        }
        and bad_ok
    )


def _test_discover_and_all(tmp: str) -> bool:
    zdir = os.path.join(tmp, "zreflect")
    ldir = os.path.join(tmp, "custom-local")
    os.makedirs(zdir)
    os.makedirs(ldir)
    _write(zdir, "__init__.py", "")
    _write(zdir, "_helper.py", "")
    _write(zdir, "measure_skip.py", "")
    _write(zdir, "check_ok.py", "GATE = {}\n")
    _write(zdir, "check_bad.py", 'GATE = {"optional": 1}\n')
    _write(zdir, "check_bare.py", "")
    _write(zdir, "doctor.py", "")
    _write(zdir, "mod_ok.py", 'MODULE = {"selftest": True}\nimport sys\nif "--selftest" in sys.argv:\n    pass\n')
    _write(zdir, "mod_dead.py", 'MODULE = {"selftest": True}\nFLAG = "--selftest"\n')
    _write(zdir, "mod_miss.py", 'MODULE = {"selftest": True}\n')
    _write(zdir, "mod_off.py", 'MODULE = {"selftest": False}\n')
    _write(zdir, "stray.py", "")
    _write(ldir, "check_local.py", "GATE = {}\n")
    _write(ldir, "local_helper.py", "")
    res = discover_all(zdir, ldir, exempt_modules=("measure_skip",))
    return (
        [g["file"] for g in res["gs"]] == ["zreflect/check_ok.py", "custom-local/check_local.py"]
        and res["missing"] == ["zreflect/check_bad.py", "zreflect/check_bare.py", "zreflect/doctor.py"]
        and [m["file"] for m in res["mods"]] == [
            "zreflect/mod_dead.py",
            "zreflect/mod_miss.py",
            "zreflect/mod_ok.py",
        ]
        and res["st_ok"] == ["zreflect/mod_ok.py"]
        and res["st_miss"] == ["zreflect/mod_dead.py", "zreflect/mod_miss.py"]
        and res["undecl"] == [
            "zreflect/_helper.py",
            "zreflect/check_bad.py",
            "zreflect/check_bare.py",
            "zreflect/doctor.py",
            "zreflect/mod_off.py",
            "zreflect/stray.py",
        ]
        and len(res["errors"]) == 2
        and any("zreflect/check_bad.py" in str(e) for e in res["errors"])
        and any("zreflect/mod_off.py" in str(e) for e in res["errors"])
    )


def _test_decl_and_plugin_helpers(tmp: str) -> bool:
    pdir = os.path.join(tmp, "hooks-x")
    os.makedirs(pdir)
    p_decl = _write(pdir, "decls.py", "A = 1\nB: int = 2\nC = D = 3\ndef f():\n    Z = 9\n")
    p_st = _write(pdir, "plugin_ok.py", 'import sys\nif "--selftest" in sys.argv:\n    pass\n')
    p_gate = _write(pdir, "check_g.py", 'GATE = {}\nimport sys\nif "--selftest" in sys.argv:\n    pass\n')
    p_no = _write(pdir, "plain.py", "X = 1\n")
    p_bin = os.path.join(pdir, "bin.py")
    with open(p_bin, "wb") as fh:
        fh.write(b"\xff\xfe\xfd")
    return (
        top_decl_names(p_decl) == {"A", "B", "C", "D"}
        and top_decl_names(os.path.join(pdir, "missing.py")) == set()
        and file_has_selftest(p_st)
        and file_has_selftest(p_gate)
        and not file_has_selftest(p_no)
        and not file_has_selftest(p_bin)
        and is_gate_candidate("a/b/check_x.py")
        and is_gate_candidate("doctor.py")
        and not is_gate_candidate("check_notes.md")
        and is_gate_candidate("audit.py", extra_gates=("audit.py",))
        and discover_plugins(pdir) == ["hooks-x/plugin_ok.py"]
        and discover_plugins(pdir, "alt") == ["alt/plugin_ok.py"]
    )


def _test_is_gate_file(tmp: str) -> bool:
    p_yes = _write(tmp, "yes.py", "GATE = {}\n")
    p_no = _write(tmp, "no.py", "MODULE = {}\n")
    p_call = _write(tmp, "call.py", 'GATE = meta("a", "b")\n')
    p_bad = _write(tmp, "bad.py", 'GATE = {"parallel": "true"}\n')
    p_nul = os.path.join(tmp, "nul.py")
    p_bin = os.path.join(tmp, "bin.py")
    open(p_nul, "wb").write(b"GATE = {}\x00\n")
    open(p_bin, "wb").write(b"\xff\xfe\xfd")
    return (
        is_gate_file(p_yes)
        and not is_gate_file(p_no)
        and not is_gate_file(p_call)
        and not is_gate_file(p_bad)
        and not is_gate_file(p_nul)
        and not is_gate_file(p_bin)
        and not is_gate_file(os.path.join(tmp, "missing.py"))
    )


def _test_zero_suite_imports() -> bool:
    with open(os.path.abspath(__file__), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name.split(".")[0] in _FORBIDDEN_IMPORTS for a in node.names):
                return False
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.split(".")[0] in _FORBIDDEN_IMPORTS
        ):
            return False
    return True


def _selftest() -> int:
    import tempfile  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        cases = [
            ("meta.valid_gates_and_docline", _test_valid_gates(tmp)),
            ("meta.reject_invalid_gates", _test_invalid_gates(tmp)),
            ("meta.module_decl_validation", _test_module_decls(tmp)),
            ("meta.discover_dir_and_all", _test_discover_and_all(tmp)),
            ("meta.decl_and_plugin_helpers", _test_decl_and_plugin_helpers(tmp)),
            ("meta.is_gate_file_semantics", _test_is_gate_file(tmp)),
            ("meta.zero_suite_imports", _test_zero_suite_imports()),
        ]
    passed = 0
    failed = 0
    for name, ok in cases:
        if ok:
            print(f"PASS | {name}")
            passed += 1
        else:
            print(f"fail | {name}")
            failed += 1
    print(f"=== {passed} PASS / {failed} FAIL ===")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting `--selftest`."""
    args = sys.argv[1:] if argv is None else argv
    if args == ["--selftest"]:
        return _selftest()
    print("usage: meta.py --selftest", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
