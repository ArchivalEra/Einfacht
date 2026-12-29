#!/usr/bin/env python3
"""Local commit gate: run ubuntu-latest gates workflow via `act` (skips inside ACT/CI)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = ".github/workflows/gates.yml"
JOB = "gates"
MATRIX = "os:ubuntu-latest"
DEFAULT_TIMEOUT = 300


_PROXY_KEYS = (
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "all_proxy", "no_proxy",
)


def _in_ci(env: dict[str, str]) -> bool:
    return env.get("ACT") == "true" or env.get("GITHUB_ACTIONS") == "true"


def _proxy_env_args(env: dict[str, str]) -> list[str]:
    args: list[str] = []
    for key in _PROXY_KEYS:
        val = env.get(key)
        if val:
            args.extend(["--env", f"{key}={val}"])
    return args


def _act_argv(
    workflow: str = WORKFLOW,
    job: str = JOB,
    matrix: str = MATRIX,
    env: dict[str, str] | None = None,
) -> list[str]:
    argv = ["act", "push", "-W", workflow, "-j", job, "--matrix", matrix, "--bind", "--rm"]
    if env:
        argv.extend(_proxy_env_args(env))
    return argv


def _docker_ready() -> tuple[bool, str]:
    docker = shutil.which("docker")
    if not docker:
        return False, "act.docker_missing"
    try:
        cp = subprocess.run(
            [docker, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True, text=True, timeout=15, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"act.docker_error({exc})"
    if cp.returncode != 0:
        return False, f"act.docker_down({(cp.stderr or cp.stdout).strip()[:120]})"
    return True, ""


_LOG_NAME = "einfacht-act-last.log"
_ERR_MARKERS = ("❌", "Failure", "FATAL:", "FAIL", "fail |", "Error:", "error:", "Job 'gates' failed")


def _write_last_log(text: str) -> str:
    log_path = os.path.join(ROOT, ".git", _LOG_NAME)
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return log_path
    except OSError:
        return ""


def _failure_summary(text: str, log_path: str = "", limit: int = 5) -> str:
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    hits = [ln for ln in lines if any(m in ln for m in _ERR_MARKERS)]
    picked = hits[-limit:] if hits else lines[-limit:]
    head = f"act.failed (full log: {log_path})" if log_path else "act.failed"
    return "\n".join([head, *picked])


def _as_text(val: str | bytes | None) -> str:
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val or ""


def _run_act(env: dict[str, str]) -> int:
    if _in_ci(env):
        print("act.skip_in_ci")
        return 0
    if not shutil.which("act"):
        print("FATAL: act not found in PATH", file=sys.stderr)
        return 1
    ok, err = _docker_ready()
    if not ok:
        print(f"FATAL: {err}", file=sys.stderr)
        return 1
    argv = _act_argv(env=env)
    try:
        cp = subprocess.run(
            argv, cwd=ROOT, env=env, capture_output=True, text=True,
            timeout=DEFAULT_TIMEOUT, check=False, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raw = _as_text(exc.stdout) + _as_text(exc.stderr)
        log_path = _write_last_log(raw)
        print(_failure_summary(f"FATAL: act timed out after {DEFAULT_TIMEOUT}s\n{raw}", log_path), file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"FATAL: act failed to launch: {exc}", file=sys.stderr)
        return 1
    if cp.returncode != 0:
        combined = (cp.stdout or "") + (cp.stderr or "")
        log_path = _write_last_log(combined)
        print(_failure_summary(combined, log_path), file=sys.stderr)
        return cp.returncode
    print("act.ok(job=gates, os=ubuntu-latest)")
    return 0


def _selftest_skip_in_ci() -> bool:
    return (
        _in_ci({"ACT": "true"})
        and _in_ci({"GITHUB_ACTIONS": "true"})
        and not _in_ci({})
        and not _in_ci({"ACT": "false"})
    )


def _selftest_argv_shape() -> bool:
    argv = _act_argv(env={"HTTPS_PROXY": "http://127.0.0.1:2080", "HTTP_PROXY": ""})
    return (
        argv[:4] == ["act", "push", "-W", WORKFLOW]
        and "--matrix" in argv
        and MATRIX in argv
        and "--bind" in argv
        and "--rm" in argv
        and "HTTPS_PROXY=http://127.0.0.1:2080" in argv
        and not any(item.startswith("HTTP_PROXY=") for item in argv)
    )


def _selftest_run_skips_when_act_true() -> bool:
    return _run_act({"ACT": "true"}) == 0 and _run_act({"GITHUB_ACTIONS": "true"}) == 0


def _selftest_failure_summary_prioritizes_errors() -> bool:
    sample = "\n".join([
        "[gates/gates] | harness.heading",
        *[f"[gates/gates] | harness.gate_ok(file='g{i}.py')" for i in range(10)],
        "[gates/gates] | fail | trust.something",
        "[gates/gates] ❌ Failure - Main 全量自证 [1.2s]",
        "Error: Job 'gates' failed",
    ])
    out = _failure_summary(sample, ".git/einfacht-act-last.log")
    lines = out.splitlines()
    return (
        len(lines) <= 6
        and ".git/einfacht-act-last.log" in lines[0]
        and any("trust.something" in ln for ln in lines)
        and any("Job 'gates' failed" in ln for ln in lines)
        and not any("harness.gate_ok" in ln for ln in lines)
    )


def _cases() -> list[tuple[str, Any]]:
    return [
        ("act.skip_in_ci_flag", _selftest_skip_in_ci),
        ("act.argv_shape", _selftest_argv_shape),
        ("act.run_skips_inside_act", _selftest_run_skips_when_act_true),
        ("act.failure_summary_prioritizes_errors", _selftest_failure_summary_prioritizes_errors),
    ]


def _run_selftest() -> int:
    passed = failed = 0
    for name, fn in _cases():
        ok = bool(fn())
        print(f"{'PASS' if ok else 'fail'} | {name}")
        passed += int(ok)
        failed += int(not ok)
    print(f"=== {passed} PASS / {failed} FAIL ===")
    return 0 if failed == 0 else 1


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return _run_selftest()
    return _run_act(dict(os.environ))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
