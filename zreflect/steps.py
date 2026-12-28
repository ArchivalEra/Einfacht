#!/usr/bin/env python3
"""Pure rank-0 single-step runner driven by optional flat `steps.json`.

Contract (zero suite imports, no recursion, no temp files, strictly serial):
  - Missing `<repo>/steps.json` => only `{argv, rc?}` is allowed on steps.
  - `<repo>/steps.json` shape: `{"fields": {"<name>": [{"argv": [...], "rc"?: 0}, ...]}}`.
    Each field maps directly to a non-empty list of `{argv, rc?}` primitives;
    reserved field names `{"argv", "rc"}` and nested custom fields are rejected.
    Symlinks (including dangling symlinks) and non-regular files fail closed.
  - Attached fields run in `steps.json["fields"]` declaration order (trigger = key presence).
    Each guard primitive receives `EINFACHT_STEP = {"argv": [...], "rc": int}` via env.
    If ALL attached fields match (`rc == 0`), `execute` is skipped and `(0, "")` is returned.
    On the FIRST failing field (`None` timeout or non-zero `rc`), remaining fields are
    short-circuited, `<name>=timeout` or `<name>!=0` is written to `stderr`, and `execute`
    runs with `EINFACHT_STEP` removed from its environment.
"""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile

MODULE = {"selftest": True}

STEPS_FILE = "steps.json"
STEP_ENV = "EINFACHT_STEP"
REPLAY_DEPTH_ENV = "EINFACHT_REPLAY_DEPTH"
DEFAULT_TIMEOUT = 10.0

_RESERVED_FIELDS = frozenset({"argv", "rc"})
_FIELD_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_PY_TOKENS = frozenset({"python", "python3", "{python}"})
_STEP_TOOL_REL = re.compile(r"zreflect/[A-Za-z_]\w*\.py")
_PY_VALUE_FLAGS = frozenset({"-W", "-X"})
_BANNED_IMPORTS = frozenset({
    "gate", "knobs", "i18n", "registry", "runpy", "trust", "trust_core",
    "doc", "impact", "facts", "harness", "next", "meta", "threading",
})


def _argv_ok(argv: object) -> bool:
    return isinstance(argv, list) and bool(argv) and all(isinstance(a, str) and a for a in argv)


def _rc_ok(rc: object) -> bool:
    return not isinstance(rc, bool) and isinstance(rc, int) and 0 <= rc <= 255


def _primitive_problems(item: object, prefix: str, allowed: frozenset[str] | set[str]) -> list[str]:
    if not isinstance(item, dict):
        return [f"{prefix}: not_object"]
    out = [f"{prefix}: unknown_field:{k}" for k in sorted(item, key=str) if k not in allowed]
    if not _argv_ok(item.get("argv")):
        out.append(f"{prefix}: argv_bad")
    if "rc" in item and not _rc_ok(item["rc"]):
        out.append(f"{prefix}: rc_bad")
    return out


def _validate_field_spec(name: object, spec: object) -> list[str]:
    if not isinstance(name, str) or not _FIELD_NAME_RE.fullmatch(name):
        return [f"{STEPS_FILE}: invalid_field_name:{name!r}"]
    if name in _RESERVED_FIELDS:
        return [f"{STEPS_FILE}: reserved_field:{name}"]
    if not isinstance(spec, list) or not spec:
        return [f"{STEPS_FILE}: field {name!r}: must be non-empty list"]
    errs: list[str] = []
    for idx, item in enumerate(spec, 1):
        errs += _primitive_problems(
            item, f"{STEPS_FILE}: field {name!r} step {idx}", _RESERVED_FIELDS
        )
    return errs


def _no_dup_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key: {k}")
        out[k] = v
    return out


def _open_regular_nofollow(path: str) -> int:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        is_reg = stat.S_ISREG(os.fstat(fd).st_mode)
    except Exception:
        os.close(fd)
        raise
    if not is_reg:
        os.close(fd)
        raise OSError("not a regular file")
    return fd


