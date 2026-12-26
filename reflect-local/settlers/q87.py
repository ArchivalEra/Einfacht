#!/usr/bin/env python3
"""Settler for Q87 Parts B & C: P0 false-green fixes and CI gap closures."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import check_facts  # noqa: E402
import check_facts_replay  # noqa: E402
import doc  # noqa: E402
import doctor  # noqa: E402
import facts  # noqa: E402
import gate  # noqa: E402


def _load_local(name):
    path = os.path.join(ROOT, "reflect-local", f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"q87_{name}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check_trust_local_dir():
    with tempfile.TemporaryDirectory() as td:
        open(os.path.join(td, "knobs.json"), "w", encoding="utf-8").write(
            '{"REFLECT_LOCAL_DIR": "cfg-local"}\n'
        )
        env = dict(os.environ)
        env["REFLECT_LOCAL_DIR"] = "env-local"
        r = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, 'zreflect'); import trust; print(trust.local_dir_name(sys.argv[1]))",
             td],
            capture_output=True, text=True, env=env, timeout=30,
        )
        if r.returncode != 0 or r.stdout.strip() != "cfg-local":
            return f"trust.local_dir_name honored env override: rc={r.returncode} out={r.stdout!r} err={r.stderr!r}"
    return None


def _check_doctor_docker_probe():
    fake = subprocess.CompletedProcess(
        args=["docker", "inspect"], returncode=1, stdout="", stderr="permission denied\n"
    )
    with patch.object(subprocess, "run", return_value=fake):
        ok, msg = doctor._docker_probe({"container": "c"}, 1.0)
    if ok is not False or msg.code != "doctor.docker_inspect_failed":
        return f"unexpected doctor verdict: {(ok, msg)}"
    if "permission denied" not in str(msg.params.get("error", "")):
        return f"stderr lost in doctor message: {msg.params}"
    return None


def _check_replay_failure_rows():
    led = {"facts": {"principle.only_measured": {"value": "ok", "cmd": "c", "kind": "principle"}}}
    for bad in ("FATAL: boom\n", "fail | broken\n", "DOWN: svc\n"):
        res = check_facts_replay.replay_all(led, runner=lambda _c, out=bad: (0, out))
        if res["ok"] != 0 or [p.code for p in res["problems"]] != ["replay.command_failed"]:
            return f"replay accepted failure row {bad!r}: {res}"
    return None


def _check_authors_rc():
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "reflect-local", "authors.py"), td],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    if r.returncode != 2 or "FATAL:" not in (r.stderr or ""):
        return f"authors.py non-git rc={r.returncode} stderr={r.stderr!r} stdout={r.stdout!r}"
    if "roster ok" in (r.stdout or ""):
        return "authors.py printed roster ok on git failure"
    return None


def _check_parallel_gate():
    cp = _load_local("check_parallel")
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "zreflect"))
        os.makedirs(os.path.join(td, "reflect-local"))
        open(os.path.join(td, "knobs.json"), "w", encoding="utf-8").write(
            '{"REFLECT_PARALLEL": false}\n'
        )
        open(os.path.join(td, "FACTS.json"), "w", encoding="utf-8").write("{bad json")
        open(os.path.join(td, "reflect-local", "check_local_orch.py"), "w", encoding="utf-8").write(
            "import gate\n"
            "def run(_a): return gate.run_owners([], lambda x: x)\n"
            "GATE = gate.meta('local orch', 'desc')\n"
        )
        probs = cp.problems(td, rules={})
    if not any("check_local_orch.py" in p and "parallel.orchestrator_not_serial" in p for p in probs):
        return f"check_parallel missed reflect-local orchestrator: {probs}"
    if not any("parallel.facts_unreadable" in p for p in probs):
        return f"check_parallel swallowed corrupt FACTS.json: {probs}"
    orchs = [{"file": "zreflect/check_questions.py", "parallel": False}]
    p_bad = cp.problems(
        gate.GATE_REPO, orchestrators=orchs, rules={},
        facts={"q": {"value": "1", "cmd": "python3 'unterminated"}},
    )
    if not any("parallel.cmd_parse_error" in p for p in p_bad):
        return f"check_parallel did not flag bad shlex cmd: {p_bad}"
    return None


def _check_facts_accept_schema2():
    old_repo = gate.GATE_REPO
    with tempfile.TemporaryDirectory() as td:
        gate.GATE_REPO = td
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                if facts.cmd_accept(["--accept", "first", "10", "python3 -c 'print(10)'", "cli"]) != 0:
                    return "cmd_accept failed creating first fact"
                if facts.cmd_accept(["--accept", "badq", "1", "python3 -c 'unterminated", "cli"]) != 2:
                    return "cmd_accept did not reject bad quote"
                if facts.cmd_accept(["--accept", "second", "20", "python3 -c 'print(20)'", "cli"]) != 0:
                    return "cmd_accept failed adding second fact"
            led = facts.load_or_fatal(os.path.join(td, "FACTS.json"))
        finally:
            gate.GATE_REPO = old_repo
    if led.get("schema") != 2:
        return f"cmd_accept downgraded schema to {led.get('schema')!r}"
    for key in ("first", "second"):
        ent = led["facts"][key]
        if "steps" not in ent or "cmd" in ent:
            return f"cmd_accept wrote legacy entry for {key}: {ent}"
    return None


def _check_facts_gate():
    if hasattr(check_facts, "_FENCE"):
        return "dead _FENCE regex still exists"
    f = {"n": {"value": 100, "cmd": "c"}}
    if check_facts._copied_fact_problems(f, [(1, "1000 2100 100.5 v100")], 10):
        return "copied_fact_problems false-positived on substring match"
    if not check_facts._copied_fact_problems(f, [(1, "count is 100.")], 10):
        return "copied_fact_problems missed exact value before period"
    if check_facts._cite_problems("doc says `[[nope]]`", f):
        return "_cite_problems flagged inline code example"
    if not check_facts._line_unaccounted(
        "example `[[n]]` 100", 1, f, 10, set(), re.compile("(?!)")
    ):
        return "_line_unaccounted treated backticked cite as provenance"
    return None


def _check_companion_settlers():
    banned = "/mnt/hdd/t3code-projects/Einfacht-approve-individual"
    env = dict(os.environ, EINFACHT_APPROVER_ROOT="")
    for q in ("q57", "q66", "q75", "q76"):
        sp = pathlib.Path(ROOT, "reflect-local", "settlers", f"{q}.py")
        if banned in sp.read_text(encoding="utf-8"):
            return f"{sp.name} still contains hardcoded host path"
        r = subprocess.run(
            [sys.executable, str(sp)], cwd=ROOT, env=env,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        out = (r.stdout or "") + (r.stderr or "")
        if q == "q76":
            if "FAIL:" not in out or r.returncode == 0:
                return "q76.py did not exit nonzero with explicit FAIL when companion repo missing"
        elif "SKIP:" not in out:
            return f"{sp.name} did not emit explicit SKIP when companion repo missing"
    return None


def _check_questions_aligned():
    expected = {
        "82": "reflect-local/settlers/q82.py",
        "83": "reflect-local/settlers/q83.py",
        "86": "reflect-local/settlers/q86.py",
    }
    qdir = pathlib.Path(ROOT, "questions")
    for num, settler in expected.items():
        matches = list(qdir.glob(f"{num}-*.md"))
        if len(matches) != 1:
            return f"expected single question file for Q{num}, got {matches}"
        fmt, meta, _counts, _body, err = doc.parse_question_record(matches[0].read_text(encoding="utf-8"))
        if fmt != "json" or err or meta.get("status") != "resolved":
            return f"Q{num} not resolved JSON header: fmt={fmt} err={err} meta={meta}"
        sv = meta.get("settling") or {}
        if sv.get("kind") != "command" or settler not in str(sv.get("steps")):
            return f"Q{num} settler not wired to {settler}: {sv}"
        if not pathlib.Path(ROOT, settler).is_file():
            return f"missing settler {settler}"
    return None


def _check_workflows():
    gates = pathlib.Path(ROOT, ".github/workflows/gates.yml").read_text(encoding="utf-8")
    required = (
        ("reflect-local/settlers/*.py", "gates.yml mypy list missing reflect-local/settlers/*.py"),
        ("trust.py --verify-seal", "gates.yml dropped required verify-seal"),
        ("ruff check .", "gates.yml dropped required ruff check"),
    )
    forbidden = (
        ("facts.py --check", "gates.yml still runs redundant facts.py --check"),
        ("REFLECT_QUESTIONS:", "gates.yml still sets redundant REFLECT_QUESTIONS"),
        ("706", "gates.yml still carries stale 706 functions comment"),
        ("fromJSON", "gates.yml still gates ubuntu-latest behind workflow_dispatch"),
    )
    if gates.count('["ubuntu-latest", "macos-latest", "windows-latest"]') < 3:
        return "gates.yml missing ubuntu-latest on one or more jobs"
    for needle, msg in required:
        if needle not in gates:
            return msg
    for needle, msg in forbidden:
        if needle in gates:
            return msg
    for name in ("readme-sync.yml", "attest-suite.yml"):
        txt = pathlib.Path(ROOT, ".github/workflows", name).read_text(encoding="utf-8")
        if 'python-version: "3.11"' not in txt or "check-latest: true" not in txt:
            return f"{name} not aligned to python 3.11 + check-latest: true"
    return None


def main():
    checks = (
        ("trust_local_dir", _check_trust_local_dir),
        ("doctor_docker_probe", _check_doctor_docker_probe),
        ("replay_failure_rows", _check_replay_failure_rows),
        ("authors_rc", _check_authors_rc),
        ("check_parallel", _check_parallel_gate),
        ("facts_accept_schema2", _check_facts_accept_schema2),
        ("check_facts", _check_facts_gate),
        ("companion_settlers", _check_companion_settlers),
        ("questions_aligned", _check_questions_aligned),
        ("workflows", _check_workflows),
    )
    for name, fn in checks:
        err = fn()
        if err:
            print(f"FAIL [{name}]: {err}", file=sys.stderr)
            return 1
    print("q87=ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
