#!/usr/bin/env python3
"""User-space `steps.json` guard example for an opt-in `"cache"` field.

Repo-root `steps.json` carries this inert `"cache"` example field.
NOT official `steps.py` kernel semantics:
- A guard skip returns `(0, "")`, so it is UNSAFE for stdout-checked steps such as
  `FACTS.json` replay.
- A `before`-only cache guard executes a failing command twice (once here on cache miss,
  then again when `steps.py` falls through to `execute`), so attach it ONLY to idempotent
  exit-code checks.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_PY_TOKENS = frozenset({"python", "python3", "{python}"})
_CACHE_DIRNAME = "einfacht-step-cache"
_ENV_KEYS = ("REFLECT_LANG", "GATE_REPO", "REFLECT_ROOT")
_GIT_TIMEOUT = 15
_RUN_TIMEOUT = 180
_DIFF_FLAGS = ("--binary", "--no-ext-diff", "--no-textconv", "--no-color")


def _git_bytes(cwd: Path, args: list[str]) -> tuple[int, bytes]:
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=cwd,
            shell=False,
            capture_output=True,
            timeout=_GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 127, b""
    return res.returncode, res.stdout


def _feed_part(hasher: hashlib._Hash, part: bytes) -> None:
    hasher.update(f"{len(part)}:".encode("ascii"))
    hasher.update(part)


def _parse_step_spec(raw: str | None) -> tuple[list[str], int] | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("cache") is not True:
        return None
    argv = data.get("argv")
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) and a for a in argv)):
        return None
    rc = data.get("rc", 0)
    if isinstance(rc, bool) or not isinstance(rc, int) or not (0 <= rc <= 255):
        return None
    return list(argv), rc


def _resolve_git_dir(cwd: Path) -> Path | None:
    rc, out = _git_bytes(cwd, ["rev-parse", "--absolute-git-dir"])
    if rc != 0:
        return None
    text = out.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    path = Path(text)
    return path if path.is_dir() else None


def _read_head(cwd: Path) -> tuple[bool, bytes] | None:
    rc, head = _git_bytes(cwd, ["rev-parse", "--verify", "-q", "HEAD"])
    if rc == 0:
        return True, head
    if rc != 1:
        return None
    sym_rc, sym_out = _git_bytes(cwd, ["symbolic-ref", "-q", "HEAD"])
    if sym_rc != 0:
        return None
    sym_ref = sym_out.decode("utf-8", errors="replace").strip()
    if not sym_ref:
        return None
    ref_rc, _ = _git_bytes(cwd, ["show-ref", "--verify", "-q", sym_ref])
    return (False, b"") if ref_rc == 1 else None


def _repo_top(cwd: Path) -> Path | None:
    rc, out = _git_bytes(cwd, ["rev-parse", "--show-toplevel"])
    if rc != 0:
        return None
    top = out.decode("utf-8", errors="replace").strip()
    return Path(top) if top else None


def _rel_cwd(cwd: Path, top: Path) -> str | None:
    try:
        rel = os.path.relpath(cwd.resolve(), top.resolve())
    except (OSError, ValueError):
        return None
    return rel.replace("\\", "/")


def _hash_untracked(top: Path, hasher: hashlib._Hash) -> bool:
    rc, out = _git_bytes(top, ["ls-files", "--others", "--exclude-standard", "-z"])
    if rc != 0:
        return False
    entries = sorted(p for p in out.split(b"\x00") if p)
    _feed_part(hasher, str(len(entries)).encode("ascii"))
    for raw_rel in entries:
        rel = os.fsdecode(raw_rel)
        full = top / rel
        try:
            st = os.lstat(full)
        except OSError:
            return False
        _feed_part(hasher, raw_rel)
        _feed_part(hasher, f"{st.st_mode:o}".encode("ascii"))
        if stat.S_ISLNK(st.st_mode):
            try:
                _feed_part(hasher, os.fsencode(os.readlink(full)))
            except OSError:
                return False
        elif stat.S_ISREG(st.st_mode):
            try:
                _feed_part(hasher, full.read_bytes())
            except OSError:
                return False
        else:
            return False
    return True


def _hash_diffs(cwd: Path, has_head: bool, hasher: hashlib._Hash) -> bool:
    head_args = ["diff", *_DIFF_FLAGS, "HEAD"] if has_head else ["diff", *_DIFF_FLAGS]
    rc_head, diff_head = _git_bytes(cwd, head_args)
    rc_cached, diff_cached = _git_bytes(cwd, ["diff", "--cached", *_DIFF_FLAGS])
    if rc_head != 0 or rc_cached != 0:
        return False
    _feed_part(hasher, diff_head)
    _feed_part(hasher, diff_cached)
    return True


def compute_cache_key(
    cwd: Path,
    argv: list[str],
    want_rc: int,
    *,
    git_dir: Path | None = None,
) -> str | None:
    """Return SHA-256 hex digest over HEAD, status, diffs, untracked files, cwd, env, and spec."""
    resolved = _resolve_git_dir(cwd) if git_dir is None else git_dir
    if resolved is None:
        return None
    top = _repo_top(cwd)
    head_info = _read_head(cwd)
    rel_cwd = _rel_cwd(cwd, top) if top is not None else None
    status_rc, status = _git_bytes(cwd, ["status", "--porcelain"])
    if top is None or head_info is None or rel_cwd is None or status_rc != 0:
        return None
    has_head, head = head_info
    raw_env = dict(os.environ)
    env_snap = {k: raw_env.get(k) for k in _ENV_KEYS}
    spec_blob = json.dumps(
        {
            "argv": argv,
            "cwd": rel_cwd,
            "env": env_snap,
            "executable": sys.executable,
            "rc": want_rc,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    h = hashlib.sha256()
    _feed_part(h, head)
    _feed_part(h, status)
    if not _hash_diffs(cwd, has_head, h) or not _hash_untracked(top, h):
        return None
    _feed_part(h, spec_blob.encode("utf-8"))
    return h.hexdigest()


_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _is_reparse(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)


def _cache_dir_safe(cache_dir: Path) -> bool:
    try:
        st = os.lstat(cache_dir)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode) and not _is_reparse(st)


def _marker_matches(marker: Path, key: str) -> bool:
    try:
        st = os.lstat(marker)
    except OSError:
        return False
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or _is_reparse(st):
        return False
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(marker, flags)
    except OSError:
        return False
    taken = False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return False
        fh = os.fdopen(fd, "rb")
        taken = True
        with fh:
            data = fh.read()
    except OSError:
        return False
    finally:
        if not taken:
            try:
                os.close(fd)
            except OSError:
                pass
    return data == f"{key}\n".encode("ascii")


def _write_marker_atomic(marker: Path, payload: bytes) -> None:
    if not _cache_dir_safe(marker.parent):
        raise OSError("unsafe cache directory")
    marker.parent.mkdir(parents=True, exist_ok=True)
    if not _cache_dir_safe(marker.parent):
        raise OSError("unsafe cache directory")
    fd, tmp_name = tempfile.mkstemp(dir=marker.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(tmp_name, marker)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _resolve_argv(argv: list[str]) -> list[str]:
    if argv and argv[0] in _PY_TOKENS:
        return [sys.executable, *argv[1:]]
    return list(argv)


def _run_child(cwd: Path, argv: list[str], want_rc: int) -> bool:
    child_env = dict(os.environ)
    child_env.pop("EINFACHT_STEP", None)
    try:
        res = subprocess.run(
            _resolve_argv(argv),
            cwd=cwd,
            env=child_env,
            shell=False,
            capture_output=True,
            timeout=_RUN_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == want_rc


def _run_and_cache(cwd: Path, git_dir: Path, marker: Path, key: str, argv: list[str], want_rc: int) -> int:
    if not _run_child(cwd, argv, want_rc):
        return 1
    if compute_cache_key(cwd, argv, want_rc, git_dir=git_dir) != key:
        return 1
    try:
        _write_marker_atomic(marker, f"{key}\n".encode("ascii"))
    except PermissionError:
        return 0 if _marker_matches(marker, key) else 1
    except OSError:
        return 1
    return 0


def run_guard(cwd: Path, raw_spec: str | None) -> int:
    """Return 0 on cache hit or verified pass (marker written), 1 to fall through uncached."""
    parsed = _parse_step_spec(raw_spec)
    git_dir = _resolve_git_dir(cwd) if parsed is not None else None
    if parsed is None or git_dir is None:
        return 1
    cache_dir = git_dir / _CACHE_DIRNAME
    if not _cache_dir_safe(cache_dir):
        return 1
    argv, want_rc = parsed
    key = compute_cache_key(cwd, argv, want_rc, git_dir=git_dir)
    if key is None:
        return 1
    marker = cache_dir / f"{key}.ok"
    if os.path.lexists(marker):
        return 0 if _marker_matches(marker, key) else 1
    return _run_and_cache(cwd, git_dir, marker, key, argv, want_rc)


def _init_fixture_repo(repo: Path) -> None:
    cmds = (
        ["git", "init", "-q"],
        ["git", "config", "user.name", "cache-test"],
        ["git", "config", "user.email", "cache-test@example.invalid"],
    )
    for cmd in cmds:
        subprocess.run(cmd, cwd=repo, check=True, capture_output=True)
    (repo / "tracked.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True, capture_output=True)


def _st_miss_runs_once_then_hits() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-hit-") as td:
        base = Path(td)
        repo = base / "repo"
        repo.mkdir()
        _init_fixture_repo(repo)
        count_p = base / "count.txt"
        cmd = (
            f"from pathlib import Path; p = Path({str(count_p)!r}); "
            "n = int(p.read_text()) if p.exists() else 0; p.write_text(str(n + 1))"
        )
        raw = json.dumps({"argv": ["{python}", "-c", cmd], "rc": 0, "cache": True})
        if run_guard(repo, raw) != 0 or count_p.read_text(encoding="utf-8") != "1":
            return False
        return run_guard(repo, raw) == 0 and count_p.read_text(encoding="utf-8") == "1"


def _st_failure_never_caches() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-fail-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        raw = json.dumps({"argv": ["{python}", "-c", "import sys; sys.exit(7)"], "rc": 0, "cache": True})
        if run_guard(repo, raw) != 1:
            return False
        cache_dir = repo / ".git" / _CACHE_DIRNAME
        return not cache_dir.exists() or list(cache_dir.iterdir()) == []


def _st_same_commit_edit_invalidates_key() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-edit-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        argv = ["{python}", "-c", "pass"]
        k1 = compute_cache_key(repo, argv, 0)
        (repo / "tracked.txt").write_text("v2\n", encoding="utf-8")
        k2 = compute_cache_key(repo, argv, 0)
        return k1 is not None and k2 is not None and k1 != k2


def _st_untracked_edit_invalidates_key() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-untracked-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        argv = ["{python}", "-c", "pass"]
        uf = repo / "extra.txt"
        uf.write_text("a\n", encoding="utf-8")
        k1 = compute_cache_key(repo, argv, 0)
        uf.write_text("b\n", encoding="utf-8")
        k2 = compute_cache_key(repo, argv, 0)
        return k1 is not None and k2 is not None and k1 != k2


def _st_binary_edit_invalidates_key() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-bin-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        bf = repo / "blob.bin"
        bf.write_bytes(b"\x00\x01\x02\xff")
        subprocess.run(["git", "add", "blob.bin"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "bin"], cwd=repo, check=True, capture_output=True)
        argv = ["{python}", "-c", "pass"]
        k1 = compute_cache_key(repo, argv, 0)
        bf.write_bytes(b"\x00\x01\x03\xff")
        k2 = compute_cache_key(repo, argv, 0)
        return k1 is not None and k2 is not None and k1 != k2


def _st_symlink_marker_rejected() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-sym-") as td:
        base = Path(td)
        repo = base / "repo"
        repo.mkdir()
        _init_fixture_repo(repo)
        argv = ["{python}", "-c", "pass"]
        key = compute_cache_key(repo, argv, 0)
        if key is None:
            return False
        target = base / "fake.ok"
        target.write_text(f"{key}\n", encoding="utf-8")
        cache_dir = repo / ".git" / _CACHE_DIRNAME
        cache_dir.mkdir(parents=True)
        try:
            os.symlink(target, cache_dir / f"{key}.ok")
        except OSError:
            return True
        return run_guard(repo, json.dumps({"argv": argv, "rc": 0, "cache": True})) == 1


def _st_concurrent_misses_race_free() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-race-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        raw = json.dumps({"argv": ["{python}", "-c", "import time; time.sleep(0.05)"], "rc": 0, "cache": True})
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: run_guard(repo, raw), range(4)))
        cache_dir = repo / ".git" / _CACHE_DIRNAME
        entries = list(cache_dir.iterdir()) if cache_dir.is_dir() else []
        ok_files = [p for p in entries if p.suffix == ".ok"]
        tmp_files = [p for p in entries if p.name.startswith(".tmp-")]
        return results == [0, 0, 0, 0] and len(ok_files) == 1 and not tmp_files


def _st_cache_false_and_argv_token_ignored() -> bool:
    with tempfile.TemporaryDirectory(prefix="cache-false-") as td:
        repo = Path(td)
        _init_fixture_repo(repo)
        marker_dir = repo / ".git" / _CACHE_DIRNAME
        raw_false = json.dumps({"argv": ["{python}", "-c", "pass"], "rc": 0, "cache": False})
        raw_no_key = json.dumps({"argv": ["{python}", "-c", "pass", "--cache"], "rc": 0})
        return (
            run_guard(repo, raw_false) == 1
            and run_guard(repo, raw_no_key) == 1
            and (not marker_dir.exists() or list(marker_dir.iterdir()) == [])
        )


def _cases():
    return [
        ("cache.miss_runs_once_then_hits", _st_miss_runs_once_then_hits),
        ("cache.failure_never_caches", _st_failure_never_caches),
        ("cache.false_and_argv_token_ignored", _st_cache_false_and_argv_token_ignored),
        ("cache.same_commit_edit_invalidates_key", _st_same_commit_edit_invalidates_key),
        ("cache.untracked_edit_invalidates_key", _st_untracked_edit_invalidates_key),
        ("cache.binary_edit_invalidates_key", _st_binary_edit_invalidates_key),
        ("cache.symlink_marker_rejected", _st_symlink_marker_rejected),
        ("cache.concurrent_misses_race_free", _st_concurrent_misses_race_free),
    ]


def _run_selftest() -> int:
    passed = 0
    failed = 0
    for label, fn in _cases():
        ok = bool(fn())
        print(f"{'PASS' if ok else 'FAIL'} | {label}")
        if ok:
            passed += 1
        else:
            failed += 1
    print(f"=== {passed} PASS / {failed} FAIL ===")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--selftest" in args:
        return _run_selftest()
    raw_spec = dict(os.environ).get("EINFACHT_STEP")
    return run_guard(Path.cwd(), raw_spec)


if __name__ == "__main__":
    raise SystemExit(main())