def _validate_config_dict(config: object) -> list[str]:
    if not isinstance(config, dict):
        return [f"{STEPS_FILE}: config must be object"]
    errs: list[str] = []
    for name, spec in config.items():
        errs += _validate_field_spec(name, spec)
    return errs


def _validate_timeout(timeout: object) -> tuple[float | None, str | None]:
    if timeout is None:
        return DEFAULT_TIMEOUT, None
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        return None, f"invalid_timeout:{timeout!r}"
    val = float(timeout)
    if not math.isfinite(val) or val <= 0:
        return None, f"invalid_timeout:{timeout!r}"
    return val, None


def load_config(root: str | os.PathLike[str] | None = None) -> tuple[dict | None, list[str]]:
    """Load and validate optional flat `<repo>/steps.json`."""
    base = os.getcwd() if root is None else os.fspath(root)
    path = os.path.join(base, STEPS_FILE)
    if not os.path.lexists(path):
        return {}, []
    if os.path.islink(path) or not os.path.isfile(path):
        return None, [f"{STEPS_FILE}: not_a_file"]
    try:
        fd = _open_regular_nofollow(path)
        with os.fdopen(fd, encoding="utf-8") as fh:
            data = json.load(fh, object_pairs_hook=_no_dup_pairs)
    except (OSError, ValueError) as e:
        return None, [f"{STEPS_FILE}: invalid_json:{e}"]
    if not isinstance(data, dict) or set(data) != {"fields"} or not isinstance(data["fields"], dict):
        return None, [f"{STEPS_FILE}: must contain only object key 'fields'"]
    fields = data["fields"]
    errs = _validate_config_dict(fields)
    if errs:
        return None, errs
    return dict(fields), []


def step_shape_problems(
    steps: object,
    *,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
) -> list[str]:
    """Validate a sequence of steps against `{argv, rc?}` plus declared `steps.json` fields."""
    if config is None:
        fields, cfg_errs = load_config(root)
        if cfg_errs or fields is None:
            return cfg_errs
    else:
        fields = config
    if not isinstance(steps, (list, tuple)) or not steps:
        return ["steps_empty"]
    allowed = _RESERVED_FIELDS | set(fields)
    out: list[str] = []
    for idx, step in enumerate(steps, 1):
        out += _primitive_problems(step, f"step {idx}", allowed)
    return out


def step_hook_argvs(
    step: object,
    *,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
) -> tuple[list[list[str]], list[str]]:
    """Return guard `argv` lists attached to `step` in declaration order."""
    if config is None:
        fields, cfg_errs = load_config(root)
        if cfg_errs or fields is None:
            return [], cfg_errs
    else:
        fields = config
    if not isinstance(step, dict):
        return [], ["step 1: not_object"]
    out: list[list[str]] = []
    for name, spec in fields.items():
        if name not in step:
            continue
        for item in spec:
            out.append(list(item["argv"]))
    return out, []


def resolve_argv(argv: list[str], *, tool_root: str | None = None) -> list[str]:
    """Map python sentinel tokens to `sys.executable` and `zreflect/<mod>.py` under `tool_root`."""
    if not argv or argv[0] not in _PY_TOKENS:
        return list(argv)
    out = [sys.executable]
    after_code = False
    for arg in argv[1:]:
        if after_code:
            out.append(arg)
            continue
        if arg in ("-c", "-m"):
            out.append(arg)
            after_code = True
            continue
        norm = arg.replace("\\", "/")
        if tool_root is not None and _STEP_TOOL_REL.fullmatch(norm):
            out.append(os.path.join(tool_root, norm))
        else:
            out.append(arg)
    return out


def _child_env(step_spec_json: str | None, *, bump_depth: bool) -> dict[str, str]:
    env = dict(os.environ)
    try:
        raw_d = int(os.environ.get(REPLAY_DEPTH_ENV, "0") or 0)
    except ValueError:
        raw_d = 0
    if raw_d < 0:
        raw_d = 0
    if step_spec_json is None:
        env.pop(STEP_ENV, None)
    else:
        env[STEP_ENV] = step_spec_json
    env[REPLAY_DEPTH_ENV] = str(raw_d + (1 if bump_depth else 0))
    return env


