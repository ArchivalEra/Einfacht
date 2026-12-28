#!/usr/bin/env python3
"""Module-level snapshot aliasing gate.

Guards against mutable global snapshots in ``zreflect/*.py``:
``from gate import GATE_REPO`` freezes a value copy at import time, and
top-level derived assignments such as ``OUT = repo("L.json")`` freeze its
derived value. Import the module and read the attribute on demand instead.

Boundaries:
  - Static AST analysis flags risk shapes without proving runtime reassignment.
  - Assignments outside the scan surface (``REFLECT_SNAPSHOT_ROOT``, defaulting
    to ``gate.zdir()``) are invisible.
"""
from __future__ import annotations

import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate  # noqa: E402
import knobs  # noqa: E402
from gate import fatal, finish, main_selftest_or  # noqa: E402
from i18n import M  # noqa: E402

KNOB = "REFLECT_SNAPSHOT_ROOT"


def _module_level_assigns(tree):
    """Names assigned at module top level (`NAME = ...` / `NAME: T = ...`)."""
    return {name for node in tree.body
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            for name in _target_names(node)}


def _import_aliases(trees):
    """`import <mod> as <alias>` => `{alias: mod}` (the alias also points at that module)."""
    aliases = {}
    for _m, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        aliases[a.asname] = a.name
    return aliases


def _assign_targets(node):
    """All targets written by an assignment-like node (`Assign` / `AnnAssign` / `AugAssign`)."""
    if isinstance(node, ast.Assign):
        return node.targets
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return [node.target]
    return []


def _attribute_mutations(tree, aliases):
    """Shape 1: `<src_mod>.<name> = ...` or `<alias>.<name> = ...`."""
    out = set()
    for node in ast.walk(tree):
        for t in _assign_targets(node):
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                owner = t.value.id
                out.add((aliases.get(owner, owner), t.attr))
    return out


def _module_global_mutations(tree, module):
    """Shape 2: the module itself reassigns via `global NAME` (rewrite within the same module)."""
    globs = _globals_of(tree)
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AugAssign)):
            continue
        for t in _assign_targets(node):
            if isinstance(t, ast.Name) and t.id in globs:
                out.add((module, t.id))
    return out


_MUTATING_METHODS = frozenset({
    "append", "extend", "insert", "pop", "clear", "update",
    "setdefault", "add", "remove", "discard", "sort", "reverse",
})


def _root_target(node, module, aliases):
    cur = node
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    if isinstance(cur, ast.Attribute) and isinstance(cur.value, ast.Name):
        return (aliases.get(cur.value.id, cur.value.id), cur.attr)
    if isinstance(cur, ast.Name):
        return (module, cur.id)
    return None


def _inplace_mutations(tree, module, aliases):
    """Shape 3: `DICT[k] = v`, `del DICT[k]`, or `LIST.append(...)` / `.update(...)`."""
    out = set()
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Delete) else _assign_targets(node)
        for t in targets:
            pair = _root_target(t, module, aliases) if isinstance(t, ast.Subscript) else None
            if pair is not None:
                out.add(pair)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            pair = (_root_target(node.func.value, module, aliases)
                    if node.func.attr in _MUTATING_METHODS else None)
            if pair is not None:
                out.add(pair)
    return out


def _mutated_globals(trees):
    """Index the `(module, name)` pairs that others assign or mutate in-place at runtime."""
    aliases = _import_aliases(trees)
    out = set()
    for module, tree in trees.items():
        out |= _attribute_mutations(tree, aliases)
        out |= _module_global_mutations(tree, module)
        out |= _inplace_mutations(tree, module, aliases)
    return out


