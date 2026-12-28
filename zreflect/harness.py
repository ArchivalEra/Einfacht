#!/usr/bin/env python3
"""Unified discovery roster, phase runner, changed-hook runner, and selftest harness."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402
import steps  # noqa: E402
from i18n import M, fatal, main_selftest_or  # noqa: E402

HERE = knobs.tool_repo()
_MAX_GATE_BULLETS = 5
_MAX_GATE_LINES = 6


def _exempt_modules(root=None):
    raw_val = (knobs.raw("REFLECT_MEASURE_MODULE", root) or "").strip()
    return (raw_val,) if raw_val else ()


def _local_prefix_for(local_dir, base_root):
    try:
        rel = os.path.relpath(local_dir, base_root).replace(os.sep, "/")
    except ValueError:
        rel = ".."
    if rel in ("", ".") or rel.startswith(".."):
        return os.path.basename(os.path.normpath(local_dir))
    return rel


def _discover_all(zdir=None, *, local_dir=None, root=None):
    base_root = knobs.repo_root(root)
    d = zdir if zdir is not None else knobs.zdir()
    exempt = _exempt_modules(base_root)
    if zdir is not None and local_dir is None:
        return meta.discover_dir(d, "zreflect", check_modules=True, exempt_modules=exempt)
    if local_dir is not None:
        ldir = local_dir
        ldir_name = _local_prefix_for(local_dir, base_root)
    else:
        ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR", base_root)
        ldir = os.path.join(base_root, ldir_name)
    return meta.discover_all(
        d,
        ldir if os.path.isdir(ldir) else None,
        local_prefix=ldir_name,
        exempt_modules=exempt,
    )


def modules(zdir=None, *, root=None):
    """Discover `MODULE` declarations under `zdir`; return `(declared, undeclared)`."""
    res = _discover_all(zdir, root=root)
    return res["mods"], res["undecl"]


def selftest_modules(zdir=None, *, root=None):
    """Return `(runnable_module_files, missing_selftest_entry_files)`."""
    res = _discover_all(zdir, root=root)
    return res["st_ok"], res["st_miss"]


def gates(zdir=None, *, local_dir=None, root=None):
    """Discover literal `GATE = {...}` declarations in `zreflect/` and local dir; return `(gates, missing)`."""
    res = _discover_all(zdir, local_dir=local_dir, root=root)
    return res["gs"], res["missing"]


def plugins(hooks_dir=None, *, root=None):
    """Discover non-gate scripts under `REFLECT_LOCAL_DIR` exposing `--selftest`."""
    base_root = knobs.repo_root(root)
    ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR", base_root)
    d = hooks_dir if hooks_dir is not None else os.path.join(base_root, ldir_name)
    prefix = _local_prefix_for(d, base_root) if hooks_dir is not None else ldir_name
    return meta.discover_plugins(d, local_prefix=prefix)


def gates_without_selftest(root=None):
    """Return declared gate files that lack an AST-verified `--selftest` dispatch."""
    base_root = knobs.repo_root(root)
    gs, _ = gates(root=base_root)
    return [g["file"] for g in gs if not meta.file_has_selftest(os.path.join(base_root, g["file"]))]


def _gate_problems(gs, missing, *, root=None):
    out = []
    if missing:
        out.append(M("registry.missing_declaration", files=", ".join(missing)))
    known = knobs.phases(root)
    reg_keys = set(knobs.REGISTRY)
    for g in gs:
        if g.get("runs_at", "commit") not in known:
            out.append(M("registry.unknown_phase", file=g["file"],
                         runs_at=g.get("runs_at"), phases=" | ".join(known)))
        for k in g.get("knobs") or ():
            if k not in reg_keys:
                out.append(M("knobs.phantom_token", token=f"{g['file']}:{k}"))
    if not gs and not missing:
        out.append(M("registry.empty_roster"))
    return out


def _resolve_mod_checks(mods, mods_missing, undeclared, errors, *, root=None):
    disc_errors = list(errors or ())
    if mods is None and (mods_missing is None or undeclared is None):
        disc = meta.discover_dir(
            knobs.zdir(), "zreflect", check_modules=True, exempt_modules=_exempt_modules(root),
        )
        return (
            disc["st_ok"],
            disc["st_miss"],
            disc["undecl"] if undeclared is None else undeclared,
            disc["errors"] if errors is None else disc_errors,
        )
    if mods is None or mods_missing is None:
        m_ok, m_miss = selftest_modules(root=root)
        return m_ok, m_miss, undeclared, disc_errors
    return mods, mods_missing, undeclared, disc_errors


def problems(gs, missing, mods=None, mods_missing=None, knob_problems=None, undeclared=None, errors=None, *, root=None, verify_trust: bool = True):
    """Reconcile declarations, phases, `GATE["knobs"]`, `knobs.json`, and `SEAL.json`."""
    mods, mods_missing, undeclared, disc_errors = _resolve_mod_checks(
        mods, mods_missing, undeclared, errors, root=root,
    )
    out = _gate_problems(gs, missing, root=root) + disc_errors
    if mods_missing:
        out.append(M("registry.selftest_no_entry", files=", ".join(mods_missing)))
    if not mods:
        out.append(M("registry.no_module_selftest"))
    undecl = modules(root=root)[1] if undeclared is None else undeclared
    if undecl:
        out.append(M("registry.undeclared_module", files=", ".join(undecl)))
    raw_kp = knobs.config_problems(root) if knob_problems is None else knob_problems
    out += [i18n.format_issue(p) for p in raw_kp]
    if verify_trust:
        import trust  # noqa: PLC0415
        if trust.seal_exists() or os.path.isfile(os.path.join(knobs.zdir(), "trust.py")):
            out += trust.verify_problems()
    return out


def _run_step_cmd(argv, *, cwd, root=None, timeout_knob="REFLECT_HARNESS_TIMEOUT"):
    eff_root = root or cwd
    timeout = knobs.positive_number(timeout_knob, eff_root)[0]
    steps_file = knobs.get("REFLECT_STEPS", eff_root)
    return steps.run_step(
        {"argv": list(argv)},
        timeout=timeout,
        cwd=cwd,
        root=eff_root,
        steps_file=steps_file,
    )


def default_runner(f, repo_root=None):
    """Execute gate file `f` in `repo_root or knobs.repo_root()` via `steps.run_step`."""
    root = knobs.repo_root(repo_root)
    return _run_step_cmd([sys.executable, f], cwd=root, root=root, timeout_knob="REFLECT_HARNESS_TIMEOUT")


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


def _pluggable_gates(root=None):
    gs, _ = gates(root=root)
    return frozenset(os.path.basename(g["file"]) for g in gs if g.get("optional"))


def _off_policy_error(off_list, pluggable=None, *, root=None):
    plugs = _pluggable_gates(root) if pluggable is None else pluggable
    core_off = [f for f in off_list if os.path.basename(f) not in plugs]
    if core_off:
        return M("registry.core_gate_off", files=", ".join(core_off))
    declared_off = {os.path.basename(s) for s in knobs.get_list("REFLECT_OFF_GATES", root)}
    undeclared_off = [f for f in off_list if os.path.basename(f) not in declared_off]
    if undeclared_off:
        return M("registry.pluggable_off_undeclared", files=", ".join(undeclared_off))
    return None


def _emit_run_result(phase, res, *, root=None):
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
        off_err = _off_policy_error(res["off_list"], root=root)
        if off_err is not None:
            return fatal(off_err)
    return 1 if (res["failed"] or res.get("fatal") or res.get("error")) else 0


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


def run_phase(phase, gates_list, runner=None, repo_root=None, *, default_parallel=None):
    """Run phase gates via unified owner pool (`Local > Global`, `serial_group` then `parallel_group`)."""
    run = runner or (lambda f: default_runner(f, repo_root))
    res: dict[str, Any] = {
        "ran": 0, "off": 0, "skipped": 0, "failed": 0, "fatal": 0, "error": 0,
        "off_list": [], "skip_list": [], "fail_list": [], "fatal_list": [],
        "error_list": [], "fail_out": {},
    }
    selected = [
        item for item in gates_list
        if not (isinstance(item, dict) and item.get("runs_at") not in (None, phase))
    ]
    base = default_parallel if isinstance(default_parallel, bool) else knobs.parallel_default(repo_root)

    def _file_of(item):
        return item["file"] if isinstance(item, dict) else item

    def _par_of(item):
        return item.get("parallel") if isinstance(item, dict) else None

    outputs = steps.run_owners(
        selected,
        lambda it: run(_file_of(it)),
        parallel_of=_par_of,
        default_parallel=base,
    )
    for item, (rc, out) in zip(selected, outputs, strict=True):
        _record_gate_result(res, _file_of(item), rc, out)
    return res


def _tail(text, n=5):
    """Lines to relay on failure: prefer `fail |` / `FATAL:` lines; keep head+tail on crashes."""
    all_lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    notable = [ln for ln in all_lines if ln.lstrip().startswith(("fail |", "FATAL:"))]
    if notable:
        return notable[:n]
    if len(all_lines) <= n or n <= 2:
        return all_lines[-n:]
    return [all_lines[0], all_lines[1], "...", *all_lines[-(n - 2):]]


def _has_summary(text):
    for ln in (text or "").splitlines():
        s = ln.strip()
        if i18n.is_summary(s):
            parts = s.split()
            if int(parts[1]) >= 1 and int(parts[4]) == 0:
                return True
    return False


def _local_dir(repo):
    return os.path.join(repo, knobs.dir_name("REFLECT_LOCAL_DIR", repo))


def _derive_gates(repo):
    return gates(os.path.join(repo, "zreflect"), local_dir=_local_dir(repo), root=repo)


def _derive_plugins(repo, gate_files=None):
    names = plugins(_local_dir(repo), root=repo)
    if gate_files is None:
        gs, _ = _derive_gates(repo)
        gate_files = {g["file"] for g in gs}
    return [p for p in names if p not in gate_files]


def _parallel_pref(repo):
    par, err = knobs.parallel_with_status(repo)
    if err is not None:
        return False, str(i18n.format_issue(err))
    return bool(par), None


def _gate_parallel_map(repo, listing, known_gates=None):
    if known_gates is not None:
        return {g["file"]: g.get("parallel") for g in known_gates}
    par_map: dict[str, bool | None] = {}
    for rel in listing:
        g_decl, _m_decl, _tree = meta.parse_file(os.path.join(repo, rel), rel)
        par_val = g_decl.get("parallel") if g_decl is not None else None
        par_map[rel] = par_val if isinstance(par_val, bool) else None
    return par_map


def _exec_tasks(repo, tasks, use_par):
    return steps.run_owners(
        tasks,
        lambda t: (t[0], _run_selftest_target(repo, t[1], check_advert=t[2])),
        parallel_of=lambda t: t[3],
        default_parallel=use_par,
    )


def _ok_msg(path, out):
    last = _tail(out, 1)
    summary = last[0].strip("= ") if last else ""
    return str(M("harness.gate_ok", file=path, summary=summary))


def _run_selftest_target(repo, rel, *, cmd=None, check_advert=False):
    """Run one gate/plugin/module selftest via `steps.run_step`; return `(passed?, lines)`."""
    f = os.path.join(repo, rel)
    if not os.path.isfile(f):
        return False, [str(M("harness.missing_file", file=rel))]
    if check_advert and not meta.file_has_selftest(f):
        return False, [str(M("harness.no_selftest_entry", file=rel))]
    argv = cmd or [sys.executable, f, "--selftest"]
    rc, out = _run_step_cmd(argv, cwd=repo, root=repo, timeout_knob="REFLECT_HARNESS_TIMEOUT")
    if rc != 0:
        return False, [str(M("harness.selftest_failed", file=rel))] + ["      " + ln for ln in _tail(out)]
    if not _has_summary(out):
        return False, [str(M("harness.no_machine_summary", file=rel))]
    return True, [_ok_msg(rel, out)]


def run_gates(repo, listing=None):
    """Run a group of gates' selftests. Returns `(ok, n, bad, lines)`."""
    missing_decl: list[str] = []
    known_gates = None
    if listing is None:
        known_gates, missing_decl = _derive_gates(repo)
        listing = [g["file"] for g in known_gates]
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, 0, 1, [par_err]
    par_map = _gate_parallel_map(repo, listing, known_gates)
    tasks = [("gate", r, True, par_map.get(r)) for r in listing]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    ok, lines = _format_gate_section(missing_decl, results)
    n = len(results)
    bad = len(missing_decl) + sum(0 if passed else 1 for passed, _ in results)
    if n == 0:
        bad += 1
    return ok, n, bad, lines


