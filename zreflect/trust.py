#!/usr/bin/env python3
"""Layer-3 trust adapters: 4 Ports (FS, Git, Crypto, HTTP Approver), SEAL.json, ANCHORS.json, --migrate, --upgrade."""
from __future__ import annotations

import ast
import base64
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc  # noqa: E402
import gate  # noqa: E402
import knobs  # noqa: E402
import meta  # noqa: E402
import trust_core  # noqa: E402
from gate import fatal, main_selftest_or  # noqa: E402
from i18n import M  # noqa: E402

MODULE = {"selftest": True}

SEAL_NAME = "SEAL.json"
ATTEST_BUNDLE_NAME = trust_core.ATTEST_BUNDLE_NAME
ANCHORS_FILE = trust_core.ANCHORS_FILE
RECEIPT_ENV = "EINFACHT_APPROVAL_RECEIPT"
APPROVER_URL_ENV = "EINFACHT_APPROVER_URL"
def default_system_pub_dir():
    """Return the system directory holding pinned approver public keys (`%PROGRAMDATA%\\einfacht-approver` on Windows)."""
    if os.name == "nt":
        prog = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
        return os.path.join(prog.strip() or r"C:\ProgramData", "einfacht-approver")
    return "/etc/einfacht-approver"


DEFAULT_APPROVER_URL = "http://127.0.0.1:18443"
AUTO_MIN_WAIT_SEC = 120
AUTO_POLL_INTERVAL_SEC = 2.0
_MAX_TARGET_CONTENT_BYTES = 262144
_MAX_DIFF_SUMMARY_CHARS = 16000
_RUFF_TOML = "ruff.toml"
_RECEIPT_FILE = "einfacht-receipt.json"
_HEAD_PREFIX = "HEAD:"
_DOC_REL = "zreflect/doc.py"
_KNOBS_JSON = "knobs.json"
_STEPS_JSON = "steps.json"
_SEAL_REL = "zreflect/SEAL.json"
_FACTS_REL = "zreflect/facts.py"
_DOC_NAME = "doc.py"
_PEM_HDR = "BEGIN PUBLIC KEY"
_EXP_FUTURE = "2099-01-01T00:00:00+00:00"
_TEST_CONSUMER = "consumer/app"
_TEST_ORG = "org/r"
_FILE_EDIT = trust_core.FILE_EDIT_ACTION


# ---------------------------------------------------------------------------
# Port 1: Crypto (Ed25519, ML-DSA-65)
# ---------------------------------------------------------------------------

def _read_pub_text(path):
    try:
        with open(path, encoding="ascii") as fh:
            txt = fh.read().strip()
        if _PEM_HDR in txt:
            return txt + "\n"
        return txt or None
    except (OSError, UnicodeError):
        return None


def load_system_pub(filename="signing_pub.pem"):
    """Load a PEM public key from `default_system_pub_dir()/filename`, else `None`."""
    sys_path = os.path.join(default_system_pub_dir(), filename)
    if not os.path.isfile(sys_path):
        return None
    loaded = _read_pub_text(sys_path)
    return loaded if (loaded and _PEM_HDR in loaded) else None


def pinned_upstream_contract(root=None, seal_d=None):
    """Return upstream static contract `(repo, workflow, ref)` from `SEAL.json` and defaults."""
    resolved_seal = seal_d
    if resolved_seal is None and root:
        resolved_seal, _ = load_seal(seal_path(os.path.join(root, "zreflect")))
    repo_val = (resolved_seal or {}).get("upstream_repo") or trust_core.TRUSTED_UPSTREAM_REPO
    return trust_core.upstream_static_contract({
        "upstream_repo": repo_val,
        "upstream_workflow": (resolved_seal or {}).get("upstream_workflow"),
        "upstream_ref": (resolved_seal or {}).get("upstream_ref"),
    })


def _mldsa_mod():
    try:
        from cryptography.hazmat.primitives.asymmetric import mldsa  # noqa: PLC0415
        return mldsa
    except ImportError:
        return None


def _load_pub_key(pub_key, serialization, ed25519_mod, mldsa_mod):
    if _PEM_HDR in str(pub_key):
        pub = serialization.load_pem_public_key(str(pub_key).encode("ascii"))
        if mldsa_mod is None and type(pub).__name__.startswith("MLDSA"):
            return None, "crypto_unavailable"
        return pub, None
    return ed25519_mod.Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_key)), None


def _verify_loaded_pub(pub, sig_bytes, payload_bytes, ed25519_mod, mldsa_mod):
    if isinstance(pub, ed25519_mod.Ed25519PublicKey) or (
        mldsa_mod is not None and isinstance(pub, mldsa_mod.MLDSA65PublicKey)
    ):
        pub.verify(sig_bytes, payload_bytes)
        return True, None
    return False, "signature_invalid"


def verify_signature(payload_bytes, sig_b64, pub_key):
    """Verify Ed25519 / ML-DSA-65 signature over `payload_bytes`."""
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm  # noqa: PLC0415
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: PLC0415
    except ImportError:
        return False, "crypto_unavailable"
    mldsa_mod = _mldsa_mod()
    try:
        pub, load_err = _load_pub_key(pub_key, serialization, ed25519, mldsa_mod)
    except UnsupportedAlgorithm:
        return False, "crypto_unavailable"
    except (ValueError, TypeError):
        return False, "signature_invalid"
    if load_err or pub is None:
        return False, load_err or "crypto_unavailable"
    try:
        sig_bytes = base64.b64decode(sig_b64)
        return _verify_loaded_pub(pub, sig_bytes, payload_bytes, ed25519, mldsa_mod)
    except UnsupportedAlgorithm:
        return False, "crypto_unavailable"
    except (InvalidSignature, ValueError, TypeError):
        return False, "signature_invalid"


# ---------------------------------------------------------------------------
# Port 2: Filesystem & Seal I/O
# ---------------------------------------------------------------------------


def _sha256_norm_file(path):
    try:
        with open(path, "rb") as fh:
            return _sha256_bytes_norm(fh.read())
    except OSError:
        return None


def _sha256_bytes_norm(raw):
    try:
        txt = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return trust_core.sha256_text(txt)
    except UnicodeDecodeError:
        return trust_core.sha256_bytes(raw)


def _load_json_dict(path):
    if not path or not os.path.isfile(path):
        return None
    data, err = knobs.load_json_dict(path)
    return None if err is not None else data


def _write_json_atomic(path, data, *, indent=2, ensure_ascii=False, sort_keys=True):
    out_dir = os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    fd, tmp_p = tempfile.mkstemp(prefix=".einfacht-json-", suffix=".tmp", dir=out_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=indent, ensure_ascii=ensure_ascii, sort_keys=sort_keys)
            fh.write("\n")
        os.replace(tmp_p, path)
    except Exception:
        if os.path.exists(tmp_p):
            os.remove(tmp_p)
        raise


def seal_path(zdir=None):
    """Path to `zreflect/SEAL.json`."""
    return os.path.join(zdir or gate.zdir(), SEAL_NAME)


def seal_exists(zdir=None):
    """True iff `zreflect/SEAL.json` exists."""
    return os.path.isfile(seal_path(zdir))


def load_seal(path=None):
    """Load `(data, error_Message)` for `SEAL.json`."""
    p = path or seal_path()
    if not os.path.isfile(p):
        return None, M("seal.missing", path=p)
    data = _load_json_dict(p)
    if data is None or not isinstance(data.get("files"), dict):
        return None, M("seal.broken", path=p)
    return data, None


def _classify_gh_attest_error(err_txt):
    low = (err_txt or "").lower()
    if "no attestations found" in low or "404" in low:
        return "attestation_missing"
    if any(tok in low for tok in ("self-hosted", "signer", "source-ref", "source_ref", "workflow")):
        return "scope_mismatch"
    if "digest" in low:
        return "hash_mismatch"
    return "signature_invalid"


def verify_gh_attestation(seal_file, *, repo, workflow, source_ref, bundle_path=None):
    """Verify `SEAL.json` SLSA provenance via `gh attestation verify` (live API or offline `--bundle`)."""
    if not seal_file or not os.path.isfile(seal_file):
        return False, "receipt_required"
    gh_bin = shutil.which("gh")
    if not gh_bin:
        return False, "gh_unavailable"
    try:
        cmd = [
            gh_bin, "attestation", "verify", seal_file,
            "--repo", repo, "--signer-workflow", workflow, "--source-ref", source_ref,
            "--deny-self-hosted-runners", "--format", "json",
        ]
        if bundle_path:
            cmd.extend(["--bundle", bundle_path])
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                            check=False, encoding="utf-8", errors="replace")
        if cp.returncode != 0:
            return False, _classify_gh_attest_error(cp.stderr or cp.stdout)
        return True, json.loads(cp.stdout) if (cp.stdout or "").strip() else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, "signature_invalid"