def _globals_of(tree):
    """All names covered by `global <name>` declarations in this module."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            out.update(node.names)
    return out


def _functions_reading(src_tree, name):
    """Top-level function names in `src_mod` that transitively read `name`.

    The reader set is a fixed point: a function that directly loads `name`, or
    whose calls include a known reader, is added until no more appear. This
    catches wrappers such as `OUT = a()` where `a()` calls `repo()`.
    """
    defs = {}
    for node in src_tree.body:
        if isinstance(node, ast.FunctionDef):
            calls = {getattr(c.func, "id", None) or getattr(c.func, "attr", None)
                     for c in ast.walk(node) if isinstance(c, ast.Call)}
            reads = any(isinstance(n, ast.Name) and n.id == name
                        and isinstance(n.ctx, ast.Load)
                        for n in ast.walk(node))
            defs[node.name] = (reads, calls - {None})
    readers = {f for f, (reads, _c) in defs.items() if reads}
    changed = True
    while changed:
        changed = False
        for f, (_reads, calls) in defs.items():
            if f not in readers and (calls & readers):
                readers.add(f)
                changed = True
    return readers


def _calls_outside_lambda(node):
    """Call nodes inside `node` that are **not within a lambda body** (lambda bodies evaluate lazily).

    ⚠️ `node` **itself** must be counted: in `OUT = repo("L")` the `node.value`
    is itself a Call -- walking only children misses it (measured: derived
    detection completely dead).
    """
    out: list[ast.Call] = []
    def walk(n):
        if isinstance(n, ast.Call):
            out.append(n)
        for child in ast.iter_child_nodes(n):
            if isinstance(child, ast.Lambda):
                continue            # skip the entire lambda body
            walk(child)
    walk(node)
    return out


def _call_graph(tree):
    """Per top-level function of this module: the set of bare function names it **calls** (built once, avoiding repeated ast.walk)."""
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        out[node.name] = {n.func.id for n in ast.walk(node)
                          if isinstance(n, ast.Call)
                          and isinstance(n.func, ast.Name)}
    return out


def _reaches(node, readers, graph):
    """Can this expression reach a function in `readers`?

    Follows bare-name calls through the prebuilt call `graph` with an explicit
    stack and a `seen` set (no recursion, no repeated AST walk). Lambda bodies
    are skipped: their calls are lazy. A same-named local function shadows a
    reader but is still followed through the graph; attribute calls
    (`tools.repo(...)`) do not count.
    """
    # ⚠️ **Do not enter lambda bodies**: calls inside
    # `CASES = [("label", lambda: check_doc(..., repo(...)))]` are **executed
    # lazily**, not evaluated at import, so nothing freezes. A previous version
    # scanned indiscriminately with `ast.walk`, counting the repo call inside
    # the lambda body => false positive on `facts.CASES` (measured).
    seen = set()
    stack = [n.func.id for n in _calls_outside_lambda(node)
             if isinstance(n.func, ast.Name)]
    while stack:
        fn = stack.pop()
        if fn in seen:
            continue
        seen.add(fn)
        if fn in graph:
            stack.extend(graph[fn])     # local function: keep following what it calls
        elif fn in readers:
            return True                 # a reader inside the source module
    return False


def _is_valued_assign(node):
    return isinstance(node, ast.Assign) or (
        isinstance(node, ast.AnnAssign) and node.value is not None
    )


def _module_level_assign_nodes(tree):
    """All valued assignment nodes at module top level (including class attributes)."""
    nodes = []
    for node in tree.body:
        if _is_valued_assign(node):
            nodes.append(node)
        elif isinstance(node, ast.ClassDef):
            nodes.extend(n for n in node.body if _is_valued_assign(n))
    return nodes


def _target_names(node):
    """Target names of an assignment node (`Assign` / `AnnAssign` / `AugAssign`)."""
    return [t.id for t in _assign_targets(node) if isinstance(t, ast.Name)]


def _module_level_derivations(tree, src_mod, name, readers=(), graph=None):
    """Names assigned at module top level whose value mentions `src_mod.name` or
    reaches a reader through the call graph.

    Both `from gate import GATE_REPO` and `OUT = repo(NAME)` freeze at import;
    the second is detected via `_reaches`. Returns target names, one per hit.
    """
    marker = "%s.%s" % (src_mod, name)
    hits = []
    for node in _module_level_assign_nodes(tree):
        text = ast.unparse(node.value)
        hit = marker in text or (bool(readers)
                                 and _reaches(node.value, readers, graph))
        if hit:
            hits += _target_names(node)
    return hits


def _loaded_names(tree):
    """Set of all names read (`Load`) in this module, cached once for O(1) lookup."""
    return {n.id for n in ast.walk(tree)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _index(sources):
    """Precompute ASTs, assignments, mutations, loaded names, call graph, and reader sets."""
    trees = {}
    rels = {}
    for mod, src in sources.items():
        if isinstance(src, tuple):
            rel, src = src
        else:
            rel = mod + ".py"
        rels[mod] = rel
        try:
            trees[mod] = ast.parse(src)
        except SyntaxError:
            continue
    assigned = {mod: _module_level_assigns(tree) for mod, tree in trees.items()}
    mutated = _mutated_globals(trees)
    mutable = {(m, n) for m, names in assigned.items() for n in names
               if (m, n) in mutated}
    return {
        "trees": trees,
        "rels": rels,
        "assigned": assigned,
        "mutable": mutable,
        "loaded": {mod: _loaded_names(tree) for mod, tree in trees.items()},
        "graph": {mod: _call_graph(tree) for mod, tree in trees.items()},
        "readers": {(m, n): _functions_reading(trees[m], n)
                    for (m, n) in mutable},
    }


def _derived_hits(ix, mod, tree, src_mod, names):
    """In one consumer module: names where a mutable global from `src_mod` is baked into a derived constant."""
    loaded = ix["loaded"][mod]
    graph = ix["graph"][mod]
    hits = []
    for name in sorted(names):
        if (src_mod, name) not in ix["mutable"]:
            continue
        readers = ix["readers"].get((src_mod, name), set())
        for derived in _module_level_derivations(tree, src_mod, name,
                                                 readers, graph):
            if derived in loaded:
                hits.append(M("snapshot.derived_copy",
                              file=ix["rels"][mod], derived=derived,
                              source=src_mod, imported=name))
    return hits


def _derived_copy_problems(ix):
    """2. **Derived snapshots**: the module top level stores "an expression containing a mutable global" as a constant (freezes just like an import)."""
    out: list[str] = []
    for mod, tree in sorted(ix["trees"].items()):
        for src_mod, names in sorted(ix["assigned"].items()):
            out += _derived_hits(ix, mod, tree, src_mod, names)
    return out


def _import_source_module(node):
    if not node.module:
        return None
    if node.level > 0:
        return node.module.split(".")[-1]
    return node.module.removeprefix("zreflect.")


def _mutable_copy_problems(ix):
    """1. **Value snapshots**: `from <local module> import ALL_CAPS` where that global is reassigned elsewhere => the copy stays frozen at import time."""
    out: list[str] = []
    for mod, tree in sorted(ix["trees"].items()):
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            src_mod = _import_source_module(node)
            for name in _frozen_imports(ix, mod, node, src_mod):
                out.append(M("snapshot.mutable_copy",
                             file=ix["rels"][mod], imported=name,
                             source=src_mod))
    return out


def _frozen_imports(ix, mod, node, src_mod=None):
    """Which names in this `from <src> import ...` are **value snapshots** (the copy freezes)."""
    src_mod = _import_source_module(node) if src_mod is None else src_mod
    if src_mod not in ix["trees"] or src_mod not in ix["assigned"]:
        return []
    loaded = ix["loaded"][mod]
    out: list[str] = []
    for alias in node.names:
        if alias.name == "*":
            out.extend(n for n in sorted(ix["assigned"][src_mod])
                       if (src_mod, n) in ix["mutable"])
            continue
        name = alias.name
        if name not in ix["assigned"][src_mod] or (src_mod, name) not in ix["mutable"]:
            continue
        if (alias.asname or name) not in loaded:
            continue
        out.append(name)
    return out


def problems(paths=None, sources=None):
    """Pure function: return the problem list (empty = no snapshot risk).

    `sources` accepts injected `{module name: source}` (for self-proof, zero
    file I/O).

    Orchestration only: the index is built once (`_index`), and each of the
    two detection passes reads it (`_mutable_copy_problems` /
    `_derived_copy_problems`). Previously both passes were jammed into one
    function with indexing interleaved -- to change one you had to read the
    other.
    """
    if sources is None:
        if paths is None:
            return [M("snapshot.empty_scan")]
        sources = {}
        for name, src in paths:
            mod = name[:-3] if name.endswith(".py") else name
            sources[mod] = (name, src)
    if not sources:
        return [M("snapshot.empty_scan")]
    ix = _index(sources)
    return _derived_copy_problems(ix) + _mutable_copy_problems(ix)


def run(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    configured = (knobs.raw(KNOB) or "").strip()
    root = gate.zdir() if not configured \
        else os.path.join(gate.GATE_REPO, configured)
    if not os.path.isdir(root):
        return fatal(M("snapshot.scan_empty_dir", root=root))
    paths = gate.py_sources(root)
    if not paths:
        return fatal(M("snapshot.scan_empty_dir", root=root))
    probs = problems(paths)
    return finish(M("snapshot.title"), probs,
                  M("snapshot.ok", files=len(paths)))


ALIAS_GATE = 'GATE_REPO = "/repo"\n'
ALIAS_USER = 'import gate as g\ng.GATE_REPO = "/other"\n'
ALIAS_VICTIM = 'from gate import GATE_REPO\ndef f():\n    return GATE_REPO\n'
CHECK_AS_SOURCE = 'SHARED = "/x"\n'
CHECK_AS_VICTIM = ('import check_zzz\ncheck_zzz.SHARED = "/y"\n'
                   'from check_zzz import SHARED\ndef f():\n    return SHARED\n')

GATE_WITH_REPO = """
GATE_REPO = "/repo"
def repo(*parts):
    return os.path.join(GATE_REPO, *parts)