def run_plugins(repo):
    """Pluggable plugins (excluding gate files). Returns `(ok, lines)`."""
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, [par_err]
    names = _derive_plugins(repo)
    tasks = [("plugin", p, False, None) for p in names]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    return _format_plugin_section(names, results)


def _prepare_module_targets(repo, *, lang_smoke=False):
    z = os.path.join(repo, "zreflect")
    disc = meta.discover_dir(z, "zreflect", check_modules=True, exempt_modules=_exempt_modules(repo))
    if disc["undecl"]:
        return None, [str(M("registry.undeclared_module", files=", ".join(disc["undecl"])))]
    if disc["st_miss"]:
        return None, [str(M("harness.no_selftest_entry", file=m)) for m in disc["st_miss"]]
    gate_files = {g["file"] for g in disc["gs"]}
    lang_inv = {m["file"] for m in disc["mods"] if m.get("lang_invariant")}
    targets = [
        m for m in disc["st_ok"]
        if m not in gate_files and (not lang_smoke or m not in lang_inv)
    ]
    return targets, []


def run_modules(repo, *, lang_smoke=False):
    """Platform modules' selftests (skipping `lang_invariant` modules in `lang_smoke`)."""
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, [par_err]
    targets, err_lines = _prepare_module_targets(repo, lang_smoke=lang_smoke)
    if targets is None:
        return False, err_lines
    tasks = [("module", m, False, None) for m in targets]
    results = [r for _k, r in _exec_tasks(repo, tasks, use_par)]
    return _format_module_section(targets, results)