def _kill_proc_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True, check=False, timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            proc.kill()
        return
    killpg = getattr(os, "killpg", None)
    sigkill = getattr(signal, "SIGKILL", None)
    if killpg is None or sigkill is None:
        proc.kill()
        return
    try:
        killpg(proc.pid, sigkill)
    except OSError:
        proc.kill()


def _popen_capture(
    argv: list[str],
    timeout: float,
    cwd: str | None,
    env: dict[str, str],
) -> tuple[int | None, str, bool]:
    try:
        if os.name == "nt":
            proc = subprocess.Popen(
                argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, errors="replace", env=env, encoding="utf-8", shell=False,
            )
        else:
            proc = subprocess.Popen(
                argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, errors="replace", env=env, encoding="utf-8", shell=False,
                start_new_session=True,
            )
    except OSError as e:
        return 127, f"FATAL: {e}", True
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_proc_tree(proc)
        try:
            proc.communicate(timeout=5)
        except (subprocess.TimeoutExpired, OSError):
            pass
        return None, "", False
    if proc.returncode != 0 and stderr:
        return proc.returncode, (stdout or "") + stderr, False
    if stdout is None:
        return (proc.returncode if proc.returncode != 0 else 2), f"FATAL: stdout=None rc={proc.returncode}", True
    return proc.returncode, stdout, False


def _run_primitive(
    prim: dict,
    timeout: float,
    cwd: str | None,
    env: dict[str, str],
    tool_root: str | None,
) -> tuple[int | None, str, bool]:
    argv = resolve_argv(prim["argv"], tool_root=tool_root)
    raw_rc, out, hard_err = _popen_capture(argv, timeout, cwd, env)
    if hard_err or raw_rc is None:
        return raw_rc, out, hard_err
    want_rc = prim.get("rc", 0)
    if raw_rc != want_rc:
        return (raw_rc if raw_rc != 0 else 1), out, False
    return 0, out, False


def _run_guard_block(
    prims: list[dict],
    timeout: float,
    cwd: str | None,
    env: dict[str, str],
    tool_root: str | None,
) -> tuple[int | None, bool]:
    for prim in prims:
        rc, _out, hard_err = _run_primitive(prim, timeout, cwd, env, tool_root)
        if hard_err or rc is None or rc != 0:
            return rc, hard_err
    return 0, False


def _guards_all_pass(
    step: dict,
    attached: list[tuple[str, list[dict]]],
    timeout: float,
    cwd: str | None,
    tool_root: str | None,
    bump_depth: bool,
) -> bool:
    spec_json = json.dumps({"argv": step["argv"], "rc": step.get("rc", 0)})
    guard_env = _child_env(spec_json, bump_depth=bump_depth)
    for name, prims in attached:
        g_rc, hard_err = _run_guard_block(prims, timeout, cwd, guard_env, tool_root)
        if g_rc is None:
            sys.stderr.write(f"{name}=timeout\n")
            sys.stderr.flush()
            return False
        if g_rc != 0:
            sys.stderr.write(f"{name}={'error' if hard_err else '!=0'}\n" if hard_err else f"{name}!=0\n")
            sys.stderr.flush()
            return False
    return True


def run_step(
    step: object,
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    bump_depth: bool = True,
) -> tuple[int | None, str]:
    """Execute one structured step with optional `steps.json` short-circuiting guards."""
    eff_timeout, t_err = _validate_timeout(timeout)
    if t_err or eff_timeout is None:
        return 2, f"FATAL: {t_err}"
    try:
        cwd_s = os.fspath(cwd) if cwd is not None else None
        root_s = os.fspath(root) if root is not None else None
    except TypeError as e:
        return 2, f"FATAL: invalid_path:{e}"
    cfg_root = root_s if root_s is not None else (cwd_s or os.getcwd())
    if config is None:
        fields, cfg_errs = load_config(cfg_root)
        if cfg_errs or fields is None:
            return 2, f"FATAL: {'; '.join(cfg_errs)}"
    else:
        cfg_errs = _validate_config_dict(config)
        if cfg_errs:
            return 2, f"FATAL: {'; '.join(cfg_errs)}"
        fields = dict(config)
    shape_errs = step_shape_problems([step], config=fields)
    if shape_errs:
        return 2, f"FATAL: {'; '.join(shape_errs)}"
    assert isinstance(step, dict)
    run_cwd = cwd_s if cwd_s is not None else root_s
    attached = [(name, prims) for name, prims in fields.items() if name in step]
    if attached and _guards_all_pass(step, attached, eff_timeout, run_cwd, tool_root, bump_depth):
        return 0, ""
    exec_env = _child_env(None, bump_depth=bump_depth)
    rc, out, _hard_err = _run_primitive(step, eff_timeout, run_cwd, exec_env, tool_root)
    return rc, out


