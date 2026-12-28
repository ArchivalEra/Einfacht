#!/usr/bin/env python3
"""Gate platform: path roots, rc/output contract, spec loader, parallel pool, selftest entrypoint."""
from __future__ import annotations

import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
import knobs  # noqa: E402

GATE_REPO = os.environ.get("GATE_REPO") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_POOL_BUDGET = max(1, os.cpu_count() or 4)
_POOL_SEM = threading.BoundedSemaphore(_POOL_BUDGET)


def repo(*parts):
    """Join path segments onto `GATE_REPO`."""
    return os.path.join(GATE_REPO, *parts)


def repo_path(path, root=None):
    """Anchor relative `path` onto `root` (defaults to `GATE_REPO`); pass absolute paths through."""
    base = GATE_REPO if root is None else root
    return path if os.path.isabs(path) else os.path.join(base, path)


def zdir():
    """Return the tool's `zreflect/` directory."""
    return os.path.dirname(os.path.abspath(__file__))


def tool_repo():
    """Return the parent directory of `zreflect/` (where bundled suite assets live)."""
    return os.path.dirname(zdir())


def guard_nonempty(name, seq, what=None):
    """Empty input prints FATAL to stderr and returns rc=2; non-empty returns None."""
    items = list(seq)
    if items:
        return None
    label = what if what is not None else i18n.M("gate.default_input_label")
    return fatal(i18n.M("gate.require_nonempty", name=name, what=str(label)))


def off(notice):
    """Emit `OFF:` marker on stdout and return rc=0."""
    print(i18n.emit("off", notice))
    return 0


def fatal(msg):
    """Emit `FATAL:` marker on stderr and return rc=2."""
    print(i18n.emit("fatal", msg), file=sys.stderr)
    return 2


def fatal_exit(msg):
    """Abort with `FATAL:` SystemExit(2)."""
    raise SystemExit(fatal(msg))


def py_sources(base):
    """Collect `[(relpath, source)]` for all `.py` files under `base` with forward slashes."""
    out: list[tuple[str, str]] = []
    if not os.path.isdir(base):
        return out
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".git"))
        for n in sorted(filenames):
            if not n.endswith(".py"):
                continue
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            try:
                out.append((rel, open(p, encoding="utf-8", errors="replace").read()))
            except OSError:
                continue
    return out


def resolve_spec(argv, default):
    """Resolve spec path (`--spec` > `default`) and return `(path, was_explicit)`."""
    for i, a in enumerate(argv):
        if a == "--spec":
            return (argv[i + 1] if i + 1 < len(argv) else ""), True
        if a.startswith("--spec="):
            return a[len("--spec="):], True
    return default, False


def load_spec(path):
    """Load JSON spec object at `path`; return `(data, error_msg_or_None)`."""
    data, err = knobs.load_json_dict(path)
    if err is not None:
        return None, i18n.M("gate.spec_unreadable", path=path, error=err)
    return data, None


def _resolve_gate_spec_name(argv, knob_name):
    """Resolve `(spec_name, explicit)` with `--spec` > `knobs.raw` > `REGISTRY` default."""
    dflt = knobs.default(knob_name)
    spec_arg, arg_explicit = resolve_spec(argv, dflt)
    if arg_explicit:
        return spec_arg, True
    raw_val = knobs.raw(knob_name)
    if raw_val is not None:
        s = raw_val.strip()
        return (s, True) if s else ("", False)
    return dflt, False


def load_gate_spec(argv, knob_name, *, off_msg, missing_msg, broken_msg=None):
    """Shared spec-gate bootstrap: resolve `--spec` > knob > registry default."""
    spec_name, explicit = _resolve_gate_spec_name(argv, knob_name)
    if not spec_name:
        if explicit:
            return None, "", fatal(missing_msg(""))
        return None, "", off(off_msg(""))
    path = repo_path(spec_name)
    if os.path.isdir(path):
        return None, spec_name, fatal(missing_msg(spec_name))
    if not os.path.isfile(path):
        rc = fatal(missing_msg(spec_name)) if explicit else off(off_msg(spec_name))
        return None, spec_name, rc
    spec, err = load_spec(path)
    if err:
        msg = broken_msg(spec_name, err) if broken_msg else err
        return None, spec_name, fatal(msg)
    return spec, spec_name, None