def _section(heading, runner):
    """PINNED: section dispatcher receives static harness.section_* literal."""
    print(str(M(heading)))
    ok, *_, lines = runner()
    for ln in lines:
        print(ln)
    return 0 if ok else 1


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
        return fatal(par_err)
    known_gates, missing_decl = _derive_gates(repo)
    plug_names = _derive_plugins(repo, {g["file"] for g in known_gates})
    mod_targets, mod_err = _prepare_module_targets(repo, lang_smoke=lang_smoke)
    tasks: list[tuple[str, str, bool, bool | None]] = [
        ("gate", g["file"], True, g.get("parallel")) for g in known_gates
    ]
    tasks += [("plugin", p, False, None) for p in plug_names]
    tasks += [("module", m, False, None) for m in (mod_targets or ())]
    raw = _exec_tasks(repo, tasks, use_par)
    g_res = [r for k, r in raw if k == "gate"]
    p_res = [r for k, r in raw if k == "plugin"]
    m_res = [r for k, r in raw if k == "module"]
    g_ok, g_lines = _format_gate_section(missing_decl, g_res)
    p_ok, p_lines = _format_plugin_section(plug_names, p_res)
    m_ok, m_lines = ((False, mod_err) if mod_targets is None else _format_module_section(mod_targets, m_res))
    rc = _section("harness.heading", lambda: (g_ok, g_lines))
    r_p = _section("harness.plugins_heading", lambda: (p_ok, p_lines))
    r_m = _section("harness.modules_heading", lambda: (m_ok, m_lines))
    return max(rc, r_p, r_m)