def run_steps_serial(
    steps: list | tuple,
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    bump_depth: bool = True,
) -> tuple[int | None, str]:
    """Run steps serially, stopping on the first timeout or non-zero exit."""
    if not isinstance(steps, (list, tuple)) or not steps:
        return 2, "FATAL: steps_empty"
    if config is None:
        try:
            cwd_s = os.fspath(cwd) if cwd is not None else None
            root_s = os.fspath(root) if root is not None else None
        except TypeError as e:
            return 2, f"FATAL: invalid_path:{e}"
        cfg_root = root_s if root_s is not None else (cwd_s or os.getcwd())
        fields, cfg_errs = load_config(cfg_root)
        if cfg_errs or fields is None:
            return 2, f"FATAL: {'; '.join(cfg_errs)}"
        eff_config: dict = fields
    else:
        eff_config = config
    outputs: list[str] = []
    for step in steps:
        rc, out = run_step(
            step,
            timeout=timeout,
            cwd=cwd,
            root=root,
            config=eff_config,
            tool_root=tool_root,
            bump_depth=bump_depth,
        )
        if out.strip():
            outputs.append(out.rstrip("\n"))
        if rc is None or rc != 0:
            return rc, "\n".join(outputs)
    return 0, "\n".join(outputs)


def _ps_field(pid: int, field: str) -> str:
    cmd = (
        ["ps", "-ww", "-o", f"{field}=", "-p", str(pid)]
        if field == "args"
        else ["ps", "-o", f"{field}=", "-p", str(pid)]
    )
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, timeout=2,
            encoding="utf-8", errors="replace", check=False,
        )
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _proc_argv(pid: int) -> list[str]:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            raw = fh.read()
        return [a.decode("utf-8", "replace") for a in raw.split(b"\x00") if a]
    except OSError:
        if sys.platform != "darwin":
            return []
    raw_ps = _ps_field(pid, "args")
    if not raw_ps:
        return []
    import shlex

    try:
        return shlex.split(raw_ps)
    except ValueError:
        return raw_ps.split()