def run_spec_gate(argv, knob_name, *, off_msg, missing_msg,
                  title, judge, ok_msg, check_shape=None):
    """Run a standard spec gate end-to-end (load -> shape -> judge -> emit skips -> finish)."""
    spec, spec_name, rc = load_gate_spec(
        argv, knob_name, off_msg=off_msg, missing_msg=missing_msg,
    )
    if rc is not None:
        return rc
    if check_shape is not None:
        shape_rc = check_shape(spec, spec_name)
        if shape_rc is not None:
            return shape_rc
    problems, skips = judge(spec)
    return finish(title, list(problems) + list(skips), ok_msg(spec))


def finish(name, problems, ok):
    """Report problems to stderr (`rc=1`) or `ok` to stdout (`rc=0`)."""
    if problems:
        print(i18n.M("gate.problems_header", name=name, count=len(problems)), file=sys.stderr)
        for p in problems:
            print("  · " + p, file=sys.stderr)
            forged = getattr(p, "forged", ())
            if forged:
                print("  " + i18n.M("gate.forged_row_neutralised", count=len(forged)),
                      file=sys.stderr)
        return 1
    print(ok)
    return 0


def resolve_parallel(local_val, default_val=None):
    """Resolve `Local > Global` parallel preference (`bool` or `None`)."""
    if isinstance(local_val, bool):
        return local_val
    if isinstance(default_val, bool):
        return default_val
    return knobs.parallel_default()


def _run_with_budget(fn, item):
    with _POOL_SEM:
        return fn(item)


def pool_map(items, fn, *, parallel=None):
    """Run `fn(item)` sequentially or via the shared global concurrency budget, preserving order."""
    seq = list(items)
    if not seq:
        return []
    use_par = resolve_parallel(None, parallel) if parallel is None or isinstance(parallel, bool) else bool(parallel)
    if not use_par or len(seq) <= 1:
        return [fn(item) for item in seq]
    import concurrent.futures  # noqa: PLC0415
    workers = min(_POOL_BUDGET, len(seq))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_run_with_budget, fn, item) for item in seq]
        return [fut.result() for fut in futs]


def run_owners(items, fn, *, parallel_of=None, default_parallel=None):
    """Execute same-type owners: `serial_group` first one-by-one, then `parallel_group`, preserving order."""
    seq = list(items)
    if not seq:
        return []
    base = default_parallel if isinstance(default_parallel, bool) else knobs.parallel_default()
    serial_idx: list[int] = []
    par_idx: list[int] = []
    for idx, item in enumerate(seq):
        local = parallel_of(item) if parallel_of is not None else None
        (par_idx if resolve_parallel(local, base) else serial_idx).append(idx)
    out: list[object] = [None] * len(seq)
    for idx in serial_idx:
        out[idx] = fn(seq[idx])
    if par_idx:
        for idx, res in zip(par_idx, pool_map([seq[i] for i in par_idx], fn, parallel=True), strict=True):
            out[idx] = res
    return out


def _run_selftest_case(label, fn):
    try:
        passed, failure = bool(fn()), None
    except SystemExit as e:
        passed, failure = False, i18n.M("gate.case_unexpected_systemexit", label=label, error=e)
    except Exception as e:                           # noqa: BLE001
        passed, failure = False, i18n.M("gate.case_raised", label=label, error=e)
    if failure is not None:
        print(i18n.emit("fail", failure))
        return 1
    print(i18n.emit("pass" if passed else "fail", label))
    return 0 if passed else 1