def _exec_changed_hooks(repo, hooks, eff_path, runner):
    rc_max = 0
    for g in hooks:
        if runner is not None:
            rc, out = runner(g["file"], eff_path)
        else:
            rc, out = _run_step_cmd(
                [sys.executable, g["file"], "--changed", eff_path],
                cwd=repo,
                root=repo,
                timeout_knob="REFLECT_REPLAY_TIMEOUT",
            )
        if rc != 0:
            if out:
                sys.stderr.write(out if out.endswith("\n") else out + "\n")
            rc_max = max(rc_max, 2 if rc is None or rc == 2 else 1)
    return rc_max


def run_changed(repo, changed_path, *, runner=None):
    """Run all `changed_hook: True` gates against `changed_path` (skipping optional `REFLECT_OFF_GATES`)."""
    disc = _discover_all(os.path.join(repo, "zreflect"), local_dir=_local_dir(repo), root=repo)
    if disc["errors"]:
        for err in disc["errors"]:
            print(f"  · {err}", file=sys.stderr)
        return 1
    off = {os.path.basename(x) for x in knobs.get_list("REFLECT_OFF_GATES", repo)}
    hooks = [
        g for g in disc["gs"]
        if g.get("changed_hook")
        and not (g.get("optional") and os.path.basename(g["file"]) in off)
    ]
    if not hooks:
        return 0
    tmp_path = None
    eff_path = changed_path
    if changed_path == "-":
        fd, tmp_path = tempfile.mkstemp()
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(sys.stdin.read())
        eff_path = tmp_path
    try:
        return _exec_changed_hooks(repo, hooks, eff_path, runner)
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def run_lang_smoke_all(repo):
    """Run `--lang-smoke` for every installed language pack via `steps.run_owners`."""
    langs = i18n.installed_langs()
    if not langs:
        return fatal(M("knobs.pack_sync_empty", pack_dir=i18n.pack_dir()))
    script = os.path.join(repo, "zreflect", "harness.py")
    if not os.path.isfile(script):
        script = os.path.abspath(__file__)
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return fatal(par_err)

    def _one_lang(lang):
        code = (
            "import os, sys; "
            "os.environ['REFLECT_LANG']=sys.argv[1]; "
            f"os.environ[{knobs.ENV_ROOT!r}]=sys.argv[3]; "
            "sys.path.insert(0, os.path.dirname(sys.argv[2])); "
            "import harness, i18n; "
            "rc=i18n.activate_or_fatal(); "
            "sys.exit(rc) if rc else sys.exit(harness.main(['--lang-smoke']))"
        )
        rc, out = _run_step_cmd(
            [sys.executable, "-c", code, lang, script, repo],
            cwd=repo,
            root=repo,
            timeout_knob="REFLECT_HARNESS_TIMEOUT",
        )
        return lang, rc, out

    results = steps.run_owners(langs, _one_lang, default_parallel=use_par)
    rc_max = 0
    for lang, rc, out in results:
        if rc != 0:
            print(i18n.emit("fail", f"lang-smoke:{lang} (rc={rc})"))
            for ln in _tail(out, 8):
                print(f"      {ln}")
            rc_max = max(rc_max, 2 if rc is None or rc == 2 else 1)
        else:
            print(i18n.emit("pass", f"lang-smoke:{lang}"))
    return rc_max