def _proc_ppid(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
        tail = raw[raw.rfind(")") + 2:].split()
        return int(tail[1]) if len(tail) > 1 else 0
    except (OSError, ValueError):
        if sys.platform != "darwin":
            return 0
    raw_ps = _ps_field(pid, "ppid")
    try:
        return int(raw_ps) if raw_ps else 0
    except ValueError:
        return 0


def _norm_suite_roots(suite_roots: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(os.path.realpath(r).rstrip(os.sep) + os.sep for r in suite_roots if r)


def _proc_cwd(pid: int) -> str | None:
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None


def _extract_script_arg(argv: list[str]) -> str | None:
    idx = 1
    while idx < len(argv):
        tok = argv[idx]
        if not tok:
            return None
        if tok in ("-c", "-m", "--"):
            return None
        if tok in _PY_VALUE_FLAGS:
            idx += 2
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        return tok
    return None


def _is_suite_argv(argv: list[str], norm_roots: tuple[str, ...], *, proc_cwd: str | None = None) -> bool:
    if len(argv) < 2:
        return False
    script = _extract_script_arg(argv)
    if not script:
        return False
    cand = script if (os.path.isabs(script) or not proc_cwd) else os.path.join(proc_cwd, script)
    if not os.path.isfile(cand):
        return False
    return os.path.realpath(cand).startswith(norm_roots)


def has_suite_ancestor(suite_roots: tuple[str, ...], only_pid: int | None = None) -> bool:
    """Return True iff an ancestor (>0 hops above current PID) runs a script under `suite_roots`.

    Note: returns False on Windows (`os.name == "nt"`), where `/proc` and POSIX `ps` are absent.
    """
    if os.name == "nt":
        return False
    norm_roots = _norm_suite_roots(suite_roots)
    if not norm_roots:
        return False
    pid = os.getppid()
    for _ in range(32):
        if pid <= 1:
            return False
        if (
            _is_suite_argv(_proc_argv(pid), norm_roots, proc_cwd=_proc_cwd(pid))
            and (only_pid is None or pid == only_pid)
        ):
            return True
        nxt = _proc_ppid(pid)
        if nxt <= 0 or nxt == pid:
            return False
        pid = nxt
    return False


def trusted_replay_depth(suite_roots: tuple[str, ...]) -> int:
    """Return replay depth from `EINFACHT_REPLAY_DEPTH` iff a live suite ancestor is verified."""
    try:
        depth = int(os.environ.get(REPLAY_DEPTH_ENV, "0") or 0)
    except ValueError:
        depth = 0
    if depth > 0 and has_suite_ancestor(suite_roots):
        return depth
    return 0


def _write_json(path: str, obj: object) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)


def _case_zero_suite_imports() -> bool:
    import ast

    with open(os.path.abspath(__file__), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    return not (imported & _BANNED_IMPORTS)


def _case_missing_config_strict() -> bool:
    with tempfile.TemporaryDirectory() as d:
        fields, errs = load_config(d)
        if fields != {} or errs:
            return False
        prob = step_shape_problems([{"argv": ["python3", "-V"], "impact": True}], root=d)
        if not any("unknown_field:impact" in e for e in prob):
            return False
        rc, out = run_step({"argv": ["python3", "-c", "print('plain')"]}, root=d)
        return rc == 0 and out.strip() == "plain"


def _case_invalid_config_and_symlink_rejected() -> bool:
    bad_configs: list[object] = [
        "{bad",
        [],
        {"extra": {}},
        {"fields": "nope"},
        {"fields": {"": [{"argv": ["python3", "-V"]}]}},
        {"fields": {"   ": [{"argv": ["python3", "-V"]}]}},
        {"fields": {"argv": [{"argv": ["python3", "-V"]}]}},
        {"fields": {"rc": [{"argv": ["python3", "-V"]}]}},
        {"fields": {"x": []}},
        {"fields": {"x": {"before": [{"argv": ["python3", "-V"]}]}}},
        {"fields": {"x": {"after": [{"argv": ["python3", "-V"]}]}}},
        {"fields": {"x": [{"argv": ["python3", "-V"], "nested": True}]}},
        {"fields": {"x": [{"argv": []}]}},
        {"fields": {"x": [{"argv": ["python3"], "rc": True}]}},
        {"fields": {"x": [{"argv": ["python3"], "rc": 256}]}},
    ]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, STEPS_FILE)
        for cfg in bad_configs:
            if isinstance(cfg, str):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(cfg)
            else:
                _write_json(p, cfg)
            fields, errs = load_config(d)
            if fields is not None or not errs:
                return False
            rc, out = run_step({"argv": ["python3", "-c", "print('no')"]}, root=d)
            if rc != 2 or not out.startswith("FATAL:"):
                return False
    return _check_bad_paths()


def _check_bad_paths() -> bool:
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, STEPS_FILE))
        fields, errs = load_config(d)
        if fields is not None or not any("not_a_file" in e for e in errs):
            return False
    if not hasattr(os, "symlink"):
        return True
    with tempfile.TemporaryDirectory() as d:
        os.symlink(os.path.join(d, "missing.json"), os.path.join(d, STEPS_FILE))
        fields, errs = load_config(d)
        if fields is not None or not any("not_a_file" in e for e in errs):
            return False
    with tempfile.TemporaryDirectory() as d:
        real = os.path.join(d, "real.json")
        _write_json(real, {"fields": {}})
        os.symlink(real, os.path.join(d, STEPS_FILE))
        fields, errs = load_config(d)
        return fields is None and any("not_a_file" in e for e in errs)


