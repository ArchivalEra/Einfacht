#!/usr/bin/env python3
"""Discovered gate/module/plugin rosters and phase runner CLI."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate  # noqa: E402
import i18n  # noqa: E402
import impact  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402
import trust  # noqa: E402
from gate import fatal, main_selftest_or, repo  # noqa: E402
from i18n import M  # noqa: E402


def _discover_all(zdir=None, *, local_dir=None):
    d = zdir if zdir is not None else gate.zdir()
    if zdir is not None and local_dir is None:
        return meta.discover_dir(d, "zreflect", check_modules=True)
    if local_dir is not None:
        ldir = local_dir
        try:
            rel = os.path.relpath(local_dir, gate.GATE_REPO).replace(os.sep, "/")
        except ValueError:
            rel = ".."
        ldir_name = (
            os.path.basename(os.path.normpath(local_dir))
            if (rel in ("", ".") or rel.startswith(".."))
            else rel
        )
    else:
        ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR")
        ldir = repo(ldir_name)
    return meta.discover_all(d, ldir if os.path.isdir(ldir) else None, local_prefix=ldir_name)


def modules(zdir=None):
    """Discover `MODULE` declarations under `zdir`; return `(declared, undeclared)`."""
    res = _discover_all(zdir)
    return res["mods"], res["undecl"]


def selftest_modules(zdir=None):
    """Return `(runnable_module_files, missing_selftest_entry_files)`."""
    res = _discover_all(zdir)
    return res["st_ok"], res["st_miss"]


def gates(zdir=None, *, local_dir=None):
    """Discover literal `GATE = {...}` declarations in `zreflect/` and local dir; return `(gates, missing)`."""
    res = _discover_all(zdir, local_dir=local_dir)
    return res["gs"], res["missing"]


def runnable(phase="commit", zdir=None):
    """Return discovered gates whose `runs_at` matches `phase`."""
    gs, _missing = gates(zdir)
    return [g for g in gs if g.get("runs_at", "commit") == phase]


def _gate_problems(gs, missing):
    out = []
    if missing:
        out.append(M("registry.missing_declaration", files=", ".join(missing)))
    known = knobs.phases()
    for g in gs:
        if g.get("runs_at", "commit") not in known:
            out.append(M("registry.unknown_phase", file=g["file"],
                         runs_at=g.get("runs_at"), phases=" | ".join(known)))
    if not gs and not missing:
        out.append(M("registry.empty_roster"))
    return out


def _resolve_mod_checks(mods, mods_missing, undeclared, errors):
    disc_errors = list(errors or ())
    if mods is None and (mods_missing is None or undeclared is None):
        disc = meta.discover_dir(gate.zdir(), "zreflect", check_modules=True)
        return disc["st_ok"], disc["st_miss"], (disc["undecl"] if undeclared is None else undeclared), (disc["errors"] if errors is None else disc_errors)
    if mods is None or mods_missing is None:
        m_ok, m_miss = selftest_modules()
        return m_ok, m_miss, undeclared, disc_errors
    return mods, mods_missing, undeclared, disc_errors


def problems(gs, missing, mods=None, mods_missing=None, knob_problems=None, undeclared=None, errors=None):
    """Reconcile declarations, phases, `knobs.json`, and `SEAL.json`."""
    auto = mods is None
    mods, mods_missing, undeclared, disc_errors = _resolve_mod_checks(mods, mods_missing, undeclared, errors)
    out = _gate_problems(gs, missing) + disc_errors
    if mods_missing:
        out.append(M("registry.selftest_no_entry", files=", ".join(mods_missing)))
    if not mods:
        out.append(M("registry.no_module_selftest"))
    undecl = modules()[1] if undeclared is None else undeclared
    if undecl:
        out.append(M("registry.undeclared_module", files=", ".join(undecl)))
    out += list(knobs.config_problems() if knob_problems is None else knob_problems)
    if auto and (trust.seal_exists() or os.path.isfile(os.path.join(gate.zdir(), "trust.py"))):
        out += trust.verify_problems()
    return out


def _has_selftest_code(text):
    try:
        return meta.has_selftest_ast(ast.parse(text))
    except SyntaxError:
        return False


def plugins(hooks_dir=None):
    """Discover hook scripts under `reflect-local/` exposing `--selftest`."""
    ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR")
    d = hooks_dir if hooks_dir is not None else repo(ldir_name)
    out: list[str] = []
    if not os.path.isdir(d):
        return out
    for n in sorted(os.listdir(d)):
        if not n.endswith(".py"):
            continue
        try:
            with open(os.path.join(d, n), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if _has_selftest_code(text):
            out.append(ldir_name + "/" + n)
    return out


def _arg_after(argv, flag):
    i = argv.index(flag)
    if len(argv) <= i + 1 or argv[i + 1].startswith("-"):
        return None
    return argv[i + 1]


_MAX_GATE_BULLETS = 5
_MAX_GATE_LINES = 6


def _format_gate_output(text):
    lines = [ln.rstrip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return []
    bullets = [ln for ln in lines if ln.startswith("  \u00b7 ")]
    if bullets:
        out, shown = [], 0
        for ln in lines:
            if ln.startswith("  \u00b7 "):
                if shown >= _MAX_GATE_BULLETS:
                    continue
                shown += 1
            out.append("      " + ln)
        extra = len(bullets) - shown
        if extra > 0:
            out.append("      " + str(M("registry.more_items", count=extra)))
        return out
    selected = lines if len(lines) <= _MAX_GATE_LINES else [lines[0], lines[1], "...", *lines[-4:]]
    return ["      " + ln for ln in selected]


def _emit_phase_group(files, maker, fail_out):
    for f in files:
        print(maker(f))
        for ln in _format_gate_output(fail_out.get(f) or ""):
            print(ln)


def _pluggable_gates():
    gs, _ = gates()
    return frozenset(os.path.basename(g["file"]) for g in gs if g.get("optional"))


def _off_policy_error(off_list, pluggable=None):
    plugs = _pluggable_gates() if pluggable is None else pluggable
    core_off = [f for f in off_list if os.path.basename(f) not in plugs]
    if core_off:
        return M("registry.core_gate_off", files=", ".join(core_off))
    declared_off = {os.path.basename(s) for s in knobs.get_list("REFLECT_OFF_GATES")}
    undeclared_off = [f for f in off_list if os.path.basename(f) not in declared_off]
    if undeclared_off:
        return M("registry.pluggable_off_undeclared", files=", ".join(undeclared_off))
    return None


def _select_affected(gs, argv):
    if "--all" in argv:
        return gs
    plan = impact.affected_plan(impact.git_changed_files(), gs)
    print(M("registry.affected_plan", selected=len(plan["selected"]),
            total=plan["total"], reason=plan["reason"]), flush=True)
    if not plan["selected"]:
        print(M("registry.affected_none"), flush=True)
    return plan["selected"]


def _emit_run_result(phase, res):
    print(M("registry.phase_summary", phase=phase, ran=res["ran"], off=res["off"],
            failed=res["failed"], fatal=res.get("fatal", 0), error=res.get("error", 0)))
    fail_out = res.get("fail_out", {})
    _emit_phase_group(res["fail_list"], lambda f: M("registry.phase_failed", file=f), fail_out)
    _emit_phase_group(res.get("fatal_list", ()), lambda f: M("registry.phase_fatal", file=f), fail_out)
    _emit_phase_group(res.get("error_list", ()), lambda f: M("registry.phase_error", file=f), fail_out)
    if res.get("skip_list"):
        print(M("registry.phase_skip_list", count=len(res["skip_list"]),
                files=", ".join(res["skip_list"])))
        return fatal(M("registry.phase_skipped_fail", count=len(res["skip_list"]),
                       files=", ".join(res["skip_list"])))
    if res["off_list"]:
        print(M("registry.phase_off_list", count=len(res["off_list"]),
                files=", ".join(res["off_list"])))
        off_err = _off_policy_error(res["off_list"])
        if off_err is not None:
            return fatal(off_err)
    return 1 if (res["failed"] or res.get("fatal") or res.get("error")) else 0


def default_runner(f, repo_root=None, *, env_extra=None):
    """Execute gate file `f` in `repo_root or GATE_REPO` as a plain subprocess."""
    root = repo_root or gate.GATE_REPO
    env = None
    if env_extra is not None:
        env = dict(os.environ)
        for k, v in env_extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
    p = subprocess.run([sys.executable, f], capture_output=True, text=True,
                       cwd=root, env=env, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _record_ok_gate(res, f, out):
    text = out or ""
    if any(k == "skip" for _i, k, _ln in i18n.scan(text)):
        res["skipped"] += 1
        res["skip_list"].append(f)
        res["fail_out"][f] = text
        return
    first_ln = next((ln for ln in text.splitlines() if ln.strip()), "")
    scanned = i18n.scan(first_ln)
    if scanned and scanned[0][1] == "off":
        res["off"] += 1
        res["off_list"].append(f)
    else:
        res["ran"] += 1


def _record_gate_result(res, f, rc, out):
    if rc is None:
        res["error"] += 1
        res["error_list"].append(f)
        res["fail_out"][f] = out or i18n.emit("fatal", f"timeout: {f}")
        return
    if rc == 0:
        _record_ok_gate(res, f, out)
        return
    if rc == 2:
        bucket, lst = "fatal", "fatal_list"
    elif rc < 0 or rc > 2:
        bucket, lst = "error", "error_list"
    else:
        bucket, lst = "failed", "fail_list"
    res[bucket] += 1
    res[lst].append(f)
    res["fail_out"][f] = out or ""


def run_phase(phase, gates, runner=None, repo_root=None, *, default_parallel=None):
    """Run phase gates via unified owner pool (`Local > Global`, `serial_group` then `parallel_group`)."""
    run = runner or (lambda f: default_runner(f, repo_root))
    res: dict[str, Any] = {
        "ran": 0, "off": 0, "skipped": 0, "failed": 0, "fatal": 0, "error": 0,
        "off_list": [], "skip_list": [], "fail_list": [], "fatal_list": [],
        "error_list": [], "fail_out": {},
    }
    selected = [
        item for item in gates
        if not (isinstance(item, dict) and item.get("runs_at") not in (None, phase))
    ]
    base = default_parallel if isinstance(default_parallel, bool) else knobs.parallel_default(repo_root)

    def _file_of(item):
        return item["file"] if isinstance(item, dict) else item

    def _par_of(item):
        return item.get("parallel") if isinstance(item, dict) else None

    outputs = gate.run_owners(selected, lambda it: run(_file_of(it)), parallel_of=_par_of, default_parallel=base)
    for item, (rc, out) in zip(selected, outputs, strict=True):
        _record_gate_result(res, _file_of(item), rc, out)
    return res


def _main_run(argv):
    phase = _arg_after(argv, "--run")
    if phase not in knobs.phases():
        return fatal(M("registry.empty_phase", phase=phase))
    disc = _discover_all()
    gs, missing = disc["gs"], disc["missing"]
    reg_probs = problems(
        gs, missing, mods=disc["st_ok"], mods_missing=disc["st_miss"],
        undeclared=disc["undecl"], errors=disc["errors"],
    ) + trust.check_knobs_anchor()
    if reg_probs:
        for p in reg_probs:
            print("  · %s" % p, file=sys.stderr)
        return 1
    phase_gs = [g for g in gs if g.get("runs_at", "commit") == phase]
    if not phase_gs:
        return fatal(M("registry.empty_phase", phase=phase))
    selected = _select_affected(phase_gs, argv)
    if not selected:
        return 0
    return _emit_run_result(
        phase,
        run_phase(
            phase,
            selected,
            runner=lambda f: default_runner(
                f, env_extra={"EINFACHT_AFFECTED": None if "--all" in argv else "1"}
            ),
        ),
    )


def _main_affected_plan():
    plan = impact.affected_plan(impact.git_changed_files(), runnable("commit"))
    print(M("registry.affected_plan", selected=len(plan["selected"]),
            total=plan["total"], reason=plan["reason"]))
    for g in plan["selected"]:
        print("  · %s" % g["file"])
    return 0


def cli_selftest_missing_lines(missing):
    """Format CLI lines for modules missing `--selftest`."""
    return [M("registry.selftest_no_entry_cli", file=m) for m in missing]


def _main_lists(argv):
    simple = {
        "--runnable": lambda: [print(g["file"]) for g in runnable(_arg_after(argv, "--runnable"))],
        "--all-runnable": lambda: [print(g["file"]) for g in gates()[0]],
        "--plugins": lambda: print("\n".join(plugins())),
    }
    for flag, fn in simple.items():
        if flag in argv:
            fn()
            return 0
    return None


def _main_gates():
    disc = _discover_all()
    gs, missing = disc["gs"], disc["missing"]
    probs = problems(
        gs, missing, mods=disc["st_ok"], mods_missing=disc["st_miss"],
        undeclared=disc["undecl"], errors=disc["errors"],
    )
    for x in probs:
        print("  · %s" % x, file=sys.stderr)
    if probs:
        return fatal(M("registry.roster_problems", count=len(probs)))
    for g in gs:
        print("%s\t%s\t%s" % (g["file"], g["name"], g["desc"]))
    return 0


def _main_selftest_mods():
    mods, missing = selftest_modules()
    for line in cli_selftest_missing_lines(missing):
        print(line, file=sys.stderr)
    if missing:
        return 1
    print("\n".join(mods))
    return 0


_KNOWN_FLAGS = frozenset({
    "--runnable", "--all-runnable", "--plugins", "--affected-plan",
    "--run", "--affected", "--all", "--selftest-modules", "--gates", "--selftest",
})


def _unknown_flag(argv):
    for a in argv:
        if a.startswith("-") and a not in _KNOWN_FLAGS:
            return a
    return None


def main(argv):
    bad = _unknown_flag(argv)
    if bad is not None:
        return fatal(M("registry.unknown_flag", flag=bad))
    rc = _main_lists(argv)
    if rc is not None:
        return rc
    if "--affected-plan" in argv:
        return _main_affected_plan()
    if "--run" in argv:
        return _main_run(argv)
    if "--selftest-modules" in argv:
        return _main_selftest_mods()
    if "--gates" in argv:
        return _main_gates()
    print(M("registry.usage"), file=sys.stderr)
    return 2


def _cases():
    gs, missing = gates()
    fake_g = [{"file": "zreflect/check_x.py", "name": "check_x", "desc": "d",
               "knobs": ("REFLECT_DOCTOR",), "scopes": (),
               "runs_at": "commit", "optional": False, "parallel": None}]
    return [
        ("registry.real_gates_clean", lambda: len(gs) > 0 and problems(gs, missing) == []),
        ("★ registry.missing_declaration_reported",
         lambda: any(p.code == "registry.missing_declaration"
                     for p in problems(gs, ["zreflect/check_orphan.py"],
                                       mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[]))),
        ("★ registry.unknown_phase_reported",
         lambda: any(p.code == "registry.unknown_phase"
                     for p in problems([dict(fake_g[0], runs_at="bogus")], [],
                                       mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[]))),
        ("★ registry.empty_roster",
         lambda: any(p.code == "registry.empty_roster"
                     for p in problems([], [], mods=["m.py"], mods_missing=[],
                                       knob_problems=[], undeclared=[]))),
        ("★ registry.selftest_no_entry",
         lambda: any(p.code == "registry.selftest_no_entry"
                     for p in problems(gs, missing, mods=["m.py"], mods_missing=["m.py"],
                                       knob_problems=[], undeclared=[]))),
        ("★ registry.undeclared_module",
         lambda: any(p.code == "registry.undeclared_module"
                     for p in problems(gs, missing, mods=["m.py"], mods_missing=[],
                                       knob_problems=[], undeclared=["zreflect/stray.py"]))),
        ("registry.plugins_discovered",
         lambda: "reflect-local/hook.py" in plugins()
         and any(g["file"] == "zreflect/doctor.py" for g in gs)),
        ("registry.emit_multi_bullets_bounded", lambda: _emit_bullets_ok()),
        ("★ registry.custom_phase_isolated_from_commit", lambda: _custom_phase_ok()),
        ("★ registry.off_policy_rejects_core_and_undeclared", lambda: _off_policy_ok()),
        ("★ registry.phase_tiers_and_local_parallel", lambda: _phase_tiers_and_local_parallel_ok()),
        ("★ registry.bad_flags_and_missing_run_phase_fail",
         lambda: main(["--run"]) == 2 and main(["--runnable", "--badflag"]) == 2),
    ]


def _phase_tiers_and_local_parallel_ok():
    import threading  # noqa: PLC0415
    ph = run_phase(
        "commit", ["a.py", "b.py", "c.py", "d.py", "e.py", "t.py"],
        runner=lambda f: {"a.py": (0, ""), "b.py": (0, "OFF: x"), "c.py": (1, "bad"),
                          "d.py": (2, "FATAL: cfg"), "e.py": (0, "SKIP: opt"), "t.py": (None, "")}[f],
        default_parallel=False,
    )
    if not (ph["fatal_list"] == ["d.py"] and ph["skip_list"] == ["e.py"]
            and ph["error_list"] == ["t.py"] and "timeout" in ph["fail_out"].get("t.py", "")
            and ph["ran"] == 1 and "FATAL: cfg" in ph["fail_out"].get("d.py", "")):
        return False
    ph_sk = run_phase("commit", ["s.py"],
                      runner=lambda _f: (0, "ok line\nSKIP: hidden on stderr\n"), default_parallel=False)
    if not (ph_sk["skipped"] == 1 and ph_sk["ran"] == 0 and ph_sk["skip_list"] == ["s.py"]):
        return False
    lock, bar = threading.Lock(), threading.Barrier(2, timeout=5)
    active, overlap, log = 0, False, []
    gs_par = [
        {"file": "reflect-local/check_s.py", "runs_at": "commit", "parallel": False},
        {"file": "reflect-local/check_a.py", "runs_at": "commit"},
        {"file": "zreflect/check_c.py", "runs_at": "commit"},
    ]

    def _run_p(f):
        nonlocal active, overlap
        with lock:
            if f.endswith("check_s.py") and active > 0:
                overlap = True
            active += 1
            log.append(f"start:{f}")
        try:
            if not f.endswith("check_s.py"):
                bar.wait()
            return 0, ""
        finally:
            with lock:
                active -= 1
                log.append(f"end:{f}")

    ph_par = run_phase("commit", gs_par, runner=_run_p, default_parallel=True)
    return (ph_par["ran"] == 3 and not overlap
            and log.index("end:reflect-local/check_s.py") < log.index("start:reflect-local/check_a.py")
            and log.index("end:reflect-local/check_s.py") < log.index("start:zreflect/check_c.py"))


def _custom_phase_ok():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        ld = os.path.join(rt, "reflect-local")
        os.makedirs(ld)
        open(os.path.join(ld, "check_answer.py"), "w", encoding="utf-8").write(
            '"""Custom phase probe."""\n'
            "GATE = {'runs_at': 'lab'}\n"
            "if __name__ == '__main__':\n    print('answer-ok')\n"
        )
        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = rt
            with open(os.path.join(rt, knobs.CONFIG_NAME), "w", encoding="utf-8") as fh:
                fh.write('{"REFLECT_PHASES": "lab"}\n')
            local_res = meta.discover_dir(ld, "reflect-local", check_modules=False)
            found, miss = local_res["gs"], local_res["missing"]
            lab_files = [g["file"] for g in found if g.get("runs_at") == "lab"]
            commit_files = [g["file"] for g in found if g.get("runs_at") == "commit"]
            if miss or lab_files != ["reflect-local/check_answer.py"] or "reflect-local/check_answer.py" in commit_files:
                return False
            if problems(found, miss, mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[]):
                return False
            seen = []

            def _rec(f):
                seen.append(f)
                return 0, "ok"

            ph_lab = run_phase("lab", found, runner=_rec, repo_root=rt)
            ph_commit = run_phase("commit", found, runner=lambda f: (0, "ok"), repo_root=rt)
            return ph_lab["ran"] == 1 and seen == ["reflect-local/check_answer.py"] and ph_commit["ran"] == 0
        finally:
            gate.GATE_REPO = old_repo


def _off_policy_ok():
    core = _off_policy_error(["zreflect/check_facts.py"])
    undecl = _off_policy_error(["zreflect/doctor.py"]) if not knobs.get_list("REFLECT_OFF_GATES") else None
    return (core is not None and core.code == "registry.core_gate_off"
            and (undecl is None or undecl.code == "registry.pluggable_off_undeclared"))


def _emit_bullets_ok():
    joined = "\n".join(_format_gate_output(
        "hdr\n" + "\n".join("  \u00b7 p%d" % i for i in range(1, 8))))
    return "  \u00b7 p1" in joined and "  \u00b7 p5" in joined and "  \u00b7 p6" not in joined and "2" in joined


MODULE = {"selftest": True}

if __name__ == "__main__":
    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.registry"), _cases, main))