def _arg_after(argv, flag):
    for i, a in enumerate(argv):
        if a == flag:
            if len(argv) <= i + 1 or (argv[i + 1].startswith("-") and argv[i + 1] != "-"):
                return None
            return argv[i + 1]
        if a.startswith(flag + "="):
            val = a[len(flag) + 1:]
            return val if val else None
    return None


def _validated_roster(root=None):
    import trust  # noqa: PLC0415
    disc = _discover_all(root=root)
    gs, missing = disc["gs"], disc["missing"]
    reg_probs = problems(
        gs, missing, mods=disc["st_ok"], mods_missing=disc["st_miss"],
        undeclared=disc["undecl"], errors=disc["errors"], root=root,
    ) + trust.check_knobs_anchor(root=root)
    return gs, reg_probs


def _main_run(argv, *, root=None):
    phase = _arg_after(argv, "--run")
    if phase not in knobs.phases(root):
        return fatal(M("registry.empty_phase", phase=phase))
    gs, reg_probs = _validated_roster(root=root)
    if reg_probs:
        for p in reg_probs:
            print("  · %s" % p, file=sys.stderr)
        return 1
    phase_gs = [g for g in gs if g.get("runs_at", "commit") == phase]
    if not phase_gs:
        return fatal(M("registry.empty_phase", phase=phase))
    return _emit_run_result(phase, run_phase(phase, phase_gs, repo_root=root), root=root)


def _main_run_all(*, root=None, runner=None):
    gs, reg_probs = _validated_roster(root=root)
    if reg_probs:
        for p in reg_probs:
            print("  · %s" % p, file=sys.stderr)
        return 1
    rc_max = 0
    for phase in knobs.phases(root):
        phase_gs = [g for g in gs if g.get("runs_at", "commit") == phase]
        if not phase_gs:
            return fatal(M("registry.empty_phase", phase=phase))
        res = run_phase(phase, phase_gs, runner=runner, repo_root=root)
        rc = _emit_run_result(phase, res, root=root)
        if rc != 0:
            rc_max = max(rc_max, rc)
    return rc_max


def _main_gates(root=None):
    gs, probs = _validated_roster(root=root)
    for x in probs:
        print("  · %s" % x, file=sys.stderr)
    if probs:
        return fatal(M("registry.roster_problems", count=len(probs)))
    for g in gs:
        print("%s\t%s\t%s" % (g["file"], g["name"], g["desc"]))
    return 0


def _main_selftest_mods(root=None):
    disc = _discover_all(root=root)
    mods, missing = disc["st_ok"], disc["st_miss"]
    for err in disc["errors"]:
        print(f"  · {err}", file=sys.stderr)
    if disc["undecl"]:
        print(M("registry.undeclared_module", files=", ".join(disc["undecl"])), file=sys.stderr)
    for m in missing:
        print(M("registry.selftest_no_entry_cli", file=m), file=sys.stderr)
    if not mods and not missing and not disc["errors"] and not disc["undecl"]:
        print(M("registry.no_module_selftest"), file=sys.stderr)
    if disc["errors"] or disc["undecl"] or missing or not mods:
        return 1
    print("\n".join(mods))
    return 0


_KNOWN_FLAGS = frozenset({
    "--run", "--run-all", "--run-changed", "--selftest-modules",
    "--gates", "--lang-smoke", "--lang-smoke-all", "--selftest",
})