def _case_all_pass_skips_exec() -> bool:
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "log.txt")
        _write_json(os.path.join(d, STEPS_FILE), {
            "fields": {
                "first": [{"argv": ["python3", "-c", f"open({log!r},'a').write('g1\\n')"]}],
                "second": [{"argv": ["python3", "-c", f"open({log!r},'a').write('g2\\n')"]}],
            },
        })
        step = {
            "argv": ["python3", "-c", f"open({log!r},'a').write('e\\n'); print('nope')"],
            "second": False,
            "first": None,
        }
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc, out = run_step(step, root=d)
        cap_out, cap_err = out_buf.getvalue(), err_buf.getvalue()
        with open(log, encoding="utf-8") as fh:
            events = fh.read().splitlines()
        return (rc == 0 and out == "" and cap_out == "" and cap_err == ""
                and events == ["g1", "g2"])


def _case_first_fail_short_circuits_and_runs_exec() -> bool:
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "log.txt")
        _write_json(os.path.join(d, STEPS_FILE), {
            "fields": {
                "f1": [{"argv": ["python3", "-c", f"open({log!r},'a').write('g1\\n')"]}],
                "f2": [
                    {"argv": ["python3", "-c", f"open({log!r},'a').write('g2a\\n'); raise SystemExit(1)"]},
                    {"argv": ["python3", "-c", f"open({log!r},'a').write('g2b\\n')"]},
                ],
                "f3": [{"argv": ["python3", "-c", f"open({log!r},'a').write('g3\\n')"]}],
            },
        })
        exec_code = (
            f"import os; assert {STEP_ENV!r} not in os.environ; "
            f"open({log!r},'a').write('e\\n'); print('exec_ok')"
        )
        step = {"argv": ["python3", "-c", exec_code], "f3": 1, "f2": 1, "f1": 1}
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc, out = run_step(step, root=d)
        cap_out, cap_err = out_buf.getvalue(), err_buf.getvalue()
        with open(log, encoding="utf-8") as fh:
            events = fh.read().splitlines()
        return (rc == 0 and out.strip() == "exec_ok" and cap_out == ""
                and cap_err.strip() == "f2!=0" and events == ["g1", "g2a", "e"])


def _case_guard_timeout_runs_exec() -> bool:
    with tempfile.TemporaryDirectory() as d:
        _write_json(os.path.join(d, STEPS_FILE), {
            "fields": {
                "slow": [{"argv": ["python3", "-c", "import time; time.sleep(5)"]}],
            },
        })
        step = {"argv": ["python3", "-c", "print('ran')"], "slow": True}
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc, out = run_step(step, timeout=0.3, root=d)
        cap_out, cap_err = out_buf.getvalue(), err_buf.getvalue()
        return (rc == 0 and out.strip() == "ran" and cap_out == ""
                and cap_err.strip() == "slow=timeout")


def _case_run_steps_serial() -> bool:
    if run_steps_serial([]) != (2, "FATAL: steps_empty"):
        return False
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "seq.txt")
        rc_ok, out_ok = run_steps_serial([
            {"argv": ["python3", "-c", f"open({log!r},'a').write('1\\n'); print('one')"]},
            {"argv": ["python3", "-c", f"open({log!r},'a').write('2\\n')"]},
            {"argv": ["python3", "-c", f"open({log!r},'a').write('3\\n'); print('three')"]},
        ], config={})
        with open(log, encoding="utf-8") as fh:
            seen_ok = fh.read().splitlines()
        if not (rc_ok == 0 and out_ok == "one\nthree" and seen_ok == ["1", "2", "3"]):
            return False
        open(log, "w", encoding="utf-8").close()
        rc_fail, out_fail = run_steps_serial([
            {"argv": ["python3", "-c", f"open({log!r},'a').write('a\\n'); print('ok_a')"]},
            {"argv": ["python3", "-c", f"open({log!r},'a').write('b\\n'); print('bad_b'); raise SystemExit(4)"]},
            {"argv": ["python3", "-c", f"open({log!r},'a').write('c\\n'); print('skip_c')"]},
        ], config={})
        with open(log, encoding="utf-8") as fh:
            seen_fail = fh.read().splitlines()
        return rc_fail == 4 and out_fail == "ok_a\nbad_b" and seen_fail == ["a", "b"]


