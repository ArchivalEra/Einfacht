import ast
import pathlib
import sys

SUITE_MODS = {"doc", "facts", "harness", "trust", "trust_core", "next", "impact", "doctor"}


def _imports(path: str) -> set[str]:
    tree = ast.parse(pathlib.Path(path).read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


def _no_suite_imports(imps: set[str]) -> bool:
    return not (imps & SUITE_MODS) and not any(m.startswith("check_") for m in imps)


k_src = pathlib.Path("zreflect/knobs.py").read_text(encoding="utf-8")
i_src = pathlib.Path("zreflect/i18n.py").read_text(encoding="utf-8")
k_imps = _imports("zreflect/knobs.py")
i_imps = _imports("zreflect/i18n.py")
m_imps = _imports("zreflect/meta.py")
s_imps = _imports("zreflect/steps.py")

ok = (
    "ast" not in k_imps
    and "direct_environ_problems" not in k_src
    and "ast" not in i_imps
    and "doc" not in i_imps
    and "PROSE_EXEMPT" not in i_src
    and "_repo_root" not in i_src
    and _no_suite_imports(m_imps)
    and _no_suite_imports(s_imps)
)
sys.exit(0 if ok else 1)