def _unknown_flag(argv):
    for a in argv:
        if a == "-" or not a.startswith("-"):
            continue
        head = a.split("=", 1)[0]
        if head not in _KNOWN_FLAGS:
            return a
    return None


def _has_flag(argv, flag):
    return flag in argv or any(a.startswith(flag + "=") for a in argv)


def _main_run_changed(argv, repo):
    changed_path = _arg_after(argv, "--run-changed")
    if not changed_path:
        return fatal(M("registry.unknown_flag", flag="--run-changed"))
    return run_changed(repo, changed_path)


def main(argv):
    """Unified CLI entry point for discovery, phase execution, changed hooks, and selftests."""
    bad = _unknown_flag(argv)
    if bad is not None:
        return fatal(M("registry.unknown_flag", flag=bad))
    repo = knobs.repo_root()
    if _has_flag(argv, "--run"):
        return _main_run(argv, root=repo)
    if _has_flag(argv, "--run-changed"):
        return _main_run_changed(argv, repo)
    simple = {
        "--run-all": lambda: _main_run_all(root=repo),
        "--selftest-modules": lambda: _main_selftest_mods(root=repo),
        "--gates": lambda: _main_gates(root=repo),
        "--lang-smoke-all": lambda: run_lang_smoke_all(repo),
        "--lang-smoke": lambda: _run_all_sections(repo, lang_smoke=True),
    }
    for flag, handler in simple.items():
        if flag in argv:
            return handler()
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


def _nosummary_is_red():
    ok, _n, _bad, lines = _fixture(
        {"zreflect/check_nosummary.py":
         'import sys\nsys.exit(0 if "--selftest" in sys.argv else 0)\n'},
        listing=["zreflect/check_nosummary.py"],
    )
    want = str(M("harness.no_machine_summary", file="zreflect/check_nosummary.py"))
    return not ok and any(want in ln for ln in lines)


def _undeclared_module_ok():
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, "zreflect"))
        open(os.path.join(d, "zreflect", "stray.py"), "w", encoding="utf-8").write("x = 1\n")
        ok, lines = run_modules(d)
        return not ok and any("stray.py" in ln for ln in lines)
    finally:
        shutil.rmtree(d, True)


def _summary_shape_ok():
    return i18n.is_summary("=== 3 PASS / 0 FAIL ===") and not i18n.is_summary("=== 3 PASS / 0 fail ===")


def _emit_bullets_ok():
    joined = "\n".join(_format_gate_output(
        "hdr\n" + "\n".join("  \u00b7 p%d" % i for i in range(1, 8))))
    return "  \u00b7 p1" in joined and "  \u00b7 p5" in joined and "  \u00b7 p6" not in joined and "2" in joined


def _off_policy_ok():
    core = _off_policy_error(["zreflect/check_facts.py"])
    undecl = _off_policy_error(["zreflect/doctor.py"]) if not knobs.get_list("REFLECT_OFF_GATES") else None
    return (core is not None and core.code == "registry.core_gate_off"
            and (undecl is None or undecl.code == "registry.pluggable_off_undeclared"))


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
    ph_sk = run_phase(
        "commit", ["s.py"],
        runner=lambda _f: (0, "ok line\nSKIP: hidden on stderr\n"),
        default_parallel=False,
    )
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


