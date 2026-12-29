#!/usr/bin/env python3
"""Cross-version upgrade verification for frozen git snapshots (Q96)."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

_CUSTOM_CHECK = b"#!/bin/sh\necho consumer-custom\n"
_CONSUMER_Q = "# Q01 consumer check\n\nConsumer-owned question fixture.\n"
_STAGE_PREFIX = ".zreflect-stage-"
_KEEP_ENV = ("PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "PATHEXT", "TMPDIR", "TEMP", "TMP")

_UPGRADE_RUNNER = """
import hashlib, os, sys
runner_root, to_dir, dst = sys.argv[1:4]
sys.path.insert(0, os.path.join(runner_root, "zreflect"))
import trust
seal_p = os.path.join(to_dir, "zreflect", "SEAL.json")
with open(seal_p, "rb") as fh:
    raw = fh.read().decode("utf-8").replace("\\r\\n", "\\n").replace("\\r", "\\n").encode("utf-8")
digest = hashlib.sha256(raw).hexdigest()
def _verify(_seal_d, contract, _bundle):
    repo, wf, ref = contract
    return True, [{"verificationResult": {
        "signature": {"certificate": {
            "RunnerEnvironment": "github-hosted",
            "SourceRepository": repo,
            "SourceRepositoryRef": ref,
            "BuildSignerURI": f"https://github.com/{wf}@{ref}",
        }},
        "statement": {
            "predicateType": "https://slsa.dev/provenance/v1",
            "subject": [{"name": "zreflect/SEAL.json", "digest": {"sha256": digest}}],
        },
    }}]
