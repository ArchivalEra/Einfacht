#!/usr/bin/env python3
"""Thin runner over `knobs.json` `REFLECT_GATES` (`steps` syntax), `--run-changed`, and selftests."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import steps  # noqa: E402
from i18n import M, fatal, main_selftest_or  # noqa: E402

_MAX_GATE_BULLETS = 5
_MAX_GATE_LINES = 6
_CHANGED_TOKEN = "{changed}"
_LANG_INVARIANT_MODULES = frozenset({"trust.py", "facts.py"})


def _local_dir(repo: str) -> str:
    return os.path.join(repo, knobs.dir_name("REFLECT_LOCAL_DIR", repo))


def _exempt_modules(root=None) -> set[str]:
    raw_val = (knobs.raw("REFLECT_MEASURE_MODULE", root) or "").strip()
    if not raw_val:
        return set()
    stem = os.path.splitext(raw_val)[0]
    return {raw_val, f"{stem}.py", stem}


def _module_files(repo: str, *, lang_smoke: bool = False) -> tuple[list[str], list[str]]:
    zdir = os.path.join(repo, "zreflect")
    if not os.path.isdir(zdir):
        return [], []
    gate_rels = set(knobs.gate_scripts(repo))
    exempt = _exempt_modules(repo)
    ok_list: list[str] = []
    miss_list: list[str] = []
    for fn in sorted(os.listdir(zdir)):
        if not fn.endswith(".py") or fn == "__init__.py" or fn in exempt:
            continue
        rel = f"zreflect/{fn}"
        if rel in gate_rels:
            continue
        if lang_smoke and fn in _LANG_INVARIANT_MODULES:
            continue
        if doc.file_has_selftest(os.path.join(zdir, fn)):
            ok_list.append(rel)
        else:
            miss_list.append(rel)
    return ok_list, miss_list


def _plugin_files(repo: str) -> list[str]:
    ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR", repo)
    ldir = os.path.join(repo, ldir_name)
    if not os.path.isdir(ldir):
        return []
    gate_rels = set(knobs.gate_scripts(repo))
    out: list[str] = []
    for fn in sorted(os.listdir(ldir)):
        if not fn.endswith(".py") or fn == "__init__.py":
            continue
        rel = f"{ldir_name}/{fn}"
        if rel not in gate_rels and doc.file_has_selftest(os.path.join(ldir, fn)):
            out.append(rel)
    return out


def _gate_step_problems(base_root: str, gates_map: dict[str, list[dict[str, Any]]]) -> list[str]:
    out: list[str] = []
    if not any(p != knobs.CHANGED_PHASE for p in gates_map):
        out.append(str(M("registry.empty_roster")))
        return out
    steps_file = knobs.get("REFLECT_STEPS", base_root)
    fields, cfg_errs = steps.load_config(base_root, steps_file=steps_file)
    if cfg_errs or fields is None:
        return list(cfg_errs)
    for phase, entries in gates_map.items():
        out.extend(
            f"{phase}: {e}"
            for e in steps.step_shape_problems(
                [_step_of(st) for st in entries], root=base_root, config=fields, steps_file=steps_file,
            )
        )
        for st in entries:
            rel = knobs.step_script_path(st)
            if rel and not os.path.isfile(os.path.join(base_root, rel)):
                out.append(str(M("harness.missing_file", file=rel)))
    return out


def _validated_state(root=None) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    import trust  # noqa: PLC0415
    base_root = knobs.repo_root(root)
    probs = [str(i18n.format_issue(p)) for p in knobs.config_problems(base_root)]
    gmap = knobs.gates_map(base_root)
    if not any(isinstance(p, str) and "REFLECT_GATES" in p for p in probs):
        probs += _gate_step_problems(base_root, gmap)
    if trust.seal_exists() or os.path.isfile(os.path.join(knobs.zdir(), "trust.py")):
        probs += [str(p) for p in trust.verify_problems()]
    probs += [str(p) for p in trust.check_knobs_anchor(root=base_root)]
    return gmap, probs


def _run_step_cmd(step_dict: dict[str, Any], *, cwd: str, root=None, timeout_knob="REFLECT_HARNESS_TIMEOUT"):
    eff_root = root or cwd
    timeout = knobs.positive_number(timeout_knob, eff_root)[0]
    steps_file = knobs.get("REFLECT_STEPS", eff_root)
    return steps.run_step(step_dict, timeout=timeout, cwd=cwd, root=eff_root, steps_file=steps_file)


def _format_gate_output(text: str) -> list[str]:
    lines = [ln.rstrip() for ln in (text or "").splitlines() if ln.strip()]
    shown = lines[:_MAX_GATE_LINES]
    out = ["      " + ln for ln in shown]
    if len(lines) > _MAX_GATE_LINES:
        out.append("      " + str(M("registry.more_items", count=len(lines) - _MAX_GATE_LINES)))
    return out


def _emit_phase_group(files: list[str], maker, fail_out: dict[str, str]) -> None:
    for f in files:
        print(maker(f))
        for ln in _format_gate_output(fail_out.get(f) or ""):
            print(ln)


def _off_policy_error(off_list: list[str], *, root=None):
    declared_off = {os.path.basename(s) for s in knobs.get_list("REFLECT_OFF_GATES", root)}
    undeclared_off = [f for f in off_list if os.path.basename(f) not in declared_off]
    if undeclared_off:
        return M("registry.pluggable_off_undeclared", files=", ".join(undeclared_off))
    return None


def _emit_run_result(phase: str, res: dict[str, Any], *, root=None) -> int:
    print(M("registry.phase_summary", phase=phase, ran=res["ran"], off=res["off"],
            failed=res["failed"], fatal=res.get("fatal", 0), error=res.get("error", 0)))
    fail_out = res.get("fail_out", {})
    _emit_phase_group(res["fail_list"], lambda f: M("registry.phase_failed", file=f), fail_out)
    _emit_phase_group(res.get("fatal_list", ()), lambda f: M("registry.phase_fatal", file=f), fail_out)
    _emit_phase_group(res.get("error_list", ()), lambda f: M("registry.phase_error", file=f), fail_out)
    if res["off_list"]:
        print(M("registry.phase_off_list", count=len(res["off_list"]),
                files=", ".join(res["off_list"])))
        off_err = _off_policy_error(res["off_list"], root=root)
        if off_err is not None:
            print(off_err)
            return 1
    if res["skipped"]:
        print(M("registry.phase_skip_list", count=len(res["skip_list"]),
                files=", ".join(res["skip_list"])))
        print(M("registry.phase_skipped_fail", count=res["skipped"],
                files=", ".join(res["skip_list"])))
        return 1
    if res["error"]:
        return 2
    if res["fatal"]:
        return 2
    return 1 if res["failed"] else 0


def _record_ok_gate(res: dict[str, Any], f: str, out: str) -> None:
    hits = i18n.scan(out or "")
    kinds = {k for _i, k, _ln in hits}
    if "skip" in kinds:
        res["skipped"] += 1
        res["skip_list"].append(f)
    elif "off" in kinds:
        res["off"] += 1
        res["off_list"].append(f)
    else:
        res["ran"] += 1


def _record_gate_result(res: dict[str, Any], f: str, rc: int | None, out: str) -> None:
    if rc == 0:
        _record_ok_gate(res, f, out)
        return
    if rc is None or rc < 0 or rc > 2:
        res["error"] += 1
        res["error_list"].append(f)
    elif rc == 2:
        res["fatal"] += 1
        res["fatal_list"].append(f)
    else:
        res["failed"] += 1
        res["fail_list"].append(f)
    res["fail_out"][f] = out or ""


def _label_of(item: Any) -> str:
    if isinstance(item, dict):
        if isinstance(item.get("file"), str):
            return item["file"]
        rel = knobs.step_script_path(item)
        if rel:
            return rel
        argv = item.get("argv")
        return " ".join(argv) if isinstance(argv, list) else str(item)
    return str(item)


def _step_of(item: Any) -> dict[str, Any]:
    if isinstance(item, dict) and isinstance(item.get("argv"), list):
        return {k: v for k, v in item.items() if k != "parallel"}
    return {"argv": [sys.executable, _label_of(item)]}


def run_phase(phase: str, entries: list[Any], runner=None, repo_root=None, *, default_parallel=None) -> dict[str, Any]:
    """Run phase entries via unified owner pool (`Local > Global`, serial group then parallel group)."""
    _ = phase
    eff_root = knobs.repo_root(repo_root)
    res: dict[str, Any] = {
        "ran": 0, "off": 0, "skipped": 0, "failed": 0, "fatal": 0, "error": 0,
        "off_list": [], "skip_list": [], "fail_list": [], "fatal_list": [],
        "error_list": [], "fail_out": {},
    }
    base = default_parallel if isinstance(default_parallel, bool) else knobs.parallel_default(eff_root)

    def _exec(item):
        if runner is not None:
            return runner(_label_of(item))
        return _run_step_cmd(_step_of(item), cwd=eff_root, root=eff_root)

    def _par_of(item):
        return item.get("parallel") if isinstance(item, dict) else None

    outputs = steps.run_owners(entries, _exec, parallel_of=_par_of, default_parallel=base)
    for item, (rc, out) in zip(entries, outputs, strict=True):
        _record_gate_result(res, _label_of(item), rc, out)
    return res


def _tail(text: str, n: int = 5) -> list[str]:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return lines[-n:] if lines else []


def _parallel_pref(repo: str) -> tuple[bool, str | None]:
    par, err = knobs.parallel_with_status(repo)
    if err is not None:
        return False, str(i18n.format_issue(err))
    return bool(par), None


def _run_selftest_target(repo: str, rel: str, *, check_advert: bool = False) -> tuple[bool, list[str]]:
    f = os.path.join(repo, rel)
    if not os.path.isfile(f):
        return False, [str(M("harness.missing_file", file=rel))]
    if check_advert and not doc.file_has_selftest(f):
        return False, [str(M("harness.no_selftest_entry", file=rel))]
    rc, out = _run_step_cmd(
        {"argv": [sys.executable, f, "--selftest"]},
        cwd=repo,
        root=repo,
        timeout_knob="REFLECT_HARNESS_TIMEOUT",
    )
    if rc != 0:
        return False, [str(M("harness.selftest_failed", file=rel))] + ["      " + ln for ln in _tail(out)]
    if not any(i18n.is_summary(ln) for ln in (out or "").splitlines()):
        return False, [str(M("harness.no_machine_summary", file=rel))]
    last = _tail(out, 1)
    summary = last[0].strip("= ") if last else ""
    return True, [str(M("harness.gate_ok", file=rel, summary=summary))]


def _format_results(empty_msg: object, results: list[tuple[bool, list[str]]]) -> tuple[bool, list[str]]:
    if not results:
        return False, [str(empty_msg)]
    lines: list[str] = []
    ok = True
    for passed, msg_lines in results:
        if not passed:
            ok = False
        lines.extend(msg_lines)
    return ok, lines


def _run_group(repo: str, targets: list[str], *, parallel_map: dict[str, bool | None] | None = None,
               check_advert: bool = False, empty_msg: object) -> tuple[bool, list[str]]:
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, [par_err]
    pmap = parallel_map or {}
    results = steps.run_owners(
        targets,
        lambda rel: _run_selftest_target(repo, rel, check_advert=check_advert),
        parallel_of=lambda rel: pmap.get(rel),
        default_parallel=use_par,
    )
    return _format_results(empty_msg, results)


def _gate_parallel_map(repo: str) -> dict[str, bool | None]:
    out: dict[str, bool | None] = {}
    for entries in knobs.gates_map(repo).values():
        for st in entries:
            rel = knobs.step_script_path(st)
            if rel and isinstance(st.get("parallel"), bool):
                out[rel] = st["parallel"] if out.get(rel) is None else (out[rel] and st["parallel"])
    return out


def run_gates(repo: str, listing: list[str] | None = None) -> tuple[bool, int, int, list[str]]:
    """Run selftests for scheduled gates in `REFLECT_GATES` (or explicit `listing`)."""
    targets = knobs.gate_scripts(repo) if listing is None else list(listing)
    use_par, par_err = _parallel_pref(repo)
    if par_err is not None:
        return False, 0, 1, [par_err]
    pmap = _gate_parallel_map(repo)
    results = steps.run_owners(
        targets,
        lambda rel: _run_selftest_target(repo, rel, check_advert=True),
        parallel_of=lambda rel: pmap.get(rel),
        default_parallel=use_par,
    )
    n = len(results)
    bad = sum(0 if passed else 1 for passed, _ in results)
    if n == 0:
        return False, 0, 1, [str(M("harness.no_gates_found"))]
    lines = [ln for _p, msg_lines in results for ln in msg_lines]
    if bad:
        lines.append(str(M("harness.some_failed", count=n, bad=bad)))
    else:
        lines.append(str(M("harness.all_can_red", count=n)))
    return bad == 0, n, bad, lines


def run_plugins(repo: str) -> tuple[bool, list[str]]:
    return _run_group(repo, _plugin_files(repo), empty_msg=M("harness.no_plugins"))


def run_modules(repo: str, *, lang_smoke: bool = False) -> tuple[bool, list[str]]:
    ok_list, miss_list = _module_files(repo, lang_smoke=lang_smoke)
    if miss_list:
        return False, [str(M("harness.no_selftest_entry", file=m)) for m in miss_list]
    return _run_group(repo, ok_list, empty_msg=M("harness.no_modules_found"))


def _section(heading: object, runner) -> int:
    print(heading)
    ok, lines = runner()
    for ln in lines:
        print(ln)
    return 0 if ok else 1


def _run_all_sections(repo: str, *, lang_smoke: bool = False) -> int:
    rc_g = _section(M("harness.heading"), lambda: run_gates(repo)[::3])
    rc_p = _section(M("harness.plugins_heading"), lambda: run_plugins(repo))
    rc_m = _section(M("harness.modules_heading"), lambda: run_modules(repo, lang_smoke=lang_smoke))
    return max(rc_g, rc_p, rc_m)


def _subst_changed(step_dict: dict[str, Any], eff_path: str) -> dict[str, Any]:
    out = {k: v for k, v in step_dict.items() if k != "parallel"}
    out["argv"] = [eff_path if tok == _CHANGED_TOKEN else tok for tok in step_dict["argv"]]
    return out


def _exec_changed(repo: str, entries: list[dict[str, Any]], eff_path: str, runner) -> int:
    rc_max = 0
    for st in entries:
        rel = knobs.step_script_path(st) or ""
        if runner is not None:
            rc, out = runner(rel, eff_path)
        else:
            rc, out = _run_step_cmd(_subst_changed(st, eff_path), cwd=repo, root=repo,
                                    timeout_knob="REFLECT_REPLAY_TIMEOUT")
        if rc != 0:
            if out:
                sys.stderr.write(out if out.endswith("\n") else out + "\n")
            rc_max = max(rc_max, 2 if rc is None or rc == 2 else 1)
    return rc_max


def run_changed(repo: str, changed_path: str, *, runner=None) -> int:
    """Run `REFLECT_GATES["changed"]` entries against `changed_path` (skipping `REFLECT_OFF_GATES`)."""
    entries = knobs.gate_entries(knobs.CHANGED_PHASE, repo)
    if not entries:
        return 0
    shape_errs = steps.step_shape_problems(
        [_step_of(st) for st in entries], root=repo, steps_file=knobs.get("REFLECT_STEPS", repo),
    )
    if shape_errs:
        for err in shape_errs:
            print(f"  · {err}", file=sys.stderr)
        return 1
    off = {os.path.basename(x) for x in knobs.get_list("REFLECT_OFF_GATES", repo)}
    active = [st for st in entries if os.path.basename(knobs.step_script_path(st) or "") not in off]
    if not active:
        return 0
    tmp_path = None
    eff_path = changed_path
    if changed_path == "-":
        fd, tmp_path = tempfile.mkstemp()
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(sys.stdin.read())
        eff_path = tmp_path
    try:
        return _exec_changed(repo, active, eff_path, runner)
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def run_lang_smoke_all(repo: str) -> int:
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

    def _one_lang(lang: str) -> tuple[str, int | None, str]:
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
            {"argv": [sys.executable, "-c", code, lang, script, repo]},
            cwd=repo,
            root=repo,
            timeout_knob="REFLECT_HARNESS_TIMEOUT",
        )
        return lang, rc, out

    rc_max = 0
    for lang, rc, out in steps.run_owners(langs, _one_lang, default_parallel=use_par):
        if rc != 0:
            print(i18n.emit("fail", f"lang-smoke:{lang} (rc={rc})"))
            for ln in _tail(out, 8):
                print(f"      {ln}")
            rc_max = max(rc_max, 2 if rc is None or rc == 2 else 1)
        else:
            print(i18n.emit("pass", f"lang-smoke:{lang}"))
    return rc_max


def _arg_after(argv: list[str], flag: str) -> str | None:
    if flag not in argv:
        return None
    idx = argv.index(flag)
    if idx + 1 >= len(argv) or argv[idx + 1].startswith("-"):
        return None
    return argv[idx + 1]


def _main_run(argv: list[str], *, root=None) -> int:
    phase = _arg_after(argv, "--run")
    if not phase:
        return fatal(M("registry.unknown_flag", flag="--run"))
    gmap, probs = _validated_state(root)
    if probs:
        for p in probs:
            print(f"  · {p}", file=sys.stderr)
        return 1
    entries = gmap.get(phase)
    if not entries or phase == knobs.CHANGED_PHASE:
        return fatal(M("registry.empty_phase", phase=phase))
    return _emit_run_result(phase, run_phase(phase, entries, repo_root=root), root=root)


def _main_run_all(*, root=None, runner=None) -> int:
    gmap, probs = _validated_state(root)
    if probs:
        for p in probs:
            print(f"  · {p}", file=sys.stderr)
        return 1
    rc_max = 0
    for phase, entries in gmap.items():
        if phase == knobs.CHANGED_PHASE:
            continue
        rc = _emit_run_result(phase, run_phase(phase, entries, runner=runner, repo_root=root), root=root)
        if rc != 0:
            rc_max = max(rc_max, rc)
    return rc_max


def _main_gates(root=None) -> int:
    gmap, probs = _validated_state(root)
    for x in probs:
        print(f"  · {x}", file=sys.stderr)
    if probs:
        return fatal(M("registry.roster_problems", count=len(probs)))
    for phase, entries in gmap.items():
        for st in entries:
            rel = knobs.step_script_path(st) or " ".join(st.get("argv") or ())
            print(f"{phase}\t{rel}")
    return 0


def _main_selftest_mods(root=None) -> int:
    base = knobs.repo_root(root)
    ok, miss = _module_files(base)
    for m in miss:
        print(M("registry.selftest_no_entry_cli", file=m), file=sys.stderr)
    if miss or not ok:
        if not ok and not miss:
            print(M("harness.no_modules_found"), file=sys.stderr)
        return 1
    print("\n".join(ok))
    return 0


_KNOWN_FLAGS = frozenset({
    "--run", "--run-all", "--run-changed", "--selftest-modules",
    "--gates", "--lang-smoke", "--lang-smoke-all", "--selftest",
})


def _unknown_flag(argv: list[str]) -> str | None:
    skip = False
    for tok in argv:
        if skip:
            skip = False
            continue
        if tok in ("--run", "--run-changed"):
            skip = True
            continue
        if tok.startswith("-") and tok not in _KNOWN_FLAGS:
            return tok
    return None


def _main_run_changed(argv: list[str], repo: str) -> int:
    cp = _arg_after(argv, "--run-changed")
    if not cp:
        return fatal(M("registry.unknown_flag", flag="--run-changed"))
    return run_changed(repo, cp)


def main(argv: list[str]) -> int:
    bad = _unknown_flag(argv)
    if bad is not None:
        return fatal(M("registry.unknown_flag", flag=bad))
    repo = knobs.repo_root()
    if "--run" in argv:
        return _main_run(argv, root=repo)
    if "--run-changed" in argv:
        return _main_run_changed(argv, repo)
    simple = {
        "--run-all": lambda: _main_run_all(root=repo),
        "--gates": lambda: _main_gates(root=repo),
        "--selftest-modules": lambda: _main_selftest_mods(root=repo),
        "--lang-smoke-all": lambda: run_lang_smoke_all(repo),
    }
    for flag, fn in simple.items():
        if flag in argv:
            return fn()
    return _run_all_sections(repo, lang_smoke="--lang-smoke" in argv)


def _fixture(files: dict[str, str], gates_cfg: dict[str, list[dict[str, Any]]] | None = None):
    d = tempfile.mkdtemp()
    zd = os.path.join(d, "zreflect")
    os.makedirs(zd)
    for rel, body in files.items():
        fp = os.path.join(d, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write(body)
    if gates_cfg is not None:
        with open(os.path.join(d, "knobs.json"), "w", encoding="utf-8") as fh:
            import json  # noqa: PLC0415
            json.dump({"REFLECT_PARALLEL": False, "REFLECT_GATES": gates_cfg}, fh)
    return d


def _t_good() -> bool:
    d = _fixture(
        {"zreflect/check_ok.py": 'import sys\nif "--selftest" in sys.argv:\n    print("=== 1 PASS / 0 FAIL ===")\n'},
        {"commit": [{"argv": ["{python}", "zreflect/check_ok.py"]}]},
    )
    try:
        ok, n, bad, _ = run_gates(d)
        return ok and n == 1 and bad == 0
    finally:
        shutil.rmtree(d, True)


def _t_no_selftest() -> bool:
    d = _fixture(
        {"zreflect/check_bare.py": "print('hi')\n"},
        {"commit": [{"argv": ["{python}", "zreflect/check_bare.py"]}]},
    )
    try:
        ok, n, bad, lines = run_gates(d)
        want = str(M("harness.no_selftest_entry", file="zreflect/check_bare.py"))
        return (not ok) and n == 1 and bad == 1 and want in lines
    finally:
        shutil.rmtree(d, True)


def _t_cannot_go_red() -> bool:
    d = _fixture(
        {"zreflect/check_red.py": 'import sys\nif "--selftest" in sys.argv:\n    print("=== 0 PASS / 1 FAIL ===")\n    sys.exit(1)\n'},
        {"commit": [{"argv": ["{python}", "zreflect/check_red.py"]}]},
    )
    try:
        ok, n, bad, _ = run_gates(d)
        return (not ok) and n == 1 and bad == 1
    finally:
        shutil.rmtree(d, True)


def _t_no_summary() -> bool:
    d = _fixture(
        {"zreflect/check_ns.py": 'import sys\nif "--selftest" in sys.argv:\n    print("done")\n'},
        {"commit": [{"argv": ["{python}", "zreflect/check_ns.py"]}]},
    )
    try:
        ok, _n, bad, lines = run_gates(d)
        want = str(M("harness.no_machine_summary", file="zreflect/check_ns.py"))
        return (not ok) and bad == 1 and want in lines
    finally:
        shutil.rmtree(d, True)


def _t_missing_and_empty() -> bool:
    d1 = _fixture({}, {"commit": [{"argv": ["{python}", "zreflect/check_gone.py"]}]})
    d2 = _fixture({}, {})
    try:
        return (not run_gates(d1)[0]) and (not run_gates(d2)[0])
    finally:
        shutil.rmtree(d1, True)
        shutil.rmtree(d2, True)


def _t_off_and_skip_policy() -> bool:
    d = _fixture({}, {"commit": [{"argv": ["{python}", "zreflect/check_a.py"]}]})
    try:
        undecl = _off_policy_error(["zreflect/check_a.py"], root=d)
        ph = run_phase("commit", ["s.py"], runner=lambda _f: (0, "ok\nSKIP: hidden\n"), default_parallel=False)
        return undecl is not None and ph["skipped"] == 1 and ph["ran"] == 0
    finally:
        shutil.rmtree(d, True)


def _t_run_changed() -> bool:
    d = _fixture(
        {"zreflect/check_c.py": 'import sys\nprint(" ".join(sys.argv[1:]))\n'},
        {"changed": [{"argv": ["{python}", "zreflect/check_c.py", "--changed", "{changed}"]}]},
    )
    try:
        seen: list[tuple[str, str]] = []

        def _rec(rel: str, p: str) -> tuple[int, str]:
            seen.append((rel, p))
            return 0, ""

        rc = run_changed(d, "list.txt", runner=_rec)
        return rc == 0 and seen == [("zreflect/check_c.py", "list.txt")]
    finally:
        shutil.rmtree(d, True)


def _t_lang_inv_skipped() -> bool:
    d = _fixture(
        {
            "zreflect/trust.py": 'import sys\nif "--selftest" in sys.argv: pass\n',
            "zreflect/doc.py": 'import sys\nif "--selftest" in sys.argv: pass\n',
        },
        {},
    )
    try:
        full, miss = _module_files(d, lang_smoke=False)
        smoke, _ = _module_files(d, lang_smoke=True)
        return not miss and "zreflect/trust.py" in full and "zreflect/trust.py" not in smoke and "zreflect/doc.py" in smoke
    finally:
        shutil.rmtree(d, True)


def _cases():
    return [
        ("harness.good_gate_is_green", _t_good),
        ("★ harness.gate_without_selftest_entry_is_red", _t_no_selftest),
        ("★ harness.gate_that_cannot_go_red_is_red", _t_cannot_go_red),
        ("★ harness.gate_without_summary_is_red", _t_no_summary),
        ("★ harness.missing_and_empty_is_red", _t_missing_and_empty),
        ("★ harness.off_policy_and_skip_rejected", _t_off_and_skip_policy),
        ("★ harness.run_changed_substitutes_token", _t_run_changed),
        ("★ harness.lang_invariant_skipped_in_smoke", _t_lang_inv_skipped),
        ("★ harness.bad_flags_and_missing_phase_fail",
         lambda: main(["--run"]) == 2 and main(["--run", "--badflag"]) == 2 and main(["--run-changed"]) == 2),
    ]


if __name__ == "__main__":
    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.harness"), _cases, main))