def _custom_phase_and_run_all_ok():
    import contextlib  # noqa: PLC0415
    import io  # noqa: PLC0415
    from unittest.mock import patch  # noqa: PLC0415

    import trust  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        ld = os.path.join(rt, "reflect-local")
        os.makedirs(ld)
        open(os.path.join(ld, "check_answer.py"), "w", encoding="utf-8").write(
            '"""Custom phase probe."""\n'
            "GATE = {'runs_at': 'lab'}\n"
            "if __name__ == '__main__':\n    print('answer-ok')\n"
        )
        with open(os.path.join(rt, knobs.CONFIG_NAME), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PHASES": "lab"}\n')
        local_res = meta.discover_dir(ld, "reflect-local", check_modules=False)
        found, miss = local_res["gs"], local_res["missing"]
        lab_files = [g["file"] for g in found if g.get("runs_at") == "lab"]
        commit_files = [g["file"] for g in found if g.get("runs_at") == "commit"]
        if miss or lab_files != ["reflect-local/check_answer.py"] or "reflect-local/check_answer.py" in commit_files:
            return False
        if problems(found, miss, mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[], root=rt, verify_trust=False):
            return False
        seen = []

        def _rec(f):
            seen.append(f)
            return 0, "ok"

        ph_lab = run_phase("lab", found, runner=_rec, repo_root=rt)
        ph_commit = run_phase("commit", found, runner=lambda f: (0, "ok"), repo_root=rt)
        if not (ph_lab["ran"] == 1 and seen == ["reflect-local/check_answer.py"] and ph_commit["ran"] == 0):
            return False
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        open(os.path.join(zd, "check_c.py"), "w", encoding="utf-8").write(
            'GATE = {"runs_at": "commit"}\n'
        )
        open(os.path.join(zd, "check_s.py"), "w", encoding="utf-8").write(
            'GATE = {"runs_at": "start-of-work"}\n'
        )
        open(os.path.join(zd, "m.py"), "w", encoding="utf-8").write(
            'MODULE = {"selftest": True}\nimport sys\nif "--selftest" in sys.argv: pass\n'
        )
        seen_all = []

        def _rec_all(f):
            seen_all.append(f)
            return 0, "ok"

        with (patch.object(knobs, "zdir", return_value=zd),
              patch.object(trust, "verify_problems", return_value=[]),
              patch.object(trust, "check_knobs_anchor", return_value=[]),
              contextlib.redirect_stdout(io.StringIO()),
              contextlib.redirect_stderr(io.StringIO())):
            rc_ok = _main_run_all(root=rt, runner=_rec_all)
            with open(os.path.join(rt, knobs.CONFIG_NAME), "w", encoding="utf-8") as fh:
                fh.write('{"REFLECT_PHASES": "lab,empty_phase"}\n')
            rc_empty = _main_run_all(root=rt, runner=_rec_all)
        return (
            rc_ok == 0
            and set(seen_all) == {
                "zreflect/check_c.py",
                "zreflect/check_s.py",
                "reflect-local/check_answer.py",
            }
            and rc_empty == 2
        )


def _gate_knobs_validation_ok():
    fake = [{"file": "zreflect/check_bad.py", "name": "check_bad", "desc": "d",
             "knobs": ("REFLECT_NO_SUCH_KNOB",),
             "runs_at": "commit", "optional": False, "parallel": None}]
    probs = problems(fake, [], mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[], verify_trust=False)
    return any(getattr(p, "code", "") == "knobs.phantom_token" for p in probs)


def _run_changed_ok():
    import contextlib  # noqa: PLC0415
    import io  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        open(os.path.join(zd, "check_yes.py"), "w", encoding="utf-8").write(
            'GATE = {"changed_hook": True, "optional": True}\n'
            'import sys\nif __name__ == "__main__": sys.exit(0)\n'
        )
        open(os.path.join(zd, "check_req.py"), "w", encoding="utf-8").write(
            'GATE = {"changed_hook": True, "optional": False}\n'
            'import sys\nif __name__ == "__main__": sys.exit(0)\n'
        )
        open(os.path.join(zd, "check_no.py"), "w", encoding="utf-8").write(
            'GATE = {}\nimport sys\nif __name__ == "__main__": sys.exit(0)\n'
        )
        seen = []

        def _rec_changed(f, p):
            seen.append((f, p))
            return 0, ""

        rc = run_changed(rt, "changed.txt", runner=_rec_changed)
        if rc != 0 or sorted(seen) != [
            ("zreflect/check_req.py", "changed.txt"),
            ("zreflect/check_yes.py", "changed.txt"),
        ]:
            return False
        open(os.path.join(rt, knobs.CONFIG_NAME), "w", encoding="utf-8").write(
            '{"REFLECT_OFF_GATES": "check_yes.py,check_req.py"}\n'
        )
        seen_off = []

        def _rec_off(f, p):
            seen_off.append((f, p))
            return 0, ""

        rc_off = run_changed(rt, "changed.txt", runner=_rec_off)
        if rc_off != 0 or seen_off != [("zreflect/check_req.py", "changed.txt")]:
            return False
        open(os.path.join(zd, "broken.py"), "w", encoding="utf-8").write("def (:\n")
        with contextlib.redirect_stderr(io.StringIO()):
            rc_err = run_changed(rt, "changed.txt", runner=_rec_off)
        return rc_err != 0


def _lang_invariant_skipped_ok():
    with tempfile.TemporaryDirectory() as rt:
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        open(os.path.join(zd, "mod_inv.py"), "w", encoding="utf-8").write(
            'MODULE = {"selftest": True, "lang_invariant": True}\n'
            'import sys\nif "--selftest" in sys.argv: pass\n'
        )
        open(os.path.join(zd, "mod_lang.py"), "w", encoding="utf-8").write(
            'MODULE = {"selftest": True}\n'
            'import sys\nif "--selftest" in sys.argv: pass\n'
        )
        full, err1 = _prepare_module_targets(rt, lang_smoke=False)
        smoke, err2 = _prepare_module_targets(rt, lang_smoke=True)
        return (not err1 and not err2
                and full == ["zreflect/mod_inv.py", "zreflect/mod_lang.py"]
                and smoke == ["zreflect/mod_lang.py"])


def _cases():
    gs, missing = gates()
    fake_g = [{"file": "zreflect/check_x.py", "name": "check_x", "desc": "d",
               "knobs": ("REFLECT_DOCTOR",),
               "runs_at": "commit", "optional": False, "parallel": None}]
    return [
        ("harness.good_gate_is_green",
         lambda: _fixture({"zreflect/check_ok.py": GOOD_GATE % 3}, listing=["zreflect/check_ok.py"])[0]),
        ("★ harness.gate_without_selftest_entry_is_red",
         lambda: not _fixture({"zreflect/check_silent.py": "import sys\nsys.exit(0)\n"},
                              listing=["zreflect/check_silent.py"])[0]),
        ("★ harness.gate_that_cannot_go_red_is_red",
         lambda: not _fixture(
             {"zreflect/check_bad.py":
              'import sys\nprint("=== 1 PASS / 1 FAIL ===")\n'
              'sys.exit(1 if "--selftest" in sys.argv else 0)\n'},
             listing=["zreflect/check_bad.py"])[0]),
        ("★ harness.gate_without_summary_is_red", _nosummary_is_red),
        ("★ harness.missing_file_is_red",
         lambda: not _fixture({}, listing=["zreflect/check_gone.py"])[0]),
        ("★ harness.no_gates_at_all_is_red",
         lambda: not _fixture({}, listing=[])[0]),
        ("★ harness.summary_shape_can_red", _summary_shape_ok),
        ("★ harness.undeclared_module_reported_cleanly", _undeclared_module_ok),
        ("registry.real_gates_clean", lambda: len(gs) > 0 and problems(gs, missing) == []),
        ("★ registry.missing_declaration_reported",
         lambda: any(p.code == "registry.missing_declaration"
                     for p in problems(gs, ["zreflect/check_orphan.py"],
                                       mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[],
                                       verify_trust=False))),
        ("★ registry.unknown_phase_reported",
         lambda: any(p.code == "registry.unknown_phase"
                     for p in problems([dict(fake_g[0], runs_at="bogus")], [],
                                       mods=["m.py"], mods_missing=[], knob_problems=[], undeclared=[],
                                       verify_trust=False))),
        ("★ harness.unknown_gate_knob_rejected", _gate_knobs_validation_ok),
        ("★ registry.empty_roster",
         lambda: any(p.code == "registry.empty_roster"
                     for p in problems([], [], mods=["m.py"], mods_missing=[],
                                       knob_problems=[], undeclared=[], verify_trust=False))),
        ("★ registry.selftest_no_entry",
         lambda: any(p.code == "registry.selftest_no_entry"
                     for p in problems(gs, missing, mods=["m.py"], mods_missing=["m.py"],
                                       knob_problems=[], undeclared=[], verify_trust=False))),
        ("★ registry.undeclared_module",
         lambda: any(p.code == "registry.undeclared_module"
                     for p in problems(gs, missing, mods=["m.py"], mods_missing=[],
                                       knob_problems=[], undeclared=["zreflect/stray.py"],
                                       verify_trust=False))),
        ("registry.plugins_discovered",
         lambda: f"{knobs.dir_name('REFLECT_LOCAL_DIR')}/hook.py" in plugins()
         and any(g["file"] == "zreflect/doctor.py" for g in gs)),
        ("registry.emit_multi_bullets_bounded", _emit_bullets_ok),
        ("★ registry.custom_phase_isolated_from_commit", _custom_phase_and_run_all_ok),
        ("★ harness.run_changed_respects_flag_and_off", _run_changed_ok),
        ("★ harness.lang_invariant_skipped_in_smoke", _lang_invariant_skipped_ok),
        ("★ registry.off_policy_rejects_core_and_undeclared", _off_policy_ok),
        ("★ registry.phase_tiers_and_local_parallel", _phase_tiers_and_local_parallel_ok),
        ("★ registry.bad_flags_and_missing_run_phase_fail",
         lambda: main(["--run"]) == 2 and main(["--run", "--badflag"]) == 2 and main(["--run-changed"]) == 2),
    ]


MODULE = {"selftest": True, "layer": 6}

if __name__ == "__main__":
    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.harness"), _cases, main))