def set_repo(p):
    global GATE_REPO
    GATE_REPO = p
"""


def _fixtures():
    """Fixture source dict for the self-proof.

    Built inside a function, never as module-level constants: the gate scans
    module-level assignments, so hoisting these would make the gate report its
    own fixtures as derived snapshots.
    """
    return {
        "good": "GATE_REPO = \"/repo\"\nCONST = [1]\n",
        "good_user": "from gate import CONST\ndef f():\n    return CONST\n",
        "bad_gate": ("GATE_REPO = \"/repo\"\ndef set_repo(p):\n"
                     "    global GATE_REPO\n    GATE_REPO = p\n"),
        "bad_user": "from gate import GATE_REPO\ndef f():\n    return GATE_REPO\n",
        "ok_style": "import gate\ndef f():\n    return gate.GATE_REPO\n",
    }


def _cases_value_copy(fx):
    """Value copies: constants/attribute reads pass; mutable global imports fail."""
    mut_code = "snapshot.mutable_copy"
    return [
        ("snapshot.constant_copy_is_fine",
         lambda: problems(sources={"gate": fx["good"],
                                   "check_x": fx["good_user"]}) == []),
        ("snapshot.attribute_style_is_fine",
         lambda: problems(sources={"gate": fx["bad_gate"],
                                   "check_x": fx["ok_style"]}) == []),
        ("\u2605 snapshot.mutable_copy",
         lambda: [p.code for p in problems(
             sources={"gate": fx["bad_gate"], "check_x": fx["bad_user"]})
         ] == [mut_code]),
        ("snapshot.dead_import_not_reported",
         lambda: problems(sources={
             "gate": fx["bad_gate"],
             "check_x": "from gate import GATE_REPO\n"}) == []),
        ("\u2605 snapshot.mutable_copy_via_alias",
         lambda: [p.code for p in problems(sources={
             "gate": ALIAS_GATE, "usr": ALIAS_USER, "victim": ALIAS_VICTIM})
         ] == [mut_code]),
        ("\u2605 snapshot.source_from_any_module",
         lambda: [p.code for p in problems(sources={
             "check_zzz": CHECK_AS_SOURCE, "victim": CHECK_AS_VICTIM})
         ] == [mut_code]),
        ("\u2605 snapshot.inplace_dict_and_list_mutations",
         lambda: [p.code for p in problems(sources={
             "cfg": "CACHE = {}\nITEMS = []\ndef f():\n    CACHE['k'] = 1\n    ITEMS.append(2)\n",
             "u1": "from cfg import CACHE\nprint(CACHE)\n",
             "u2": "from cfg import ITEMS\nprint(ITEMS)\n",
         })] == [mut_code, mut_code]),
        ("\u2605 snapshot.star_and_relative_imports",
         lambda: [p.code for p in problems(sources={
             "gate": fx["bad_gate"],
             "u_star": "from gate import *\n",
             "u_rel": "from .gate import GATE_REPO\nprint(GATE_REPO)\n",
         })] == [mut_code, mut_code]),
    ]


def _cases_derived():
    """Derived snapshots: top-level calls reading mutable globals."""
    deriv_code = "snapshot.derived_copy"
    return [
        ("\u2605 snapshot.derived_copy",
         lambda: [p.code for p in problems(sources={
             "gate": GATE_WITH_REPO,
             "facts": "OUT = repo('L.json')\nprint(OUT)\n"})
         ] == [deriv_code]),
        ("\u2605 snapshot.derived_copy_annotated",
         lambda: [p.code for p in problems(sources={
             "gate": GATE_WITH_REPO,
             "facts": "OUT: str = repo('L.json')\nprint(OUT)\n"})
         ] == [deriv_code]),
    ]


def _default_root_case():
    """Default scan anchors at tool repo regardless of cwd."""
    import subprocess  # noqa: PLC0415
    import tempfile  # noqa: PLC0415
    d = tempfile.mkdtemp()
    env = {k: v for k, v in os.environ.items() if k != KNOB}
    try:
        p = subprocess.run([sys.executable, os.path.abspath(__file__)],
                           cwd=d, env=env, capture_output=True, text=True,
                           timeout=120, encoding="utf-8", errors="replace")
        return p.returncode == 0
    finally:
        import shutil  # noqa: PLC0415
        shutil.rmtree(d, True)


def _cases():
    """Value copies, derived snapshots, empty input, and cwd independence."""
    return (_cases_value_copy(_fixtures()) + _cases_derived()
            + [("\u2605 snapshot.empty_scan",
                lambda: problems(sources={}) != []),
               ("★ snapshot.default_root_is_cwd_free",
                lambda: _default_root_case())])


GATE = {
    "knobs": ("REFLECT_SNAPSHOT_ROOT",),
    "scopes": ("*.py",),
}

if __name__ == "__main__":
    sys.exit(main_selftest_or(sys.argv[1:],
                              M("gate.title.snapshot"), _cases(), run))