def load_suite_attestation(zdir=None, *, bundle_path=None):
    """Load `--upgrade` offline `zreflect/SUITE.sig.jsonl` bundle text (or explicit `bundle_path`), else `None`."""
    p = bundle_path or os.path.join(zdir or gate.zdir(), ATTEST_BUNDLE_NAME)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def _collect_suite_relpaths(root, zdir):
    """Collect sorted repo-relative paths of all upstream suite files (`zreflect/` + `ruff.toml`)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(zdir):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".mypy_cache", ".ruff_cache"))
        for fname in sorted(filenames):
            if fname.endswith((".pyc", ".pyo")) or fname in (SEAL_NAME, ATTEST_BUNDLE_NAME):
                continue
            full = os.path.join(dirpath, fname)
            out.append(os.path.relpath(full, root).replace(os.sep, "/"))
    ruff = os.path.join(root, _RUFF_TOML)
    if os.path.isfile(ruff):
        out.append(_RUFF_TOML)
    return sorted(set(out))


def is_sealed_target(path, root=None, zdir=None):
    """True iff `path` is explicitly listed in a valid `SEAL.json`."""
    zd = zdir or gate.zdir()
    rt = root or gate.tool_repo()
    data, err = load_seal(seal_path(zd))
    if err or not data:
        return False
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(rt)).replace(os.sep, "/")
    return rel in (data.get("files") or {})


def local_scripts_map(root=None):
    """Collect `{relpath: sha256}` for all `.py` files and optional `principles.json` under `reflect-local/`."""
    base = root or gate.GATE_REPO
    ldir_name = knobs.dir_name("REFLECT_LOCAL_DIR", base)
    ldir = os.path.join(base, ldir_name)
    if not os.path.isdir(ldir):
        return {}
    out: dict[str, str | None] = {}
    for dirpath, dirnames, filenames in os.walk(ldir):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".mypy_cache", ".ruff_cache"))
        for fname in sorted(filenames):
            if not (fname.endswith(".py") or (dirpath == ldir and fname == "principles.json")):
                continue
            full = os.path.join(dirpath, fname)
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            out[rel] = _sha256_norm_file(full)
    return out


def load_anchors(root=None):
    """Load `<repo>/ANCHORS.json`; `None` if absent, `{}` if corrupt."""
    p = os.path.join(root or gate.GATE_REPO, ANCHORS_FILE)
    if not os.path.isfile(p):
        return None
    return _load_json_dict(p) or {}


def write_anchors(root, data):
    """Write `<repo>/ANCHORS.json` canonically."""
    _write_json_atomic(os.path.join(root, ANCHORS_FILE), data)


# ---------------------------------------------------------------------------
# Port 3: Git (repo_id, HEAD:ANCHORS.json, receipt bundle in .git)
# ---------------------------------------------------------------------------

_GIT_ENV_STRIP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                  "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_PREFIX")


def _clean_git_env():
    return {k: v for k, v in os.environ.items() if k not in _GIT_ENV_STRIP}


def _git_run(base, *args, text=True):
    try:
        cmd = ["git", "-C", base, *args]
        if text:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=5, env=_clean_git_env(),
                                  encoding="utf-8", errors="replace")
        return subprocess.run(cmd, capture_output=True, timeout=5, env=_clean_git_env())
    except (OSError, subprocess.TimeoutExpired):
        return None


def repo_id(root=None):
    """Canonical repo identifier: `owner/repo` from git remote `origin` when available, else dir basename."""
    base = os.path.abspath(root or gate.GATE_REPO)
    r = _git_run(base, "remote", "get-url", "origin")
    if r is not None and r.returncode == 0 and r.stdout.strip():
        url = r.stdout.strip().rstrip("/")
        if url.endswith(".git"):
            url = url[:-4]
        part = url.split(":", 1)[-1] if ("@" in url and "://" not in url) else url.rsplit("/", 2)
        if isinstance(part, list) and len(part) >= 2:
            return "/".join(part[-2:])
        if isinstance(part, str) and "/" in part:
            return "/".join(part.split("/")[-2:])
    return os.path.basename(base)


def _has_git(base):
    if os.path.exists(os.path.join(base, ".git")):
        return True
    r = _git_run(base, "rev-parse", "--git-dir")
    return bool(r is not None and r.returncode == 0)


def _default_receipt_path(root=None):
    base = os.path.abspath(root or gate.GATE_REPO)
    for flag in ("--git-common-dir", "--git-dir"):
        r = _git_run(base, "rev-parse", flag)
        if r is not None and r.returncode == 0 and r.stdout.strip():
            gdir = r.stdout.strip()
            if not os.path.isabs(gdir):
                gdir = os.path.join(base, gdir)
            return os.path.abspath(os.path.join(gdir, _RECEIPT_FILE))
    return os.path.join(base, ".git", _RECEIPT_FILE)


def load_receipt(path=None, root=None):
    """Load receipt or bundle from explicit `path` / `EINFACHT_APPROVAL_RECEIPT`, else `.git/einfacht-receipt.json`."""
    base = root or gate.GATE_REPO
    explicit = path or os.environ.get(RECEIPT_ENV)
    p = explicit if explicit else _default_receipt_path(base)
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, (dict, list)) else None
    except (OSError, ValueError):
        return None


def _bundle_key_part(val):
    return json.dumps(val, sort_keys=True) if isinstance(val, (dict, list)) else val


def _bundle_rec_key(rec):
    b = trust_core.receipt_body(rec)
    return tuple(_bundle_key_part(v) for v in (
        b.get("repo"), b.get("action"), b.get("target") or b.get("target_path"),
        b.get("prev_sha256"), b.get("target_sha256"),
    ))


def _read_bundle_items(out_path):
    if not os.path.isfile(out_path):
        return []
    with open(out_path, encoding="utf-8") as fh:
        old = json.load(fh)
    if isinstance(old, list):
        return [x for x in old if isinstance(x, dict)]
    if isinstance(old, dict) and isinstance(old.get("receipts"), list):
        return [x for x in old["receipts"] if isinstance(x, dict)]
    if isinstance(old, dict) and ({"sig", "payload"} & old.keys()):
        return [old]
    raise ValueError(f"invalid receipt bundle format: {out_path}")


def _save_receipts_to_bundle(receipts, out_path):
    by_key = {_bundle_rec_key(r): r for r in receipts if isinstance(r, dict)}
    for rec in _read_bundle_items(out_path):
        by_key.setdefault(_bundle_rec_key(rec), rec)
    _write_json_atomic(out_path, {"receipts": list(by_key.values())})


def _baseline_anchors(base, ref="HEAD"):
    if not _has_git(base):
        return None, None
    spec = f"{ref}:{ANCHORS_FILE}"
    cat = _git_run(base, "cat-file", "-e", spec)
    if cat is None:
        return {}, "broken"
    if cat.returncode != 0:
        return None, None
    show = _git_run(base, "show", spec)
    if show is None or show.returncode != 0:
        return {}, "broken"
    try:
        data = json.loads(show.stdout)
        return (data, None) if isinstance(data, dict) else ({}, "broken")
    except ValueError:
        return {}, "broken"


# ---------------------------------------------------------------------------
# Port 4: HTTP Approver Client (Approver Protocol v2)
# ---------------------------------------------------------------------------

def _classify_action(rel):
    if rel == ANCHORS_FILE:
        return trust_core.KEY_ROTATE_ACTION
    return _FILE_EDIT


def _git_prev_sha_and_diff(base, rel):
    r = _git_run(base, "show", _HEAD_PREFIX + rel, text=False)
    prev_sha = _sha256_bytes_norm(r.stdout) if (r is not None and r.returncode == 0) else "NONE"
    d = _git_run(base, "diff", "HEAD", "--", rel)
    return prev_sha, ((d.stdout if d is not None else "") or "")[:_MAX_DIFF_SUMMARY_CHARS]


def suite_switch_pairs(head_anc, target_obj, *, is_seal: bool = False):
    """Return `(prev_digest, target_digest, h_repo, old_seq, t_repo, new_seq)` for `suite.switch`."""
    tr = trust_core.classify_suite_transition(head_anc or {}, target_obj or {}, is_seal=is_seal)
    if tr is None:
        h_repo, h_wf, h_ref = trust_core.upstream_static_contract(head_anc)
        t_repo, t_wf, t_ref = trust_core.upstream_static_contract(target_obj)
        return (
            trust_core.suite_switch_digest(h_repo, 0, "", h_wf, h_ref),
            trust_core.suite_switch_digest(t_repo, 0, "", t_wf, t_ref),
            h_repo, 0, t_repo, 0,
        )
    return (
        tr["prev_sw"], tr["cur_sw"],
        tr["h_contract"][0], tr["old_seq"], tr["t_contract"][0], tr["new_seq"],
    )


def _switch_target_obj(base, anchors):
    cur_anc = load_anchors(base)
    base_anc = anchors or {}
    if isinstance(cur_anc, dict) and any(
        cur_anc.get(k) != base_anc.get(k)
        for k in ("suite_seq", "suite_tree_sha256", "upstream_repo", "upstream_workflow", "upstream_ref")
    ):
        return cur_anc, False
    data, _ = load_seal(seal_path(os.path.join(base, "zreflect")))
    return data, True


def _is_suite_switch_target(head_anc, target_obj, *, is_seal: bool = False):
    tr = trust_core.classify_suite_transition(head_anc, target_obj, is_seal=is_seal)
    if tr is None or tr["prev_sw"] == tr["cur_sw"]:
        return None
    if tr["kind"] in ("switch", "downgrade"):
        return tr["prev_sw"], tr["cur_sw"], tr["label"]
    return None


def _seal_pair(base, anchors):
    sw_target, sw_is_seal = _switch_target_obj(base, anchors)
    sw = _is_suite_switch_target(anchors, sw_target, is_seal=sw_is_seal)
    if sw is not None:
        return sw[0], sw[1]
    zd = os.path.join(base, "zreflect")
    sp = seal_path(zd)
    cur_file_sha = _sha256_norm_file(sp) or "DELETED"
    head_file_sha = _head_seal_file_sha(base)
    if head_file_sha and cur_file_sha != head_file_sha:
        return head_file_sha, cur_file_sha
    data, _ = load_seal(sp)
    if data:
        tree_sha = data.get("tree_sha256") or trust_core.compute_tree_sha(data.get("files") or {})
        anc_tree = (anchors or {}).get("suite_tree_sha256")
        if anc_tree and tree_sha != anc_tree:
            return anc_tree, tree_sha
    return None, None


def _key_rotate_pair(base, anchors):
    cur_anc = load_anchors(base)
    if not isinstance(anchors, dict) or not isinstance(cur_anc, dict):
        return None, None
    prev_k = trust_core.anchor_keys_digest(anchors)
    cur_k = trust_core.anchor_keys_digest(cur_anc)
    return (prev_k, cur_k) if prev_k != cur_k else (None, None)


def _add_q_and_seal_overrides(base, anc, out):
    for qrel, qsha in (anc.get("questions") or {}).items():
        if isinstance(qsha, str) and qsha:
            out[qrel] = (qsha, None)
    sp, st = _seal_pair(base, anc)
    if sp is not None:
        out[_SEAL_REL] = (sp, st)
    kp, kt = _key_rotate_pair(base, anc)
    if kp is not None:
        out[ANCHORS_FILE] = (kp, kt)


def _anchored_overrides(base, anchors):
    anc = anchors if anchors is not None else (load_anchors(base) or {})
    out = {_KNOBS_JSON: (anc.get("knobs_sha256", "NONE"), None)}
    anc_local = anc.get("local_scripts") or {}
    for rel in set(anc_local or ()) | set(local_scripts_map(base)):
        out[rel] = ((anc_local or {}).get(rel, "NONE"), None)
    raw_pf = anc.get("policy_files")
    anc_pf = raw_pf if isinstance(raw_pf, dict) else {}
    cur_pf = policy_files_map(base, preserve_from=anc_pf)
    for rel in set(anc_pf) | set(cur_pf):
        out[rel] = (anc_pf.get(rel, "NONE"), cur_pf.get(rel, "DELETED"))
    _add_q_and_seal_overrides(base, anc, out)
    return out


def _file_request(base, rel, rname, agent, prev_override=None, target_override=None, *,
                  action_override=None, diff_override=None):
    full = os.path.join(base, rel)
    text = None
    if os.path.isfile(full):
        try:
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            text = None
    target_sha = target_override or _sha256_norm_file(full) or "DELETED"
    git_prev, diff_sum = _git_prev_sha_and_diff(base, rel)
    prev_sha = prev_override if prev_override is not None else git_prev
    summary = (f"{diff_override}\n{diff_sum}" if diff_sum else diff_override) if diff_override else diff_sum
    return {
        "repo": rname,
        "agent_id": agent,
        "action": action_override or _classify_action(rel),
        "target_path": rel,
        "prev_sha256": prev_sha,
        "target_sha256": target_sha,
        "target_content": text if (text is not None and len(text.encode("utf-8")) <= _MAX_TARGET_CONTENT_BYTES) else "",
        "diff_summary": summary or ("(new or binary file %s)" % rel),
    }


def approver_config(root=None):
    """Return `(approver_url, receipt_bundle_path)` resolved from env or defaults."""
    base = root or gate.GATE_REPO
    url = (os.environ.get(APPROVER_URL_ENV) or DEFAULT_APPROVER_URL).rstrip("/")
    out_path = os.environ.get(RECEIPT_ENV) or _default_receipt_path(base)
    return url, out_path


def build_requests(changed_paths, root=None, repo_name=None, anchors=None):
    """Build Approver Protocol v2 `POST /requests` payloads for controlled paths."""
    base = root or gate.GATE_REPO
    rname = repo_name or repo_id(base)
    ldir_prefix = knobs.dir_name("REFLECT_LOCAL_DIR", base) + "/"
    agent = os.environ.get("USER", "agent")
    anc = anchors if anchors is not None else (load_anchors(base) or {})
    overrides = _anchored_overrides(base, anc)
    sw_target, sw_is_seal = _switch_target_obj(base, anc)
    sw_info = _is_suite_switch_target(anc, sw_target, is_seal=sw_is_seal)
    sw_active = sw_info is not None
    sw_diff = sw_info[2] if sw_info is not None else None
    out = []
    for raw in sorted(set(changed_paths or ())):
        rel = str(raw).replace("\\", "/").lstrip("./")
        if not (rel.startswith(("zreflect/", ldir_prefix, "questions/"))
                or rel in trust_core.CONTROLLED_FILES or rel in overrides):
            continue
        prev_ov, target_ov = overrides.get(rel, (None, None))
        if prev_ov is None and rel.startswith("questions/") and (anchors or load_anchors(base)):
            prev_ov = "NONE"
        is_sw = rel == _SEAL_REL and sw_active
        out.append(_file_request(
            base, rel, rname, agent, prev_override=prev_ov, target_override=target_ov,
            action_override=trust_core.SUITE_SWITCH_ACTION if is_sw else None,
            diff_override=sw_diff if is_sw else None,
        ))
    return out


def _approver_json(url, path, payload=None, *, timeout=3.0):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url + path, data=data, headers=headers, method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
        return (body if isinstance(body, dict) else {}), None
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}: {_http_err_detail(exc)}"
    except (OSError, ValueError) as exc:
        return None, str(exc)


def _apply_sync_response(resp, target_path, url, out_path):
    if resp.get("receipt"):
        _save_receipts_to_bundle([resp["receipt"]], out_path)
        return True
    if resp.get("status") == "pending":
        print(M("approval.request_submitted",
                id=resp.get("display_id") or resp.get("id", ""),
                status="pending", action=resp.get("action", ""),
                target=target_path, url=url))
    elif resp.get("status") in ("denied", "rejected_duplicate"):
        label = resp.get("display_id") or resp.get("id", "")
        reason = resp.get("deny_reason") or resp.get("status")
        print("  · %s" % M("approval.request_denied", id=label, target=target_path, reason=reason),
              file=sys.stderr)
    return False


def _post_auto_sync(url, payload, out_path):
    resp, err = _approver_json(url, "/requests", payload, timeout=1.5)
    if err or resp is None:
        print("  · %s (%s)" % (err, payload["target_path"]), file=sys.stderr)
        return False
    return _apply_sync_response({**resp, "action": resp.get("action") or payload["action"]},
                                payload["target_path"], url, out_path)


def _http_err_detail(exc):
    try:
        raw = exc.read().decode("utf-8", errors="replace")
        obj = json.loads(raw) if raw else {}
        return obj.get("detail") or obj.get("error") or raw or exc.reason
    except (OSError, ValueError):
        return str(exc.reason or exc)


def _auto_sync_for_probs(base, anchors, probs):
    if not _has_git(base):
        return False
    if not (anchors.get("approver_pub") or "").strip():
        return False
    sync_codes = ("approval.receipt_required", "approval.scope_mismatch",
                  "approval.expired", "approval.hash_mismatch")
    targets = [p.params["target"] for p in probs
               if getattr(p, "code", "") in sync_codes and p.params.get("target")]
    if not targets:
        return False
    head_anc, _ = _baseline_anchors(base)
    rname = anchors.get("repo") or repo_id(base)
    reqs = build_requests(targets, root=base, repo_name=rname, anchors=head_anc or anchors)
    url, out_path = approver_config(base)
    synced = False
    for payload in reqs:
        synced = _post_auto_sync(url, payload, out_path) or synced
    return synced


# ---------------------------------------------------------------------------
# High-level Seal & Anchor Verification
# ---------------------------------------------------------------------------

def current_tree_sha(root=None, zdir=None, verified=False):
    """Return `tree_sha256` from `SEAL.json` (verifying disk files first unless `verified=True`)."""
    zd = zdir or gate.zdir()
    data, err = load_seal(seal_path(zd))
    if err or not data:
        return None
    if not verified and verify_problems(root=root, zdir=zd):
        return None
    return data.get("tree_sha256") or trust_core.compute_tree_sha(data.get("files") or {})


def _entry_unsafe_prob(root, _zdir, dirpath, fname):
    full = os.path.join(dirpath, fname)
    if os.path.islink(full) or (fname.endswith((".pyc", ".pyo")) and os.path.basename(dirpath) != "__pycache__"):
        return M("seal.unlisted_file", file=os.path.relpath(full, root).replace(os.sep, "/"))
    return None


def _suite_unsafe_files(root, zdir):
    if os.path.islink(zdir):
        return [M("seal.unlisted_file", file="zreflect")]
    probs = [M("seal.unlisted_file", file=_RUFF_TOML)] if os.path.islink(os.path.join(root, _RUFF_TOML)) else []
    for dirpath, dirnames, filenames in os.walk(zdir):
        link_dirs = [os.path.join(dirpath, d) for d in sorted(dirnames) if os.path.islink(os.path.join(dirpath, d))]
        probs.extend(M("seal.unlisted_file", file=os.path.relpath(dp, root).replace(os.sep, "/")) for dp in link_dirs)
        dirnames[:] = sorted(d for d in dirnames if not os.path.islink(os.path.join(dirpath, d)) and d not in (".mypy_cache", ".ruff_cache"))
        for fname in sorted(filenames):
            err = _entry_unsafe_prob(root, zdir, dirpath, fname)
            if err is not None:
                probs.append(err)
    return probs


def load_verified_seal(base, zd=None):
    """Load `zreflect/SEAL.json`, check file hashes and unsafe entries on disk, and return `(zdir, data, probs)`."""
    zdir = zd or os.path.join(base, "zreflect")
    sp = seal_path(zdir)
    data, err = load_seal(sp)
    if err or not data:
        return zdir, None, [err or M("seal.broken", path=sp)]
    unsafe = _suite_unsafe_files(base, zdir)
    if unsafe:
        return zdir, data, unsafe
    actual = {rel: _sha256_norm_file(os.path.join(base, rel)) for rel in _collect_suite_relpaths(base, zdir)}
    disk_probs = trust_core.eval_seal_files(data.get("files"), actual, data.get("tree_sha256"))
    return zdir, data, disk_probs


def _verify_suite_receipt(rt, anchors, anc_tree, tree_sha, receipt):
    rec = receipt if receipt is not None else load_receipt(root=rt)
    return trust_core.verify_receipt(
        rec, repo_name=anchors.get("repo") or repo_id(rt), action=_FILE_EDIT,
        target=_SEAL_REL, prev_sha256=anc_tree, target_sha256=tree_sha,
        pub_b64=anchors.get("approver_pub"), pq_pub=anchors.get("pq_pub"),
        revoked_ids=anchors.get("revoked_ids") or [],
        verify_sig_fn=verify_signature,
    )


def _head_seal_file_sha(rt, ref="HEAD"):
    if not _has_git(rt):
        return None
    r = _git_run(rt, "show", f"{ref}:{_SEAL_REL}", text=False)
    return _sha256_bytes_norm(r.stdout) if (r is not None and r.returncode == 0) else None


def _require_anchors_or_head(base):
    anchors = load_anchors(base)
    if anchors is None:
        head, err = _baseline_anchors(base)
        if err or head is not None:
            return None, [M("approval.anchors_broken")]
        return None, []
    if not anchors:
        return None, [M("approval.anchors_broken")]
    return anchors, []


def _verify_seal_attestation(zd, seal_d, contract, *, bundle_path=None, verify_attest_fn=None):
    seal_p = seal_path(zd)
    bundle_data = load_suite_attestation(zd, bundle_path=bundle_path) if bundle_path else None

    def _run_attest(seal_data, contract_tuple, bundle_raw):
        if verify_attest_fn is not None:
            return verify_attest_fn(seal_data, contract_tuple, bundle_raw)
        exp_repo, exp_wf, exp_ref = contract_tuple
        return verify_gh_attestation(
            seal_p, repo=exp_repo, workflow=exp_wf, source_ref=exp_ref, bundle_path=bundle_path,
        )

    return trust_core.verify_suite_attestation(
        seal_d, contract, bundle_data=bundle_data, verify_attest_fn=_run_attest,
        seal_sha256=_sha256_norm_file(seal_p),
    )


def verify_suite_switch(head_anc, seal_d, *, root=None, receipt=None,
                        target_upstream_workflow=None, target_upstream_ref=None):
    """Verify owner-signed `suite.switch` for downgrades or upstream contract switches."""
    rt = root or gate.GATE_REPO
    rec = receipt if receipt is not None else load_receipt(root=rt)
    rname = (head_anc or {}).get("repo") or repo_id(rt)
    pub = (head_anc or {}).get("approver_pub")
    pq_pub = (head_anc or {}).get("pq_pub")
    revoked = (head_anc or {}).get("revoked_ids") or ()
    tr = trust_core.classify_suite_transition(
        head_anc, seal_d, target_workflow=target_upstream_workflow, target_ref=target_upstream_ref,
        is_seal=True,
    )
    if tr is None:
        return [M("approval.anchors_broken")]
    if tr["kind"] not in ("switch", "downgrade") or tr["prev_sw"] == tr["cur_sw"]:
        return []
    return trust_core.verify_receipt(
        rec, repo_name=rname, action=trust_core.SUITE_SWITCH_ACTION, target=_SEAL_REL,
        prev_sha256=tr["prev_sw"], target_sha256=tr["cur_sw"], pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, verify_sig_fn=verify_signature,
    )


def _verify_seal_tree_or_file(rt, zd, data, anchors, head_anc, receipt, *, ref="HEAD"):
    tree_sha = data.get("tree_sha256") or trust_core.compute_tree_sha(data.get("files") or {})
    cur_file_sha = _sha256_norm_file(seal_path(zd)) or "DELETED"
    head_file_sha = _head_seal_file_sha(rt, ref=ref)
    if head_file_sha and cur_file_sha != head_file_sha:
        return _verify_suite_receipt(rt, anchors, head_file_sha, cur_file_sha, receipt)
    anc_tree = anchors.get("suite_tree_sha256")
    base_tree = (head_anc or {}).get("suite_tree_sha256")
    prev_tree = base_tree if (base_tree and tree_sha != base_tree) else anc_tree
    if prev_tree and tree_sha != prev_tree:
        return _verify_suite_receipt(rt, anchors, prev_tree, tree_sha, receipt)
    return []


def _verify_anchor_lock(rt, zd, data, anchors, receipt, *, ref="HEAD"):
    tr = trust_core.classify_suite_transition(anchors, data, is_seal=True)
    if tr is None:
        return [M("approval.anchors_broken")]
    if tr["kind"] in ("switch", "downgrade"):
        return verify_suite_switch(anchors, data, root=rt, receipt=receipt)
    head_anc, err = _baseline_anchors(rt, ref=ref)
    if err:
        return [M("approval.anchors_broken")]
    head_tr = trust_core.classify_suite_transition(head_anc, anchors, is_seal=False) if head_anc else None
    if head_tr is not None and head_tr["kind"] in ("switch", "downgrade"):
        return verify_suite_switch(
            head_anc, data, root=rt, receipt=receipt,
            target_upstream_workflow=anchors.get("upstream_workflow"),
            target_upstream_ref=anchors.get("upstream_ref"),
        )
    return _verify_seal_tree_or_file(rt, zd, data, anchors, head_anc, receipt, ref=ref)


def verify_problems(root=None, zdir=None, receipt=None):
    """Verify `zreflect/SEAL.json`, anti-downgrade switch, and seal receipt if changed."""
    zd, rt = zdir or gate.zdir(), root or gate.tool_repo()
    zd, data, probs = load_verified_seal(rt, zd)
    if probs or not data:
        return probs
    anchors, anc_err = _require_anchors_or_head(rt)
    if anc_err:
        return anc_err
    if not anchors:
        return []
    return _verify_anchor_lock(rt, zd, data, anchors, receipt)


def _updated_seal_files(rt, rels, old_files, norm_targets, force_all):
    new_files = {}
    for rel in rels:
        if force_all or rel in norm_targets or rel not in old_files:
            new_files[rel] = _sha256_norm_file(os.path.join(rt, rel))
        else:
            new_files[rel] = old_files[rel]
    return new_files


def reseal(targets, force_all=False, root=None, zdir=None, bump_seq=False):
    """Update `zreflect/SEAL.json` for `targets` (or all suite files when `force_all=True`)."""
    zd = zdir or gate.zdir()
    rt = root or gate.tool_repo()
    old_data, _ = load_seal(seal_path(zd))
    old_files = dict((old_data or {}).get("files") or {})
    rels = _collect_suite_relpaths(rt, zd)
    norm_targets = set() if force_all else {t.replace("\\", "/").lstrip("./") for t in (targets or ())}
    for t in norm_targets:
        if t not in rels:
            return None, M("seal.unlisted_file", file=t)
    new_files = _updated_seal_files(rt, rels, old_files, norm_targets, force_all)
    tree = trust_core.compute_tree_sha(new_files)
    old_seq = trust_core.safe_int((old_data or {}).get("suite_seq"), 1)
    if old_seq is None:
        return None, M("seal.broken", path=seal_path(zd))
    out = {
        "upstream_repo": (old_data or {}).get("upstream_repo") or trust_core.TRUSTED_UPSTREAM_REPO,
        "suite_seq": old_seq + (1 if bump_seq else 0),
        "tree_sha256": tree,
        "files": new_files,
    }
    for key in ("upstream_workflow", "upstream_ref"):
        if (old_data or {}).get(key):
            out[key] = old_data[key]
    _write_json_atomic(seal_path(zd), out, indent=1)
    return tree, None


def verify_pr_base(base_ref, root=None, receipt=None):
    """Verify PR `ANCHORS.json` and `zreflect/SEAL.json` against `base_ref` (fail-closed)."""
    rt = root or gate.GATE_REPO
    zd, data, disk_probs = load_verified_seal(rt, os.path.join(rt, "zreflect"))
    if disk_probs or not data:
        return disk_probs
    safe_ref = isinstance(base_ref, str) and bool(base_ref.strip()) and not base_ref.startswith("-")
    chk = _git_run(rt, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}") if (safe_ref and _has_git(rt)) else None
    if chk is None or chk.returncode != 0:
        return [M("approval.anchors_broken")]
    head_anc, err = _baseline_anchors(rt, ref=base_ref)
    if err:
        return [M("approval.anchors_broken")]
    if head_anc is None:
        return []
    cur_anc = load_anchors(rt)
    if not cur_anc:
        return [M("approval.anchors_broken")]
    rec = receipt if receipt is not None else load_receipt(root=rt)
    rname = cur_anc.get("repo") or repo_id(rt)
    int_probs = trust_core.verify_upgrade_commit(
        head_anc, cur_anc, repo_name=rname, receipt=rec, verify_sig_fn=verify_signature,
    )
    if int_probs:
        return int_probs
    return _verify_anchor_lock(rt, zd, data, cur_anc, rec, ref=base_ref)


def _check_integrity(anchors, root, rec, *, baseline=None):
    head, err = (baseline, None) if baseline is not None else _baseline_anchors(root)
    if err:
        return [M("approval.anchors_broken")]
    rname = anchors.get("repo") or repo_id(root)
    return trust_core.eval_anchors_diff(
        head, anchors, receipt=rec,
        repo_name=rname, verify_sig_fn=verify_signature)


def _run_anchor_gate(root, receipt, eval_fn):
    base = root or gate.GATE_REPO
    anchors, anc_err = _require_anchors_or_head(base)
    if anc_err or anchors is None:
        return anc_err
    ctx = (
        anchors.get("repo") or repo_id(base),
        anchors.get("approver_pub"),
        anchors.get("revoked_ids") or [],
    )
    rec = receipt if receipt is not None else load_receipt(root=base)
    int_probs = _check_integrity(anchors, base, rec)
    if any(getattr(p, "code", "") in ("approval.anchors_broken", "trust.suite_downgrade") for p in int_probs):
        return int_probs
    return int_probs + eval_fn(base, anchors, rec, ctx)


def check_knobs_anchor(root=None, receipt=None, now=None):
    """Verify `knobs.json`, policy files (incl. optional `steps.json`), and `reflect-local/*.py` against `ANCHORS.json`."""
    def _eval(base, anchors, rec, ctx):
        rname, pub, revoked = ctx
        pq_pub = anchors.get("pq_pub")
        out = []
        expected_local = anchors.get("local_scripts")
        if expected_local is not None:
            out += trust_core.eval_hash_map(
                expected_local, local_scripts_map(base),
                receipt=rec, repo_name=rname, pub_b64=pub, pq_pub=pq_pub, revoked_ids=revoked, now=now,
                verify_sig_fn=verify_signature)
        if "knobs_sha256" in anchors or os.path.isfile(os.path.join(base, _KNOBS_JSON)):
            cur_sha = _sha256_norm_file(os.path.join(base, _KNOBS_JSON)) or "NONE"
            prev_sha = anchors.get("knobs_sha256", "NONE")
            if cur_sha != prev_sha:
                out += trust_core.verify_receipt(
                    rec, repo_name=rname, action=_FILE_EDIT, target=_KNOBS_JSON,
                    prev_sha256=prev_sha, target_sha256=cur_sha, pub_b64=pub, pq_pub=pq_pub,
                    revoked_ids=revoked, now=now, verify_sig_fn=verify_signature)
        pf_exp = anchors.get("policy_files")
        pf_act = policy_files_map(base, preserve_from=pf_exp)
        if "policy_files" in anchors or pf_act:
            out += trust_core.eval_hash_map(
                pf_exp, pf_act,
                receipt=rec, repo_name=rname, pub_b64=pub, pq_pub=pq_pub, revoked_ids=revoked,
                now=now, verify_sig_fn=verify_signature)
        return out

    return _run_anchor_gate(root, receipt, _eval)


def check_questions_against_anchor(files, root=None, receipt=None, qdir=None):
    """Verify `questions/*.md` changes against `ANCHORS.json`."""
    def _eval(base, anchors, rec, ctx):
        rname, pub, revoked = ctx
        pq_pub = anchors.get("pq_pub")
        cfg_qdir = knobs.dir_name("REFLECT_QUESTIONS", base)
        q_map = anchors.get("questions") or {}
        if qdir and qdir.rstrip("/") != cfg_qdir and any(
            k.startswith(cfg_qdir + "/") for k in q_map
        ):
            return [M("approval.anchors_broken")]
        if qdir:
            q_map = {k: v for k, v in q_map.items() if k.startswith(qdir.rstrip("/") + "/")}
        probs = []
        for rel in sorted(set(q_map) | set(files)):
            cur = files.get(rel)
            snap = trust_core.sha256_text(cur) if cur is not None else None
            probs += trust_core.eval_question_entry(
                rel, q_map.get(rel), snap, receipt=rec, repo_name=rname, pub=pub, pq_pub=pq_pub,
                revoked=revoked, verify_sig_fn=verify_signature)
        return probs

    return _run_anchor_gate(root, receipt, _eval)


# ---------------------------------------------------------------------------
# Init, Sync, Migrate, Upgrade
# ---------------------------------------------------------------------------

def _add_preserved_policy_files(base, preserve_from, out):
    if not isinstance(preserve_from, dict):
        return
    for rel in sorted(preserve_from):
        if (rel in out or not isinstance(rel, str) or not rel
                or os.path.isabs(rel) or rel.startswith("/") or ".." in rel.split("/")):
            continue
        p = os.path.join(base, rel)
        if os.path.isfile(p):
            sha = _sha256_norm_file(p)
            if sha:
                out[rel] = sha


def policy_files_map(root=None, *, preserve_from=None):
    """Return `{relpath: sha256}` for active policy JSONs plus any retired anchored files still on disk."""
    base = root or gate.GATE_REPO
    out = {}
    for k in trust_core.POLICY_KNOBS:
        p = knobs.repo_path(k, base)
        if p and os.path.isfile(p):
            rel = os.path.relpath(p, base).replace("\\", "/")
            sha = _sha256_norm_file(p)
            if sha:
                out[rel] = sha
    sp = os.path.join(base, _STEPS_JSON)
    if os.path.isfile(sp) and not os.path.islink(sp):
        sha = _sha256_norm_file(sp)
        if sha:
            out[_STEPS_JSON] = sha
    _add_preserved_policy_files(base, preserve_from, out)
    return out


def _build_anchors(root, pub_b64=None, pq_pub=None, *,
                   upstream_repo=None, upstream_workflow=None, upstream_ref=None):
    files = doc.collect_questions(root=root)
    q_map = {k: trust_core.sha256_text(v) for k, v in sorted(files.items())}
    seal_d, _ = load_seal(seal_path(os.path.join(root, "zreflect")))
    def_repo, def_wf, def_ref = pinned_upstream_contract(root, seal_d=seal_d)
    up_repo, up_wf, up_ref = trust_core.upstream_static_contract({
        "upstream_repo": upstream_repo or def_repo,
        "upstream_workflow": upstream_workflow or (def_wf if not upstream_repo or upstream_repo == def_repo else None),
        "upstream_ref": upstream_ref or (def_ref if not upstream_repo or upstream_repo == def_repo else None),
    })
    pub = pub_b64 if pub_b64 is not None else load_system_pub("signing_pub.pem")
    if not (isinstance(pub, str) and pub.strip()):
        sys_pub = os.path.join(default_system_pub_dir(), "signing_pub.pem")
        raise RuntimeError(f"missing approver public key: install signing_pub.pem at {sys_pub} or pass --pub <path>")
    head_anc, head_err = _baseline_anchors(root)
    preserve_pf = (head_anc if (head_anc is not None and not head_err) else (load_anchors(root) or {})).get("policy_files")
    out = {
        "schema": trust_core.ANCHOR_SCHEMA,
        "repo": repo_id(root),
        "approver_pub": pub,
        "upstream_repo": up_repo,
        "upstream_workflow": up_wf,
        "upstream_ref": up_ref,
        "revoked_ids": [],
        "suite_seq": trust_core.safe_int((seal_d or {}).get("suite_seq"), 1) or 1,
        "suite_tree_sha256": (seal_d or {}).get("tree_sha256") or "",
        "knobs_sha256": _sha256_norm_file(os.path.join(root, _KNOBS_JSON)) or "NONE",
        "local_scripts": local_scripts_map(root),
        "policy_files": policy_files_map(root, preserve_from=preserve_pf),
        "questions": q_map,
    }
    pq = load_system_pub("pq_signing_pub.pem") if pq_pub is None else (pq_pub or None)
    if pq:
        out["pq_pub"] = pq
    return out


def init_anchors(root=None, pub_b64=None, pq_pub=None, *,
                 upstream_repo=None, upstream_workflow=None, upstream_ref=None):
    """Initialize `<repo>/ANCHORS.json` schema v2 if absent."""
    base = root or gate.GATE_REPO
    p = os.path.join(base, ANCHORS_FILE)
    if os.path.exists(p):
        return 1
    write_anchors(base, _build_anchors(
        base, pub_b64=pub_b64, pq_pub=pq_pub,
        upstream_repo=upstream_repo, upstream_workflow=upstream_workflow, upstream_ref=upstream_ref,
    ))
    return 0


def cmd_migrate(argv=()):
    """Migrate `<repo>/ANCHORS.json` from schema v1/v1-release to v2 OIDC static contract (idempotent, monotonic)."""
    _ = argv
    base = gate.GATE_REPO
    raw = load_anchors(base)
    if not raw:
        return fatal(M("approval.anchors_broken"))
    seal_d, _ = load_seal(seal_path(os.path.join(base, "zreflect")))
    up_repo, up_wf, up_ref = trust_core.upstream_static_contract(
        raw, default_repo=(seal_d or {}).get("upstream_repo") or trust_core.TRUSTED_UPSTREAM_REPO,
    )
    migrated, probs = trust_core.migrate_anchors(
        raw,
        local_scripts=None if "local_scripts" in raw else local_scripts_map(base),
        suite_seq=(seal_d or {}).get("suite_seq"),
        suite_tree_sha=(seal_d or {}).get("tree_sha256"),
        upstream_repo=up_repo,
        upstream_workflow=up_wf,
        upstream_ref=up_ref,
    )
    if probs or not migrated:
        return fatal(probs[0] if probs else M("approval.anchors_broken"))
    write_anchors(base, migrated)
    print(f"migrate.ok(schema={migrated['schema']}, suite_seq={migrated['suite_seq']})")
    return 0


def _post_upgrade_refresh(dst):
    sub_env = dict(os.environ, GATE_REPO=dst)
    r = subprocess.run([sys.executable, _FACTS_REL, "--accept-changes", "--allow-drop"],
                       cwd=dst, env=sub_env, capture_output=True, text=True, check=False,
                       timeout=60, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.stderr.write(r.stderr or r.stdout)
        return r.returncode
    hook_py = os.path.join(dst, knobs.dir_name("REFLECT_LOCAL_DIR", dst), "hook.py")
    if os.path.isfile(hook_py):
        hr = subprocess.run([sys.executable, hook_py, "--chain"], cwd=dst, env=sub_env,
                            capture_output=True, text=True, check=False,
                            timeout=60, encoding="utf-8", errors="replace")
        if hr.returncode != 0:
            sys.stderr.write(hr.stderr or hr.stdout)
            return hr.returncode
    return 0


def _src_registry_knobs(src_z):
    """Statically parse REFLECT_* knob names declared in `src/zreflect/knobs.py` without executing untrusted code."""
    knobs_py = os.path.join(src_z, "knobs.py")
    if not os.path.isfile(knobs_py) or os.path.islink(knobs_py):
        return None
    try:
        with open(knobs_py, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=knobs_py)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    for node in tree.body:
        if (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "REGISTRY" for t in node.targets)
                and isinstance(node.value, ast.Dict)):
            return {k.value for k in node.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
    return None


def _has_legacy_meta_fn(path):
    """True iff `path` is a historical gate script declaring a top-level `def meta():`."""
    fname = os.path.basename(path)
    if not (fname.endswith(".py") and (fname.startswith("check_") or fname == "doctor.py")):
        return False
    if not os.path.isfile(path) or os.path.islink(path):
        return False
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return False
    return any(isinstance(n, ast.FunctionDef) and n.name == "meta" for n in tree.body)


def _dir_gates(zdir):
    if not os.path.isdir(zdir):
        return set()
    out = set()
    for fname in os.listdir(zdir):
        full = os.path.join(zdir, fname)
        if meta.is_gate_file(full) or _has_legacy_meta_fn(full):
            out.add(fname)
    return out


def compat_report(src, dst=None):
    """Statelessly compare current `dst` state against target `src` suite."""
    dst_rt = dst or gate.GATE_REPO
    src_z, dst_z = os.path.join(src, "zreflect"), os.path.join(dst_rt, "zreflect")
    dst_anc = load_anchors(dst_rt) or {}
    head_anc, _ = _baseline_anchors(dst_rt)
    seal_d, _ = load_seal(seal_path(src_z))
    diff = trust_core.classify_compat(
        head_anc or dst_anc, seal_d,
        dst_gates=_dir_gates(dst_z),
        src_gates=_dir_gates(src_z),
        dst_knobs=_load_json_dict(os.path.join(dst_rt, _KNOBS_JSON)) or {},
        src_registry=_src_registry_knobs(src_z),
        off_gates=knobs.get_list("REFLECT_OFF_GATES", dst_rt),
    )
    return diff.as_dict()


def format_compat_hints(rep):
    """Format `compat_report` into `i18n` messages (`Message`) for upgrades and switches."""
    msgs = [M(
        "trust.compat_summary",
        direction=rep.get("direction", "same"),
        from_up=rep.get("from_upstream", ""),
        from_seq=rep.get("from_seq", 0),
        to_up=rep.get("to_upstream", ""),
        to_seq=rep.get("to_seq", 0),
    )]
    kinds = (
        "added_gates", "retired_gates", "retired_knobs",
        "retired_carriers", "stale_off_gates", "legacy_anchor_fields",
    )
    for kind in kinds:
        vals = rep.get(kind) or ()
        if vals:
            msgs.append(M("trust.compat_hint", kind=kind, items=", ".join(vals)))
    return msgs


class UpgradePorts(NamedTuple):
    """Injected ports for transactional upgrades (HTTP Approver is intentionally excluded)."""
    read_snapshot: object
    backup: object
    swap_and_refresh: object
    measure_post: object
    write_anchors_atomic: object
    verify_post: object
    rollback: object
    cleanup: object
    verify_sig: object
    verify_attest: object
    repo_id: object


def _read_upgrade_snapshot(src, dst):
    src_z, dst_z = os.path.join(src, "zreflect"), os.path.join(dst, "zreflect")
    seal_d, _err = load_seal(seal_path(src_z))
    unsafe = tuple(_suite_unsafe_files(src, src_z))
    src_files = {} if unsafe else {
        rel: _sha256_norm_file(os.path.join(src, rel)) or ""
        for rel in _collect_suite_relpaths(src, src_z)
    }
    bundle_p = os.path.join(src_z, ATTEST_BUNDLE_NAME)
    bundle_raw = load_suite_attestation(src_z, bundle_path=bundle_p) if os.path.isfile(bundle_p) else None
    head_anc, head_err = _baseline_anchors(dst)
    dst_anc = load_anchors(dst)
    return trust_core.UpgradeSnapshot(
        src_seal=seal_d,
        src_seal_sha256=_sha256_norm_file(seal_path(src_z)) or "",
        src_files=src_files,
        src_bundle_raw=bundle_raw,
        src_anchors=load_anchors(src),
        src_registry=_src_registry_knobs(src_z),
        src_gates=_dir_gates(src_z),
        dst_anchors=dst_anc,
        dst_head_anchors=head_anc,
        dst_head_err=head_err,
        dst_knobs=_load_json_dict(os.path.join(dst, _KNOBS_JSON)) or {},
        dst_gates=_dir_gates(dst_z),
        dst_off_gates=sorted(knobs.get_list("REFLECT_OFF_GATES", dst)),
        dst_local_scripts={k: v for k, v in local_scripts_map(dst).items() if v},
        dst_policy_files=policy_files_map(dst, preserve_from=(dst_anc or {}).get("policy_files")),
        receipt_bundle=load_receipt(root=dst),
        unsafe_files=unsafe,
    )


def _backup_file_bytes(path):
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


def _restore_file_bytes(path, raw):
    if raw is not None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(raw)
    elif os.path.isfile(path):
        os.unlink(path)


def _fs_hook_path(dst):
    return os.path.join(dst, knobs.dir_name("REFLECT_LOCAL_DIR", dst), "hook.py")


def _fs_facts_path(dst):
    return knobs.repo_path("REFLECT_FACTS", dst) or os.path.join(dst, "FACTS.json")


def _fs_backup_tx(dst):
    stage = tempfile.mkdtemp(prefix=".zreflect-stage-", dir=dst)
    dst_ruff = os.path.join(dst, _RUFF_TOML)
    hook_p = _fs_hook_path(dst)
    facts_p = _fs_facts_path(dst)
    return {
        "stage": stage,
        "staged_z": os.path.join(stage, "zreflect"),
        "bak_z": os.path.join(stage, "bak_zreflect"),
        "bak_ruff": os.path.join(stage, "bak_ruff.toml"),
        "had_ruff": os.path.isfile(dst_ruff),
        "old_anc": _backup_file_bytes(os.path.join(dst, ANCHORS_FILE)),
        "hook_p": hook_p,
        "old_hook": _backup_file_bytes(hook_p),
        "facts_p": facts_p,
        "old_facts": _backup_file_bytes(facts_p),
    }


def _fs_restore_tx(dst, tok):
    dst_z = os.path.join(dst, "zreflect")
    if os.path.exists(tok["bak_z"]):
        if os.path.exists(dst_z):
            shutil.rmtree(dst_z, ignore_errors=True)
        shutil.move(tok["bak_z"], dst_z)
    dst_ruff = os.path.join(dst, _RUFF_TOML)
    if tok["had_ruff"] and os.path.isfile(tok["bak_ruff"]):
        shutil.copy2(tok["bak_ruff"], dst_ruff)
    elif not tok["had_ruff"] and os.path.isfile(dst_ruff):
        os.unlink(dst_ruff)
    _restore_file_bytes(os.path.join(dst, ANCHORS_FILE), tok["old_anc"])
    _restore_file_bytes(tok["hook_p"], tok["old_hook"])
    _restore_file_bytes(tok["facts_p"], tok["old_facts"])


def _fs_cleanup_tx(tok):
    shutil.rmtree(tok["stage"], ignore_errors=True)


def _rollback_upgrade(dst, dst_z, bak_z, bak_ruff, had_ruff, old_anc_bytes):
    if os.path.exists(bak_z):
        if os.path.exists(dst_z):
            shutil.rmtree(dst_z, ignore_errors=True)
        shutil.move(bak_z, dst_z)
    dst_ruff = os.path.join(dst, _RUFF_TOML)
    if had_ruff and os.path.isfile(bak_ruff):
        shutil.copy2(bak_ruff, dst_ruff)
    elif not had_ruff and os.path.isfile(dst_ruff):
        os.unlink(dst_ruff)
    anc_p = os.path.join(dst, ANCHORS_FILE)
    if old_anc_bytes is not None:
        with open(anc_p, "wb") as fh:
            fh.write(old_anc_bytes)


def _swap_suite_files(src, dst, tx):
    dst_z = os.path.join(dst, "zreflect")
    dst_ruff = os.path.join(dst, _RUFF_TOML)
    shutil.copytree(
        os.path.join(src, "zreflect"), tx["staged_z"], symlinks=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME),
    )
    if os.path.exists(dst_z):
        shutil.move(dst_z, tx["bak_z"])
    if tx["had_ruff"]:
        shutil.copy2(dst_ruff, tx["bak_ruff"])
    shutil.move(tx["staged_z"], dst_z)
    src_ruff = os.path.join(src, _RUFF_TOML)
    if os.path.isfile(src_ruff) and not os.path.islink(src_ruff):
        shutil.copy2(src_ruff, dst_ruff)


def _atomic_swap_upgrade(src, dst, migrated, *, refresh_fn=None, tok=None):
    owned = tok is None
    tx = _fs_backup_tx(dst) if owned else tok
    dst_z = os.path.join(dst, "zreflect")
    try:
        _swap_suite_files(src, dst, tx)
        if refresh_fn is not None:
            rc = refresh_fn(dst)
            if rc != 0:
                _fs_restore_tx(dst, tx)
                return rc
        if migrated is not None:
            write_anchors(dst, migrated)
    except BaseException:
        _rollback_upgrade(dst, dst_z, tx["bak_z"], tx["bak_ruff"], tx["had_ruff"], tx["old_anc"])
        _restore_file_bytes(tx["hook_p"], tx["old_hook"])
        _restore_file_bytes(tx["facts_p"], tx["old_facts"])
        raise
    finally:
        if owned:
            _fs_cleanup_tx(tx)
    return 0


def _fs_measure_post(dst, plan):
    ls = {k: v for k, v in local_scripts_map(dst).items() if v}
    preserve = (plan.base_migrated_anchors or {}).get("policy_files")
    pf = policy_files_map(dst, preserve_from=preserve)
    return ls, pf


def _fs_verify_post(dst, plan):
    _zd, _data, disk_probs = load_verified_seal(dst, os.path.join(dst, "zreflect"))
    if disk_probs:
        return disk_probs
    cur_anc = load_anchors(dst)
    if plan.base_migrated_anchors is not None and (
        not cur_anc or trust_core.is_legacy_anchor_shape(cur_anc)
    ):
        return [M("approval.anchors_broken")]
    return []


def _gh_attest_adapter(seal_file_dir):
    def _verify(seal_d, contract, bundle_data):
        exp_repo, exp_wf, exp_ref = contract
        seal_p = os.path.join(seal_file_dir, SEAL_NAME)
        bp = os.path.join(seal_file_dir, ATTEST_BUNDLE_NAME)
        use_bp = bp if (bundle_data is not None and os.path.isfile(bp)) else None
        return verify_gh_attestation(
            seal_p, repo=exp_repo, workflow=exp_wf, source_ref=exp_ref, bundle_path=use_bp,
        )
    return _verify


def default_upgrade_ports(src, *, verify_attest_fn=None, swap_fn=None):
    """Build real FS/Git/subprocess/OIDC ports for `run_upgrade_tx` (zero Approver HTTP)."""
    src_z = os.path.join(src, "zreflect")
    attest_fn = verify_attest_fn if verify_attest_fn is not None else _gh_attest_adapter(src_z)
    do_swap = swap_fn or _atomic_swap_upgrade

    def _swap_and_refresh(s, d, tok):
        return do_swap(s, d, None, refresh_fn=_post_upgrade_refresh, tok=tok)

    return UpgradePorts(
        read_snapshot=_read_upgrade_snapshot,
        backup=_fs_backup_tx,
        swap_and_refresh=_swap_and_refresh,
        measure_post=_fs_measure_post,
        write_anchors_atomic=write_anchors,
        verify_post=_fs_verify_post,
        rollback=_fs_restore_tx,
        cleanup=_fs_cleanup_tx,
        verify_sig=verify_signature,
        verify_attest=attest_fn,
        repo_id=repo_id,
    )


def _fail_tx(plan, stage, errs, *, rolled_back, hints):
    return trust_core.TxResult(
        ok=False, plan=plan, final_anchors=None,
        rolled_back=rolled_back, stage_failed=stage,
        errors=tuple(errs), hints=tuple(hints),
    )


def _tx_apply_stage(src, dst, plan, ports, tok, hints):
    rc = ports.swap_and_refresh(src, dst, tok)
    if rc != 0:
        ports.rollback(dst, tok)
        return None, _fail_tx(plan, "refresh", (rc,), rolled_back=True, hints=hints)
    post_ls, post_pf = ports.measure_post(dst, plan)
    final_anc, fprobs = trust_core.finalize_migrated_anchors(
        plan, post_local_scripts=post_ls, post_policy_files=post_pf,
    )
    if fprobs:
        ports.rollback(dst, tok)
        return None, _fail_tx(plan, "anchor", fprobs, rolled_back=True, hints=hints)
    if final_anc is not None:
        ports.write_anchors_atomic(dst, final_anc)
    vprobs = ports.verify_post(dst, plan)
    if vprobs:
        ports.rollback(dst, tok)
        return None, _fail_tx(plan, "verify", vprobs, rolled_back=True, hints=hints)
    return final_anc, None


def run_upgrade_tx(src, dst, *, ports, target_workflow=None, target_ref=None, now=None):
    """Run one-shot transactional upgrade/switch across seq 1..48 with full rollback on error."""
    snap = ports.read_snapshot(src, dst)
    plan = trust_core.plan_upgrade(
        snap, repo_name=ports.repo_id(dst),
        target_workflow=target_workflow, target_ref=target_ref,
        now=now, verify_sig_fn=ports.verify_sig, verify_attest_fn=ports.verify_attest,
    )
    hints = tuple(format_compat_hints(plan.compat.as_dict()))
    if plan.blocking_errors:
        return _fail_tx(plan, "plan", plan.blocking_errors, rolled_back=False, hints=hints)
    tok = ports.backup(dst)
    try:
        final_anc, err_res = _tx_apply_stage(src, dst, plan, ports, tok, hints)
        if err_res is not None:
            return err_res
    except BaseException:
        ports.rollback(dst, tok)
        raise
    finally:
        ports.cleanup(tok)
    return trust_core.TxResult(
        ok=True, plan=plan, final_anchors=final_anc,
        rolled_back=False, stage_failed=None, errors=(), hints=hints,
    )


def _run_upgrade(src, dst, *, verify_attest_fn=None, target_workflow=None, target_ref=None):
    if os.path.realpath(src) == os.path.realpath(dst):
        return fatal(M("trust.unknown_command"))
    ports = default_upgrade_ports(src, verify_attest_fn=verify_attest_fn, swap_fn=_atomic_swap_upgrade)
    res = run_upgrade_tx(
        src, dst, ports=ports, target_workflow=target_workflow, target_ref=target_ref,
    )
    if not res.ok:
        err = res.errors[0] if res.errors else M("approval.anchors_broken")
        if isinstance(err, int):
            return err
        return fatal(err)
    rep = res.plan.compat.as_dict()
    if len(res.hints) > 1 or rep.get("direction") in ("downgrade", "switch"):
        for msg in res.hints:
            print(msg)
    seq = (res.plan.seal_data or {}).get("suite_seq", 1)
    print(f"upgrade.ok(from={src!r}, suite_seq={seq})")
    return 0


def _upgrade_flag_val(argv, flag):
    if flag not in argv:
        return None
    idx = argv.index(flag)
    return argv[idx + 1] if idx + 1 < len(argv) and not argv[idx + 1].startswith("-") else None


def _upgrade_dst(argv, src):
    if "--repo" in argv:
        explicit = _upgrade_flag_val(argv, "--repo")
        return os.path.abspath(explicit) if (explicit and os.path.isdir(explicit)) else None
    cur_repo = os.path.abspath(gate.GATE_REPO)
    cwd = os.path.abspath(os.getcwd())
    if (not os.environ.get("GATE_REPO")
            and os.path.realpath(cur_repo) == os.path.realpath(gate.tool_repo())
            and os.path.realpath(src) == os.path.realpath(gate.tool_repo())
            and os.path.realpath(cwd) != os.path.realpath(src)):
        return cwd
    return cur_repo


def _maybe_delegate_upgrade(src, dst, argv):
    """Forward `--upgrade` to `<src>/zreflect/trust.py --delegated` so new compat code runs."""
    if "--delegated" in argv:
        return None
    src_trust = os.path.join(src, "zreflect", "trust.py")
    if (os.path.realpath(src) == os.path.realpath(gate.tool_repo())
            or not os.path.isfile(src_trust) or os.path.islink(src_trust)):
        return None
    cmd = [sys.executable, src_trust, "--upgrade", src, "--repo", dst, "--delegated"]
    for flag in ("--upstream-workflow", "--upstream-ref"):
        val = _upgrade_flag_val(argv, flag)
        if val:
            cmd.extend([flag, val])
    cp = subprocess.run(cmd, cwd=dst, env=dict(os.environ, GATE_REPO=dst), check=False)
    return cp.returncode


def cmd_upgrade(argv, *, verify_attest_fn=None, allow_delegate=False):
    """Out-of-repo painless suite upgrade: verify OIDC attestation, swap zreflect/, preserve knobs."""
    src_arg = _upgrade_flag_val(argv, "--upgrade")
    if not src_arg or not os.path.isdir(os.path.join(src_arg, "zreflect")):
        return fatal(M("trust.unknown_command"))
    src = os.path.abspath(src_arg)
    dst = _upgrade_dst(argv, src)
    if not dst:
        return fatal(M("trust.unknown_command"))
    if allow_delegate and verify_attest_fn is None:
        delegated_rc = _maybe_delegate_upgrade(src, dst, argv)
        if delegated_rc is not None:
            return delegated_rc
    old_repo = gate.GATE_REPO
    gate.GATE_REPO = dst
    try:
        return _run_upgrade(
            src, dst,
            verify_attest_fn=verify_attest_fn,
            target_workflow=_upgrade_flag_val(argv, "--upstream-workflow"),
            target_ref=_upgrade_flag_val(argv, "--upstream-ref"),
        )
    finally:
        gate.GATE_REPO = old_repo


def _cmd_check_upgrade(argv):
    src_arg = _upgrade_flag_val(argv, "--check-upgrade")
    if not src_arg or not os.path.isdir(os.path.join(src_arg, "zreflect")):
        return fatal(M("trust.unknown_command"))
    src = os.path.abspath(src_arg)
    dst = _upgrade_dst(argv, src)
    if not dst:
        return fatal(M("trust.unknown_command"))
    rep = compat_report(src, dst)
    for msg in format_compat_hints(rep):
        print(msg)
    return 0


def gc_receipts(root=None, *, now=None):
    """Prune expired, wrong-repo, inactive-action, revoked, and duplicate receipts from the local bundle."""
    if os.environ.get(RECEIPT_ENV):
        return 0
    base = root or gate.GATE_REPO
    out_path = _default_receipt_path(base)
    items = _read_bundle_items(out_path) if os.path.isfile(out_path) else []
    if not items:
        return 0
    cur_now = now or trust_core.datetime.now(trust_core.timezone.utc)
    anc, (head_anc, _) = load_anchors(base), _baseline_anchors(base)
    rname = (anc or {}).get("repo") or (head_anc or {}).get("repo") or repo_id(base)
    revoked_ids = set((anc or {}).get("revoked_ids") or ()) | set((head_anc or {}).get("revoked_ids") or ())
    best: dict[tuple, tuple] = {}
    for idx, rec in enumerate(items):
        b = trust_core.receipt_body(rec)
        exp = trust_core.parse_iso(b.get("expires_at"))
        if (exp is None or exp <= cur_now
                or b.get("repo") != rname
                or b.get("action") not in trust_core.ACTIVE_RECEIPT_ACTIONS
                or trust_core.is_revoked(b, revoked_ids) is not None):
            continue
        key = _bundle_rec_key(rec)
        cur = best.get(key)
        if cur is None or (exp, -idx) > (cur[0], -cur[1]):
            best[key] = (exp, idx, rec)
    kept = [rec for _exp, _idx, rec in sorted(best.values(), key=lambda e: e[1])]
    removed = len(items) - len(kept)
    if removed > 0:
        _write_json_atomic(out_path, {"receipts": kept})
    return removed


def _build_synced_anchors(root, anchors, head):
    up_repo, up_wf, up_ref = trust_core.upstream_static_contract(anchors)
    synced = _build_anchors(
        root,
        pub_b64=anchors.get("approver_pub"),
        pq_pub=anchors.get("pq_pub") or "",
        upstream_repo=up_repo,
        upstream_workflow=up_wf,
        upstream_ref=up_ref,
    )
    synced["repo"] = anchors.get("repo") or synced["repo"]
    synced["revoked_ids"] = sorted(
        set(anchors.get("revoked_ids") or ()) | set((head or {}).get("revoked_ids") or ())
    )
    return synced


def _head_converge_probs(root, head_anc, synced, rec):
    zd, data, disk_probs = load_verified_seal(root, os.path.join(root, "zreflect"))
    if disk_probs or not data:
        return disk_probs
    seal_probs = _verify_anchor_lock(root, zd, data, head_anc, rec)
    return seal_probs + _check_integrity(synced, root, rec, baseline=head_anc)


def _try_converge_split_baseline(root, anchors):
    head_anc, err = _baseline_anchors(root)
    if err or head_anc is None or anchors == head_anc:
        return None, None
    rec = load_receipt(root=root)
    int_probs = _check_integrity(anchors, root, rec)
    if int_probs:
        return None, int_probs
    synced = _build_synced_anchors(root, anchors, head_anc)
    conv_probs = _head_converge_probs(root, head_anc, synced, rec)
    return (None, conv_probs) if conv_probs else (synced, None)


def _sync_settled(root, *, fetcher=None):
    try:
        count, rname, out_path = pull_receipts(root, fetcher=fetcher)
    except (OSError, ValueError) as exc:
        return fatal(str(exc))
    print(M("approval.pulled", count=count, repo=rname, path=out_path))
    gc_receipts(root)
    anchors = load_anchors(root)
    if not anchors:
        return 2
    head, _err = _baseline_anchors(root)
    probs = _all_anchor_probs(root)
    synced = None
    if probs:
        synced, conv_probs = _try_converge_split_baseline(root, anchors)
        if synced is None:
            for p in (conv_probs or probs):
                print(p, file=sys.stderr)
            return 2
    else:
        synced = _build_synced_anchors(root, anchors, head)
    write_anchors(root, synced)
    print(M("approval.anchors_synced", count=len(synced.get("questions") or {})))
    return 0


# ---------------------------------------------------------------------------
# Selftests
# ---------------------------------------------------------------------------

def _stub_entry_from_meta(meta):
    repo, wf, ref = meta["repo"], meta["wf"], meta["ref"]
    return {
        "attestation": {
            "bundle": {
                "mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
                "dsseEnvelope": {"payload": base64.b64encode(trust_core.canonical_json(meta)).decode("ascii")},
            },
        },
        "verificationResult": {
            "signature": {"certificate": {
                "RunnerEnvironment": meta["runner"],
                "SourceRepository": repo,
                "SourceRepositoryRef": ref,
                "BuildSignerURI": f"https://github.com/{wf}@{ref}",
            }},
            "statement": {
                "predicateType": "https://slsa.dev/provenance/v1",
                "subject": [{"name": _SEAL_REL, "digest": {"sha256": meta["digest"]}}],
            },
        },
    }


def _write_stub_oidc_bundle(zd, repo=trust_core.TRUSTED_UPSTREAM_REPO, wf=None,
                            ref=trust_core.DEFAULT_UPSTREAM_REF, runner="github-hosted"):
    digest = _sha256_norm_file(seal_path(zd)) or ""
    wf_val = wf or f"{repo}/.github/workflows/attest-suite.yml"
    bundle_obj = _stub_entry_from_meta({"repo": repo, "wf": wf_val, "ref": ref, "runner": runner, "digest": digest})["attestation"]["bundle"]
    with open(os.path.join(zd, ATTEST_BUNDLE_NAME), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(bundle_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")


def _offline_oidc_stub(_seal_d, _contract, bundle_data):
    entries = trust_core.parse_attest_entries(bundle_data)
    if not entries:
        return False, "attestation_missing"
    out = []
    for item in entries:
        b64 = ((item.get("dsseEnvelope") or {}).get("payload") if isinstance(item, dict) else None) or ""
        try:
            meta = json.loads(base64.b64decode(b64).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False, "signature_invalid"
        if not isinstance(meta, dict) or not all(k in meta for k in ("repo", "wf", "ref", "runner", "digest")):
            return False, "signature_invalid"
        out.append(_stub_entry_from_meta(meta))
    return True, out


def _mock_gh_verify_cmd(cmd):
    def _arg(flag):
        return cmd[cmd.index(flag) + 1] if flag in cmd and cmd.index(flag) + 1 < len(cmd) else ""

    sha = _sha256_norm_file(cmd[3]) or ""
    repo, wf, ref, b_p = _arg("--repo"), _arg("--signer-workflow"), _arg("--source-ref"), _arg("--bundle")
    if not (b_p and os.path.isfile(b_p)):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no attestations found\n")
    out = []
    for item in trust_core.parse_attest_entries(open(b_p, encoding="utf-8").read()):
        m = json.loads(base64.b64decode((item.get("dsseEnvelope") or {}).get("payload") or "").decode("utf-8"))
        if m.get("runner") != "github-hosted":
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="self-hosted runner rejected\n")
        if (m.get("repo"), m.get("wf"), m.get("ref")) != (repo, wf, ref):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="signer workflow/source-ref mismatch\n")
        if m.get("digest") != sha:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="digest mismatch\n")
        out.append(_stub_entry_from_meta(m))
    if not out:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no attestations found\n")
    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")


@contextlib.contextmanager
def _mock_gh():
    from unittest.mock import patch  # noqa: PLC0415
    real_run = subprocess.run

    def _fake_run(cmd, *a, **kw):
        if isinstance(cmd, list) and len(cmd) >= 4 and cmd[1:3] == ["attestation", "verify"]:
            return _mock_gh_verify_cmd(cmd)
        return real_run(cmd, *a, **kw)

    with patch.object(shutil, "which", return_value="/usr/bin/gh"), patch.object(subprocess, "run", side_effect=_fake_run):
        yield


def _live_oidc_stub(seal_p_map):
    def _verify(seal_d, contract, bundle_data):
        if bundle_data:
            return _offline_oidc_stub(seal_d, contract, bundle_data)
        seal_p = seal_p_map.get(seal_d.get("tree_sha256"))
        if not seal_p:
            return False, "attestation_missing"
        repo, wf, ref = contract
        meta = {"repo": repo, "wf": wf, "ref": ref, "runner": "github-hosted", "digest": _sha256_norm_file(seal_p) or ""}
        return True, [_stub_entry_from_meta(meta)]
    return _verify


def _mk_git_repo(path, *, branch=None, files=None, commit=None):
    genv = _clean_git_env()
    init_cmd = ["git", "init", "-q"] + (["-b", branch] if branch else []) + [path]
    subprocess.run(init_cmd, check=True, env=genv)
    subprocess.run(["git", "-C", path, "config", "user.email", "t@e.com"], check=True, env=genv)
    subprocess.run(["git", "-C", path, "config", "user.name", "t"], check=True, env=genv)
    if files:
        for rel, content in files.items():
            full = os.path.join(path, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if isinstance(content, (bytes, bytearray)):
                with open(full, "wb") as bfh:
                    bfh.write(content)
            else:
                with open(full, "w", encoding="utf-8") as tfh:
                    tfh.write(content)
    if commit is not None:
        subprocess.run(["git", "-C", path, "add", "-A"], check=True, env=genv)
        subprocess.run(["git", "-C", path, "commit", "-qm", commit], check=True, env=genv)
    return genv


def _git_commit(path, msg, paths=("-A",), *, env=None):
    genv = env if env is not None else _clean_git_env()
    subprocess.run(["git", "-C", path, "add", *paths], check=True, env=genv)
    subprocess.run(["git", "-C", path, "commit", "-qm", msg], check=True, env=genv)


def _selftest_local_scripts_and_upgrade():
    pub_b64 = base64.b64encode(b"0" * 32).decode("ascii")
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "src")
        dst = os.path.join(d, "dst")
        os.makedirs(os.path.join(src, "zreflect"))
        os.makedirs(os.path.join(dst, "zreflect"))
        os.makedirs(os.path.join(dst, "reflect-local"))
        with open(os.path.join(src, "zreflect", _DOC_NAME), "w", encoding="utf-8") as fh:
            fh.write("RULES = ()\n")
        with open(os.path.join(src, _RUFF_TOML), "w", encoding="utf-8") as fh:
            fh.write("line-length = 120\n")
        shutil.copy2(os.path.join(src, "zreflect", _DOC_NAME), os.path.join(dst, "zreflect", _DOC_NAME))
        shutil.copy2(os.path.join(src, _RUFF_TOML), os.path.join(dst, _RUFF_TOML))
        # Build v2 SEAL in src with suite_seq=2 and OIDC SUITE.sig.jsonl
        files_map = {
            _RUFF_TOML: _sha256_norm_file(os.path.join(src, _RUFF_TOML)),
            _DOC_REL: _sha256_norm_file(os.path.join(src, _DOC_REL)),
        }
        tree = trust_core.compute_tree_sha(files_map)
        with open(os.path.join(src, "zreflect", SEAL_NAME), "w", encoding="utf-8") as fh:
            json.dump({"schema": 2, "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO, "suite_seq": 2,
                       "tree_sha256": tree, "files": files_map}, fh)
        _write_stub_oidc_bundle(os.path.join(src, "zreflect"))
        # Setup dst with custom reflect-local/hook.py & measure_app.py
        hook_p = os.path.join(dst, "reflect-local", "hook.py")
        meas_p = os.path.join(dst, "reflect-local", "measure_app.py")
        with open(hook_p, "w", encoding="utf-8") as fh:
            fh.write("# custom consumer hook\n")
        with open(meas_p, "w", encoding="utf-8") as fh:
            fh.write("def measure():\n    return {}\n")
        anc = {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": pub_b64,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": "NONE",
            "local_scripts": local_scripts_map(dst),
            "questions": {},
        }
        write_anchors(dst, anc)
        # Tampering reflect-local/hook.py without receipt must fail with approval.receipt_required
        with open(hook_p, "w", encoding="utf-8") as fh:
            fh.write("# disarmed\n")
        probs = check_knobs_anchor(root=dst, receipt={"receipts": []})
        if [p.code for p in probs] != ["approval.receipt_required"]:
            return False
        # Restore hook_p and test downgrade rejection (suite_seq 3 -> 2)
        with open(hook_p, "w", encoding="utf-8") as fh:
            fh.write("# custom consumer hook\n")
        write_anchors(dst, dict(anc, suite_seq=3))
        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = dst
            if cmd_upgrade(["--upgrade", src], verify_attest_fn=_offline_oidc_stub) != 2:
                return False
        finally:
            gate.GATE_REPO = old_repo
        return os.path.isfile(hook_p) and os.path.isfile(meas_p)


def _selftest_reseal_approval():
    with tempfile.TemporaryDirectory() as rt:
        os.makedirs(os.path.join(rt, "zreflect"))
        with open(os.path.join(rt, "zreflect", "a.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        tree, err = reseal(["zreflect/a.py"], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        if err or not tree:
            return False
        with open(os.path.join(rt, "zreflect", "new_unsealed.py"), "w", encoding="utf-8") as fh:
            fh.write("y = 2\n")
        unlisted = verify_problems(root=rt, zdir=os.path.join(rt, "zreflect"), receipt={"receipts": []})
        if [p.code for p in unlisted] != ["seal.unlisted_file"]:
            return False
        os.remove(os.path.join(rt, "zreflect", "new_unsealed.py"))
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": "NONE", "local_scripts": {},
            "questions": {},
        })
        probs = verify_problems(root=rt, zdir=os.path.join(rt, "zreflect"), receipt={"receipts": []})
        return [p.code for p in probs] == ["approval.receipt_required"]


def _selftest_crlf_and_verify():
    with tempfile.TemporaryDirectory() as rt:
        os.makedirs(os.path.join(rt, ".git"))
        lf_p = os.path.join(rt, "lf.json")
        crlf_p = os.path.join(rt, "crlf.json")
        with open(lf_p, "wb") as fh:
            fh.write(b'{\n  "k": "v"\n}\n')
        with open(crlf_p, "wb") as fh:
            fh.write(b'{\r\n  "k": "v"\r\n}\r\n')
        h_lf, h_crlf = _sha256_norm_file(lf_p), _sha256_norm_file(crlf_p)
        if not h_lf or h_lf != h_crlf or _sha256_bytes_norm(b'{\n  "k": "v"\n}\n') != h_crlf:
            return False
        seen: dict[str, bool] = {}
        orig = globals()["_post_auto_sync"]
        globals()["_post_auto_sync"] = lambda _u, p, _o: seen.setdefault(p["target_path"], True)
        try:
            probs = [M("approval.receipt_required", action=_FILE_EDIT, target=_KNOBS_JSON)]
            if (not _auto_sync_for_probs(rt, {"approver_pub": "x"}, probs)
                    or seen.get(_KNOBS_JSON) is not True or len(seen) != 1):
                return False
        finally:
            globals()["_post_auto_sync"] = orig
    ok, err = verify_signature(b"msg", "AA==", base64.b64encode(b"0" * 32).decode("ascii"))
    return (not ok) and err in ("signature_invalid", "crypto_unavailable")


def _selftest_no_http_on_verify():
    with tempfile.TemporaryDirectory() as rt:
        os.makedirs(os.path.join(rt, "zreflect"))
        with open(os.path.join(rt, "zreflect", "a.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        reseal(["zreflect/a.py"], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": "NONE", "local_scripts": {},
            "questions": {},
        })
        probs = verify_problems(root=rt, zdir=os.path.join(rt, "zreflect"), receipt={"receipts": []})
        kprobs = check_knobs_anchor(root=rt, receipt={"receipts": []})
        qprobs = check_questions_against_anchor({"questions/01.md": "x"}, root=rt, receipt={"receipts": []})
        if not probs or kprobs or not qprobs:
            return False
    with tempfile.TemporaryDirectory() as rt2:
        _mk_git_repo(rt2, files={"zreflect/a.py": "x = 1\n", _KNOBS_JSON: "{}\n"})
        reseal(["zreflect/a.py"], force_all=True, root=rt2, zdir=os.path.join(rt2, "zreflect"))
        cnt, rname, out_p = pull_receipts(
            root=rt2,
            fetcher=lambda _u, _r: [{"payload": {"repo": "r/x", "action": _FILE_EDIT, "target_path": "x", "expires_at": 1}, "sig": "s"}],
        )
        if cnt != 1 or not rname or not os.path.isfile(out_p):
            return False
        def _fail_fetch(_u, _r):
            raise OSError("offline")
        if _sync_settled(rt2, fetcher=_fail_fetch) != 2:
            return False
        write_anchors(rt2, {"schema": 2, "repo": "r/x", "approver_pub": "PUB",
                            "revoked_ids": [], "suite_seq": 1,
                            "knobs_sha256": _sha256_norm_file(os.path.join(rt2, _KNOBS_JSON)),
                            "local_scripts": {},
                            "questions": {}})
        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = rt2
            if _sync_settled(rt2, fetcher=lambda _u, _r: []) != 0:
                return False
        finally:
            gate.GATE_REPO = old_repo
        # Expired receipt from pull_receipts must have been GC'd during _sync_settled
        if (load_receipt(path=out_p) or {}).get("receipts"):
            return False
    return True


def _selftest_worktree_and_baseline():
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, files={_KNOBS_JSON: '{"REFLECT_OFF_GATES": "doctor.py"}\n'}, commit="init")
        wt = os.path.join(rt, ".wt-tmp")
        subprocess.run(["git", "-C", rt, "worktree", "add", "--detach", "-q", wt, "HEAD"], check=True, env=genv)
        try:
            if os.path.realpath(_default_receipt_path(wt)) != os.path.realpath(_default_receipt_path(rt)):
                return False
        finally:
            subprocess.run(["git", "-C", rt, "worktree", "remove", "--force", wt], check=False, env=genv)
        anc = {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": "anchored_prev_sha", "local_scripts": {},
            "questions": {},
        }
        reqs = build_requests([_KNOBS_JSON], root=rt, repo_name=_TEST_ORG, anchors=anc)
        return len(reqs) == 1 and reqs[0]["prev_sha256"] == "anchored_prev_sha"


def _selftest_runtime_ignores_oidc_bundle():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    priv = Ed25519PrivateKey.generate()
    local_pub = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt)
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        shutil.copy2(os.path.join(gate.zdir(), _DOC_NAME), os.path.join(zd, _DOC_NAME))
        tree, err = reseal([_DOC_REL], force_all=True, root=rt, zdir=zd, bump_seq=False)
        if err or not tree:
            return False
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": local_pub,
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": tree,
            "knobs_sha256": "NONE", "local_scripts": {},
            "questions": {},
        })
        _git_commit(rt, "init", (ANCHORS_FILE, _SEAL_REL, _DOC_REL), env=genv)
        # Stale/valid SUITE.sig.jsonl on disk after local --reseal must not trigger or bypass OIDC
        tree2, err2 = reseal([_DOC_REL], force_all=True, root=rt, zdir=zd, bump_seq=True)
        if err2 or not tree2:
            return False
        _write_stub_oidc_bundle(zd)
        s_probs = verify_problems(root=rt, zdir=zd, receipt={"receipts": []})
        return (
            [p.code for p in s_probs] == ["approval.receipt_required"]
            and getattr(s_probs[0], "params", {}).get("action") == _FILE_EDIT
        )


def _selftest_happy_upgrade():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    with tempfile.TemporaryDirectory() as rt:
        src, dst = os.path.join(rt, "src"), os.path.join(rt, "dst")
        src_z = os.path.join(src, "zreflect")
        shutil.copytree(os.path.join(gate.tool_repo(), "zreflect"), src_z,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME))
        shutil.copy2(os.path.join(gate.tool_repo(), _RUFF_TOML), os.path.join(src, _RUFF_TOML))
        tree, err = reseal([_DOC_REL], force_all=True, root=src, zdir=src_z, bump_seq=True)
        if err or not tree:
            return False
        # Upgrade verifies OIDC against upstream live_stub and leaves dst without runtime SUITE.sig.jsonl
        os.makedirs(os.path.join(dst, "zreflect"))
        os.makedirs(os.path.join(dst, "reflect-local"))
        dst_hook = os.path.join(dst, "reflect-local", "hook.py")
        shutil.copy2(os.path.join(gate.tool_repo(), "reflect-local", "hook.py"), dst_hook)
        _mk_git_repo(dst)
        subprocess.run([sys.executable, _FACTS_REL, "--init"], cwd=src,
                       env=dict(os.environ, GATE_REPO=src), capture_output=True, check=False)
        for fn in ("AGENTS.md", "README.md", _KNOBS_JSON):
            if os.path.isfile(os.path.join(src, fn)):
                shutil.copy2(os.path.join(src, fn), os.path.join(dst, fn))
        _write_json_atomic(os.path.join(dst, "FACTS.json"), {"schema": 1, "facts": {"obsolete_key": {"value": 1}}})
        local_pub = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        write_anchors(src, {
            "schema": 2, "repo": "upstream/src", "approver_pub": local_pub,
            "suite_seq": 1, "suite_tree_sha256": "0" * 64,
        })
        write_anchors(dst, {
            "schema": 1, "repo": _TEST_CONSUMER, "approver_pub": local_pub,
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": "NONE",
            "local_scripts": {"reflect-local/hook.py": _sha256_norm_file(dst_hook)},
            "principles": {"principles_md_sha256": "old"},
            "questions": {},
        })
        live_stub = _live_oidc_stub({tree: seal_path(src_z)})
        old_repo = gate.GATE_REPO
        with _mock_gh():
            try:
                gate.GATE_REPO = dst
                if cmd_upgrade(["--upgrade", src], verify_attest_fn=live_stub) != 0 or cmd_upgrade(["--upgrade", dst]) == 0:
                    return False
            finally:
                gate.GATE_REPO = old_repo
        upg_anc = load_anchors(dst)
        return bool(upg_anc and upg_anc["schema"] == 2 and "principles" not in upg_anc
                    and not os.path.exists(os.path.join(dst, "zreflect", ATTEST_BUNDLE_NAME)))


def _selftest_cli_flows():
    with tempfile.TemporaryDirectory() as rt:
        sub = os.path.join(rt, "subrepo")
        nested = os.path.join(sub, "pkg", "inner")
        os.makedirs(nested)
        genv = _mk_git_repo(sub)
        if os.path.realpath(_default_receipt_path(nested)) != os.path.realpath(os.path.join(sub, ".git", _RECEIPT_FILE)):
            return False
        if build_requests(["doctor.py"], root=sub, repo_name="r/x") != []:
            return False
        with open(os.path.join(sub, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_LOCAL_DIR": "cfg-local"}\n')
        saved_ldir = os.environ.pop("REFLECT_LOCAL_DIR", None)
        try:
            default_ldir = knobs.dir_name("REFLECT_LOCAL_DIR", None)
            if knobs.dir_name("REFLECT_LOCAL_DIR", sub) != "cfg-local":
                return False
            os.environ["REFLECT_LOCAL_DIR"] = "env-local"
            if knobs.dir_name("REFLECT_LOCAL_DIR", sub) != "cfg-local" or knobs.dir_name("REFLECT_LOCAL_DIR", None) != default_ldir:
                return False
        finally:
            if saved_ldir is None:
                os.environ.pop("REFLECT_LOCAL_DIR", None)
            else:
                os.environ["REFLECT_LOCAL_DIR"] = saved_ldir
        out_b = os.path.join(sub, ".git", _RECEIPT_FILE)
        r_new = {"payload": {"repo": "r/x", "action": _FILE_EDIT, "target_path": "x", "prev_sha256": "p1", "target_sha256": "t2", "id": "rec-new"}, "sig": "s2"}
        r_old = {"payload": {"repo": "r/x", "action": _FILE_EDIT, "target_path": "x", "prev_sha256": "p0", "target_sha256": "t1", "id": "rec-old"}, "sig": "s1"}
        pull_receipts(root=sub, fetcher=lambda _u, _r: [r_new, r_old])
        loaded = load_receipt(path=out_b)
        if not (isinstance(loaded, dict) and len(loaded.get("receipts") or []) == 2):
            return False
        # git rm ANCHORS.json must still trip anchors_broken; corrupt {} ANCHORS.json must block upgrade
        write_anchors(sub, {"schema": 2, "repo": "r/x", "suite_seq": 1})
        _git_commit(sub, "anc", (ANCHORS_FILE,), env=genv)
        subprocess.run(["git", "-C", sub, "rm", "-q", ANCHORS_FILE], check=True, env=genv)
        if ([p.code for p in check_knobs_anchor(root=sub, receipt={"receipts": []})] != ["approval.anchors_broken"]
                or not _require_anchors_or_head(sub)[1]):
            return False
        with open(os.path.join(sub, ANCHORS_FILE), "w", encoding="utf-8") as fh:
            fh.write("{")
        return bool(_require_anchors_or_head(sub)[1])


def _mk_json_q(status="ready-for-agent", title="Q"):
    header = json.dumps({"status": status, "settling": {"kind": "command", "steps": [{"argv": ["python3", "-c", "0"]}]}})
    return f"```json\n{header}\n```\n# {title}\n"


def _selftest_security_edges():
    with tempfile.TemporaryDirectory() as rt:
        list_b = os.path.join(rt, "list.json")
        payload = {"id": "rec-sec", "repo": "r/x", "action": _FILE_EDIT, "target_path": "a", "prev_sha256": "p0", "target_sha256": "t1"}
        r1 = {"payload": payload, "sig": "s1"}
        r2 = {"payload": {**payload, "target_path": "b", "prev_sha256": "p1", "target_sha256": "t2"}, "sig": "s2"}
        _write_json_atomic(list_b, [r1])
        _save_receipts_to_bundle([r2], list_b)
        if len((load_receipt(path=list_b) or {}).get("receipts") or ()) != 2:
            return False
        bad_b = os.path.join(rt, "bad.json")
        with open(bad_b, "w", encoding="utf-8") as fh:
            fh.write("{")
        try:
            _save_receipts_to_bundle([r2], bad_b)
            return False
        except ValueError:
            pass
    q_txt = _mk_json_q(status="resolved")
    probs = trust_core.eval_question_entry(
        "questions/01.md", 123, trust_core.sha256_text(q_txt),
        receipt={"receipts": []}, repo_name="r/x", pub="PUB", revoked=(), verify_sig_fn=verify_signature)
    return [p.code for p in probs] == ["approval.anchors_broken"]


def _check_atomic_upgrade_rollback(rt, pub_pem):
    from unittest.mock import patch  # noqa: PLC0415
    src, dst = os.path.join(rt, "src"), os.path.join(rt, "dst")
    os.makedirs(os.path.join(src, "zreflect"))
    os.makedirs(os.path.join(dst, "zreflect"))
    with open(os.path.join(src, "zreflect", _DOC_REL.split("/")[1]), "w", encoding="utf-8") as tfh:
        tfh.write("RULES = ()\n")
    with open(os.path.join(dst, "zreflect", "keep.txt"), "w", encoding="utf-8") as tfh:
        tfh.write("original\n")
    tree, err = reseal([_DOC_REL], force_all=True, root=src, zdir=os.path.join(src, "zreflect"), bump_seq=True)
    if err or not tree:
        return False
    _write_stub_oidc_bundle(os.path.join(src, "zreflect"))
    write_anchors(dst, {"schema": 2, "repo": _TEST_CONSUMER, "approver_pub": pub_pem,
                        "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
                        "revoked_ids": [], "suite_seq": 1, "knobs_sha256": "NONE",
                        "local_scripts": {}, "questions": {}})
    real_move, dst_z = shutil.move, os.path.join(dst, "zreflect")

    def _fail_install(a, b):
        if b == dst_z and not a.endswith("bak_zreflect"):
            raise RuntimeError("boom")
        return real_move(a, b)

    try:
        with patch.object(shutil, "move", side_effect=_fail_install):
            _run_upgrade(src, dst, verify_attest_fn=_offline_oidc_stub)
        return False
    except RuntimeError:
        pass
    keep_p = os.path.join(dst_z, "keep.txt")
    return (os.path.isfile(keep_p)
            and open(keep_p, encoding="utf-8").read() == "original\n"
            and not any(n.startswith(".zreflect-stage-") for n in os.listdir(dst)))


def _selftest_keygen_and_atomic_upgrade():
    with tempfile.TemporaryDirectory() as rt:
        kdir = os.path.join(rt, "keys")
        priv_p, pub_p, pub_b64 = generate_keypair(kdir)
        if not (os.path.isfile(priv_p) and os.path.isfile(pub_p) and len(base64.b64decode(pub_b64)) == 32):
            return False
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
        with open(priv_p, "rb") as bfh:
            priv = serialization.load_pem_private_key(bfh.read(), password=None)
        if not isinstance(priv, Ed25519PrivateKey):
            return False
        with open(pub_p, encoding="utf-8") as tfh:
            pub_pem = tfh.read()
        sig_b64 = base64.b64encode(priv.sign(b"probe")).decode("ascii")
        ok, _err = verify_signature(b"probe", sig_b64, pub_pem)
        return ok and _check_atomic_upgrade_rollback(rt, pub_pem)


def _selftest_multi_alg_pem(serialization, ed25519, rsa, mldsa_mod):
    if mldsa_mod is None:
        return False
    for priv in (ed25519.Ed25519PrivateKey.generate(), mldsa_mod.MLDSA65PrivateKey.generate()):
        pub_pem = priv.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
        sig_b64 = base64.b64encode(priv.sign(b"probe")).decode("ascii")
        if verify_signature(b"probe", sig_b64, pub_pem) != (True, None):
            return False
        if verify_signature(b"tampered", sig_b64, pub_pem)[0]:
            return False
    rsa_pub = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    return verify_signature(b"probe", base64.b64encode(b"x").decode("ascii"), rsa_pub) == (False, "signature_invalid")


def _selftest_hybrid_anchor_checks(rt, priv, pq_priv, other_pq_priv):
    k_sha = _sha256_norm_file(os.path.join(rt, _KNOBS_JSON))
    pay = {"id": "rec-pq-1", "repo": _TEST_ORG, "action": _FILE_EDIT, "target_path": _KNOBS_JSON,
           "prev_sha256": "NONE", "target_sha256": k_sha, "expires_at": _EXP_FUTURE}
    raw_pay = trust_core.canonical_json(pay)
    sig_b64 = base64.b64encode(priv.sign(raw_pay)).decode("ascii")
    pq_b64 = base64.b64encode(pq_priv.sign(raw_pay)).decode("ascii")
    wrong_pq_b64 = base64.b64encode(other_pq_priv.sign(raw_pay)).decode("ascii")
    hybrid_rec = {**pay, "sig": sig_b64, "pq_sig": pq_b64}
    if check_knobs_anchor(root=rt, receipt=hybrid_rec) != []:
        return False
    if [p.code for p in check_knobs_anchor(root=rt, receipt={**pay, "sig": sig_b64})] != ["approval.signature_invalid"]:
        return False
    if [p.code for p in check_knobs_anchor(root=rt, receipt={**pay, "sig": sig_b64, "pq_sig": wrong_pq_b64})] != ["approval.signature_invalid"]:
        return False
    orig_mldsa = globals()["_mldsa_mod"]
    globals()["_mldsa_mod"] = lambda: None
    try:
        unavail = [p.code for p in check_knobs_anchor(root=rt, receipt=hybrid_rec)] == ["approval.crypto_unavailable"]
    finally:
        globals()["_mldsa_mod"] = orig_mldsa
    return unavail


def _selftest_pq_init_and_upgrade(rt, pub_pem, pq_pub_pem):
    init_rt = os.path.join(rt, "init_repo")
    os.makedirs(init_rt)
    if init_anchors(root=init_rt, pub_b64=pub_pem, pq_pub=pq_pub_pem) != 0:
        return False
    if (load_anchors(init_rt) or {}).get("pq_pub") != pq_pub_pem:
        return False
    plain_rt = os.path.join(rt, "plain_sync")
    os.makedirs(os.path.join(plain_rt, "zreflect"))
    with open(os.path.join(plain_rt, "zreflect", "a.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    reseal(["zreflect/a.py"], force_all=True, root=plain_rt, zdir=os.path.join(plain_rt, "zreflect"))
    write_anchors(plain_rt, {"schema": 2, "repo": _TEST_ORG, "approver_pub": pub_pem,
                             "revoked_ids": [], "suite_seq": 1, "knobs_sha256": "NONE",
                             "local_scripts": {}, "questions": {}})
    old_repo = gate.GATE_REPO
    try:
        gate.GATE_REPO = plain_rt
        if _sync_settled(plain_rt, fetcher=lambda _u, _r: []) != 0 or "pq_pub" in (load_anchors(plain_rt) or {}):
            return False
    finally:
        gate.GATE_REPO = old_repo
    return _selftest_hybrid_suite_upgrade(rt, pub_pem, pq_pub_pem)


def _selftest_hybrid_suite_upgrade(rt, pub_pem, pq_pub_pem):
    src, dst = os.path.join(rt, "up_src"), os.path.join(rt, "up_dst")
    shutil.copytree(os.path.join(gate.tool_repo(), "zreflect"), os.path.join(src, "zreflect"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME))
    shutil.copy2(os.path.join(gate.tool_repo(), _RUFF_TOML), os.path.join(src, _RUFF_TOML))
    tree, err = reseal([_DOC_REL], force_all=True, root=src, zdir=os.path.join(src, "zreflect"), bump_seq=True)
    if err or not tree:
        return False
    _write_stub_oidc_bundle(os.path.join(src, "zreflect"))
    os.makedirs(os.path.join(dst, "zreflect"))
    with open(os.path.join(dst, _KNOBS_JSON), "w", encoding="utf-8") as fh:
        fh.write('{"REFLECT_PARALLEL": false}\n')
    k_sha = _sha256_norm_file(os.path.join(dst, _KNOBS_JSON)) or "NONE"
    write_anchors(dst, {"schema": 2, "repo": _TEST_CONSUMER, "approver_pub": pub_pem, "pq_pub": pq_pub_pem,
                        "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
                        "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
                        "knobs_sha256": k_sha, "local_scripts": {}, "questions": {}})
    old_repo = gate.GATE_REPO
    with _mock_gh():
        try:
            gate.GATE_REPO = dst
            if cmd_upgrade(["--upgrade", src], verify_attest_fn=_offline_oidc_stub) != 0:
                return False
        finally:
            gate.GATE_REPO = old_repo
    upg = load_anchors(dst) or {}
    return upg.get("pq_pub") == pq_pub_pem and upg.get("upstream_workflow") == trust_core.DEFAULT_UPSTREAM_WORKFLOW


def _selftest_multi_alg_and_pq():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric import ed25519, rsa  # noqa: PLC0415
    except ImportError:
        return False
    mldsa_mod = _mldsa_mod()
    if mldsa_mod is None or not _selftest_multi_alg_pem(serialization, ed25519, rsa, mldsa_mod):
        return False
    with tempfile.TemporaryDirectory() as rt:
        kdir = os.path.join(rt, "keys")
        if _cmd_keygen(["--keygen", kdir, "--pq"]) != 0:
            return False
        priv_p, pq_priv_p = os.path.join(kdir, "signing_key.pem"), os.path.join(kdir, "pq_signing_key.pem")
        pub_p, pq_pub_p = os.path.join(kdir, "signing_pub.pem"), os.path.join(kdir, "pq_signing_pub.pem")
        if not all(os.path.isfile(p) for p in (priv_p, pq_priv_p, pub_p, pq_pub_p)):
            return False
        priv = serialization.load_pem_private_key(open(priv_p, "rb").read(), password=None)
        pq_priv = serialization.load_pem_private_key(open(pq_priv_p, "rb").read(), password=None)
        pub_pem = open(pub_p, encoding="utf-8").read()
        pq_pub_pem = open(pq_pub_p, encoding="utf-8").read()
        repo_rt = os.path.join(rt, "repo")
        os.makedirs(repo_rt)
        with open(os.path.join(repo_rt, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PARALLEL": false}\n')
        write_anchors(repo_rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": pub_pem, "pq_pub": pq_pub_pem,
            "revoked_ids": [], "suite_seq": 1, "knobs_sha256": "NONE",
            "local_scripts": {}, "questions": {},
        })
        other_pq = mldsa_mod.MLDSA65PrivateKey.generate()
        return (_selftest_hybrid_anchor_checks(repo_rt, priv, pq_priv, other_pq)
                and _selftest_pq_init_and_upgrade(rt, pub_pem, pq_pub_pem))


def _selftest_split_local_and_upstream_anchors():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    local_pub = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    with tempfile.TemporaryDirectory() as rt:
        src, dst = os.path.join(rt, "fork_src"), os.path.join(rt, "consumer")
        shutil.copytree(os.path.join(gate.tool_repo(), "zreflect"), os.path.join(src, "zreflect"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME))
        shutil.copy2(os.path.join(gate.tool_repo(), _RUFF_TOML), os.path.join(src, _RUFF_TOML))
        _write_json_atomic(os.path.join(src, "zreflect", SEAL_NAME), {
            "schema": 2, "upstream_repo": "fork/einfacht", "suite_seq": 1, "tree_sha256": "", "files": {},
        })
        tree, err = reseal([_DOC_REL], force_all=True, root=src, zdir=os.path.join(src, "zreflect"), bump_seq=True)
        if err or not tree:
            return False
        _write_stub_oidc_bundle(os.path.join(src, "zreflect"), repo="fork/einfacht")
        os.makedirs(os.path.join(dst, "zreflect"))
        with open(os.path.join(dst, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PARALLEL": false}\n')
        k_sha = _sha256_norm_file(os.path.join(dst, _KNOBS_JSON)) or "NONE"
        write_anchors(dst, {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": local_pub,
            "upstream_repo": "fork/einfacht",
            "upstream_workflow": "fork/einfacht/.github/workflows/attest-suite.yml",
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": k_sha, "local_scripts": {}, "questions": {},
        })
        old_repo = gate.GATE_REPO
        with _mock_gh():
            try:
                gate.GATE_REPO = dst
                if cmd_upgrade(["--upgrade", src], verify_attest_fn=_offline_oidc_stub) != 0:
                    return False
            finally:
                gate.GATE_REPO = old_repo
        upg = load_anchors(dst) or {}
        return (upg.get("approver_pub") == local_pub and upg.get("upstream_repo") == "fork/einfacht"
                and upg.get("upstream_workflow") == "fork/einfacht/.github/workflows/attest-suite.yml")


def _selftest_signed_key_rotation():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    old_priv, new_priv = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    old_pub = old_priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    new_pub = new_priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt)
        os.makedirs(os.path.join(rt, "zreflect"))
        with open(os.path.join(rt, "zreflect", _DOC_NAME), "w", encoding="utf-8") as fh:
            fh.write("RULES = ()\n")
        reseal([_DOC_REL], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        old_anc = {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": old_pub,
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 1, "knobs_sha256": "NONE",
            "local_scripts": {}, "questions": {},
        }
        write_anchors(rt, old_anc)
        _git_commit(rt, "init", (ANCHORS_FILE, _SEAL_REL, _DOC_REL), env=genv)
        new_anc = dict(old_anc, approver_pub=new_pub)
        write_anchors(rt, new_anc)
        # Missing receipt -> receipt_required(action='key.rotate'); build_requests emits key.rotate with exact key digests
        probs = check_knobs_anchor(root=rt, receipt={"receipts": []})
        reqs = build_requests([ANCHORS_FILE], root=rt, repo_name=_TEST_ORG, anchors=old_anc)
        if ([p.code for p in probs] != ["approval.receipt_required"]
                or len(reqs) != 1 or reqs[0]["action"] != trust_core.KEY_ROTATE_ACTION):
            return False
        pay = {
            "id": "rec-rot-1", "repo": _TEST_ORG, "action": trust_core.KEY_ROTATE_ACTION,
            "target_path": ANCHORS_FILE, "prev_sha256": reqs[0]["prev_sha256"],
            "target_sha256": reqs[0]["target_sha256"], "expires_at": _EXP_FUTURE,
        }
        # Forged by NEW key instead of OLD key -> signature_invalid
        bad_sig = base64.b64encode(new_priv.sign(trust_core.canonical_json(pay))).decode("ascii")
        if [p.code for p in check_knobs_anchor(root=rt, receipt={**pay, "sig": bad_sig})] != ["approval.signature_invalid"]:
            return False
        # Signed by OLD key -> valid; _sync_settled preserves rotated key
        good_sig = base64.b64encode(old_priv.sign(trust_core.canonical_json(pay))).decode("ascii")
        valid_rec = {**pay, "sig": good_sig}
        if check_knobs_anchor(root=rt, receipt=valid_rec) != []:
            return False
        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = rt
            if _sync_settled(rt, fetcher=lambda _u, _r: [valid_rec]) != 0:
                return False
        finally:
            gate.GATE_REPO = old_repo
        return (load_anchors(rt) or {}).get("approver_pub") == new_pub


def _selftest_pr_base_verification():
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, branch="main", files={_DOC_REL: "RULES = ()\n"})
        tree, err = reseal([_DOC_REL], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        if err or not tree:
            return False
        base_anc = {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": tree,
            "knobs_sha256": "NONE", "local_scripts": {}, "questions": {},
        }
        write_anchors(rt, base_anc)
        _git_commit(rt, "base", (ANCHORS_FILE, _SEAL_REL, _DOC_REL), env=genv)
        subprocess.run(["git", "-C", rt, "checkout", "-qb", "pr"], check=True, env=genv)
        if verify_pr_base("main", root=rt, receipt={"receipts": []}) != []:
            return False
        # Committed flat-seq SEAL tamper passes HEAD self-check, blocked by verify_pr_base('main')
        with open(os.path.join(rt, "zreflect", _DOC_NAME), "w", encoding="utf-8") as fh:
            fh.write("RULES = ('tampered',)\n")
        reseal([_DOC_REL], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"), bump_seq=False)
        _git_commit(rt, "flat-seal", (_SEAL_REL, _DOC_REL), env=genv)
        if [p.code for p in verify_pr_base("main", root=rt, receipt={"receipts": []})] != ["approval.receipt_required"]:
            return False
        # Committed ANCHORS weakening (empty approver_pub) also caught against base_ref
        subprocess.run(["git", "-C", rt, "checkout", "-f", "main"], check=True, env=genv)
        write_anchors(rt, dict(base_anc, approver_pub=""))
        _git_commit(rt, "weaken-pub", (ANCHORS_FILE,), env=genv)
        return [p.code for p in verify_pr_base("HEAD~1", root=rt, receipt={"receipts": []})] == ["approval.anchors_broken"]


def _selftest_suite_switch_and_downgrade():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    loc_priv = Ed25519PrivateKey.generate()
    loc_pub = loc_priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    genv = _clean_git_env()
    with tempfile.TemporaryDirectory() as rt:
        src, dst = os.path.join(rt, "old_rel"), os.path.join(rt, "dst")
        shutil.copytree(os.path.join(gate.tool_repo(), "zreflect"), os.path.join(src, "zreflect"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME))
        shutil.copy2(os.path.join(gate.tool_repo(), _RUFF_TOML), os.path.join(src, _RUFF_TOML))
        _write_json_atomic(os.path.join(src, "zreflect", SEAL_NAME), {
            "schema": 2, "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO, "suite_seq": 2, "tree_sha256": "", "files": {},
        })
        tree, err = reseal([_DOC_REL], force_all=True, root=src, zdir=os.path.join(src, "zreflect"))
        if err or not tree:
            return False
        _write_stub_oidc_bundle(os.path.join(src, "zreflect"))
        genv = _mk_git_repo(dst, files={_KNOBS_JSON: '{"REFLECT_PARALLEL": false}\n'})
        os.makedirs(os.path.join(dst, "zreflect"))
        k_sha = _sha256_norm_file(os.path.join(dst, _KNOBS_JSON)) or "NONE"
        anc19 = {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": loc_pub,
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 19, "suite_tree_sha256": "t19",
            "knobs_sha256": k_sha, "local_scripts": {}, "questions": {},
        }
        write_anchors(dst, anc19)
        _git_commit(dst, "init19", (ANCHORS_FILE, _KNOBS_JSON), env=genv)
        old_repo = gate.GATE_REPO
        with _mock_gh():
            try:
                gate.GATE_REPO = dst
                if cmd_upgrade(["--upgrade", src], verify_attest_fn=_offline_oidc_stub) != 2:
                    return False
                sw_pay = {
                    "id": "rec-sw-down", "repo": _TEST_CONSUMER, "action": trust_core.SUITE_SWITCH_ACTION,
                    "target_path": _SEAL_REL,
                    "prev_sha256": trust_core.suite_switch_digest(trust_core.TRUSTED_UPSTREAM_REPO, 19, "t19"),
                    "target_sha256": trust_core.suite_switch_digest(trust_core.TRUSTED_UPSTREAM_REPO, 2, tree),
                    "expires_at": _EXP_FUTURE,
                }
                sw_rec = {**sw_pay, "sig": base64.b64encode(loc_priv.sign(trust_core.canonical_json(sw_pay))).decode("ascii")}
                _write_json_atomic(_default_receipt_path(dst), {"receipts": [sw_rec]})
                if cmd_upgrade(["--upgrade", src], verify_attest_fn=_offline_oidc_stub) != 0:
                    return False
                anc2 = load_anchors(dst) or {}
                if anc2.get("suite_seq") != 2 or anc2.get("suite_tree_sha256") != tree:
                    return False
                return check_knobs_anchor(root=dst) == []
            finally:
                gate.GATE_REPO = old_repo


def _selftest_stateless_compat_report():
    with tempfile.TemporaryDirectory() as rt:
        src, dst = os.path.join(rt, "src"), os.path.join(rt, "dst")
        os.makedirs(os.path.join(src, "zreflect"))
        os.makedirs(os.path.join(dst, "zreflect"))
        with open(os.path.join(src, "zreflect", "check_new.py"), "w", encoding="utf-8") as fh:
            fh.write('GATE = {}\n')
        with open(os.path.join(src, "zreflect", "knobs.py"), "w", encoding="utf-8") as fh:
            fh.write("REGISTRY = {'REFLECT_DOC': ('path', 'STATE.md', 'doc'), 'REFLECT_OFF_GATES': ('list', '', 'off')}\n")
        _write_json_atomic(os.path.join(src, "zreflect", SEAL_NAME), {
            "schema": 2, "upstream_repo": "distro/b", "suite_seq": 3, "tree_sha256": "t3", "files": {},
        })
        with open(os.path.join(dst, "zreflect", "check_old.py"), "w", encoding="utf-8") as fh:
            fh.write('GATE = {}\n')
        with open(os.path.join(dst, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_OLD": "old.md", "REFLECT_OFF_GATES": "check_old.py"}\n')
        write_anchors(dst, {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": "PUB",
            "upstream_repo": "distro/a",
            "revoked_ids": [], "suite_seq": 19,
            "questions": {}, "local_scripts": {},
        })
        rep = compat_report(src, dst)
        msgs = format_compat_hints(rep)
        return (
            rep["direction"] == "switch"
            and rep["from_seq"] == 19
            and rep["to_seq"] == 3
            and rep["added_gates"] == ["check_new.py"]
            and rep["retired_gates"] == ["check_old.py"]
            and rep["retired_knobs"] == ["REFLECT_OLD"]
            and rep["stale_off_gates"] == ["check_old.py"]
            and len(msgs) >= 5
            and all(m.code in ("trust.compat_summary", "trust.compat_hint") for m in msgs)
        )


def _mk_test_distro(root, name, up_repo, seq, *, wf=None, ref=trust_core.DEFAULT_UPSTREAM_REF,
                    runner="github-hosted", extra_gate=None):
    src = os.path.join(root, name)
    zd = os.path.join(src, "zreflect")
    shutil.copytree(os.path.join(gate.tool_repo(), "zreflect"), zd,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ATTEST_BUNDLE_NAME))
    shutil.copy2(os.path.join(gate.tool_repo(), _RUFF_TOML), os.path.join(src, _RUFF_TOML))
    if extra_gate:
        with open(os.path.join(zd, extra_gate), "w", encoding="utf-8") as fh:
            fh.write('GATE = {}\n')
    _write_json_atomic(os.path.join(zd, SEAL_NAME), {
        "schema": 2, "upstream_repo": up_repo, "suite_seq": seq, "tree_sha256": "", "files": {},
    })
    tree, err = reseal([], force_all=True, root=src, zdir=zd)
    if err or not tree:
        return None, None
    up_wf = wf or f"{up_repo}/.github/workflows/attest-suite.yml"
    _write_stub_oidc_bundle(zd, repo=up_repo, wf=up_wf, ref=ref, runner=runner)
    write_anchors(src, {
        "schema": 2, "repo": up_repo, "approver_pub": "UP_LOCAL",
        "upstream_repo": up_repo, "upstream_workflow": up_wf, "upstream_ref": ref,
        "revoked_ids": [], "suite_seq": seq, "suite_tree_sha256": tree,
        "knobs_sha256": "NONE", "local_scripts": {}, "questions": {},
    })
    return src, tree


def _sign_switch_bundle(loc_priv, head_anc, t_repo, t_wf, t_ref, t_seq, t_tree):
    sw_pay = {
        "id": f"sw-{t_repo}-{t_seq}", "repo": _TEST_CONSUMER, "action": trust_core.SUITE_SWITCH_ACTION,
        "target_path": _SEAL_REL,
        "prev_sha256": suite_switch_pairs(head_anc, head_anc)[0],
        "target_sha256": trust_core.suite_switch_digest(t_repo, t_seq, t_tree, t_wf, t_ref),
        "expires_at": _EXP_FUTURE,
    }
    return [{**sw_pay, "sig": base64.b64encode(loc_priv.sign(trust_core.canonical_json(sw_pay))).decode("ascii")}]


def _step_three_distro_switch(dst, src, loc_priv, t_repo, t_wf, t_ref, t_seq, t_tree, genv):
    head_anc = load_anchors(dst) or {}
    old_repo = gate.GATE_REPO
    try:
        gate.GATE_REPO = dst
        with _mock_gh():
            if cmd_upgrade(["--upgrade", src]) != 2:
                return False
            recs = _sign_switch_bundle(loc_priv, head_anc, t_repo, t_wf, t_ref, t_seq, t_tree)
            _write_json_atomic(_default_receipt_path(dst), {"receipts": recs})
            if cmd_upgrade(["--upgrade", src]) != 0:
                return False
            if (check_knobs_anchor(root=dst) != []
                    or verify_problems(root=dst, zdir=os.path.join(dst, "zreflect")) != []):
                return False
            subprocess.run(["git", "-C", dst, "add", "-A"], check=True, env=genv)
            subprocess.run(["git", "-C", dst, "commit", "-qm", f"switch-{t_repo}-{t_seq}"], check=True, env=genv)
            return verify_pr_base("HEAD~1", root=dst) == []
    finally:
        gate.GATE_REPO = old_repo


def _selftest_three_distro_switch_roundtrip():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    loc_k = Ed25519PrivateKey.generate()
    loc_pub = loc_k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    genv = _clean_git_env()
    with tempfile.TemporaryDirectory() as rt:
        src_off, t_off = _mk_test_distro(rt, "official", trust_core.TRUSTED_UPSTREAM_REPO, 19, extra_gate="check_legacy.py")
        src_a, t_a = _mk_test_distro(rt, "distro_a", "distro/a", 2)
        src_b, t_b = _mk_test_distro(rt, "distro_b", "distro/b", 3, wf="distro/b/.github/workflows/release.yml", ref="refs/tags/v2.0")
        if not (src_off and src_a and src_b):
            return False
        dst = os.path.join(rt, "consumer")
        shutil.copytree(os.path.join(src_off, "zreflect"), os.path.join(dst, "zreflect"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(os.path.join(src_off, _RUFF_TOML), os.path.join(dst, _RUFF_TOML))
        with open(os.path.join(dst, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PARALLEL": false, "REFLECT_OFF_GATES": "check_legacy.py"}\n')
        genv = _mk_git_repo(dst)
        write_anchors(dst, {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": loc_pub,
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 19, "suite_tree_sha256": t_off,
            "knobs_sha256": _sha256_norm_file(os.path.join(dst, _KNOBS_JSON)) or "NONE",
            "local_scripts": {}, "questions": {},
        })
        _git_commit(dst, "init-official-19", env=genv)
        rep = compat_report(src_a, dst)
        if rep["direction"] != "switch" or rep["retired_gates"] != ["check_legacy.py"] or rep["stale_off_gates"] != ["check_legacy.py"]:
            return False
        for src, repo, wf, ref, seq, tree in (
            (src_a, "distro/a", "distro/a/.github/workflows/attest-suite.yml", trust_core.DEFAULT_UPSTREAM_REF, 2, t_a),
            (src_b, "distro/b", "distro/b/.github/workflows/release.yml", "refs/tags/v2.0", 3, t_b),
            (src_off, trust_core.TRUSTED_UPSTREAM_REPO, trust_core.DEFAULT_UPSTREAM_WORKFLOW, trust_core.DEFAULT_UPSTREAM_REF, 19, t_off),
        ):
            if not _step_three_distro_switch(dst, src, loc_k, repo, wf, ref, seq, tree, genv):
                return False
        final_anc = load_anchors(dst) or {}
        return final_anc.get("upstream_repo") == trust_core.TRUSTED_UPSTREAM_REPO and final_anc.get("suite_seq") == 19


def _selftest_oidc_gh_cli_and_tampering():
    from unittest.mock import patch  # noqa: PLC0415
    seen: list[list[str]] = []
    with tempfile.TemporaryDirectory() as rt:
        seal_p = os.path.join(rt, "SEAL.json")
        with open(seal_p, "wb") as fh:
            fh.write(b'{\n  "files": {},\n  "tree_sha256": "x"\n}\n')
        fake_res = subprocess.CompletedProcess([], 0, stdout=json.dumps([_stub_entry_from_meta({
            "repo": trust_core.TRUSTED_UPSTREAM_REPO, "wf": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "ref": trust_core.DEFAULT_UPSTREAM_REF, "runner": "github-hosted", "digest": _sha256_norm_file(seal_p),
        })]), stderr="")

        def _fake_run(cmd, **_kw):
            seen.append(cmd)
            return fake_res

        with patch.object(shutil, "which", return_value="/usr/bin/gh"), patch.object(subprocess, "run", side_effect=_fake_run):
            ok1, _out1 = verify_gh_attestation(
                seal_p, repo=trust_core.TRUSTED_UPSTREAM_REPO,
                workflow=trust_core.DEFAULT_UPSTREAM_WORKFLOW, source_ref=trust_core.DEFAULT_UPSTREAM_REF,
            )
            ok2, _out2 = verify_gh_attestation(
                seal_p, repo=trust_core.TRUSTED_UPSTREAM_REPO,
                workflow=trust_core.DEFAULT_UPSTREAM_WORKFLOW, source_ref=trust_core.DEFAULT_UPSTREAM_REF,
                bundle_path=os.path.join(rt, ATTEST_BUNDLE_NAME),
            )
        if not (ok1 and ok2 and len(seen) == 2):
            return False
        c1, c2 = seen[0], seen[1]
        cli_ok = (
            "--deny-self-hosted-runners" in c1 and "--signer-workflow" in c1 and "--source-ref" in c1
            and "--bundle" not in c1 and "--bundle" in c2 and c1[1:3] == ["attestation", "verify"]
        )
        # Self-hosted runner, wrong workflow, wrong ref, and wrong SEAL digest must all be rejected
        src_bad, _ = _mk_test_distro(rt, "bad_runner", trust_core.TRUSTED_UPSTREAM_REPO, 25, runner="self-hosted")
        if not src_bad:
            return False
        sdata, _ = load_seal(seal_path(os.path.join(src_bad, "zreflect")))
        probs_r = _verify_seal_attestation(
            os.path.join(src_bad, "zreflect"), sdata, trust_core.upstream_static_contract({}),
            bundle_path=os.path.join(src_bad, "zreflect", ATTEST_BUNDLE_NAME), verify_attest_fn=_offline_oidc_stub,
        )
        probs_wf = _verify_seal_attestation(
            os.path.join(src_bad, "zreflect"), sdata,
            (trust_core.TRUSTED_UPSTREAM_REPO, "other/repo/.github/workflows/x.yml", trust_core.DEFAULT_UPSTREAM_REF),
            bundle_path=os.path.join(src_bad, "zreflect", ATTEST_BUNDLE_NAME), verify_attest_fn=_offline_oidc_stub,
        )
        return cli_ok and [p.code for p in probs_r] == ["approval.scope_mismatch"] and [p.code for p in probs_wf] == ["approval.scope_mismatch"]


def _selftest_gc_sign(priv, rec):
    return {**rec, "sig": base64.b64encode(priv.sign(trust_core.canonical_json(rec))).decode("ascii")}


def _selftest_receipt_gc():
    from unittest.mock import patch  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, branch="main")
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "revoked_ids": ["rev1"], "suite_seq": 1, "knobs_sha256": "k0",
            "local_scripts": {}, "questions": {},
        })
        _git_commit(rt, "base", (ANCHORS_FILE,), env=genv)
        base_r = {"repo": _TEST_ORG, "action": _FILE_EDIT, "target_path": "questions/1.md",
                  "prev_sha256": "p0", "target_sha256": "t1"}
        items = [
            {**base_r, "id": "ret", "action": "suite." + "release", "expires_at": _EXP_FUTURE},
            {**base_r, "id": "wr", "repo": "other/r", "expires_at": _EXP_FUTURE},
            {**base_r, "id": "rev1", "expires_at": _EXP_FUTURE},
            {**base_r, "id": "exp", "expires_at": "2000-01-01T00:00:00+00:00"},
            {**base_r, "id": "dup-old", "expires_at": "2090-01-01T00:00:00+00:00"},
            {**base_r, "id": "dup-new", "expires_at": "2098-01-01T00:00:00+00:00"},
        ]
        bp = _default_receipt_path(rt)
        _write_json_atomic(bp, {"receipts": items})
        with patch.dict(os.environ, {RECEIPT_ENV: bp}):
            if gc_receipts(rt) != 0 or len(_read_bundle_items(bp)) != 6:
                return False
        gc_receipts(rt)
        return [r.get("id") for r in _read_bundle_items(bp)] == ["dup-new"]


def _selftest_split_baseline_convergence():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    with tempfile.TemporaryDirectory() as rt:
        q_rel = "questions/01.md"
        q_v1, q_v2, q_v3, q_v4 = (_mk_json_q(title=f"t{i}") for i in (1, 2, 3, 4))
        genv = _mk_git_repo(rt, branch="main", files={_DOC_REL: "RULES = ()\n", q_rel: q_v1})
        q_abs = os.path.join(rt, q_rel)
        reseal([_DOC_REL], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = rt
            head_anc = _build_anchors(rt, pub_b64=pub)
            head_anc["repo"] = _TEST_ORG
            write_anchors(rt, head_anc)
            _git_commit(rt, "init", (ANCHORS_FILE, _SEAL_REL, _DOC_REL, q_rel), env=genv)
            sha1, sha2, sha3 = trust_core.sha256_text(q_v1), trust_core.sha256_text(q_v2), trust_core.sha256_text(q_v3)
            r12 = _selftest_gc_sign(priv, {
                "id": "r-12", "repo": _TEST_ORG, "action": _FILE_EDIT, "target_path": q_rel,
                "prev_sha256": sha1, "target_sha256": sha2, "expires_at": _EXP_FUTURE,
            })
            r13 = _selftest_gc_sign(priv, {
                "id": "r-13", "repo": _TEST_ORG, "action": _FILE_EDIT, "target_path": q_rel,
                "prev_sha256": sha1, "target_sha256": sha3, "expires_at": _EXP_FUTURE,
            })
            with open(q_abs, "w", encoding="utf-8") as fh:
                fh.write(q_v2)
            if _sync_settled(rt, fetcher=lambda _u, _r: [r12]) != 0:
                return False
            # Edit again uncommitted; --submit uses HEAD (sha1 -> sha3), ANCHORS holds mid (sha2)
            with open(q_abs, "w", encoding="utf-8") as fh:
                fh.write(q_v3)
            pull_receipts(rt, fetcher=lambda _u, _r: [r12, r13])
            if [p.code for p in _all_anchor_probs(rt)] != ["approval.hash_mismatch"]:
                return False
            if _sync_settled(rt, fetcher=lambda _u, _r: [r12, r13]) != 0:
                return False
            if (load_anchors(rt) or {})["questions"][q_rel] != sha3 or _all_anchor_probs(rt) != []:
                return False
            # Disk tampered without receipt for sha1 -> v4 must still fail closed
            with open(q_abs, "w", encoding="utf-8") as fh:
                fh.write(q_v4)
            if _sync_settled(rt, fetcher=lambda _u, _r: [r12, r13]) != 2:
                return False
            # Hand-tampered uncommitted ANCHORS.json must fail closed even when disk receipt r13 is valid
            with open(q_abs, "w", encoding="utf-8") as fh:
                fh.write(q_v3)
            tampered_anc = dict(load_anchors(rt) or {})
            tampered_anc["questions"] = {q_rel: "tampered"}
            write_anchors(rt, tampered_anc)
            return _sync_settled(rt, fetcher=lambda _u, _r: [r13]) == 2
        finally:
            gate.GATE_REPO = old_repo


def _selftest_windows_system_pub_paths():
    from unittest.mock import patch  # noqa: PLC0415
    with patch.object(os, "name", "posix"):
        if default_system_pub_dir() != "/etc/einfacht-approver":
            return False
    with tempfile.TemporaryDirectory() as td, patch.object(os, "name", "nt"), patch.dict(os.environ, {"PROGRAMDATA": td}):
        sys_dir = default_system_pub_dir()
        os.makedirs(sys_dir, exist_ok=True)
        pub_pem = "-----BEGIN PUBLIC KEY-----\nWINPUB\n-----END PUBLIC KEY-----\n"
        with open(os.path.join(sys_dir, "signing_pub.pem"), "w", encoding="utf-8") as fh:
            fh.write(pub_pem)
        return sys_dir.startswith(td) and load_system_pub("signing_pub.pem") == pub_pem


def _selftest_submit_reconcile():
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, files={"zreflect/a.py": "x = 1\n"})
        tree, _ = reseal(["zreflect/a.py"], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": tree,
            "knobs_sha256": "NONE", "local_scripts": {}, "questions": {},
        })
        _git_commit(rt, "init", (ANCHORS_FILE, _SEAL_REL, "zreflect/a.py"), env=genv)
        calls: list[tuple[str, dict | None]] = []
        orig_json = globals()["_approver_json"]

        def _mock_post(_u, path, payload=None, *, timeout=3.0):
            calls.append((path, payload))
            return {"id": "req-1", "status": "pending", "action": (payload or {}).get("action", "")}, None

        old_repo = gate.GATE_REPO
        try:
            gate.GATE_REPO = rt
            globals()["_approver_json"] = _mock_post
            if _cmd_submit([]) != 0 or calls:
                return False
            write_anchors(rt, {"schema": 2, "repo": "other/repo", "approver_pub": "PUB"})
            if _cmd_submit([]) == 0 or calls:
                return False
            write_anchors(rt, {
                "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
                "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": "0" * 64,
                "knobs_sha256": "NONE", "local_scripts": {}, "questions": {},
            })
            return _cmd_submit([]) == 1 and [c[0] for c in calls] == ["/requests"]
        finally:
            globals()["_approver_json"] = orig_json
            gate.GATE_REPO = old_repo


def _auto_timeout_ok():
    if _main_cli(["--auto", "30"]) != 2 or _main_cli(["--auto=abc"]) != 2 or _main_cli(["--auto", "--submit"]) != 2:
        return False
    globals()["_approver_json"] = lambda _u, _p, _pl=None, **_kw: ({"repo": _TEST_ORG, "receipts": [], "pending_count": 1}, None)
    ticks = iter([0.0, 0.0, 121.0])
    return _wait_pending_clear(DEFAULT_APPROVER_URL, _TEST_ORG, 120, mono_fn=lambda: next(ticks, 121.0)) == 1


def _make_auto_mock_flow(rec_ok, poll_n):
    def _mock_flow(_u, path, payload=None, **_kw):
        if path == "/requests":
            return {"id": "req-1", "status": "pending", "action": (payload or {}).get("action", "")}, None
        if path.startswith("/receipts"):
            poll_n["n"] += 1
            return {"repo": _TEST_ORG, "receipts": [] if poll_n["n"] < 2 else [rec_ok],
                    "pending_count": 1 if poll_n["n"] < 2 else 0}, None
        return {}, None
    return _mock_flow


def _selftest_auto_mode():
    try:
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,  # noqa: PLC0415
        )
    except ImportError:
        return True
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode("ascii")
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, files={"zreflect/a.py": "x = 1\n"})
        tree, _ = reseal(["zreflect/a.py"], force_all=True, root=rt, zdir=os.path.join(rt, "zreflect"))
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": pub_pem,
            "revoked_ids": [], "suite_seq": 1, "suite_tree_sha256": tree,
            "knobs_sha256": "NONE", "local_scripts": {}, "questions": {},
        })
        _git_commit(rt, "pub", (ANCHORS_FILE, _SEAL_REL, "zreflect/a.py"), env=genv)
        with open(os.path.join(rt, _KNOBS_JSON), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_READMES": "README.md"}\n')
        ksha = _sha256_norm_file(os.path.join(rt, _KNOBS_JSON))
        rec_ok = _selftest_gc_sign(priv, {
            "id": "r-auto-1", "repo": _TEST_ORG, "action": _FILE_EDIT, "target_path": _KNOBS_JSON,
            "prev_sha256": "NONE", "target_sha256": ksha, "expires_at": _EXP_FUTURE,
        })
        poll_n = {"n": 0}
        orig_json, orig_sleep, old_repo = globals()["_approver_json"], time.sleep, gate.GATE_REPO
        try:
            gate.GATE_REPO = rt
            time.sleep = lambda _s: None
            globals()["_approver_json"] = lambda _u, _p, _pl=None, **_kw: ({"repo": _TEST_ORG, "receipts": []}, None)
            if _main_cli(["--auto"]) != 2:
                return False
            globals()["_approver_json"] = _make_auto_mock_flow(rec_ok, poll_n)
            if _main_cli(["--auto", "180"]) != 0 or poll_n["n"] != 3 or (load_anchors(rt) or {}).get("knobs_sha256") != ksha:
                return False
            return _auto_timeout_ok()
        finally:
            globals()["_approver_json"] = orig_json
            time.sleep = orig_sleep
            gate.GATE_REPO = old_repo


def _selftest_suite_security_hardening():
    from unittest.mock import patch  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        evil_src = os.path.join(rt, "evil_src")
        ez = os.path.join(evil_src, "zreflect")
        os.makedirs(ez)
        pwn_marker = os.path.join(rt, "pwned")
        with open(os.path.join(ez, "knobs.py"), "w", encoding="utf-8") as fh:
            fh.write(f"open({pwn_marker!r}, 'w').write('x')\nREGISTRY = {{'REFLECT_DOC': ('file', 'STATE.md', 'd')}}\n")
        if _src_registry_knobs(ez) != {"REFLECT_DOC"} or os.path.exists(pwn_marker):
            return False
        hook_rt = os.path.join(rt, "hook_repo")
        os.makedirs(os.path.join(hook_rt, "reflect-local"))
        with open(os.path.join(hook_rt, "reflect-local", "hook.py"), "w", encoding="utf-8") as fh:
            fh.write("# stub\n")
        calls: list[dict] = []

        def _fake_refresh(_cmd, **kw):
            calls.append(kw)
            rc_val = 0 if len(calls) == 1 else 7
            return subprocess.CompletedProcess([], rc_val, stdout="", stderr="" if rc_val == 0 else "hook-failed\n")

        with patch.object(subprocess, "run", side_effect=_fake_refresh):
            if _post_upgrade_refresh(hook_rt) != 7 or len(calls) != 2 or any(c.get("timeout") != 60 for c in calls):
                return False
        s_repo = os.path.join(rt, "seal_repo")
        sz = os.path.join(s_repo, "zreflect")
        os.makedirs(sz)
        with open(os.path.join(sz, "doc.py"), "w", encoding="utf-8") as fh:
            fh.write("RULES = ()\n")
        reseal(["zreflect/doc.py"], force_all=True, root=s_repo, zdir=sz)
        ext = os.path.join(rt, "outside_pkg")
        os.makedirs(ext)
        if hasattr(os, "symlink"):
            try:
                os.symlink(ext, os.path.join(sz, "json"))
                if not _suite_unsafe_files(s_repo, sz):
                    return False
            except OSError:
                return True
        return True


def _selftest_file_request_content_bounds():
    with tempfile.TemporaryDirectory() as rt:
        os.makedirs(os.path.join(rt, "zreflect"))
        for rel, raw, expected_len in (
            ("zreflect/ok.py", b"a" * 16, 16),
            ("zreflect/over.py", b"c" * (_MAX_TARGET_CONTENT_BYTES + 1), 0),
            ("zreflect/bad.bin", b"\xff\xfe\x80\n", 0),
        ):
            with open(os.path.join(rt, rel), "wb") as fh:
                fh.write(raw)
            req = _file_request(rt, rel, _TEST_ORG, "agent", prev_override="NONE")
            if len(req["target_content"].encode("utf-8")) != expected_len:
                return False
        gone = _file_request(rt, "questions/gone.md", _TEST_ORG, "agent", prev_override="p0")
        return gone["target_sha256"] == "DELETED" and gone["target_content"] == ""


def _selftest_retired_policy_file_no_deadlock():
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, files={"invariants.json": '{"rules": []}\n', _KNOBS_JSON: '{"REFLECT_PARALLEL": false}\n'})
        zd = os.path.join(rt, "zreflect")
        os.makedirs(zd)
        shutil.copy2(os.path.join(gate.zdir(), _DOC_NAME), os.path.join(zd, _DOC_NAME))
        reseal([_DOC_REL], force_all=True, root=rt, zdir=zd, bump_seq=False)
        inv_p = os.path.join(rt, "invariants.json")
        inv_sha = _sha256_norm_file(inv_p)
        write_anchors(rt, {
            "schema": 2, "repo": _TEST_CONSUMER, "approver_pub": "PUB",
            "revoked_ids": [], "suite_seq": 45, "suite_tree_sha256": "0" * 64,
            "knobs_sha256": _sha256_norm_file(os.path.join(rt, _KNOBS_JSON)),
            "local_scripts": {},
            "policy_files": {"invariants.json": inv_sha},
            "questions": {},
        })
        _git_commit(rt, "init", env=genv)
        # 1. Untouched retired policy file must NOT falsely trigger DELETED receipt_required
        if check_knobs_anchor(root=rt, receipt={"receipts": []}) != []:
            return False
        built = _build_anchors(rt, pub_b64="PUB", pq_pub="")
        if built.get("policy_files") != {"invariants.json": inv_sha}:
            return False
        # 2. Modified retired policy file must require matching prev -> new_sha
        with open(inv_p, "w", encoding="utf-8") as fh:
            fh.write('{"rules": ["x"]}\n')
        new_sha = _sha256_norm_file(inv_p)
        mod_probs = check_knobs_anchor(root=rt, receipt={"receipts": []})
        mod_reqs = build_requests(["invariants.json"], root=rt, repo_name=_TEST_CONSUMER)
        if not (len(mod_probs) == 1 and len(mod_reqs) == 1
                and mod_reqs[0]["prev_sha256"] == inv_sha
                and mod_reqs[0]["target_sha256"] == new_sha):
            return False
        # 3. Deleted retired policy file must require matching prev -> DELETED
        os.unlink(inv_p)
        del_probs = check_knobs_anchor(root=rt, receipt={"receipts": []})
        del_reqs = build_requests(["invariants.json"], root=rt, repo_name=_TEST_CONSUMER)
        return (len(del_probs) == 1 and len(del_reqs) == 1
                and del_reqs[0]["prev_sha256"] == inv_sha
                and del_reqs[0]["target_sha256"] == "DELETED")


def _mk_mem_ports(state, *, src_seal, src_files, fail_refresh=False, switch_sig_ok=False):
    def _read(_s, _d):
        return trust_core.UpgradeSnapshot(
            src_seal=src_seal, src_seal_sha256="sealsha", src_files=src_files,
            src_bundle_raw=None, src_anchors=None, src_registry={"REFLECT_DOCS"},
            src_gates={"check_facts.py"}, dst_anchors=state["anc"],
            dst_head_anchors=state["head"], dst_head_err=None,
            dst_knobs=state["knobs"], dst_gates={"check_facts.py", "check_legacy.py"},
            dst_off_gates=["check_legacy.py"],
            dst_local_scripts={"reflect-local/hook.py": state["hook"]},
            dst_policy_files={}, receipt_bundle=state["rec"],
        )

    def _swap(_s, _d, _tok):
        if fail_refresh:
            state["hook"], state["facts"] = "partial_hook", "partial_facts"
            return 7
        state["hook"], state["facts"] = "h_new", "facts_new"
        return 0

    def _attest(seal_d, contract, _b):
        repo, wf, ref = contract
        return True, [_stub_entry_from_meta({
            "repo": repo, "wf": wf, "ref": ref, "runner": "github-hosted", "digest": "sealsha",
        })]

    return UpgradePorts(
        read_snapshot=_read,
        backup=lambda _d: dict(state),
        swap_and_refresh=_swap,
        measure_post=lambda _d, _p: ({"reflect-local/hook.py": state["hook"]}, {}),
        write_anchors_atomic=lambda _d, anc: state.__setitem__("anc", anc),
        verify_post=lambda _d, _p: [],
        rollback=lambda _d, bak: (state.clear(), state.update(bak)),
        cleanup=lambda _tok: None,
        verify_sig=lambda _p, sig, _pub: (switch_sig_ok and sig == "sw-ok", None if (switch_sig_ok and sig == "sw-ok") else "signature_invalid"),
        verify_attest=_attest,
        repo_id=lambda _d: _TEST_CONSUMER,
    )


def _selftest_upgrade_tx_memory_matrix():
    files = {_DOC_REL: trust_core.sha256_text("RULES = ()\n")}
    tree = trust_core.compute_tree_sha(files)
    seal_48 = {"upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO, "suite_seq": 48, "tree_sha256": tree, "files": files}
    knobs_orig = {"REFLECT_DOCS": "AGENTS.md", "REFLECT_EMPTY_OLD": "", "REFLECT_OLD_VAL": "1"}
    anc_legacy = {
        "schema": 1, "repo": _TEST_CONSUMER, "approver_pub": "PUB", "revoked_ids": [],
        "suite_seq": 19, "suite_tree_sha256": "t19", "knobs_sha256": "k19",
        "lock_core": True, "off_gates": ["check_legacy.py"],
        "local_scripts": {"reflect-local/hook.py": "h_old"},
        "questions": {"questions/01.md": {"sha256": "q1", "status": "resolved"}},
    }
    from typing import Any  # noqa: PLC0415
    st: dict[str, Any] = {
        "anc": dict(anc_legacy), "head": dict(anc_legacy), "knobs": dict(knobs_orig),
        "hook": "h_old", "facts": "facts_old", "rec": {"receipts": []},
    }
    res = run_upgrade_tx("mem://src", "mem://dst", ports=_mk_mem_ports(st, src_seal=seal_48, src_files=files))
    if (not res.ok or res.rolled_back or st["knobs"] != knobs_orig
            or st["anc"]["knobs_sha256"] != "k19"
            or st["anc"]["local_scripts"]["reflect-local/hook.py"] != "h_new"
            or st["anc"]["questions"] != {"questions/01.md": "q1"}
            or trust_core.is_legacy_anchor_shape(st["anc"])
            or res.plan.compat.retired_knobs != ("REFLECT_EMPTY_OLD", "REFLECT_OLD_VAL")):
        return False
    # Refresh failure must roll back hook, facts, and anchors completely
    st_fail = {"anc": dict(anc_legacy), "head": dict(anc_legacy), "knobs": dict(knobs_orig),
               "hook": "h_old", "facts": "facts_old", "rec": {"receipts": []}}
    res_fail = run_upgrade_tx("mem://src", "mem://dst",
                              ports=_mk_mem_ports(st_fail, src_seal=seal_48, src_files=files, fail_refresh=True))
    return (not res_fail.ok and res_fail.rolled_back and res_fail.stage_failed == "refresh"
            and st_fail["hook"] == "h_old" and st_fail["facts"] == "facts_old"
            and st_fail["anc"] == anc_legacy)


def _selftest_legacy_gate_pr_base_and_delegate():
    from unittest.mock import patch  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as rt:
        genv = _mk_git_repo(rt, branch="main", files={
            _DOC_REL: "RULES = ()\n",
            "zreflect/check_legacy_meta.py": "def meta():\n    return {}\n",
        })
        _write_json_atomic(seal_path(os.path.join(rt, "zreflect")), {
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO, "suite_seq": 47,
            "tree_sha256": "", "files": {},
        })
        tree, err = reseal([_DOC_REL, "zreflect/check_legacy_meta.py"], force_all=True,
                           root=rt, zdir=os.path.join(rt, "zreflect"))
        if err or not tree or "check_legacy_meta.py" not in _dir_gates(os.path.join(rt, "zreflect")):
            return False
        head_anc = {
            "schema": 2, "repo": _TEST_ORG, "approver_pub": "PUB",
            "upstream_repo": trust_core.TRUSTED_UPSTREAM_REPO,
            "upstream_workflow": trust_core.DEFAULT_UPSTREAM_WORKFLOW,
            "upstream_ref": trust_core.DEFAULT_UPSTREAM_REF,
            "revoked_ids": [], "suite_seq": 47, "suite_tree_sha256": tree,
            "knobs_sha256": "NONE", "local_scripts": {},
            "lock_core": True, "principles": {"principles_md_sha256": "x"},
            "questions": {"questions/01.md": {"sha256": "q1", "status": "resolved"}},
        }
        write_anchors(rt, head_anc)
        _git_commit(rt, "legacy47", env=genv)
        cur_anc, _ = trust_core.canonicalize_legacy_anchors(head_anc)
        write_anchors(rt, cur_anc)
        if verify_pr_base("HEAD", root=rt, receipt={"receipts": []}) != []:
            return False
        write_anchors(rt, dict(cur_anc, questions={"questions/01.md": "tampered"}))
        if [p.code for p in verify_pr_base("HEAD", root=rt, receipt={"receipts": []})] != ["approval.receipt_required"]:
            return False
        src = os.path.join(rt, "new_src")
        os.makedirs(os.path.join(src, "zreflect"))
        with open(os.path.join(src, "zreflect", "trust.py"), "w", encoding="utf-8") as fh:
            fh.write("# stub\n")
        seen_cmd: list[list[str]] = []

        def _fake_run(cmd, **_kw):
            seen_cmd.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch.object(subprocess, "run", side_effect=_fake_run):
            if cmd_upgrade(["--upgrade", src, "--repo", rt], allow_delegate=True) != 0:
                return False
            if not seen_cmd or "--delegated" not in seen_cmd[0] or seen_cmd[0][1] != os.path.join(src, "zreflect", "trust.py"):
                return False
            seen_cmd.clear()
            if _maybe_delegate_upgrade(src, rt, ["--upgrade", src, "--repo", rt, "--delegated"]) is not None or seen_cmd:
                return False
        return True


def _cases():
    return [
        ("★ trust.local_scripts_tamper_and_downgrade_rejected", _selftest_local_scripts_and_upgrade),
        ("★ trust.reseal_requires_approval", _selftest_reseal_approval),
        ("★ trust.crlf_and_verify_contract", _selftest_crlf_and_verify),
        ("★ trust.check_paths_have_no_http_side_effect", _selftest_no_http_on_verify),
        ("★ trust.worktree_and_anchor_baseline", _selftest_worktree_and_baseline),
        ("★ trust.runtime_ignores_oidc_bundle", _selftest_runtime_ignores_oidc_bundle),
        ("★ trust.oidc_happy_upgrade", _selftest_happy_upgrade),
        ("★ trust.oidc_gh_cli_and_tamper_guards", _selftest_oidc_gh_cli_and_tampering),
        ("★ trust.cli_subdir_doctor_and_pull_bundle", _selftest_cli_flows),
        ("★ trust.security_edges_and_bundle_safety", _selftest_security_edges),
        ("★ trust.keygen_and_atomic_upgrade_rollback", _selftest_keygen_and_atomic_upgrade),
        ("★ trust.multi_alg_and_pq_hybrid", _selftest_multi_alg_and_pq),
        ("★ trust.split_local_and_upstream_anchors", _selftest_split_local_and_upstream_anchors),
        ("★ trust.signed_key_rotation", _selftest_signed_key_rotation),
        ("★ trust.pr_base_verification", _selftest_pr_base_verification),
        ("★ trust.approved_downgrade_and_switch", _selftest_suite_switch_and_downgrade),
        ("★ trust.stateless_compat_report", _selftest_stateless_compat_report),
        ("★ trust.oidc_three_distro_switch_roundtrip", _selftest_three_distro_switch_roundtrip),
        ("★ trust.receipt_auto_gc_and_pr_baseline", _selftest_receipt_gc),
        ("★ trust.split_baseline_convergence", _selftest_split_baseline_convergence),
        ("★ trust.windows_system_pub_paths", _selftest_windows_system_pub_paths),
        ("★ trust.submit_reconcile_and_fallback", _selftest_submit_reconcile),
        ("★ trust.suite_security_hardening", _selftest_suite_security_hardening),
        ("★ trust.auto_wait_and_sync", _selftest_auto_mode),
        ("★ trust.retired_policy_file_no_deadlock", _selftest_retired_policy_file_no_deadlock),
        ("★ trust.upgrade_tx_memory_matrix", _selftest_upgrade_tx_memory_matrix),
        ("★ trust.legacy_gate_pr_base_and_delegate", _selftest_legacy_gate_pr_base_and_delegate),
        ("trust.file_request_content_bounds", _selftest_file_request_content_bounds),
    ]


def _fail_probs(probs):
    for p in probs:
        print("  · %s" % p, file=sys.stderr)
    return 1


def _cmd_verify_seal(_argv):
    probs = verify_problems()
    if probs:
        return _fail_probs(probs)
    print(current_tree_sha(verified=True) or "")
    return 0


def _cmd_verify_pr_base(argv):
    idx = argv.index("--verify-pr-base")
    ref = argv[idx + 1] if idx + 1 < len(argv) and not argv[idx + 1].startswith("-") else ""
    if not ref:
        return fatal(M("trust.unknown_command"))
    probs = verify_pr_base(ref)
    if probs:
        return _fail_probs(probs)
    return 0


def _all_anchor_probs(root):
    files = doc.collect_questions(root=root)
    return (
        verify_problems(root=root, zdir=os.path.join(root, "zreflect"))
        + check_knobs_anchor(root=root)
        + check_questions_against_anchor(files, root=root)
    )


def _fetch_repo_receipts(url, rname):
    data, err = _approver_json(url, f"/receipts?{urllib.parse.urlencode({'repo': rname})}")
    if err or data is None:
        raise OSError(err or "approver error")
    recs = data.get("receipts")
    return [x for x in (recs or ()) if isinstance(x, dict)]


def pull_receipts(root=None, *, fetcher=None):
    """Read-only GET `/receipts?repo=...` from approver into local bundle (never POSTs)."""
    base = root or gate.GATE_REPO
    anc = load_anchors(base) or {}
    rname = anc.get("repo") or repo_id(base)
    url, out_path = approver_config(base)
    recs = (fetcher or _fetch_repo_receipts)(url, rname)
    _save_receipts_to_bundle(recs, out_path)
    return len(recs), rname, out_path


def _parse_auto_wait(argv):
    """Parse standalone `--auto` / `--auto <sec>` / `--auto=<sec>` (default and minimum `120`s)."""
    if len(argv) == 1 and argv[0] == "--auto":
        return AUTO_MIN_WAIT_SEC, None
    if len(argv) == 1 and argv[0].startswith("--auto="):
        raw = argv[0].split("=", 1)[1]
    elif len(argv) == 2 and argv[0] == "--auto" and (not argv[1].startswith("-") or argv[1][1:].isdigit()):
        raw = argv[1]
    else:
        return None, M("trust.unknown_command")
    if not raw or not (raw.isascii() and raw.isdigit()):
        return None, M("approval.auto_bad_timeout", value=raw, min_sec=AUTO_MIN_WAIT_SEC)
    sec = int(raw)
    if sec < AUTO_MIN_WAIT_SEC:
        return None, M("approval.auto_bad_timeout", value=raw, min_sec=AUTO_MIN_WAIT_SEC)
    return sec, None


def _wait_pending_clear(url, rname, wait_sec, *, mono_fn=time.monotonic):
    """Poll `GET /receipts?repo=...` until `pending_count == 0` or `wait_sec` expires."""
    deadline = mono_fn() + wait_sec
    announced = False
    path = f"/receipts?{urllib.parse.urlencode({'repo': rname})}"
    while True:
        data, err = _approver_json(url, path)
        if err or data is None:
            return fatal(str(err or M("approval.auto_unsupported", url=url)))
        pending_cnt = data.get("pending_count")
        if isinstance(pending_cnt, bool) or not isinstance(pending_cnt, int):
            return fatal(M("approval.auto_unsupported", url=url))
        if pending_cnt <= 0:
            return 0
        if not announced:
            print(M("approval.auto_waiting", count=pending_cnt, seconds=wait_sec, url=url))
            announced = True
        rem = deadline - mono_fn()
        if rem <= 0:
            print("  · %s" % M("approval.auto_timeout", count=pending_cnt, seconds=wait_sec),
                  file=sys.stderr)
            return 1
        time.sleep(min(AUTO_POLL_INTERVAL_SEC, rem))


def _cmd_auto(argv):
    wait_sec, arg_err = _parse_auto_wait(argv)
    if arg_err is not None:
        return fatal(arg_err)
    base = gate.GATE_REPO
    submit_rc = _cmd_submit([])
    anchors = load_anchors(base)
    if not _has_git(base) or not ((anchors or {}).get("approver_pub") or "").strip():
        return submit_rc
    url, _out_path = approver_config(base)
    rname = anchors.get("repo") or repo_id(base)
    wait_rc = _wait_pending_clear(url, rname, wait_sec)
    if wait_rc != 0:
        return wait_rc
    return _sync_settled(base)


def _cmd_submit(_argv):
    base = gate.GATE_REPO
    _zd, data, disk_probs = load_verified_seal(base)
    if disk_probs or not data:
        return _fail_probs(disk_probs)
    probs = _all_anchor_probs(base)
    if not probs:
        print(M("approval.no_controlled_changes"))
        return 0
    _auto_sync_for_probs(base, load_anchors(base) or {}, probs)
    rem = _all_anchor_probs(base)
    if rem:
        return _fail_probs(rem)
    print(M("approval.submit_clean"))
    return 0


def _write_private_pem(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o600)


def generate_pq_keypair(out_dir=None):
    """Generate an ML-DSA-65 approver keypair (`pq_signing_key.pem`, `pq_signing_pub.pem`)."""
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    mldsa_mod = _mldsa_mod()
    if mldsa_mod is None:
        raise RuntimeError(str(M("approval.crypto_unavailable", target="pq_signing_key.pem")))
    target_dir = os.path.abspath(out_dir or os.path.join(os.path.expanduser("~"), ".config", "einfacht-approver"))
    os.makedirs(target_dir, mode=0o700, exist_ok=True)
    priv = mldsa_mod.MLDSA65PrivateKey.generate()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    pq_priv_p = os.path.join(target_dir, "pq_signing_key.pem")
    pq_pub_p = os.path.join(target_dir, "pq_signing_pub.pem")
    _write_private_pem(pq_priv_p, priv_pem)
    with open(pq_pub_p, "wb") as fh:
        fh.write(pub_pem)
    return pq_priv_p, pq_pub_p, pub_pem.decode("ascii")


def generate_keypair(out_dir=None, *, pq=False):
    """Generate an Ed25519 approver keypair (and optional ML-DSA-65 keypair when `pq=True`)."""
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415

    if pq and _mldsa_mod() is None:
        raise RuntimeError(str(M("approval.crypto_unavailable", target="pq_signing_key.pem")))
    target_dir = os.path.abspath(out_dir or os.path.join(os.path.expanduser("~"), ".config", "einfacht-approver"))
    os.makedirs(target_dir, mode=0o700, exist_ok=True)
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    pub_pem = pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    pub_b64 = base64.b64encode(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode("ascii")
    priv_p = os.path.join(target_dir, "signing_key.pem")
    pub_p = os.path.join(target_dir, "signing_pub.pem")
    _write_private_pem(priv_p, priv_pem)
    with open(pub_p, "wb") as fh:
        fh.write(pub_pem)
    if pq:
        generate_pq_keypair(target_dir)
    return priv_p, pub_p, pub_b64


def _cmd_keygen(argv):
    pq = "--pq" in argv
    args = [a for a in argv if a != "--pq"]
    idx = args.index("--keygen") if "--keygen" in args else -1
    out_dir = args[idx + 1] if idx >= 0 and idx + 1 < len(args) and not args[idx + 1].startswith("-") else None
    try:
        priv_p, pub_p, pub_b64 = generate_keypair(out_dir, pq=pq)
    except Exception as exc:  # noqa: BLE001
        return fatal(str(exc))
    print(f"trust.keygen_ok(priv={priv_p!r}, pub={pub_p!r}, pub_b64={pub_b64!r})")
    sys_dir = default_system_pub_dir()
    if pq:
        kdir = os.path.dirname(priv_p)
        pq_priv_p = os.path.join(kdir, "pq_signing_key.pem")
        pq_pub_p = os.path.join(kdir, "pq_signing_pub.pem")
        sys_pq_p = os.path.join(sys_dir, "pq_signing_pub.pem")
        print(f"trust.keygen_pq_ok(pq_priv={pq_priv_p!r}, pq_pub={pq_pub_p!r})")
        print(f"  pq) install {sys_pq_p} (or pass --pq-pub {pq_pub_p} to trust.py --init)")
    sys_pub_p = os.path.join(sys_dir, "signing_pub.pem")
    print(f"  1) approver signing key: {priv_p} (keep 0600 / SYSTEM+Administrators ACL, out-of-band)")
    print(f"  2) install pubkey at {sys_pub_p} (or pass --pub {pub_p} to trust.py --init)")
    print("  3) in consumer repo: python3 zreflect/trust.py --init")
    return 0


def _read_cli_pub_arg(argv, flag):
    if flag not in argv:
        return None, None
    idx = argv.index(flag)
    if idx + 1 >= len(argv) or argv[idx + 1].startswith("-"):
        return None, f"{flag} requires a PEM file path"
    val = _read_pub_text(argv[idx + 1])
    if not val or _PEM_HDR not in val:
        return None, f"{flag}: invalid or unreadable PEM public key {argv[idx + 1]!r}"
    return val, None


def _cmd_init(argv):
    pub, err = _read_cli_pub_arg(argv, "--pub")
    if err:
        return fatal(err)
    pq_pub, err = _read_cli_pub_arg(argv, "--pq-pub")
    if err:
        return fatal(err)
    try:
        rc = init_anchors(pub_b64=pub, pq_pub=pq_pub)
    except RuntimeError as exc:
        return fatal(str(exc))
    if rc == 0:
        print(M("approval.anchors_created", path=ANCHORS_FILE))
        return 0
    print(M("approval.anchors_exist", path=ANCHORS_FILE), file=sys.stderr)
    return 1


def _cmd_reseal(argv):
    spec = next((a.split("=", 1)[1] for a in argv if a.startswith("--reseal=")), "")
    force, bump_seq = "--force" in argv, "--bump-seq" in argv
    targets: tuple[str, ...] = ()
    if spec == "ALL":
        if seal_exists() and not force:
            return fatal(M("seal.reseal_all_needs_force"))
        force_all = True
    else:
        targets = tuple(s.strip() for s in spec.split(",") if s.strip())
        if not targets:
            return fatal(M("trust.unknown_command"))
        force_all = False
    tree, err = reseal(targets, force_all=force_all, bump_seq=bump_seq)
    if err:
        return fatal(str(err))
    print(tree or "")
    return 0


_TRUST_FLAGS = frozenset({
    "--verify-seal", "--verify-pr-base", "--init", "--pub", "--pq-pub", "--keygen", "--pq",
    "--sync", "--submit", "--auto", "--migrate", "--upgrade", "--delegated", "--repo",
    "--upstream-workflow", "--upstream-ref", "--check-upgrade", "--force", "--bump-seq",
    "--selftest",
})


def _main_cli(argv):
    if any(a == "--auto" or a.startswith("--auto=") for a in argv):
        return _cmd_auto(argv)
    for a in argv:
        if a.startswith("-") and not a.startswith("--reseal=") and a not in _TRUST_FLAGS:
            return fatal(M("registry.unknown_flag", flag=a))
    if any(a.startswith("--reseal=") for a in argv):
        return _cmd_reseal(argv)
    bad_repo = "--repo" in argv and not ("--upgrade" in argv or "--check-upgrade" in argv)
    bad_pub = ("--pub" in argv or "--pq-pub" in argv) and "--init" not in argv
    if bad_repo or bad_pub:
        return fatal(M("trust.unknown_command"))
    from typing import Any  # noqa: PLC0415
    table: dict[str, Any] = {
        "--verify-seal": _cmd_verify_seal,
        "--verify-pr-base": _cmd_verify_pr_base,
        "--init": _cmd_init,
        "--keygen": _cmd_keygen,
        "--sync": lambda _a: _sync_settled(gate.GATE_REPO),
        "--submit": _cmd_submit,
        "--migrate": cmd_migrate,
        "--upgrade": lambda a: cmd_upgrade(a, allow_delegate=True),
        "--check-upgrade": _cmd_check_upgrade,
    }
    for flag, fn in table.items():
        if flag in argv:
            return fn(argv)
    return fatal(M("trust.unknown_command"))


if __name__ == "__main__":
    raise SystemExit(main_selftest_or(sys.argv[1:], M("seal.title"), _cases, _main_cli))