def _case_execute_timeout_and_rc_rules() -> bool:
    rc_t, out_t = run_step({"argv": ["python3", "-c", "import time; time.sleep(5)"]}, timeout=0.3)
    rc_z, _ = run_step({"argv": ["python3", "-c", "pass"], "rc": 3})
    rc_o, out_o = run_step({"argv": ["no-such-einfacht-binary-xyz"]})
    rc_ok, out_ok = run_step({"argv": ["python3", "-c", "print('m')"], "rc": 0})
    return (rc_t is None and out_t == "" and rc_z == 1
            and rc_o == 127 and out_o.startswith("FATAL:")
            and rc_ok == 0 and out_ok.strip() == "m")


def _case_step_hook_argvs() -> bool:
    with tempfile.TemporaryDirectory() as d:
        _write_json(os.path.join(d, STEPS_FILE), {
            "fields": {
                "a": [{"argv": ["python3", "-c", "1"]}, {"argv": ["python3", "-c", "2"]}],
                "b": [{"argv": ["python3", "-c", "3"]}],
            },
        })
        argvs, errs = step_hook_argvs({"argv": ["python3", "-V"], "b": True, "a": False}, root=d)
        bad_argvs, bad_errs = step_hook_argvs("nope", root=d)
        return (not errs and argvs == [["python3", "-c", "1"], ["python3", "-c", "2"], ["python3", "-c", "3"]]
                and bad_argvs == [] and bool(bad_errs))


def _case_resolve_argv() -> bool:
    root = os.path.join(os.sep, "opt", "repo")
    r1 = resolve_argv(["{python}", "zreflect/foo.py", "--flag"], tool_root=root)
    r2 = resolve_argv(["python", "zreflect\\bar.py", "-c", "zreflect/baz.py"], tool_root=root)
    r3 = resolve_argv(["python3", "-m", "zreflect/mod.py"], tool_root=root)
    r4 = resolve_argv(["echo", "zreflect/foo.py"], tool_root=root)
    r5 = resolve_argv(["python3", "zreflect/foo.py"])
    return (r1 == [sys.executable, os.path.join(root, "zreflect/foo.py"), "--flag"]
            and r2 == [sys.executable, os.path.join(root, "zreflect/bar.py"), "-c", "zreflect/baz.py"]
            and r3 == [sys.executable, "-m", "zreflect/mod.py"]
            and r4 == ["echo", "zreflect/foo.py"]
            and r5 == [sys.executable, "zreflect/foo.py"])


def _case_replay_depth_and_ancestor() -> bool:
    old = os.environ.get(REPLAY_DEPTH_ENV)
    try:
        os.environ[REPLAY_DEPTH_ENV] = "bogus"
        rc1, out1 = run_step({"argv": ["python3", "-c", f"import os; print(os.environ[{REPLAY_DEPTH_ENV!r}])"]})
        rc2, out2 = run_step(
            {"argv": ["python3", "-c", f"import os; print(os.environ[{REPLAY_DEPTH_ENV!r}])"]},
            bump_depth=False,
        )
        os.environ[REPLAY_DEPTH_ENV] = "3"
        rc3, out3 = run_step({"argv": ["python3", "-c", f"import os; print(os.environ[{REPLAY_DEPTH_ENV!r}])"]})
    finally:
        if old is None:
            os.environ.pop(REPLAY_DEPTH_ENV, None)
        else:
            os.environ[REPLAY_DEPTH_ENV] = old
    if not (rc1 == 0 and out1.strip() == "1" and rc2 == 0 and out2.strip() == "0"
            and rc3 == 0 and out3.strip() == "4"):
        return False
    return _check_ancestor_depth()