def selftest(name, cases):
    """Execute `(label, callable)` cases and print summary."""
    if not cases:
        fatal_exit(i18n.M("gate.selftest_empty_cases", name=name))
    bad = sum(_run_selftest_case(label, fn) for label, fn in cases)
    print(i18n.emit_summary(len(cases) - bad, bad))
    return 1 if bad else 0


def _force_utf8_streams():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                continue


def activate_or_fatal():
    """Configure UTF-8 stdio and activate language pack (rc=0 ok, rc=2 FATAL)."""
    _force_utf8_streams()
    try:
        i18n.activate()
    except Exception as e:                               # noqa: BLE001
        print(i18n.emit("fatal", i18n.M("gate.pack_assembly_failed", error=e)), file=sys.stderr)
        return 2
    cfg_probs = knobs.config_problems()
    if cfg_probs:
        for p in cfg_probs:
            print(i18n.emit("fatal", p), file=sys.stderr)
        return 2
    return 0


def main_selftest_or(args, name, cases, run):
    """Standard gate entrypoint: activate language pack, dispatch `--selftest` or `run(args)`."""
    rc = activate_or_fatal()
    if rc:
        return rc
    if "--selftest" in args:
        return selftest(name, cases() if callable(cases) else cases)
    return run([a for a in args if a != "--selftest"])


def _case_run_owners_and_concurrency():
    rows = [
        (True, None, True), (True, True, True), (True, False, False),
        (False, None, False), (False, False, False), (False, True, True),
    ]
    if any(resolve_parallel(loc, glob) is not want for glob, loc, want in rows):
        return False
    log: list[str] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2, timeout=5)
    active = 0
    overlap = False
    items = [
        {"id": "p1", "parallel": True},
        {"id": "s1", "parallel": False},
        {"id": "p2", "parallel": True},
        {"id": "s2", "parallel": False},
    ]

    def _run_it(it):
        nonlocal active, overlap
        with lock:
            if not it["parallel"] and active > 0:
                overlap = True
            active += 1
            log.append(f"start:{it['id']}")
        try:
            if it["parallel"]:
                barrier.wait()
            return it["id"]
        finally:
            with lock:
                active -= 1
                log.append(f"end:{it['id']}")

    res = run_owners(items, _run_it, parallel_of=lambda x: x["parallel"], default_parallel=False)
    return (
        not overlap
        and res == ["p1", "s1", "p2", "s2"]
        and log.index("end:s1") < log.index("start:p1")
        and log.index("end:s2") < log.index("start:p2")
    )


def _case_guard_nonempty_and_paths():
    import contextlib  # noqa: PLC0415
    import io  # noqa: PLC0415
    with contextlib.redirect_stderr(io.StringIO()):
        empty_rc = guard_nonempty("x", [])
    return (
        empty_rc == 2
        and guard_nonempty("x", [1]) is None
        and os.path.isabs(zdir())
        and os.path.dirname(zdir()) == tool_repo()
        and repo_path("a/b", "/root") == os.path.join("/root", "a/b")
        and repo_path("/abs/x", "/root") == "/abs/x"
    )


def _cases():
    return [
        ("★ gate.guard_nonempty_and_paths", _case_guard_nonempty_and_paths),
        ("gate.resolve_spec_precedence",
         lambda: resolve_spec(["--spec", "x.json"], "d.json") == ("x.json", True)
         and resolve_spec(["--spec=foo.json"], "d.json") == ("foo.json", True)
         and resolve_spec([], "d.json") == ("d.json", False)),
        ("★ gate.run_owners_local_over_global_and_barrier", _case_run_owners_and_concurrency),
    ]


MODULE = {"selftest": True}

if __name__ == "__main__":
    rc = activate_or_fatal()
    if rc:
        sys.exit(rc)
    if "--selftest" in sys.argv[1:]:
        sys.exit(selftest(i18n.M("gate.platform_root", root=repo()), _cases()))
    print(i18n.M("gate.platform_root", root=GATE_REPO))
    print(i18n.M("gate.platform_usage"))
    sys.exit(0)
