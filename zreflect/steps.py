#!/usr/bin/env python3
"""Pure rank-0 single-step runner driven by optional flat `steps.json`.

Contract (zero suite imports, no recursion, no temp files; independent owners may run concurrently via `pool_map`/`run_owners`):
  - Missing `<repo>/steps.json` => only `{argv, rc?, continue?}` is allowed on steps.
  - `<repo>/steps.json` shape: `{"fields": {"<name>": [{"argv": [...], "rc"?: 0}, ...]}}`.
    Each field maps directly to a non-empty list of `{argv, rc?}` guard primitives;
    reserved field names `{"argv", "rc", "continue"}` and nested custom fields (including
    `"continue"` inside guard primitives) are rejected. Non-regular files fail closed.
  - Attached fields run in `steps.json["fields"]` declaration order (trigger = key presence).
    Each guard primitive receives `EINFACHT_STEP = {"argv": [...], "rc": int}` via env.
    If ALL attached fields match (`rc == 0`), `execute` is skipped and `(0, "")` is returned.
    On the FIRST failing field (`None` timeout or non-zero `rc`), remaining fields are
    short-circuited, `<name>=timeout` or `<name>!=0` is written to `stderr`, and `execute`
    runs with `EINFACHT_STEP` removed from its environment.
  - Optional `"continue"` on top-level steps is a strict JSON boolean (default `False`).
    Consecutive `"continue": true` steps overlap in caller-local daemon threads until the
    next blocking barrier step (`"continue": false` or omitted) or end of sequence, with
    results/diagnostics drained in strict declaration order.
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
import threading
from collections.abc import Callable, Iterable, Mapping
from typing import Any, TypeVar

STEPS_FILE = "steps.json"
STEP_ENV = "EINFACHT_STEP"
REPLAY_DEPTH_ENV = "EINFACHT_REPLAY_DEPTH"
DEFAULT_TIMEOUT = 10.0
MAX_DEPTH = 4

PY_TOKENS = frozenset({"python", "python3", "{python}"})
_GUARD_PRIMITIVE_FIELDS = frozenset({"argv", "rc"})
_RESERVED_FIELDS = frozenset({"argv", "rc", "continue"})
_FIELD_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_STEP_TOOL_REL = re.compile(r"zreflect/[A-Za-z_]\w*\.py")
_BANNED_IMPORTS = frozenset({
    "gate", "knobs", "i18n", "registry", "runpy", "trust", "trust_core",
    "doc", "facts", "harness", "next", "meta",
})

_T = TypeVar("_T")
_R = TypeVar("_R")
_DEDUP_LOCK = threading.Lock()
_DEDUP_INFLIGHT: dict[tuple[int, str], threading.Event] = {}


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
    if "continue" in allowed and "continue" in item and not isinstance(item["continue"], bool):
        out.append(f"{prefix}: continue_bad")
    return out


def _validate_field_spec(name: object, spec: object, steps_file: str = STEPS_FILE) -> list[str]:
    if not isinstance(name, str) or not _FIELD_NAME_RE.fullmatch(name):
        return [f"{steps_file}: invalid_field_name:{name!r}"]
    if name in _RESERVED_FIELDS:
        return [f"{steps_file}: reserved_field:{name}"]
    if not isinstance(spec, list) or not spec:
        return [f"{steps_file}: field {name!r}: must be non-empty list"]
    errs: list[str] = []
    for idx, item in enumerate(spec, 1):
        errs += _primitive_problems(
            item, f"{steps_file}: field {name!r} step {idx}", _GUARD_PRIMITIVE_FIELDS
        )
    return errs


def _no_dup_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key: {k}")
        out[k] = v
    return out


def _validate_config_dict(config: object, steps_file: str = STEPS_FILE) -> list[str]:
    if not isinstance(config, dict):
        return [f"{steps_file}: config must be object"]
    errs: list[str] = []
    for name, spec in config.items():
        errs += _validate_field_spec(name, spec, steps_file=steps_file)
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


def _open_regular_utf8(path: str):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError("not_a_file")
    try:
        return os.fdopen(fd, encoding="utf-8")
    except BaseException:
        os.close(fd)
        raise


def load_config(
    root: str | os.PathLike[str] | None = None,
    *,
    steps_file: str = STEPS_FILE,
) -> tuple[dict | None, list[str]]:
    """Load and validate optional flat `<repo>/<steps_file>`."""
    base = os.getcwd() if root is None else os.fspath(root)
    path = os.path.join(base, steps_file)
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return {}, []
    except OSError as e:
        return None, [f"{steps_file}: invalid_config:{e}"]
    if not stat.S_ISREG(st.st_mode):
        return None, [f"{steps_file}: not_a_file"]
    try:
        with _open_regular_utf8(path) as fh:
            data = json.load(fh, object_pairs_hook=_no_dup_pairs)
    except (OSError, ValueError) as e:
        return None, [f"{steps_file}: invalid_json:{e}"]
    if not isinstance(data, dict) or set(data) != {"fields"} or not isinstance(data["fields"], dict):
        return None, [f"{steps_file}: must contain only object key 'fields'"]
    fields = data["fields"]
    errs = _validate_config_dict(fields, steps_file=steps_file)
    if errs:
        return None, errs
    return dict(fields), []


def step_shape_problems(
    steps: object,
    *,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    steps_file: str = STEPS_FILE,
) -> list[str]:
    """Validate a sequence of steps against `{argv, rc?, continue?}` plus declared `steps.json` fields."""
    if config is None:
        fields, cfg_errs = load_config(root, steps_file=steps_file)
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
    steps_file: str = STEPS_FILE,
) -> tuple[list[list[str]], list[str]]:
    """Return guard `argv` lists attached to `step` in declaration order."""
    if config is None:
        fields, cfg_errs = load_config(root, steps_file=steps_file)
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


def format_argv_display(argv: list[str] | tuple[str, ...]) -> list[str]:
    """Return display argv with `{python}` sentinel mapped to `python3`."""
    return ["python3" if i == 0 and a == "{python}" else a for i, a in enumerate(argv)]


def script_path_tokens(argv: list[str] | tuple[str, ...]) -> list[str]:
    """Return non-flag, non-URL argv tokens outside opaque python `-c`/`-m` tails."""
    if not argv:
        return []
    is_py = argv[0] in PY_TOKENS
    out: list[str] = []
    for tok in argv[1:]:
        if is_py and not out and (
            tok in ("-c", "-m")
            or (len(tok) > 2 and tok.startswith(("-c", "-m")))
        ):
            break
        if tok.startswith("-") or "://" in tok:
            continue
        out.append(tok)
    return out


def is_reentrant_argv(
    argv: list[str] | tuple[str, ...],
    target_names: Iterable[str],
) -> bool:
    """Return True when an executable/script token outside `-c`/`-m` matches `target_names`."""
    if not argv:
        return False
    targets = {t.replace("\\", "/") for t in target_names}
    cands = script_path_tokens(argv)
    if argv[0] not in PY_TOKENS:
        cands.insert(0, argv[0])
    for tok in cands:
        norm = tok.replace("\\", "/")
        base = os.path.basename(norm)
        stem = os.path.splitext(base)[0]
        if norm in targets or base in targets or stem in targets:
            return True
    return False


def _norm_dedup_step(step: object) -> object:
    if not isinstance(step, dict):
        return step
    if step.get("continue") is False:
        return {k: v for k, v in step.items() if k != "continue"}
    return step


def dedup_key(
    steps: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    *,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    steps_file: str = STEPS_FILE,
    timeout: float | None = None,
) -> str:
    """Return canonical JSON key for `(steps, cwd, root, config, tool_root, steps_file, timeout)` deduplication."""
    cwd_s = os.fspath(cwd) if cwd is not None else None
    root_s = os.fspath(root) if root is not None else None
    eff_timeout = DEFAULT_TIMEOUT if timeout is None else float(timeout)
    norm_steps = [_norm_dedup_step(s) for s in steps]
    return json.dumps(
        {
            "steps": norm_steps,
            "cwd": cwd_s,
            "root": root_s,
            "config": config,
            "tool_root": tool_root,
            "steps_file": steps_file,
            "timeout": eff_timeout,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def resolve_argv(argv: list[str], *, tool_root: str | None = None) -> list[str]:
    """Map python sentinel tokens to `sys.executable` and `zreflect/<mod>.py` under `tool_root`."""
    if not argv or argv[0] not in PY_TOKENS:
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


def _child_env(step_spec_json: str | None) -> dict[str, str]:
    env = dict(os.environ)
    raw_d = trusted_replay_depth()
    if step_spec_json is None:
        env.pop(STEP_ENV, None)
    else:
        env[STEP_ENV] = step_spec_json
    env[REPLAY_DEPTH_ENV] = str(raw_d + 1)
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


def _close_pipes(proc: subprocess.Popen[str]) -> None:
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def _kill_and_close(proc: subprocess.Popen[str], *, drain: bool) -> None:
    try:
        _kill_proc_tree(proc)
        if drain:
            proc.communicate(timeout=5)
        else:
            proc.wait(timeout=1)
    except (subprocess.TimeoutExpired, OSError):
        pass
    except BaseException:
        if drain:
            raise
    finally:
        _close_pipes(proc)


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
        _kill_and_close(proc, drain=True)
        return None, "", False
    except BaseException:
        _kill_and_close(proc, drain=False)
        raise
    if proc.returncode != 0 and stderr:
        return proc.returncode, (stdout or "") + stderr, False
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
) -> tuple[bool, str]:
    spec_json = json.dumps({"argv": step["argv"], "rc": step.get("rc", 0)})
    guard_env = _child_env(spec_json)
    for name, prims in attached:
        g_rc, hard_err = _run_guard_block(prims, timeout, cwd, guard_env, tool_root)
        if g_rc is None:
            return False, f"{name}=timeout"
        if g_rc != 0:
            return False, f"{name}=error" if hard_err else f"{name}!=0"
    return True, ""


def _prepare_run(
    timeout: float | None,
    cwd: str | os.PathLike[str] | None,
    root: str | os.PathLike[str] | None,
    config: dict | None,
    steps_file: str,
) -> tuple[tuple[float, str | None, dict] | None, str | None]:
    eff_timeout, t_err = _validate_timeout(timeout)
    if t_err or eff_timeout is None:
        return None, f"FATAL: {t_err}"
    try:
        cwd_s = os.fspath(cwd) if cwd is not None else None
        root_s = os.fspath(root) if root is not None else None
    except TypeError as e:
        return None, f"FATAL: invalid_path:{e}"
    cfg_root = root_s if root_s is not None else (cwd_s or os.getcwd())
    if config is None:
        fields, cfg_errs = load_config(cfg_root, steps_file=steps_file)
        if cfg_errs or fields is None:
            return None, f"FATAL: {'; '.join(cfg_errs)}"
    else:
        cfg_errs = _validate_config_dict(config, steps_file=steps_file)
        if cfg_errs:
            return None, f"FATAL: {'; '.join(cfg_errs)}"
        fields = dict(config)
    run_cwd = cwd_s if cwd_s is not None else root_s
    return (eff_timeout, run_cwd, fields), None


def _run_step_validated(
    step: object,
    eff_timeout: float,
    run_cwd: str | None,
    fields: dict,
    tool_root: str | None,
    steps_file: str,
) -> tuple[int | None, str, str]:
    shape_errs = step_shape_problems([step], config=fields, steps_file=steps_file)
    if shape_errs:
        return 2, f"FATAL: {'; '.join(shape_errs)}", ""
    assert isinstance(step, dict)
    attached = [(name, prims) for name, prims in fields.items() if name in step]
    diag = ""
    if attached:
        passed, diag = _guards_all_pass(step, attached, eff_timeout, run_cwd, tool_root)
        if passed:
            return 0, "", ""
    exec_env = _child_env(None)
    rc, out, _hard_err = _run_primitive(step, eff_timeout, run_cwd, exec_env, tool_root)
    return rc, out, diag


def run_step_diag(
    step: object,
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    steps_file: str = STEPS_FILE,
) -> tuple[int | None, str, str]:
    """Execute one step and return `(rc, out, guard_diag)` without writing to stderr."""
    prep, err = _prepare_run(timeout, cwd, root, config, steps_file)
    if err or prep is None:
        return 2, err or "FATAL: invalid_config", ""
    eff_timeout, run_cwd, fields = prep
    return _run_step_validated(step, eff_timeout, run_cwd, fields, tool_root, steps_file)


def run_step(
    step: object,
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    steps_file: str = STEPS_FILE,
) -> tuple[int | None, str]:
    """Execute one structured step with optional `steps.json` short-circuiting guards."""
    rc, out, diag = run_step_diag(
        step,
        timeout=timeout,
        cwd=cwd,
        root=root,
        config=config,
        tool_root=tool_root,
        steps_file=steps_file,
    )
    if diag:
        sys.stderr.write(f"{diag}\n")
        sys.stderr.flush()
    return rc, out


def _dedup_acquire(
    dedup: dict[str, tuple[int | None, str]],
    key: str,
) -> tuple[bool, tuple[int | None, str] | None, threading.Event | None]:
    """Single-flight acquire: return `(is_owner, cached_result, inflight_event)`."""
    slot = (id(dedup), key)
    while True:
        with _DEDUP_LOCK:
            if key in dedup:
                return False, dedup[key], None
            ev = _DEDUP_INFLIGHT.get(slot)
            if ev is None:
                ev = threading.Event()
                _DEDUP_INFLIGHT[slot] = ev
                return True, None, ev
        ev.wait()


def _dedup_finish(
    dedup: dict[str, tuple[int | None, str]],
    key: str,
    ev: threading.Event,
    result: tuple[int | None, str] | None,
) -> None:
    slot = (id(dedup), key)
    with _DEDUP_LOCK:
        if result is not None:
            dedup[key] = result
        _DEDUP_INFLIGHT.pop(slot, None)
        ev.set()


def _record_step_result(
    res: tuple[int | None, str, str],
    outputs: list[str],
) -> tuple[bool, int | None]:
    rc, out, diag = res
    if diag:
        sys.stderr.write(f"{diag}\n")
        sys.stderr.flush()
    if out.strip():
        outputs.append(out.rstrip("\n"))
    if rc is None or rc != 0:
        return True, rc
    return False, 0


def _spawn_step(
    step: object,
    eff_timeout: float,
    run_cwd: str | None,
    fields: dict,
    tool_root: str | None,
    steps_file: str,
) -> tuple[threading.Thread, list[tuple[int | None, str, str]], list[BaseException]]:
    slot: list[tuple[int | None, str, str]] = []
    err: list[BaseException] = []

    def _worker() -> None:
        try:
            slot.append(_run_step_validated(
                step, eff_timeout, run_cwd, fields, tool_root, steps_file,
            ))
        except BaseException as exc:
            err.append(exc)

    th = threading.Thread(target=_worker, daemon=True)
    th.start()
    return th, slot, err


def _drain_pending_steps(
    pending: list[tuple[threading.Thread, list[tuple[int | None, str, str]], list[BaseException]]],
    outputs: list[str],
) -> tuple[bool, int | None]:
    if not pending:
        return False, 0
    for th, _slot, _err in pending:
        th.join()
    batch = list(pending)
    pending.clear()
    for _th, slot, err in batch:
        if err:
            raise err[0]
        failed, rc = _record_step_result(slot[0], outputs)
        if failed:
            return True, rc
    return False, 0


def _join_threads_quiet(threads: Iterable[threading.Thread]) -> None:
    for th in threads:
        with contextlib.suppress(BaseException):
            th.join()


def _exec_steps_seq(
    steps: list | tuple,
    eff_timeout: float,
    run_cwd: str | None,
    fields: dict,
    tool_root: str | None,
    steps_file: str,
) -> tuple[int | None, str]:
    outputs: list[str] = []
    pending: list[tuple[
        threading.Thread, list[tuple[int | None, str, str]], list[BaseException]
    ]] = []
    try:
        for step in steps:
            if isinstance(step, dict) and step.get("continue") is True:
                pending.append(_spawn_step(
                    step, eff_timeout, run_cwd, fields, tool_root, steps_file,
                ))
                continue
            failed, rc = _drain_pending_steps(pending, outputs)
            if failed:
                return rc, "\n".join(outputs)
            failed, rc = _record_step_result(
                _run_step_validated(step, eff_timeout, run_cwd, fields, tool_root, steps_file),
                outputs,
            )
            if failed:
                return rc, "\n".join(outputs)
        failed, rc = _drain_pending_steps(pending, outputs)
        if failed:
            return rc, "\n".join(outputs)
        return 0, "\n".join(outputs)
    finally:
        _join_threads_quiet(th for th, _slot, _err in pending)
        pending.clear()


def run_steps_serial(
    steps: list | tuple,
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    root: str | os.PathLike[str] | None = None,
    config: dict | None = None,
    tool_root: str | None = None,
    steps_file: str = STEPS_FILE,
    dedup: dict[str, tuple[int | None, str]] | None = None,
) -> tuple[int | None, str]:
    """Run steps serially, stopping on the first timeout or non-zero exit."""
    if not isinstance(steps, (list, tuple)) or not steps:
        return 2, "FATAL: steps_empty"
    prep, err = _prepare_run(timeout, cwd, root, config, steps_file)
    if err or prep is None:
        return 2, err or "FATAL: invalid_config"
    eff_timeout, run_cwd, fields = prep
    if dedup is None:
        return _exec_steps_seq(steps, eff_timeout, run_cwd, fields, tool_root, steps_file)
    if not isinstance(dedup, dict):
        return 2, "FATAL: dedup_must_be_dict"
    try:
        key = dedup_key(
            steps, cwd=run_cwd, root=root, config=fields,
            tool_root=tool_root, steps_file=steps_file, timeout=eff_timeout,
        )
    except (TypeError, ValueError):
        return 2, "FATAL: step_not_serializable"
    is_owner, cached, ev = _dedup_acquire(dedup, key)
    if not is_owner:
        assert cached is not None
        return cached
    res: tuple[int | None, str] | None = None
    try:
        res = _exec_steps_seq(steps, eff_timeout, run_cwd, fields, tool_root, steps_file)
        return res
    finally:
        if ev is not None:
            _dedup_finish(dedup, key, ev, res)


def trusted_replay_depth(
    env: Mapping[str, str] | None = None,
    *,
    depth_env: str = REPLAY_DEPTH_ENV,
) -> int:
    """Return non-negative replay depth from `depth_env` (defaults to `EINFACHT_REPLAY_DEPTH`)."""
    src = os.environ if env is None else env
    try:
        return max(0, int(src.get(depth_env, "0") or 0))
    except ValueError:
        return 0


def check_replay_depth(
    env: Mapping[str, str] | None = None,
    *,
    depth_env: str = REPLAY_DEPTH_ENV,
    max_depth: int = MAX_DEPTH,
) -> tuple[int, bool]:
    """Return `(depth, exceeded)` for replay recursion guard."""
    depth = trusted_replay_depth(env, depth_env=depth_env)
    return depth, depth >= max_depth


def resolve_parallel(local_val: bool | None, default_val: bool | None = None) -> bool:
    """Resolve `Local > Global` parallel preference (`bool` or `None`; defaults to `False`)."""
    if isinstance(local_val, bool):
        return local_val
    if isinstance(default_val, bool):
        return default_val
    return False


def _owner_is_async(
    item: _T,
    parallel_of: Callable[[_T], bool | None] | None,
    default_parallel: bool,
    continue_of: Callable[[_T], bool] | None,
) -> bool:
    if continue_of is not None:
        return bool(continue_of(item))
    local = parallel_of(item) if parallel_of is not None else None
    return resolve_parallel(local, default_parallel)


def _spawn_owner(
    idx: int,
    item: _T,
    fn: Callable[[_T], _R],
    results: list[Any],
    errors: list[tuple[int, BaseException]],
    lock: threading.Lock,
) -> threading.Thread:
    def _worker() -> None:
        try:
            val = fn(item)
        except BaseException as exc:
            with lock:
                errors.append((idx, exc))
            return
        with lock:
            results[idx] = val

    th = threading.Thread(target=_worker, daemon=True)
    th.start()
    return th


def _join_pending(
    pending: list[tuple[int, threading.Thread]],
    errors: list[tuple[int, BaseException]],
    lock: threading.Lock,
) -> None:
    if not pending:
        return
    for _idx, th in pending:
        th.join()
    pending.clear()
    with lock:
        if errors:
            errors.sort(key=lambda pair: pair[0])
            exc = errors[0][1]
            errors.clear()
            raise exc


def pool_map(
    items: Iterable[_T],
    fn: Callable[[_T], _R],
    *,
    parallel: bool = False,
) -> list[_R]:
    """Run `fn(item)` sequentially or concurrently across caller-local threads, preserving order."""
    seq = list(items)
    if not seq:
        return []
    if not resolve_parallel(None, parallel) or len(seq) <= 1:
        return [fn(item) for item in seq]
    return run_owners(seq, fn, default_parallel=True)


def run_owners(
    items: Iterable[_T],
    fn: Callable[[_T], _R],
    *,
    parallel_of: Callable[[_T], bool | None] | None = None,
    default_parallel: bool = False,
    continue_of: Callable[[_T], bool] | None = None,
) -> list[_R]:
    """Execute items in declaration order; async items overlap until the next barrier item."""
    seq = list(items)
    if not seq:
        return []
    pending: list[tuple[int, threading.Thread]] = []
    results: list[Any] = [None] * len(seq)
    errors: list[tuple[int, BaseException]] = []
    lock = threading.Lock()
    try:
        for idx, item in enumerate(seq):
            if _owner_is_async(item, parallel_of, default_parallel, continue_of):
                pending.append((idx, _spawn_owner(idx, item, fn, results, errors, lock)))
                continue
            _join_pending(pending, errors, lock)
            results[idx] = fn(item)
        _join_pending(pending, errors, lock)
        return results
    finally:
        _join_threads_quiet(th for _idx, th in pending)
        pending.clear()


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
        prob = step_shape_problems([{"argv": ["python3", "-V"], "bogus": True}], root=d)
        if not any("unknown_field:bogus" in e for e in prob):
            return False
        rc, out = run_step({"argv": ["python3", "-c", "print('plain')"]}, root=d)
        return rc == 0 and out.strip() == "plain"


def _case_invalid_config_rejected() -> bool:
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
        p = os.path.join(d, STEPS_FILE)
        os.mkdir(p)
        fields, errs = load_config(d)
        if fields is not None or not any("not_a_file" in e for e in errs):
            return False
        os.rmdir(p)
        if hasattr(os, "symlink"):
            try:
                os.symlink(os.path.join(d, "missing.json"), p)
            except OSError:
                pass
            else:
                fields, errs = load_config(d)
                if fields is not None or not any("not_a_file" in e for e in errs):
                    return False
                os.unlink(p)
        if hasattr(os, "mkfifo"):
            os.mkfifo(p)
            fields, errs = load_config(d)
            if fields is not None or not any("not_a_file" in e for e in errs):
                return False
            os.unlink(p)
        return True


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


def _case_replay_depth() -> bool:
    old = os.environ.get(REPLAY_DEPTH_ENV)
    try:
        os.environ[REPLAY_DEPTH_ENV] = "bogus"
        if trusted_replay_depth() != 0 or check_replay_depth() != (0, False):
            return False
        rc1, out1 = run_step({"argv": ["python3", "-c", f"import os; print(os.environ[{REPLAY_DEPTH_ENV!r}])"]})
        os.environ[REPLAY_DEPTH_ENV] = "-2"
        if trusted_replay_depth() != 0:
            return False
        os.environ[REPLAY_DEPTH_ENV] = "3"
        if trusted_replay_depth() != 3 or check_replay_depth() != (3, False):
            return False
        os.environ[REPLAY_DEPTH_ENV] = str(MAX_DEPTH)
        if trusted_replay_depth() != MAX_DEPTH or check_replay_depth() != (MAX_DEPTH, True):
            return False
        if check_replay_depth({"D": "2"}, depth_env="D", max_depth=3) != (2, False):
            return False
        rc3, out3 = run_step({"argv": ["python3", "-c", f"import os; print(os.environ[{REPLAY_DEPTH_ENV!r}])"]})
    finally:
        if old is None:
            os.environ.pop(REPLAY_DEPTH_ENV, None)
        else:
            os.environ[REPLAY_DEPTH_ENV] = old
    return rc1 == 0 and out1.strip() == "1" and rc3 == 0 and out3.strip() == str(MAX_DEPTH + 1)


def _case_argv_tokens_and_reentrant() -> bool:
    return (
        format_argv_display(["{python}", "a.py"]) == ["python3", "a.py"]
        and format_argv_display(["sh", "{python}"]) == ["sh", "{python}"]
        and script_path_tokens(["python3", "-c", "print('a/b.py')", "extra/path.py"]) == []
        and script_path_tokens(["python3", "-cprint(1)", "a/b.py"]) == []
        and script_path_tokens(["python3", "-m", "pkg.mod", "arg/path.py"]) == []
        and script_path_tokens(["pytest", "-m", "slow", "zreflect/missing.py"]) == ["slow", "zreflect/missing.py"]
        and script_path_tokens(["python3", "zreflect/a.py", "--flag", "https://x/y.py", "b.md"])
        == ["zreflect/a.py", "b.md"]
        and not is_reentrant_argv(["python3", "-c", "print('check_questions')"], ("check_questions",))
        and not is_reentrant_argv(["python3", "docs/check_questions_notes.md"], ("check_questions",))
        and is_reentrant_argv(["python3", "zreflect/check_questions.py", "--selftest"], ("check_questions",))
        and is_reentrant_argv(["pytest", "-m", "unit", "zreflect/check_questions.py"], ("check_questions",))
        and is_reentrant_argv(["python3", "zreflect/harness.py"], ("harness.py",))
        and is_reentrant_argv(["check_questions.py"], ("check_questions",))
    )


def _case_dedup_and_diag() -> bool:
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "hits.txt")
        seq = [{"argv": ["python3", "-c", f"import time; time.sleep(0.1); open({log!r},'a').write('x'); print('ok')"]}]
        if run_steps_serial(seq, cwd=d, config={}, dedup=set())[0] != 2:  # type: ignore[arg-type]
            return False
        if (dedup_key(seq, cwd=d, steps_file="a.json", timeout=1.0)
                == dedup_key(seq, cwd=d, steps_file="b.json", timeout=1.0)):
            return False
        if (dedup_key(seq, cwd=d, steps_file="a.json", timeout=1.0)
                == dedup_key(seq, cwd=d, steps_file="a.json", timeout=2.0)):
            return False
        cache: dict[str, tuple[int | None, str]] = {}
        par_res = pool_map(
            [seq] * 4,
            lambda s: run_steps_serial(s, cwd=d, config={}, dedup=cache),
            parallel=True,
        )
        fail_log = os.path.join(d, "fail_hits.txt")
        fail_seq = [{"argv": ["python3", "-c", f"import time; time.sleep(0.1); open({fail_log!r},'a').write('f'); print('boom'); raise SystemExit(5)"]}]
        fail_cache: dict[str, tuple[int | None, str]] = {}
        fail_res = pool_map(
            [fail_seq] * 4,
            lambda s: run_steps_serial(s, cwd=d, config={}, dedup=fail_cache),
            parallel=True,
        )
        with open(log, encoding="utf-8") as fh:
            hits = fh.read()
        with open(fail_log, encoding="utf-8") as fh:
            fail_hits = fh.read()
        _write_json(os.path.join(d, "alt_steps.json"), {
            "fields": {"g": [{"argv": ["python3", "-c", "raise SystemExit(1)"]}]},
        })
        rc_d, out_d, diag = run_step_diag(
            {"argv": ["python3", "-c", "print('ran')"], "g": True},
            root=d,
            steps_file="alt_steps.json",
        )
        return (
            par_res == [(0, "ok")] * 4
            and hits == "x"
            and fail_res == [(5, "boom")] * 4
            and fail_hits == "f"
            and rc_d == 0 and out_d.strip() == "ran" and diag == "g!=0"
        )


def _case_run_owners() -> bool:
    rows = [
        (True, None, True), (True, True, True), (True, False, False),
        (False, None, False), (False, False, False), (False, True, True),
    ]
    if any(resolve_parallel(loc, glob) is not want for glob, loc, want in rows):
        return False
    return _check_declaration_barrier() and _check_lowest_index_error()


def _check_declaration_barrier() -> bool:
    log: list[str] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2, timeout=5)
    items: list[dict[str, Any]] = [
        {"id": "s1", "cont": True},
        {"id": "s2", "cont": True},
        {"id": "s3", "cont": False},
        {"id": "s4", "cont": False},
    ]

    def _run_it(it: dict[str, Any]) -> str:
        with lock:
            log.append(f"start:{it['id']}")
        if it["cont"]:
            barrier.wait()
        with lock:
            log.append(f"end:{it['id']}")
        return it["id"]

    res_c = run_owners(items, _run_it, continue_of=lambda x: x["cont"])
    ok_c = (
        res_c == ["s1", "s2", "s3", "s4"]
        and log.index("end:s1") < log.index("start:s3")
        and log.index("end:s2") < log.index("start:s3")
        and log.index("end:s3") < log.index("start:s4")
    )
    log.clear()
    barrier.reset()
    res_p = run_owners(items, _run_it, parallel_of=lambda x: x["cont"], default_parallel=False)
    return (
        ok_c
        and res_p == ["s1", "s2", "s3", "s4"]
        and log.index("end:s1") < log.index("start:s3")
        and log.index("end:s2") < log.index("start:s3")
        and log.index("end:s3") < log.index("start:s4")
    )


def _check_lowest_index_error() -> bool:
    def _boom(idx: int) -> int:
        if idx == 1:
            raise ValueError("e1")
        if idx == 2:
            raise RuntimeError("e2")
        return idx

    try:
        pool_map([0, 1, 2, 3], _boom, parallel=True)
    except ValueError as exc:
        return str(exc) == "e1"
    except BaseException:
        return False
    return False


def _case_nested_run_owners() -> bool:
    def _outer(i: int) -> list[tuple[int, int]]:
        return run_owners(
            range(4),
            lambda j: (i, j),
            default_parallel=True,
        )

    res = run_owners(range(8), _outer, default_parallel=True)
    want = [[(i, j) for j in range(4)] for i in range(8)]
    return res == want


def _case_continue_validation() -> bool:
    if any(k.startswith("_POOL_") for k in globals()):
        return False
    if any(isinstance(v, threading.Semaphore) for v in globals().values()):
        return False
    with tempfile.TemporaryDirectory() as d:
        bad_vals: list[object] = ["true", 1, 0, None, [], {}]
        for bad in bad_vals:
            probs = step_shape_problems([{"argv": ["python3", "-V"], "continue": bad}], root=d)
            if not any("continue_bad" in e for e in probs):
                return False
            if run_step({"argv": ["python3", "-V"], "continue": bad}, root=d)[0] != 2:
                return False
        sp = os.path.join(d, STEPS_FILE)
        bad_cfgs = [
            {"fields": {"continue": [{"argv": ["python3", "-V"]}]}},
            {"fields": {"g": [{"argv": ["python3", "-V"], "continue": True}]}},
            {"fields": {"g": [{"argv": ["python3", "-V"], "continue": False}]}},
        ]
        for cfg in bad_cfgs:
            _write_json(sp, cfg)
            if load_config(d)[0] is not None:
                return False
        rc_s, out_s = run_step(
            {"argv": ["python3", "-c", "print('single_ok')"], "continue": True},
            config={},
        )
        return rc_s == 0 and out_s.strip() == "single_ok"


def _case_steps_continue_barrier() -> bool:
    with tempfile.TemporaryDirectory() as d:
        for label, fn in (
            ("overlap_and_order", _check_steps_overlap_and_order),
            ("fail_before_barrier", _check_steps_fail_before_barrier),
            ("continue_dedup", _check_steps_continue_dedup),
        ):
            if not fn(d):
                print(f"  detail: {label} failed", file=sys.stderr)
                return False
        return True


def _check_steps_overlap_and_order(d: str) -> bool:
    f1 = os.path.join(d, "ready1")
    f2 = os.path.join(d, "ready2")
    e1 = os.path.join(d, "done1")
    e2 = os.path.join(d, "done2")
    s3 = os.path.join(d, "s3_ok")
    cfg = {"g1": [{"argv": ["python3", "-c", "raise SystemExit(1)"]}],
           "g2": [{"argv": ["python3", "-c", "raise SystemExit(1)"]}]}
    c1 = (
        f"import os,time; open({f1!r},'w').close(); "
        f"dl=time.time()+10\n"
        f"while not os.path.exists({f2!r}) and time.time()<dl: time.sleep(0.01)\n"
        f"assert os.path.exists({f2!r}); "
        f"open({e1!r},'w').close(); print('out1')"
    )
    c2 = (
        f"import os,time; open({f2!r},'w').close(); "
        f"dl=time.time()+10\n"
        f"while not os.path.exists({f1!r}) and time.time()<dl: time.sleep(0.01)\n"
        f"assert os.path.exists({f1!r}); "
        f"open({e2!r},'w').close(); print('out2')"
    )
    c3 = (
        f"import os; ok = os.path.exists({e1!r}) and os.path.exists({e2!r}); "
        f"assert ok; open({s3!r},'w').close(); print('out3')"
    )
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        rc, out = run_steps_serial([
            {"argv": ["python3", "-c", c1], "continue": True, "g1": True},
            {"argv": ["python3", "-c", c2], "continue": True, "g2": True},
            {"argv": ["python3", "-c", c3]},
        ], config=cfg, timeout=15.0)
    return (
        rc == 0
        and out == "out1\nout2\nout3"
        and err_buf.getvalue().splitlines() == ["g1!=0", "g2!=0"]
        and os.path.exists(s3)
    )


def _check_steps_fail_before_barrier(d: str) -> bool:
    sentinel = os.path.join(d, "barrier_ran")
    done2 = os.path.join(d, "s2_done")
    cfg = {"g1": [{"argv": ["python3", "-c", "raise SystemExit(1)"]}]}
    c1 = "print('bad1'); raise SystemExit(7)"
    c2 = f"import time; time.sleep(0.15); open({done2!r},'w').close(); print('late2')"
    c3 = f"open({sentinel!r},'w').close(); print('never3')"
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        rc, out = run_steps_serial([
            {"argv": ["python3", "-c", c1], "continue": True, "g1": True},
            {"argv": ["python3", "-c", c2], "continue": True},
            {"argv": ["python3", "-c", c3]},
        ], config=cfg, timeout=15.0)
    return (
        rc == 7
        and out == "bad1"
        and err_buf.getvalue().splitlines() == ["g1!=0"]
        and not os.path.exists(sentinel)
        and os.path.exists(done2)
    )


def _check_steps_continue_dedup(d: str) -> bool:
    s_none = [{"argv": ["python3", "-c", "print('k')"]}]
    s_false = [{"argv": ["python3", "-c", "print('k')"], "continue": False}]
    s_true = [{"argv": ["python3", "-c", "print('k')"], "continue": True}]
    s_bad = [{"argv": ["python3", "-c", "print('k')"], "continue": "true"}]
    k0 = dedup_key(s_none, cwd=d, timeout=1.0)
    k1 = dedup_key(s_false, cwd=d, timeout=1.0)
    k2 = dedup_key(s_true, cwd=d, timeout=1.0)
    kb = dedup_key(s_bad, cwd=d, timeout=1.0)
    s_seq_f: list[dict[str, Any]] = [s_false[0], {"argv": ["python3", "-c", "print('2')"]}]
    s_seq_t: list[dict[str, Any]] = [s_true[0], {"argv": ["python3", "-c", "print('2')"]}]
    root_a = dedup_key(s_none, cwd=d, root="a", config={}, timeout=1.0)
    root_b = dedup_key(s_none, cwd=d, root="b", config={}, timeout=1.0)
    cfg_b = dedup_key(s_none, cwd=d, root="a", config={"g": []}, timeout=1.0)
    rc_bad, out_bad = run_steps_serial(
        [{"argv": ["python3", "-c", "print('x')"], "extra": {1, 2}}],
        cwd=d,
        config={},
        dedup={},
    )
    return (
        k0 == k1 and k1 != k2 and k0 != kb and k2 != kb
        and dedup_key(s_seq_f, cwd=d, timeout=1.0) != dedup_key(s_seq_t, cwd=d, timeout=1.0)
        and root_a != root_b and root_a != cfg_b
        and rc_bad == 2 and out_bad == "FATAL: step_not_serializable"
    )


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
        return run_step({"argv": ["python3", "-V"]}, config={"bad\n": []})[0] == 2


def _cases():
    return [
        ("steps.zero_suite_imports", _case_zero_suite_imports),
        ("steps.missing_config_strict", _case_missing_config_strict),
        ("steps.invalid_config_rejected", _case_invalid_config_rejected),
        ("steps.all_pass_skips_exec", _case_all_pass_skips_exec),
        ("steps.first_fail_short_circuits_and_runs_exec", _case_first_fail_short_circuits_and_runs_exec),
        ("steps.guard_timeout_runs_exec", _case_guard_timeout_runs_exec),
        ("steps.run_steps_serial", _case_run_steps_serial),
        ("steps.execute_timeout_and_rc_rules", _case_execute_timeout_and_rc_rules),
        ("steps.step_hook_argvs", _case_step_hook_argvs),
        ("steps.resolve_argv", _case_resolve_argv),
        ("steps.replay_depth", _case_replay_depth),
        ("steps.argv_tokens_and_reentrant", _case_argv_tokens_and_reentrant),
        ("steps.dedup_and_diag", _case_dedup_and_diag),
        ("steps.run_owners", _case_run_owners),
        ("steps.nested_run_owners", _case_nested_run_owners),
        ("steps.continue_validation", _case_continue_validation),
        ("steps.continue_barrier", _case_steps_continue_barrier),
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