def _check_ancestor_depth() -> bool:
    if os.name == "nt":
        return not has_suite_ancestor((os.getcwd(),))
    zdir = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as d:
        suite_dir = os.path.join(d, "suite")
        other_dir = os.path.join(d, "other")
        os.mkdir(suite_dir)
        os.mkdir(other_dir)
        child = os.path.join(d, "child.py")
        anc = os.path.join(suite_dir, "anc.py")
        with open(child, "w", encoding="utf-8") as fh:
            fh.write(
                f"import json, sys; sys.path.insert(0, {zdir!r}); import steps; "
                f"print(json.dumps({{'yes': steps.trusted_replay_depth(({suite_dir!r},)), "
                f"'no': steps.trusted_replay_depth(({other_dir!r},)), "
                f"'empty': steps.has_suite_ancestor(())}}))"
            )
        with open(anc, "w", encoding="utf-8") as fh:
            fh.write(
                f"import os, subprocess, sys; env = dict(os.environ, {REPLAY_DEPTH_ENV}='4'); "
                f"p = subprocess.run([sys.executable, {child!r}], env=env, capture_output=True, text=True); "
                "print(p.stdout.strip())"
            )
        proc = subprocess.run([sys.executable, anc], capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode != 0:
            return False
        data = json.loads(proc.stdout.strip())
        return data == {"yes": 4, "no": 0, "empty": False}


def _case_hardening_guards() -> bool:
    with tempfile.TemporaryDirectory() as d:
        sp = os.path.join(d, STEPS_FILE)
        with open(sp, "w", encoding="utf-8") as fh:
            fh.write('{"fields": {"g": [{"argv": ["python3", "-V"]}], "g": [{"argv": ["python3", "-V"]}]}}\n')
        if load_config(d)[0] is not None:
            return False
        for bad_name in ("bad\nname", "bad=name", "OFF: x"):
            with open(sp, "w", encoding="utf-8") as fh:
                json.dump({"fields": {bad_name: [{"argv": ["python3", "-V"]}]}}, fh)
            if load_config(d)[0] is not None:
                return False
        if any(run_step({"argv": ["python3", "-V"]}, timeout=t, config={})[0] != 2  # type: ignore[arg-type]
               for t in (True, 0, -1, float("nan"), float("inf"), "10")):
            return False
        if run_step({"argv": ["python3", "-V"]}, config={"bad\n": []})[0] != 2:
            return False
        script = os.path.join(d, "runner.py")
        open(script, "w", encoding="utf-8").write("pass\n")
        nr = _norm_suite_roots((d,))
        return _is_suite_argv(["python3", "-u", "-X", "utf8", "runner.py"], nr, proc_cwd=d)


def _cases():
    return [
        ("steps.zero_suite_imports", _case_zero_suite_imports),
        ("steps.missing_config_strict", _case_missing_config_strict),
        ("steps.invalid_config_and_symlink_rejected", _case_invalid_config_and_symlink_rejected),
        ("steps.all_pass_skips_exec", _case_all_pass_skips_exec),
        ("steps.first_fail_short_circuits_and_runs_exec", _case_first_fail_short_circuits_and_runs_exec),
        ("steps.guard_timeout_runs_exec", _case_guard_timeout_runs_exec),
        ("steps.run_steps_serial", _case_run_steps_serial),
        ("steps.execute_timeout_and_rc_rules", _case_execute_timeout_and_rc_rules),
        ("steps.step_hook_argvs", _case_step_hook_argvs),
        ("steps.resolve_argv", _case_resolve_argv),
        ("steps.replay_depth_and_ancestor", _case_replay_depth_and_ancestor),
        ("steps.hardening_guards", _case_hardening_guards),
    ]


def _run_selftest() -> int:
    passed = failed = 0
    for name, fn in _cases():
        ok = bool(fn())
        if ok:
            passed += 1
            print(f"PASS | {name}")
        else:
            failed += 1
            print(f"fail | {name}")
    print(f"=== {passed} PASS / {failed} FAIL ===")
    return 0 if failed == 0 else 1


def _main(args: list[str]) -> int:
    if args == ["--selftest"]:
        return _run_selftest()
    sys.stderr.write("usage: steps.py [--selftest]\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
