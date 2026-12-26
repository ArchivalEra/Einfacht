"""Q91 settler: verify Q01..Q45 archiving, Q18/Q20/Q42 rewrite, and settler de-overlap/fixes."""
import ast
import json
import pathlib
import re

ARCHIVED = (
    "01-example.md",
    "02-comment-triage.md",
    "12-spec-honesty-readme-and-history.md",
    "13-wire-start-of-work-and-coverage-gaps.md",
    "15-harden-gate-wire-and-doc-exec.md",
    "16-harden-facts-and-replay-integrity.md",
    "17-harden-text-and-question-ledgers.md",
    "19-harden-python-static-gates-and-examples.md",
    "21-enforce-full-replay-of-questions-retractions-and-hooks.md",
    "23-close-exec-position-and-i18n-wire-escapes.md",
    "24-eliminate-handwritten-prose-in-living-docs-and-python.md",
    "25-close-static-spec-and-harness-remaining-gaps.md",
    "27-parallel-settling-replay-semantics.md",
    "28-mechanical-affected-gate-rerun.md",
    "35-inprocess-selftest-and-perf.md",
    "38-consolidate-trust-facts-and-impact.md",
    "39-unify-doc-seal-authorization.md",
    "40-decide-suite-signature-lifetime.md",
    "41-upgrade-retired-items-hint.md",
    "43-pqc-hybrid-crypto-agility.md",
    "44-forbid-history-md-in-folder-mode.md",
    "45-no-middle-layers-gate.md",
)


def _header_ok(txt: str, num: str) -> bool:
    m = re.match(r"^```json\s*\n(.*?)\n```", txt, flags=re.DOTALL)
    if not m:
        return False
    try:
        meta = json.loads(m.group(1))
    except json.JSONDecodeError:
        return False
    if not isinstance(meta, dict) or meta.get("status") != "resolved":
        return False
    settling = meta.get("settling")
    if not isinstance(settling, dict) or settling.get("kind") != "command":
        return False
    steps = settling.get("steps")
    if not isinstance(steps, list):
        return False
    target = f"reflect-local/settlers/q{num}.py"
    argvs = [
        step["argv"]
        for step in steps
        if isinstance(step, dict) and isinstance(step.get("argv"), list)
    ]
    return (
        len(argvs) == len(steps)
        and any(target in argv for argv in argvs)
        and all("--selftest" not in argv for argv in argvs)
    )


def _has_newline_join(src: str) -> bool:
    tree = ast.parse(src)
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "join"
        and isinstance(node.func.value, ast.Constant)
        and node.func.value.value == "\n"
        for node in ast.walk(tree)
    )


def main() -> int:
    qdir = pathlib.Path("questions")
    hist = pathlib.Path("HISTORY.md").read_text(encoding="utf-8")
    archived_ok = all(not (qdir / name).exists() and name in hist for name in ARCHIVED)

    rewritten_ok = True
    for num, fn in (
        ("18", "18-harden-spec-gates-and-probes.md"),
        ("20", "20-eliminate-off-skip-warn-and-optional-downgrades.md"),
        ("42", "42-audit-remediation-code-items.md"),
    ):
        txt = (qdir / fn).read_text(encoding="utf-8")
        if not _header_ok(txt, num):
            rewritten_ok = False
        if not pathlib.Path(f"reflect-local/settlers/q{num}.py").is_file():
            rewritten_ok = False

    q48_txt = pathlib.Path("reflect-local/settlers/q48.py").read_text(encoding="utf-8")
    q58_txt = pathlib.Path("reflect-local/settlers/q58.py").read_text(encoding="utf-8")
    q68_txt = pathlib.Path("reflect-local/settlers/q68.py").read_text(encoding="utf-8")
    q69_txt = pathlib.Path("reflect-local/settlers/q69.py").read_text(encoding="utf-8")
    q77_txt = pathlib.Path("reflect-local/settlers/q77.py").read_text(encoding="utf-8")
    settlers_ok = (
        "_init_skeleton" in q48_txt
        and "SUITE_SWITCH_ACTION" in q58_txt
        and "_NON_DELEGABLE_ACTIONS" in q58_txt
        and not _has_newline_join(q68_txt)
        and "for f in readmes:" in q68_txt
        and "json.loads" in q69_txt
        and "'resolved' in q51" not in q69_txt
        and "windows-latest" in q77_txt
    )
    checks = {
        "archived_ok": archived_ok,
        "rewritten_ok": rewritten_ok,
        "settlers_ok": settlers_ok,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        print(f"FAIL: {', '.join(failed)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