sys.exit(trust.cmd_upgrade(["--upgrade", to_dir, "--repo", dst], verify_attest_fn=_verify))
"""


def _clean_env() -> dict[str, str]:
    raw = dict(os.environ)
    env = {k: raw[k] for k in _KEEP_ENV if k in raw}
    env["PYTHONUTF8"] = "1"
    return env


def _load_seal_files(root: Path) -> tuple[dict, dict[str, str]]:
    seal_p = root / "zreflect" / "SEAL.json"
    if not seal_p.is_file():
        return {}, {}
    data = json.loads(seal_p.read_text(encoding="utf-8"))
    files = data.get("files") if isinstance(data, dict) else {}
    return (data if isinstance(data, dict) else {}), (files if isinstance(files, dict) else {})


def _retired_files(old_root: Path, new_root: Path) -> list[str]:
    _, old_files = _load_seal_files(old_root)
    _, new_files = _load_seal_files(new_root)
    return sorted(rel for rel in old_files if rel not in new_files and (old_root / rel).is_file())


def _extract_ref(repo_root: Path, ref: str, dst: Path) -> None:
    raw = subprocess.check_output(["git", "archive", ref], cwd=repo_root)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        if hasattr(tarfile, "data_filter"):
            tf.extractall(dst, filter="data")
        else:
            tf.extractall(dst)


def _ephemeral_ed25519_pub() -> str | None:
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        return None
    pub = ed25519.Ed25519PrivateKey.generate().public_key()
    return pub.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def _ensure_anchors(dst: Path) -> None:
    anc_p = dst / "ANCHORS.json"
    if anc_p.is_file():
        return
    pub = _ephemeral_ed25519_pub()
    if not pub:
        return
    seal_d, _ = _load_seal_files(dst)
    anc = {
        "schema": 2,
        "repo": "consumer/verify",
        "approver_pub": pub,
        "upstream_repo": seal_d.get("upstream_repo") or "ArchivalEra/Einfacht",
        "upstream_workflow": "ArchivalEra/Einfacht/.github/workflows/attest-suite.yml",
        "upstream_ref": "refs/heads/main",
        "revoked_ids": [],
        "suite_seq": seal_d.get("suite_seq", 1),
        "suite_tree_sha256": seal_d.get("tree_sha256", ""),
        "local_scripts": {},
    }
    anc_p.write_text(json.dumps(anc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _commit_repo(dst: Path) -> None:
    env = _clean_env()
    cmds = (
        ["git", "init", "-q"],
        ["git", "config", "user.name", "verify"],
        ["git", "config", "user.email", "verify@example.invalid"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "snapshot"],
    )
    for cmd in cmds:
        subprocess.run(cmd, cwd=dst, env=env, check=True, capture_output=True)


def _overlay_consumer(dst: Path, to_dir: Path, test_modified_retired: bool) -> dict[str, bytes]:
    local_dir = dst / "reflect-local"
    local_dir.mkdir(parents=True, exist_ok=True)
    (local_dir / "custom_check.sh").write_bytes(_CUSTOM_CHECK)
    q_dir = dst / "questions"
    q_dir.mkdir(parents=True, exist_ok=True)
    (q_dir / "01-consumer.md").write_text(_CONSUMER_Q, encoding="utf-8")
    secrets_p = dst / "secrets.json"
    if not secrets_p.is_file():
        secrets_p.write_text("{}\n", encoding="utf-8")
    retired_map: dict[str, bytes] = {}
    for rel in _retired_files(dst, to_dir):
        p = dst / rel
        if test_modified_retired:
            p.write_bytes(p.read_bytes() + b"\n# consumer local edit\n")
        retired_map[rel] = p.read_bytes()
    _ensure_anchors(dst)
    return retired_map


def _run_isolated_upgrade(runner_root: Path, to_dir: Path, dst: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", _UPGRADE_RUNNER, str(runner_root), str(to_dir), str(dst)],
        cwd=dst,
        env=_clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _assert_no_stage_dirs(dst: Path) -> None:
    leftovers = [p.name for p in dst.iterdir() if p.name.startswith(_STAGE_PREFIX)]
    if leftovers:
        raise AssertionError(f"leftover stage dirs: {leftovers}")


def _norm_sha256(path: Path) -> str:
    raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _flatten_legacy_gates(dst: Path) -> bool:
    kp = dst / "knobs.json"
    if not kp.is_file():
        return False
    data = json.loads(kp.read_text(encoding="utf-8"))
    raw_gates = data.get("REFLECT_GATES") if isinstance(data, dict) else None
    if not isinstance(raw_gates, dict):
        return False
    chk = (
        "import sys; sys.path.insert(0, str(sys.argv[1])); import knobs; "
        "probs = [str(p) for p in knobs.config_problems(sys.argv[2])]; "
        "ok = any('REFLECT_GATES' in p for p in probs); "
        "print(probs, file=sys.stderr) if not ok else None; "
        "sys.exit(0 if ok else 1)"
    )
    res = subprocess.run(
        [sys.executable, "-c", chk, str(dst / "zreflect"), str(dst)],
        cwd=dst, env=_clean_env(), capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise AssertionError(f"legacy REFLECT_GATES did not fail closed: {res.stderr or res.stdout}")
    flat = [
        {k: v for k, v in st.items() if k != "parallel"}
        for items in raw_gates.values()
        if isinstance(items, list)
        for st in items
        if isinstance(st, dict)
    ]
    data["REFLECT_GATES"] = flat
    kp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    anc_p = dst / "ANCHORS.json"
    if anc_p.is_file():
        anc = json.loads(anc_p.read_text(encoding="utf-8"))
        anc["knobs_sha256"] = _norm_sha256(kp)
        anc_p.write_text(json.dumps(anc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return True


def _assert_post_state(dst: Path, retired_map: dict[str, bytes], test_modified_retired: bool) -> None:
    _assert_no_stage_dirs(dst)
    chk = (
        "import sys; sys.path.insert(0, str(sys.argv[1])); import trust; "
        "_, d, probs = trust.load_verified_seal(sys.argv[2], sys.argv[1]); "
        "anc = trust.load_anchors(sys.argv[2]) or {}; "
        "ok = (not probs) and bool(d) and anc.get('suite_seq') == d.get('suite_seq') "
        "and anc.get('suite_tree_sha256') == d.get('tree_sha256'); "
        "print(probs or anc.get('suite_seq'), file=sys.stderr) if not ok else None; "
        "sys.exit(0 if ok else 1)"
    )
    ds = subprocess.run(
        [sys.executable, "-c", chk, str(dst / "zreflect"), str(dst)],
        cwd=dst, env=_clean_env(), capture_output=True, text=True, check=False,
    )
    if ds.returncode != 0:
        raise AssertionError(f"disk seal/anchor mismatch ({ds.returncode}): {ds.stderr or ds.stdout}")
    _flatten_legacy_gates(dst)
    _commit_repo(dst)
    vs = subprocess.run(
        [sys.executable, str(dst / "zreflect" / "trust.py"), "--verify-seal"],
        cwd=dst, env=_clean_env(), capture_output=True, text=True, check=False,
    )
    if vs.returncode != 0:
        raise AssertionError(f"verify-seal failed ({vs.returncode}): {vs.stderr or vs.stdout}")
    custom_p = dst / "reflect-local" / "custom_check.sh"
    if not custom_p.is_file() or custom_p.read_bytes() != _CUSTOM_CHECK:
        raise AssertionError("reflect-local/custom_check.sh was modified or removed")
    for rel, expected in retired_map.items():
        p = dst / rel
        if test_modified_retired and not rel.startswith("zreflect/"):
            if not p.is_file() or p.read_bytes() != expected:
                raise AssertionError(f"modified retired file not preserved: {rel}")
        elif p.exists():
            raise AssertionError(f"retired suite file not removed: {rel}")


def _run_forward_check(repo_root: Path, from_ref: str, to_dir: Path, mode: str,
                       test_modified_retired: bool) -> None:
    with tempfile.TemporaryDirectory(prefix=f"verify-up-{mode}-") as td:
        dst = Path(td)
        _extract_ref(repo_root, from_ref, dst)
        retired_map = _overlay_consumer(dst, to_dir, test_modified_retired)
        _commit_repo(dst)
        runner = to_dir if mode == "new" else dst
        res = _run_isolated_upgrade(runner, to_dir, dst)
        if res.returncode != 0:
            raise AssertionError(f"upgrade ({mode}) failed ({res.returncode}): {res.stderr or res.stdout}")
        _assert_post_state(dst, retired_map, test_modified_retired)


def _snapshot_files(paths: list[Path]) -> dict[Path, bytes | None]:
    return {p: (p.read_bytes() if p.is_file() else None) for p in paths}


def _inject_refresh_failure(dst: Path) -> Path | None:
    (dst / "FACTS.json").write_text("{corrupt-json", encoding="utf-8")
    hook_p = dst / "reflect-local" / "hook.py"
    if hook_p.is_file():
        return hook_p
    z_hook = dst / "zreflect" / "hook.py"
    return z_hook if z_hook.is_file() else None


def _run_rollback_check(repo_root: Path, from_ref: str, to_dir: Path, mode: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"verify-rb-{mode}-") as td:
        dst = Path(td)
        _extract_ref(repo_root, from_ref, dst)
        _overlay_consumer(dst, to_dir, False)
        hook_p = _inject_refresh_failure(dst)
        _commit_repo(dst)
        watched = [
            dst / "zreflect" / "SEAL.json",
            dst / "ruff.toml",
            dst / "FACTS.json",
            dst / "ANCHORS.json",
            dst / ".git" / "hooks" / "pre-commit",
        ]
        if hook_p is not None:
            watched.append(hook_p)
        before = _snapshot_files(watched)
        runner = to_dir if mode == "new" else dst
        res = _run_isolated_upgrade(runner, to_dir, dst)
        if res.returncode == 0:
            raise AssertionError(f"rollback ({mode}): expected upgrade failure, got exit 0")
        _assert_no_stage_dirs(dst)
        for p, expected in before.items():
            actual = p.read_bytes() if p.is_file() else None
            if actual != expected:
                raise AssertionError(f"rollback ({mode}) did not restore {p.relative_to(dst)}")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--from-ref", help="Historical git ref or SHA to extract as consumer")
    p.add_argument("--to-dir", default=str(Path(__file__).resolve().parent.parent))
    p.add_argument("--mode", choices=("new", "old", "both"), default="new")
    p.add_argument("--test-rollback", action="store_true")
    p.add_argument("--test-modified-retired", action="store_true")
    p.add_argument("--selftest", action="store_true")
    return p.parse_args(argv)


def _selftest() -> int:
    ns = _parse_args(["--from-ref", "HEAD", "--mode", "both", "--test-rollback"])
    if ns.from_ref != "HEAD" or ns.mode != "both" or not ns.test_rollback:
        return 1
    try:
        main([])
    except SystemExit as exc:
        if exc.code == 0:
            return 1
    with tempfile.TemporaryDirectory(prefix="verify-selftest-") as td:
        old_r, new_r = Path(td) / "old", Path(td) / "new"
        (old_r / "zreflect").mkdir(parents=True)
        (new_r / "zreflect").mkdir(parents=True)
        (old_r / "ruff.toml").write_text("line-length = 100\n", encoding="utf-8")
        (old_r / "zreflect" / "SEAL.json").write_text(json.dumps({"files": {"ruff.toml": "a"}}), encoding="utf-8")
        (new_r / "zreflect" / "SEAL.json").write_text(json.dumps({"files": {}}), encoding="utf-8")
        if _retired_files(old_r, new_r) != ["ruff.toml"]:
            return 1
    print("PASS | verify_upgrade.args_and_retired_diff")
    print("=== 1 PASS / 0 FAIL ===")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.selftest:
        return _selftest()
    if not args.from_ref:
        raise SystemExit("--from-ref is required unless --selftest is given")
    repo_root = Path(__file__).resolve().parent.parent
    to_dir = Path(args.to_dir).resolve()
    if not shutil.which("git"):
        raise SystemExit("git is required")
    modes = ("new", "old") if args.mode == "both" else (args.mode,)
    for mode in modes:
        _run_forward_check(repo_root, args.from_ref, to_dir, mode, args.test_modified_retired)
        if args.test_rollback:
            _run_rollback_check(repo_root, args.from_ref, to_dir, mode)
    print(f"verify_upgrade.ok(from={args.from_ref}, modes={','.join(modes)}, rollback={args.test_rollback})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
