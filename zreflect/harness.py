#!/usr/bin/env python3
"""Gate selftest harness: **discovers** every gate and first proves it can go red.

All of its text goes through `M()`, under the same zero-language regime as
every other gate; only `einfacht-env.sh` remains shell, and its summary-line
shape is checked by actually running it in `run_plugins()`.

## Why "discovery" and not a "roster"

A handwritten roster always drifts. Add a new checker and forget to
register it, and that checker becomes "a checker nobody watches" -- while
the roster itself stays green and tells you everything is fine. So here it
is the other way around: **registration is discovered**, not remembered
(rosters are always derived from `registry`'s declaration lines).

## Three sections of duty

    gates        discover and run every gate → must be able to red + must emit a machine summary line
    plugins      pluggable plugins (those in reflect-local/*.sh carrying the selftest marker + named specials)
    modules      platform modules' selftests (set difference: gates' selftests already ran in the gates section)

## Honest boundary

  · The plugins section runs **the user's** `.sh` -- their output is not
    subject to the zero-language regime (user-made scripts are their own
    business); only their rc and machine summary line are judged here.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from i18n import M  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Machine summary line: the criterion lives in `machine.is_summary()` (single
# source of truth).


def _run(argv, cwd=None, env=None):
    """Run one command, return `(rc, merged output)`. rc is the **real return
    code**, not piped."""
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                           env=env, timeout=600,
                           encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as e:
        return 127, "harness: %r" % (e,)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _tail(text, n=5):
    """Lines to relay on failure: prefer `fail |` / `FATAL:` lines; keep head+tail on crashes."""
    all_lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    notable = [ln for ln in all_lines
               if ln.lstrip().startswith(("fail |", "FATAL:"))]
    if notable:
        return notable[:n]
    if len(all_lines) <= n or n <= 2:
        return all_lines[-n:]
    return [all_lines[0], all_lines[1], "...", *all_lines[-(n - 2):]]


def _has_summary(text):
    import i18n  # noqa: PLC0415
    for ln in (text or "").splitlines():
        s = ln.strip()
        if i18n.is_summary(s):
            parts = s.split()
            if int(parts[1]) >= 1 and int(parts[4]) == 0:
                return True
    return False


def _local_dir(repo):
    import knobs  # noqa: PLC0415
    return os.path.join(repo, knobs.dir_name("REFLECT_LOCAL_DIR", repo))


def _derive_gates(repo):
    """Discover gate dicts and missing declarations across `zreflect/` and local dir."""
    import registry  # noqa: PLC0415
    return registry.gates(os.path.join(repo, "zreflect"), local_dir=_local_dir(repo))


def _derive_listing(repo):
    """Derive the gate listing from `registry.gates` (in-process, discovered)."""
    gs, missing = _derive_gates(repo)
    return [g["file"] for g in gs], missing


def _derive_plugins(repo, gate_files=None):
    import registry  # noqa: PLC0415
    names = registry.plugins(_local_dir(repo))
    if gate_files is None:
        gs, _ = _derive_gates(repo)
        gate_files = {g["file"] for g in gs}
    return [p for p in names if p not in gate_files]


def _parallel_pref(repo):
    import knobs  # noqa: PLC0415
    par, err = knobs.parallel_with_status(repo)
    if err is not None:
        return False, str(err)
    return bool(par), None


def _has_selftest_advert(path):
    import meta  # noqa: PLC0415
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError):
        return False
    return meta.has_selftest_ast(tree)


def _gate_parallel_map(repo, listing, known_gates=None):
    if known_gates is not None:
        return {g["file"]: g.get("parallel") for g in known_gates}
    import meta  # noqa: PLC0415
    par_map: dict[str, bool | None] = {}
    for rel in listing:
        g_decl, _m_decl, _tree = meta.parse_file(os.path.join(repo, rel), rel)
        par_val = g_decl.get("parallel") if g_decl is not None else None
        par_map[rel] = par_val if isinstance(par_val, bool) else None
    return par_map


def _exec_tasks(repo, tasks, use_par):
    import gate  # noqa: PLC0415
    return gate.run_owners(
        tasks,
        lambda t: (t[0], _run_selftest_target(repo, t[1], check_advert=t[2], env=t[3])),
        parallel_of=lambda t: t[4],
        default_parallel=use_par,
    )


def _ok_msg(path, out):
    last = _tail(out, 1)
    summary = last[0].strip("= ") if last else ""
    return str(M("harness.gate_ok", file=path, summary=summary))


def _run_selftest_target(repo, rel, *, cmd=None, check_advert=False, env=None):
    """Run one gate/plugin/module selftest; return `(passed?, lines)`."""
    f = os.path.join(repo, rel)
    if not os.path.isfile(f):
        return False, [str(M("harness.missing_file", file=rel))]
    if check_advert and not _has_selftest_advert(f):
        return False, [str(M("harness.no_selftest_entry", file=rel))]
    argv = cmd or [sys.executable, f, "--selftest"]
    rc, out = _run(argv, cwd=repo, env=env)
    if rc != 0:
        return False, [str(M("harness.selftest_failed", file=rel))] + ["      " + ln for ln in _tail(out)]
    if not _has_summary(out):
        return False, [str(M("harness.no_machine_summary", file=rel))]
    return True, [_ok_msg(rel, out)]


def run_gates(repo, listing=None):
    """Run a group of gates' selftests. Returns `(ok, n, bad, lines)`.

    `listing` is injectable (selftest uses a fake listing, no dependence on
    the real repo); None => derived from `registry`.
    """
    missing_decl: list[str] = []
    known_gates = None
    if listing is None:
        known_gates, missing_decl = _derive_gates(repo)
        listing = [g["file"] for g in known_gates]
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, 0, 1, [par_err]
    par_map = _gate_parallel_map(repo, listing, known_gates)
    env = {**os.environ, "GATE_REPO": repo}
    tasks = [("gate", r, True, env, par_map.get(r)) for r in listing]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    ok, lines = _format_gate_section(missing_decl, results)
    n = len(results)
    bad = len(missing_decl) + sum(0 if passed else 1 for passed, _ in results)
    if n == 0:
        bad += 1
    return ok, n, bad, lines


def run_plugins(repo):
    """Pluggable plugins (roster derived from registry, excluding gate files). Returns `(ok, lines)`."""
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, [par_err]
    names = _derive_plugins(repo)
    tasks = [("plugin", p, False, None, None) for p in names]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    return _format_plugin_section(names, results)


_LANG_INVARIANT_MODULES = frozenset({"facts.py", "trust.py"})


def run_modules(repo, *, lang_smoke=False):
    """Platform modules' selftests (set difference: gates' selftests already ran in `run_gates`)."""
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, [par_err]
    targets, err_lines = _prepare_module_targets(repo, lang_smoke=lang_smoke)
    if targets is None:
        return False, err_lines
    tasks = [("module", m, False, None, None) for m in targets]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    return _format_module_section(targets, results)


def _section(heading, runner):
    """PINNED: section dispatcher receives static harness.section_* literal."""
    print(str(M(heading)))
    ok, *_, lines = runner()
    for ln in lines:
        print(ln)
    return 0 if ok else 1


def _run_affected_gates(repo):
    import impact  # noqa: PLC0415
    gs, _ = _derive_gates(repo)
    plan = impact.affected_plan(impact.git_changed_files(repo), gs)
    print(str(M("registry.affected_plan", selected=len(plan["selected"]),
                total=plan["total"], reason=plan["reason"])))
    if not plan["selected"]:
        print(str(M("registry.affected_none")))
        return 0, False
    listing = [g["file"] for g in plan["selected"]]
    rc = _section("harness.heading", lambda: run_gates(repo, listing=listing))
    return rc, bool(plan["full_fallback"])


def _prepare_module_targets(repo, *, lang_smoke=False):
    import registry  # noqa: PLC0415
    z = os.path.join(repo, "zreflect")
    _, undeclared = registry.modules(z)
    if undeclared:
        return None, [str(M("registry.undeclared_module", files=", ".join(undeclared)))]
    mods, missing = registry.selftest_modules(z)
    if missing:
        return None, [str(M("harness.no_selftest_entry", file=m)) for m in missing]
    gs, _ = registry.gates(z)
    gates = {g["file"] for g in gs}
    targets = [m for m in mods if m not in gates
               and (not lang_smoke or os.path.basename(m) not in _LANG_INVARIANT_MODULES)]
    return targets, []


def _format_gate_section(missing_decl, results):
    lines = [str(M("registry.missing_declaration", files=rel)) for rel in missing_decl]
    bad = len(missing_decl)
    n = 0
    for passed, out in results:
        lines += out
        n += 1
        if not passed:
            bad += 1
    if n == 0:
        lines.append(str(M("harness.no_gates_found")))
        return False, lines
    if bad:
        lines.append(str(M("harness.some_failed", count=n, bad=bad)))
        return False, lines
    lines.append(str(M("harness.all_can_red", count=n)))
    return True, lines


def _format_plugin_section(names, results):
    if not names:
        return False, [str(M("harness.no_plugins"))]
    lines: list[str] = []
    bad = 0
    for ok, out in results:
        lines += out
        bad += 0 if ok else 1
    return bad == 0, lines


def _format_module_section(targets, results):
    if not targets:
        return False, [str(M("harness.no_modules_found"))]
    lines: list[str] = []
    bad = 0
    for ok, out in results:
        lines += out
        bad += 0 if ok else 1
    return bad == 0, lines


def _run_all_sections(repo, *, lang_smoke=False):
    """Run gates, plugins, and modules in one shared pool while printing identical sections."""
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        from gate import fatal  # noqa: PLC0415
        return fatal(par_err)
    known_gates, missing_decl = _derive_gates(repo)
    plugins = _derive_plugins(repo, {g["file"] for g in known_gates})
    mod_targets, mod_err = _prepare_module_targets(repo, lang_smoke=lang_smoke)
    gate_env = {**os.environ, "GATE_REPO": repo}
    tasks: list[tuple[str, str, bool, dict[str, str] | None, bool | None]] = [
        ("gate", g["file"], True, gate_env, g.get("parallel")) for g in known_gates
    ]
    tasks += [("plugin", p, False, None, None) for p in plugins]
    tasks += [("module", m, False, None, None) for m in (mod_targets or ())]
    raw = _exec_tasks(repo, tasks, use_par)
    g_res = [r for k, r in raw if k == "gate"]
    p_res = [r for k, r in raw if k == "plugin"]
    m_res = [r for k, r in raw if k == "module"]
    g_ok, g_lines = _format_gate_section(missing_decl, g_res)
    p_ok, p_lines = _format_plugin_section(plugins, p_res)
    m_ok, m_lines = ((False, mod_err) if mod_targets is None else _format_module_section(mod_targets, m_res))
    rc = _section("harness.heading", lambda: (g_ok, g_lines))
    r_p = _section("harness.plugins_heading", lambda: (p_ok, p_lines))
    r_m = _section("harness.modules_heading", lambda: (m_ok, m_lines))
    return max(rc, r_p, r_m)


def main(argv):
    repo = HERE
    if "--selftest" in argv:
        return _selftest()
    if "--lang-smoke" in argv:
        return _run_all_sections(repo, lang_smoke=True)
    if "--affected" in argv:
        rc, full = _run_affected_gates(repo)
        if not full:
            return rc
        rc = rc or _section("harness.plugins_heading", lambda: run_plugins(repo))
        return rc or _section("harness.modules_heading", lambda: run_modules(repo))
    return _run_all_sections(repo, lang_smoke=False)


# -- selftest -----------------------------------------------------------------

def _fixture(files, listing=None):
    """Build a fixture repo and run `run_gates`. Returns (ok, n, bad, lines)."""
    d = tempfile.mkdtemp()
    try:
        for rel, body in files.items():
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w", encoding="utf-8").write(body)
        return run_gates(d, listing=listing)
    finally:
        shutil.rmtree(d, True)


GOOD_GATE = '''import sys
print("=== %d PASS / 0 FAIL ===")
sys.exit(0 if "--selftest" in sys.argv else 0)
'''


def _cases():
    return [
        # (1) healthy input reports nothing: advertises --selftest, emits a summary line, rc=0
        ("harness.good_gate_is_green",
         lambda: _fixture({"zreflect/check_ok.py": GOOD_GATE % 3,
                           }, listing=["zreflect/check_ok.py"])[0]),
        # (2) what should be reported must be reported
        ("★ harness.gate_without_selftest_entry_is_red",
         lambda: not _fixture({"zreflect/check_silent.py": "import sys\nsys.exit(0)\n"},
                              listing=["zreflect/check_silent.py"])[0]),
        ("★ harness.gate_that_cannot_go_red_is_red",
         lambda: not _fixture(
             {"zreflect/check_bad.py":
              'import sys\nprint("=== 1 PASS / 1 FAIL ===")\n'
              'sys.exit(1 if "--selftest" in sys.argv else 0)\n'},
             listing=["zreflect/check_bad.py"])[0]),
        ("★ harness.gate_without_summary_is_red",
         lambda: not _fixture(
             {"zreflect/check_nosummary.py": 'import sys\nsys.exit(0)\n'},
             listing=["zreflect/check_nosummary.py"])[0]),
        ("★ harness.missing_file_is_red",
         lambda: not _fixture({}, listing=["zreflect/check_gone.py"])[0]),
        # (3) empty input must be reported -- zero-value guard
        ("★ harness.no_gates_at_all_is_red",
         lambda: not _fixture({}, listing=[])[0]),
        # The summary-line criterion itself has teeth (criterion lives in machine.is_summary)
        ("★ harness.summary_shape_can_red", lambda: _summary_shape_ok()),
        ("★ harness.undeclared_module_reported_cleanly", _undeclared_module_ok),
        ("★ harness.affected_uses_impact_plan", lambda: _affected_plan_wired_ok()),
    ]


def _affected_plan_wired_ok():
    import contextlib  # noqa: PLC0415
    import io  # noqa: PLC0415
    from unittest.mock import patch  # noqa: PLC0415

    import impact  # noqa: PLC0415
    import registry  # noqa: PLC0415

    g_list = [{"file": "zreflect/check_demo.py", "knobs": (), "scopes": ("*.py",)}]
    ok_tuple: tuple[bool, int, int, list[str]] = (True, 1, 0, [])
    mod = sys.modules[__name__]
    with (patch.object(registry, "gates", return_value=(g_list, [])),
          patch.object(impact, "git_changed_files", return_value=["app.py"]),
          patch.object(mod, "run_gates", return_value=ok_tuple) as rg,
          patch.object(mod, "run_modules", return_value=ok_tuple) as rm,
          contextlib.redirect_stdout(io.StringIO())):
        rc_sel = main(["--affected"])
    sel_ok = (rc_sel == 0 and rg.call_count == 1
              and rg.call_args.kwargs.get("listing") == ["zreflect/check_demo.py"]
              and rm.call_count == 0)
    with (patch.object(registry, "gates", return_value=(g_list, [])),
          patch.object(impact, "git_changed_files", return_value=["zreflect/gate.py"]),
          patch.object(mod, "run_gates", return_value=ok_tuple) as rg2,
          patch.object(mod, "run_plugins", return_value=ok_tuple) as rp2,
          patch.object(mod, "run_modules", return_value=ok_tuple) as rm2,
          contextlib.redirect_stdout(io.StringIO())):
        rc_fb = main(["--affected"])
    fb_ok = (rc_fb == 0 and rg2.call_count == 1 and rp2.call_count == 1 and rm2.call_count == 1)
    return sel_ok and fb_ok


def _undeclared_module_ok():
    import tempfile  # noqa: PLC0415
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, "zreflect"))
        open(os.path.join(d, "zreflect", "stray.py"), "w", encoding="utf-8").write("x = 1\n")
        ok, lines = run_modules(d)
        return not ok and any("stray.py" in ln for ln in lines)
    finally:
        shutil.rmtree(d, True)


def _summary_shape_ok():
    import i18n  # noqa: PLC0415
    return i18n.is_summary("=== 3 PASS / 0 FAIL ===") and \
        not i18n.is_summary("=== 3 PASS / 0 fail ===")


def _selftest():
    from gate import selftest  # noqa: PLC0415
    return selftest(M("gate.title.harness"), _cases())


MODULE = {"selftest": True}

if __name__ == "__main__":
    from gate import activate_or_fatal  # noqa: PLC0415
    rc = activate_or_fatal()
    sys.exit(rc or main(sys.argv[1:]))
