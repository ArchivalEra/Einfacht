#!/usr/bin/env python3
"""Pure Layer-2 trust logic: canonical hashing, 4-law anchor migration, and offline receipt/seal evaluation."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone

import steps
from i18n import M, fatal, main_selftest_or

ANCHOR_SCHEMA = 2
SEAL_SCHEMA = 1
ANCHORS_FILE = "ANCHORS.json"
_KNOBS_JSON = "knobs.json"
_SEAL_TARGET = "zreflect/SEAL.json"
_SUITE_ATTEST = "suite.attest"
FILE_EDIT_ACTION = "file.edit"
KEY_ROTATE_ACTION = "key.rotate"
SUITE_SWITCH_ACTION = "suite.switch"
ACTIVE_RECEIPT_ACTIONS = frozenset({
    FILE_EDIT_ACTION,
    KEY_ROTATE_ACTION,
    SUITE_SWITCH_ACTION,
})
_NON_DELEGABLE_ACTIONS = (KEY_ROTATE_ACTION, SUITE_SWITCH_ACTION)
CONTROLLED_FILES = frozenset({_KNOBS_JSON, steps.STEPS_FILE})
POLICY_KNOBS = ("REFLECT_SECRETS", "REFLECT_DOCTOR", "REFLECT_RUFF")
TRUSTED_UPSTREAM_REPO = "ArchivalEra/Einfacht"
DEFAULT_UPSTREAM_WORKFLOW = f"{TRUSTED_UPSTREAM_REPO}/.github/workflows/attest-suite.yml"
DEFAULT_UPSTREAM_REF = "refs/heads/main"
ATTEST_BUNDLE_NAME = "SUITE.sig.jsonl"
_SIG_FIELDS = frozenset({"sig", "pq_sig"})
_CANONICAL_ANCHOR_KEYS = frozenset({
    "schema", "repo", "approver_pub", "pq_pub", "revoked_ids",
    "suite_seq", "suite_tree_sha256", "knobs_sha256", "local_scripts",
    "policy_files", "questions", "upstream_repo", "upstream_workflow", "upstream_ref",
})
_BASE_MIGRATE_KEYS = _CANONICAL_ANCHOR_KEYS - {
    "schema", "revoked_ids", "suite_tree_sha256", "knobs_sha256",
    "local_scripts", "policy_files", "questions",
}
_LEGACY_TOP_KEYS = frozenset({"lock_core", "off_gates", "questions_dir", "principles"})


def sha256_bytes(data):
    """Hex SHA-256 of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    """Hex SHA-256 of UTF-8 text."""
    return sha256_bytes((text or "").encode("utf-8"))


def canonical_json(obj):
    """Deterministic UTF-8 JSON bytes for signing and hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def receipt_body(receipt):
    """Extract the signed payload dict from an envelope or flat receipt."""
    if not isinstance(receipt, dict):
        return {}
    return receipt["payload"] if isinstance(receipt.get("payload"), dict) else receipt


def canonical_payload(receipt):
    """Return canonical bytes of the signed payload inside `receipt`."""
    if isinstance(receipt.get("payload"), dict):
        return canonical_json(receipt["payload"])
    return canonical_json({k: v for k, v in receipt.items() if k not in _SIG_FIELDS})


def compute_tree_sha(files_map):
    """Compute canonical `tree_sha256` from `{relpath: sha256}`."""
    return sha256_bytes(canonical_json(files_map or {}))


def safe_int(val, default=0):
    """Parse strict integer or return `None` when malformed."""
    if isinstance(val, (bool, float)):
        return None
    try:
        return int(default if val is None else val)
    except (TypeError, ValueError):
        return None


def parse_iso(ts):
    """Parse ISO-8601 string or numeric timestamp into UTC `datetime` (or `None`)."""
    if isinstance(ts, (int, float)):
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OverflowError, OSError):
            return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _receipt_items(receipt):
    if isinstance(receipt, dict) and isinstance(receipt.get("receipts"), list):
        return True, receipt["receipts"]
    if isinstance(receipt, list):
        return True, receipt
    return False, []


def _candidate_tier(item, *, repo_name, action, target, prev_sha256, target_sha256):
    if not isinstance(item, dict):
        return None
    body = receipt_body(item)
    if (body.get("action") != action
            or (body.get("target") or body.get("target_path")) != target
            or body.get("target_sha256") != target_sha256):
        return None
    if repo_name is not None and body.get("repo") != repo_name:
        return 2
    if prev_sha256 is not None and body.get("prev_sha256") != prev_sha256:
        return 1
    return 0


def upstream_static_contract(anchors, *, default_repo=TRUSTED_UPSTREAM_REPO,
                             default_workflow=None, default_ref=DEFAULT_UPSTREAM_REF):
    """Return `(upstream_repo, upstream_workflow, upstream_ref)` for v2 OIDC static attestation."""
    if isinstance(anchors, (tuple, list)) and len(anchors) == 3:
        anc = {"upstream_repo": anchors[0], "upstream_workflow": anchors[1], "upstream_ref": anchors[2]}
    else:
        anc = anchors if isinstance(anchors, dict) else {}
    up_repo = str(anc.get("upstream_repo") or default_repo or TRUSTED_UPSTREAM_REPO)
    up_workflow = str(
        anc.get("upstream_workflow")
        or default_workflow
        or f"{up_repo}/.github/workflows/attest-suite.yml"
    )
    up_ref = str(anc.get("upstream_ref") or default_ref or DEFAULT_UPSTREAM_REF)
    return up_repo, up_workflow, up_ref


def _is_valid_revoked_ids(val):
    return val is None or (isinstance(val, list) and all(isinstance(x, str) for x in val))


def is_revoked(body, revoked_ids):
    """Return revoked `id` or `delegation_id` matched in `revoked_ids`, else `None`."""
    rid = str(body.get("id") or body.get("receipt_id") or "")
    did = str(body.get("delegation_id") or "")
    if isinstance(revoked_ids, (str, bytes)) or not isinstance(revoked_ids, (list, tuple, set, frozenset)):
        return None
    rev_set = {x for x in revoked_ids if isinstance(x, str)}
    if (rid and rid in rev_set) or (did and did in rev_set):
        return did or rid
    return None


def _verify_envelope_meta(rec, *, repo_name, action, target, pub_b64, revoked_ids, now):
    if not isinstance(rec, dict) or not pub_b64:
        return None, [M("approval.receipt_required", action=action, target=target)]
    body = receipt_body(rec)
    rev_hit = is_revoked(body, revoked_ids)
    if rev_hit is not None:
        return None, [M("approval.revoked", id=rev_hit)]
    rid = str(body.get("id") or body.get("receipt_id") or "")
    exp = parse_iso(body.get("expires_at"))
    if exp is None or exp <= (now or datetime.now(timezone.utc)):
        return None, [M("approval.expired", id=rid)]
    if (body.get("repo") != repo_name
            or body.get("action") != action
            or (body.get("target") or body.get("target_path")) != target):
        return None, [M("approval.scope_mismatch", action=action, target=target)]
    if action in _NON_DELEGABLE_ACTIONS and body.get("delegation_id"):
        return None, [M("approval.scope_mismatch", action=action, target=target)]
    return body, []


def _verify_one_sig(payload_bytes, sig_b64, pub_key, *, target, verify_sig_fn):
    if verify_sig_fn is None:
        return [M("approval.crypto_unavailable", target=target)]
    ok, err = verify_sig_fn(payload_bytes, str(sig_b64 or ""), pub_key)
    if ok:
        return []
    if err == "crypto_unavailable":
        return [M("approval.crypto_unavailable", target=target)]
    return [M("approval.signature_invalid", target=target)]


def _verify_single_receipt(rec, *, repo_name, action, target, prev_sha256, target_sha256,
                           pub_b64, pq_pub=None, revoked_ids=(), now=None, verify_sig_fn=None):
    body, probs = _verify_envelope_meta(
        rec, repo_name=repo_name, action=action, target=target,
        pub_b64=pub_b64, revoked_ids=revoked_ids, now=now)
    if probs or body is None:
        return probs
    if body.get("prev_sha256") != prev_sha256 or body.get("target_sha256") != target_sha256:
        return [M("approval.hash_mismatch", target=target)]
    payload = canonical_payload(rec)
    sig_probs = _verify_one_sig(payload, rec.get("sig"), pub_b64, target=target, verify_sig_fn=verify_sig_fn)
    if sig_probs or not pq_pub:
        return sig_probs
    return _verify_one_sig(payload, rec.get("pq_sig"), pq_pub, target=target, verify_sig_fn=verify_sig_fn)


def verify_receipt(receipt, *, repo_name, action, target, prev_sha256, target_sha256,
                   pub_b64, pq_pub=None, revoked_ids=(), now=None, verify_sig_fn=None):
    """Verify an approval receipt purely via `verify_sig_fn(payload, sig_b64, pub_b64)` (plus optional `pq_pub`)."""
    is_bundle, items = _receipt_items(receipt)
    if not is_bundle:
        return _verify_single_receipt(
            receipt, repo_name=repo_name, action=action, target=target,
            prev_sha256=prev_sha256, target_sha256=target_sha256,
            pub_b64=pub_b64, pq_pub=pq_pub, revoked_ids=revoked_ids, now=now, verify_sig_fn=verify_sig_fn,
        )
    tiered = sorted(
        ((t, item) for item in items
         if (t := _candidate_tier(
             item, repo_name=repo_name, action=action, target=target,
             prev_sha256=prev_sha256, target_sha256=target_sha256,
         )) is not None),
        key=lambda pair: pair[0],
    )
    first_err = None
    for _tier, item in tiered:
        probs = _verify_single_receipt(
            item, repo_name=repo_name, action=action, target=target,
            prev_sha256=prev_sha256, target_sha256=target_sha256,
            pub_b64=pub_b64, pq_pub=pq_pub, revoked_ids=revoked_ids, now=now, verify_sig_fn=verify_sig_fn,
        )
        if not probs:
            return []
        first_err = first_err or probs
    return first_err or [M("approval.receipt_required", action=action, target=target)]


def _workflow_matches(got_val, exp_workflow, exp_ref):
    norm_exp = (exp_workflow or "").removeprefix("https://").removeprefix("http://").removeprefix("github.com/").lstrip("/")
    norm_got = (got_val or "").removeprefix("https://").removeprefix("http://").removeprefix("github.com/").lstrip("/")
    wf_part, _, ref_part = norm_got.partition("@")
    return wf_part == norm_exp and ((not ref_part) or (ref_part == exp_ref))


def _attest_cert_probs(cert, exp_repo, exp_wf, exp_ref, target):
    if not isinstance(cert, dict) or not cert:
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    runner = cert.get("RunnerEnvironment")
    src_repo = cert.get("SourceRepository")
    src_ref = cert.get("SourceRepositoryRef")
    signer_uri = cert.get("BuildSignerURI") or cert.get("SubjectAlternativeName")
    if (not isinstance(runner, str) or runner.strip().lower() != "github-hosted"
            or not isinstance(src_repo, str) or not src_repo or src_repo != exp_repo
            or not isinstance(src_ref, str) or not src_ref or src_ref != exp_ref
            or not isinstance(signer_uri, str) or not signer_uri.strip()
            or not _workflow_matches(signer_uri.strip(), exp_wf, exp_ref)):
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    return []


def _attest_stmt_probs(stmt, seal_sha256, target):
    if not isinstance(stmt, dict) or not stmt:
        return [M("approval.hash_mismatch", target=target)]
    ptype = stmt.get("predicateType")
    if ptype and not str(ptype).startswith("https://slsa.dev/provenance/"):
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    subjects = stmt.get("subject")
    if not isinstance(subjects, list) or not subjects:
        return [M("approval.hash_mismatch", target=target)]
    if not isinstance(seal_sha256, str) or not seal_sha256:
        return [M("approval.hash_mismatch", target=target)]
    digests = {((s.get("digest") or {}).get("sha256") if isinstance(s, dict) else None) for s in subjects}
    if seal_sha256 not in digests:
        return [M("approval.hash_mismatch", target=target)]
    return []


def _parse_json_lines(text):
    items = []
    for ln in text.splitlines():
        if ln.strip():
            try:
                items.append(json.loads(ln))
            except ValueError:
                return []
    return [x for x in items if isinstance(x, dict)]


def parse_attest_entries(raw):
    """Normalize JSON array / JSONL text or list of entry dicts."""
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if not isinstance(raw, str):
        return []
    stripped = raw.strip()
    if not stripped:
        return []
    try:
        data = json.loads(stripped)
    except ValueError:
        return _parse_json_lines(stripped)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return [data] if isinstance(data, dict) else []


def _attest_error_probs(reason, target):
    msg_map = {
        "crypto_unavailable": M("approval.crypto_unavailable", target=target),
        "gh_unavailable": M("approval.crypto_unavailable", target=target),
        "receipt_required": M("approval.receipt_required", action=_SUITE_ATTEST, target=target),
        "attestation_missing": M("approval.receipt_required", action=_SUITE_ATTEST, target=target),
        "scope_mismatch": M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target),
        "hash_mismatch": M("approval.hash_mismatch", target=target),
    }
    return [msg_map.get(str(reason or ""), M("approval.signature_invalid", target=target))]


def verify_suite_attestation(seal_data, contract, *, bundle_data=None, verify_attest_fn=None, seal_sha256=None):
    """Verify v2 OIDC SLSA provenance against `SEAL.json` and pinned `(repo, workflow, ref)` contract."""
    target = _SEAL_TARGET
    if not isinstance(seal_data, dict) or not isinstance(seal_data.get("files"), dict):
        return [M("approval.receipt_required", action=_SUITE_ATTEST, target=target)]
    if compute_tree_sha(seal_data["files"]) != seal_data.get("tree_sha256"):
        return [M("approval.hash_mismatch", target=target)]
    exp_repo, exp_wf, exp_ref = upstream_static_contract(contract)
    if seal_data.get("upstream_repo") and seal_data.get("upstream_repo") != exp_repo:
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    if verify_attest_fn is None:
        return [M("approval.crypto_unavailable", target=target)]
    ok, verified_out = verify_attest_fn(seal_data, (exp_repo, exp_wf, exp_ref), bundle_data)
    if not ok:
        return _attest_error_probs(verified_out, target)
    first_probs = None
    for entry in parse_attest_entries(verified_out):
        vr = entry.get("verificationResult") if isinstance(entry.get("verificationResult"), dict) else entry
        cert = ((vr.get("signature") or {}).get("certificate") or {}) if isinstance(vr.get("signature"), dict) else {}
        probs = _attest_cert_probs(cert, exp_repo, exp_wf, exp_ref, target) or _attest_stmt_probs(
            vr.get("statement"), seal_sha256, target,
        )
        if not probs:
            return []
        first_probs = first_probs or probs
    return first_probs or [M("approval.signature_invalid", target=target)]


def suite_switch_digest(upstream_repo, suite_seq, tree_sha256,
                        upstream_workflow=None, upstream_ref=None):
    """Canonical sha256 binding `(upstream_repo, upstream_workflow, upstream_ref, suite_seq, tree_sha256)`."""
    up_repo, up_wf, up_ref = upstream_static_contract({
        "upstream_repo": upstream_repo,
        "upstream_workflow": upstream_workflow,
        "upstream_ref": upstream_ref,
    })
    seq = safe_int(suite_seq, 0)
    return sha256_bytes(canonical_json({
        "upstream_repo": up_repo,
        "upstream_workflow": up_wf,
        "upstream_ref": up_ref,
        "suite_seq": 0 if seq is None else seq,
        "tree_sha256": str(tree_sha256 or ""),
    }))


def _is_valid_hash_map(val):
    return isinstance(val, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in val.items())


def _is_legacy_top_key(key):
    return isinstance(key, str) and (key in _LEGACY_TOP_KEYS or (key.startswith("upstream_") and key.endswith("_pub")))


def legacy_anchor_fields(raw):
    """Return sorted list of pre-v2/pre-seq48 shape markers present in `raw`."""
    if not isinstance(raw, dict):
        return []
    found = [k for k in raw if _is_legacy_top_key(k)]
    sc = raw.get("schema", 1)
    if "schema" not in raw or (isinstance(sc, int) and not isinstance(sc, bool) and sc < ANCHOR_SCHEMA):
        found.append("schema<2")
    qs = raw.get("questions")
    if isinstance(qs, dict) and any(isinstance(v, dict) for v in qs.values()):
        found.append("questions:dict")
    return sorted(set(found))


def is_legacy_anchor_shape(raw):
    """True iff `raw` is a dict carrying any known historical anchor shape (seq 1..48)."""
    return bool(legacy_anchor_fields(raw))


def _migrate_questions(raw_questions):
    if raw_questions is None:
        return {}, []
    if not isinstance(raw_questions, dict):
        return None, [M("approval.anchors_broken")]
    out = {}
    for k, v in sorted(raw_questions.items()):
        sha = v.get("sha256") if isinstance(v, dict) else v
        if not isinstance(k, str) or not k or not isinstance(sha, str) or not sha:
            return None, [M("approval.anchors_broken")]
        out[k] = sha
    return out, []


def _migrated_upstream_fields(raw, upstream_repo, upstream_workflow, upstream_ref, allow_switch):
    if allow_switch:
        up_repo = upstream_repo if upstream_repo is not None else raw.get("upstream_repo")
        switched_repo = upstream_repo is not None and upstream_repo != raw.get("upstream_repo")
        up_wf = upstream_workflow if upstream_workflow is not None else (
            f"{up_repo}/.github/workflows/attest-suite.yml" if switched_repo and up_repo else raw.get("upstream_workflow")
        )
        up_ref = upstream_ref if upstream_ref is not None else (
            DEFAULT_UPSTREAM_REF if switched_repo else raw.get("upstream_ref")
        )
        return up_repo, up_wf, up_ref
    up_repo = raw.get("upstream_repo") or upstream_repo
    same_or_new = (not raw.get("upstream_repo")) or (up_repo == upstream_repo)
    return (
        up_repo,
        raw.get("upstream_workflow") or (upstream_workflow if same_or_new else None),
        raw.get("upstream_ref") or (upstream_ref if same_or_new else None),
    )


def _validate_normalize_input(raw, *, apply_migration, local_scripts, suite_seq, allow_switch):
    if not isinstance(raw, dict) or not isinstance(raw.get("repo"), str) or not raw.get("repo"):
        return None, [M("approval.anchors_broken")]
    sc = raw.get("schema", 1)
    if isinstance(sc, bool) or not isinstance(sc, int) or sc < 1 or sc > ANCHOR_SCHEMA:
        return None, [M("approval.anchors_broken")]
    old_seq = safe_int(raw.get("suite_seq"), 0)
    new_seq = safe_int(suite_seq, 0) if (apply_migration and suite_seq is not None) else old_seq
    if old_seq is None or new_seq is None:
        return None, [M("approval.anchors_broken")]
    if apply_migration and new_seq < old_seq and not allow_switch:
        return None, [M("trust.suite_downgrade", old_seq=old_seq, new_seq=new_seq)]
    for key in ("policy_files", "local_scripts"):
        if key in raw and raw.get(key) is not None and not _is_valid_hash_map(raw.get(key)):
            return None, [M("approval.anchors_broken")]
    if (("revoked_ids" in raw and not _is_valid_revoked_ids(raw.get("revoked_ids")))
            or (local_scripts is not None and not _is_valid_hash_map(local_scripts))):
        return None, [M("approval.anchors_broken")]
    return new_seq, []


def _clean_normalized_fields(out, *, has_seq, new_seq, apply_migration):
    if has_seq or apply_migration:
        out["suite_seq"] = new_seq
    if out.get("revoked_ids") is None and ("revoked_ids" in out or apply_migration):
        out["revoked_ids"] = []
    if out.get("local_scripts") is None and ("local_scripts" in out or apply_migration):
        out["local_scripts"] = {}
    if "policy_files" in out:
        pf = out["policy_files"]
        if isinstance(pf, dict):
            out["policy_files"] = {k: pf[k] for k in sorted(pf)}
        else:
            del out["policy_files"]
    if "pq_pub" in out and not out["pq_pub"]:
        del out["pq_pub"]


def _normalize_anchors(raw, *, apply_migration=False, local_scripts=None, suite_seq=None,
                       suite_tree_sha=None, upstream_repo=None, upstream_workflow=None,
                       upstream_ref=None, allow_switch=False):
    new_seq, probs = _validate_normalize_input(
        raw, apply_migration=apply_migration, local_scripts=local_scripts,
        suite_seq=suite_seq, allow_switch=allow_switch,
    )
    if probs or new_seq is None:
        return None, probs
    questions, q_probs = _migrate_questions(raw.get("questions"))
    if q_probs or questions is None:
        return None, q_probs
    # Preserve unknown non-legacy keys; drop only recognized legacy top keys.
    out = {k: v for k, v in sorted(raw.items()) if not _is_legacy_top_key(k) and k != "questions"}
    out["schema"] = ANCHOR_SCHEMA
    out["questions"] = questions
    _clean_normalized_fields(out, has_seq="suite_seq" in raw, new_seq=new_seq, apply_migration=apply_migration)
    if not apply_migration:
        return out, []
    out.setdefault("approver_pub", None)
    out["suite_tree_sha256"] = suite_tree_sha if suite_tree_sha is not None else raw.get("suite_tree_sha256", "")
    out.setdefault("knobs_sha256", "NONE")
    merged_ls = dict(out.get("local_scripts") or {})
    if isinstance(local_scripts, dict):
        merged_ls.update(local_scripts)
    out["local_scripts"] = {k: merged_ls[k] for k in sorted(merged_ls)}
    for key, val in zip(
        ("upstream_repo", "upstream_workflow", "upstream_ref"),
        _migrated_upstream_fields(raw, upstream_repo, upstream_workflow, upstream_ref, allow_switch),
        strict=True,
    ):
        if val:
            out[key] = val
    return out, []


def migrate_anchors(raw, *, local_scripts=None, suite_seq=None, suite_tree_sha=None,
                    upstream_repo=None, upstream_workflow=None, upstream_ref=None,
                    allow_switch=False):
    """4-law migration algebra (schema 1 -> 2): total, scope-preserving, idempotent, monotonic unless `allow_switch`."""
    return _normalize_anchors(
        raw, apply_migration=True, local_scripts=local_scripts, suite_seq=suite_seq,
        suite_tree_sha=suite_tree_sha, upstream_repo=upstream_repo,
        upstream_workflow=upstream_workflow, upstream_ref=upstream_ref, allow_switch=allow_switch,
    )


def canonicalize_legacy_anchors(raw):
    """Normalize any historical `ANCHORS.json` (seq 1..48) to canonical schema-2 without dropping unknown keys."""
    return _normalize_anchors(raw, apply_migration=False)


def verify_upgrade_commit(head_anc, cur_anc, *, repo_name, receipt, now=None, verify_sig_fn=None):
    """Verify a commit whose `head_anc` may use a seq 1..48 shape; `cur_anc` stays strict."""
    if head_anc is None:
        return []
    if not isinstance(cur_anc, dict) or is_legacy_anchor_shape(cur_anc):
        return [M("approval.anchors_broken")]
    if is_legacy_anchor_shape(head_anc):
        base, probs = canonicalize_legacy_anchors(head_anc)
        if probs or base is None:
            return probs or [M("approval.anchors_broken")]
    else:
        base = head_anc
    return eval_anchors_diff(
        base, cur_anc, receipt=receipt, repo_name=repo_name, now=now, verify_sig_fn=verify_sig_fn,
    )


def _transition_target_contract(target_obj, h_contract, target_workflow, target_ref, *, is_seal=False):
    h_repo, h_wf, h_ref = h_contract
    if is_seal:
        t_repo = target_obj.get("upstream_repo") or h_repo
        same_repo = t_repo == h_repo
        wf = target_workflow or target_obj.get("upstream_workflow") or (h_wf if same_repo else None)
        ref = target_ref or target_obj.get("upstream_ref") or (h_ref if same_repo else None)
    else:
        t_repo = target_obj.get("upstream_repo") or TRUSTED_UPSTREAM_REPO
        wf = target_workflow or target_obj.get("upstream_workflow")
        ref = target_ref or target_obj.get("upstream_ref")
    return upstream_static_contract({
        "upstream_repo": t_repo, "upstream_workflow": wf, "upstream_ref": ref,
    })


def classify_suite_transition(head_anc, target_obj, *, target_workflow=None, target_ref=None, is_seal: bool = False):
    """Classify suite transition between `head_anc` and `target_obj` (`SEAL.json` when `is_seal=True`, else `ANCHORS.json`)."""
    if not isinstance(head_anc, dict) or not isinstance(target_obj, dict):
        return None
    old_seq = safe_int(head_anc.get("suite_seq"), 0)
    new_seq = safe_int(target_obj.get("suite_seq"), 0)
    if old_seq is None or new_seq is None:
        return None
    h_contract = upstream_static_contract(head_anc)
    t_contract = _transition_target_contract(target_obj, h_contract, target_workflow, target_ref, is_seal=is_seal)
    old_tree = head_anc.get("suite_tree_sha256") or ""
    new_tree = (target_obj.get("tree_sha256") if is_seal else target_obj.get("suite_tree_sha256")) or ""
    has_tree = bool(old_tree or (safe_int(head_anc.get("schema"), 1) or 1) >= ANCHOR_SCHEMA)
    tree_changed = bool(has_tree and new_tree != old_tree)
    h_repo, h_wf, h_ref = h_contract
    t_repo, t_wf, t_ref = t_contract
    prev_sw = suite_switch_digest(h_repo, old_seq, old_tree, h_wf, h_ref)
    cur_sw = suite_switch_digest(t_repo, new_seq, new_tree, t_wf, t_ref)
    if t_contract != h_contract:
        kind = "switch"
    elif new_seq < old_seq:
        kind = "downgrade"
    elif new_seq > old_seq:
        kind = "upgrade"
    else:
        kind = "same"
    tag = "suite.switch" if kind in ("switch", "downgrade") else f"suite.{kind}"
    return {
        "kind": kind,
        "h_contract": h_contract,
        "t_contract": t_contract,
        "old_seq": old_seq,
        "new_seq": new_seq,
        "prev_sw": prev_sw,
        "cur_sw": cur_sw,
        "tree_changed": tree_changed,
        "label": f"{tag} {h_repo}#{old_seq} -> {t_repo}#{new_seq}",
    }


def eval_seal_schema(seal_d):
    """Validate optional `seal_schema` and `min_upgrade_from` bounds on `SEAL.json`."""
    if not isinstance(seal_d, dict):
        return [M("seal.broken", path=_SEAL_TARGET)]
    if "seal_schema" in seal_d:
        s = seal_d["seal_schema"]
        if isinstance(s, bool) or not isinstance(s, int) or not (1 <= s <= SEAL_SCHEMA):
            return [M("seal.broken", path=_SEAL_TARGET)]
    if "min_upgrade_from" in seal_d:
        m = seal_d["min_upgrade_from"]
        seq = safe_int(seal_d.get("suite_seq"), 0)
        if isinstance(m, bool) or not isinstance(m, int) or seq is None or not (0 <= m <= seq):
            return [M("seal.broken", path=_SEAL_TARGET)]
    return []


def _is_unsafe_rel(rel, unsafe_set):
    if not isinstance(rel, str) or not rel or rel in unsafe_set:
        return True
    if rel.startswith("/") or "\\" in rel:
        return True
    if len(rel) >= 2 and rel[1] == ":" and rel[0].isalpha():
        return True
    return ".." in rel.split("/")


def plan_retired_files(old_seal_files, new_seal_files, *, anchored_paths=(),
                       disk_hashes=None, unsafe_paths=()):
    """Purely classify files removed between `old_seal_files` and `new_seal_files`."""
    old_map = old_seal_files if isinstance(old_seal_files, dict) else {}
    new_map = new_seal_files if isinstance(new_seal_files, dict) else {}
    anchored_set = set(anchored_paths or ())
    unsafe_set = set(unsafe_paths or ())
    plan: dict[str, list[str]] = {
        "delete": [], "skip_modified": [], "skip_anchored": [], "skip_unsafe": [], "absent": [],
    }
    for rel in sorted(set(old_map) - set(new_map)):
        if _is_unsafe_rel(rel, unsafe_set):
            plan["skip_unsafe"].append(rel)
        elif rel in anchored_set:
            plan["skip_anchored"].append(rel)
        elif disk_hashes is not None and (rel not in disk_hashes or disk_hashes[rel] is None):
            plan["absent"].append(rel)
        elif disk_hashes is not None and disk_hashes[rel] == old_map[rel]:
            plan["delete"].append(rel)
        else:
            plan["skip_modified"].append(rel)
    return plan


def _classify_retired_knobs(knobs_d, src_registry, seal_d, retired_knobs):
    raw_retired = retired_knobs if isinstance(retired_knobs, (list, dict)) else seal_d.get("retired_knobs")
    if isinstance(raw_retired, (list, dict)):
        ret_set = {k for k in raw_retired if isinstance(k, str)}
        return sorted(k for k in knobs_d if isinstance(k, str) and k in ret_set)
    if src_registry is None:
        return []
    return sorted(
        k for k in knobs_d
        if isinstance(k, str) and k.startswith("REFLECT_") and k not in src_registry
    )


def classify_compat(dst_anc, src_seal, *, dst_gates, src_gates, dst_knobs, src_registry,
                    off_gates, target_workflow=None, target_ref=None, retired_knobs=None):
    """Purely compare consumer state against target suite (never blocks on retired knobs)."""
    anc = dst_anc if isinstance(dst_anc, dict) else {}
    seal_d = src_seal if isinstance(src_seal, dict) else {}
    tr = classify_suite_transition(
        anc, seal_d, target_workflow=target_workflow, target_ref=target_ref, is_seal=True,
    )
    if tr is not None:
        direction = tr["kind"]
        old_up, new_up = tr["h_contract"][0], tr["t_contract"][0]
        old_seq, new_seq = tr["old_seq"], tr["new_seq"]
    else:
        direction = "same"
        old_up = anc.get("upstream_repo") or TRUSTED_UPSTREAM_REPO
        new_up = seal_d.get("upstream_repo") or old_up
        old_seq = safe_int(anc.get("suite_seq"), 0) or 0
        new_seq = safe_int(seal_d.get("suite_seq"), 0) or 0
    knobs_d = dst_knobs or {}
    retired_list = _classify_retired_knobs(knobs_d, src_registry, seal_d, retired_knobs)
    carriers = [f"{k}={knobs_d[k]!r}" for k in retired_list if knobs_d.get(k) not in (None, "")]
    stale_off = sorted(g for g in (off_gates or ()) if src_gates and g not in src_gates)
    return {
        "direction": direction,
        "from_upstream": old_up,
        "to_upstream": new_up,
        "from_seq": old_seq,
        "to_seq": new_seq,
        "added_gates": sorted(set(src_gates) - set(dst_gates)),
        "retired_gates": sorted(set(dst_gates) - set(src_gates)),
        "retired_knobs": retired_list,
        "retired_carriers": carriers,
        "stale_off_gates": stale_off,
        "legacy_anchor_fields": legacy_anchor_fields(anc),
    }


def _resolve_plan_contract(base_anc, seal_d, src_anc, target_workflow, target_ref):
    h_repo, h_wf, h_ref = upstream_static_contract(base_anc or {})
    t_repo = (seal_d or {}).get("upstream_repo") or h_repo
    match_src = isinstance(src_anc, dict) and t_repo in (
        src_anc.get("upstream_repo"), src_anc.get("repo"),
    )
    src_c = src_anc if match_src else {}
    same_repo = t_repo == h_repo
    wf = (target_workflow or (seal_d or {}).get("upstream_workflow")
          or src_c.get("upstream_workflow") or (h_wf if same_repo else None))
    ref = (target_ref or (seal_d or {}).get("upstream_ref")
           or src_c.get("upstream_ref") or (h_ref if same_repo else None))
    return upstream_static_contract({
        "upstream_repo": t_repo, "upstream_workflow": wf, "upstream_ref": ref,
    })


def _check_plan_locks(snapshot, base_anc, contract, *, repo_name, now,
                      verify_sig_fn, verify_attest_fn):
    seal_d = snapshot["src_seal"] or {}
    _t_repo, t_wf, t_ref = contract
    tr = classify_suite_transition(
        base_anc, seal_d, target_workflow=t_wf, target_ref=t_ref, is_seal=True,
    )
    if tr is None:
        return None, False, [M("approval.anchors_broken")]
    switched = tr["kind"] in ("switch", "downgrade")
    if not switched and "min_upgrade_from" in seal_d:
        min_seq = safe_int(seal_d.get("min_upgrade_from"), None)
        if min_seq is not None and tr["old_seq"] < min_seq:
            return tr, switched, [M("trust.upgrade_too_old", old_seq=tr["old_seq"], min_seq=min_seq)]
    if switched and tr["prev_sw"] != tr["cur_sw"]:
        sw_probs = verify_receipt(
            snapshot.get("receipt_bundle"), repo_name=repo_name, action=SUITE_SWITCH_ACTION,
            target=_SEAL_TARGET, prev_sha256=tr["prev_sw"], target_sha256=tr["cur_sw"],
            pub_b64=base_anc.get("approver_pub"), pq_pub=base_anc.get("pq_pub"),
            revoked_ids=base_anc.get("revoked_ids") or (), now=now, verify_sig_fn=verify_sig_fn,
        )
        if sw_probs:
            return tr, switched, sw_probs
    if tr["new_seq"] != tr["old_seq"] or tr["tree_changed"] or switched:
        att_probs = verify_suite_attestation(
            seal_d, contract, bundle_data=snapshot.get("src_bundle_raw"),
            verify_attest_fn=verify_attest_fn, seal_sha256=snapshot.get("src_seal_sha256"),
        )
        if att_probs:
            return tr, switched, att_probs
    return tr, switched, []


def _plan_pre_hook_clean(base_anc, dst_local_scripts, hook_rel):
    if not isinstance(base_anc, dict) or not isinstance(hook_rel, str) or not hook_rel:
        return False
    exp_ls = base_anc.get("local_scripts")
    if not isinstance(exp_ls, dict) or hook_rel not in exp_ls:
        return False
    return dst_local_scripts.get(hook_rel) == exp_ls.get(hook_rel)


def _plan_result(compat, err, *, tr=None, contract=None, switched=False,
                 seal_data=None, migrated=None, pre_hook_clean=False, hook_rel=None,
                 retired_plan=None):
    return {
        "seal_data": seal_data,
        "transition": tr,
        "target_contract": contract if contract is not None else upstream_static_contract({}),
        "switched": switched,
        "compat": compat,
        "base_migrated_anchors": migrated,
        "pre_hook_clean": pre_hook_clean,
        "hook_rel": hook_rel,
        "retired_plan": retired_plan if retired_plan is not None else {
            "delete": [], "skip_modified": [], "skip_anchored": [], "skip_unsafe": [], "absent": [],
        },
        "blocking_errors": (err,) if err is not None else (),
    }


def _plan_base_anchors(snapshot):
    dst_anc = snapshot.get("dst_anchors")
    if dst_anc is None:
        if snapshot.get("dst_head_err") or snapshot.get("dst_head_anchors") is not None:
            return None, M("approval.anchors_broken")
        return None, None
    if not dst_anc:
        return None, M("approval.anchors_broken")
    return snapshot.get("dst_head_anchors") or dst_anc, None


def _plan_migrated_anchors(snapshot, contract, switched):
    dst_anc = snapshot.get("dst_anchors")
    if not dst_anc:
        return None, []
    seal_d = snapshot.get("src_seal") or {}
    t_repo, t_wf, t_ref = contract
    head = snapshot.get("dst_head_anchors")
    mig_src = (
        dst_anc if not head
        else dict(dst_anc, **{k: v for k, v in head.items() if k in _BASE_MIGRATE_KEYS})
    )
    return migrate_anchors(
        mig_src,
        local_scripts=None if ("local_scripts" in dst_anc or (head and "local_scripts" in head)) else snapshot.get("dst_local_scripts"),
        suite_seq=seal_d.get("suite_seq"),
        suite_tree_sha=seal_d.get("tree_sha256"),
        upstream_repo=t_repo, upstream_workflow=t_wf, upstream_ref=t_ref,
        allow_switch=bool(switched),
    )


def _validate_plan_seal(snapshot):
    seal_d = snapshot.get("src_seal")
    if not isinstance(seal_d, dict) or not isinstance(seal_d.get("files"), dict):
        return None, M("seal.broken", path=_SEAL_TARGET)
    schema_probs = eval_seal_schema(seal_d)
    if schema_probs:
        return None, schema_probs[0]
    seal_probs = eval_seal_files(seal_d.get("files"), snapshot.get("src_files") or {}, seal_d.get("tree_sha256"))
    if seal_probs:
        return None, seal_probs[0]
    return seal_d, None


def _plan_retired(snapshot, seal_d):
    return plan_retired_files(
        (snapshot.get("dst_seal") or {}).get("files"),
        seal_d.get("files"),
        anchored_paths=snapshot.get("dst_anchored_paths") or (),
        disk_hashes=snapshot.get("dst_retired_hashes"),
        unsafe_paths=snapshot.get("dst_retired_unsafe") or (),
    )


def plan_upgrade(snapshot, *, repo_name="", target_workflow=None, target_ref=None,
                 now=None, verify_sig_fn=None, verify_attest_fn=None):
    """Plan an upgrade/switch across seq 1..48; retired knobs are marked, never blocked/pruned."""
    hook_rel = snapshot.get("hook_rel")
    compat = classify_compat(
        snapshot.get("dst_head_anchors") or snapshot.get("dst_anchors"), snapshot.get("src_seal"),
        dst_gates=snapshot.get("dst_gates") or (), src_gates=snapshot.get("src_gates") or (),
        dst_knobs=snapshot.get("dst_knobs") or {}, src_registry=snapshot.get("src_registry"),
        off_gates=snapshot.get("dst_off_gates") or (),
        target_workflow=target_workflow, target_ref=target_ref,
    )
    base_anc, anc_err = _plan_base_anchors(snapshot)
    if anc_err is not None:
        return _plan_result(compat, anc_err, hook_rel=hook_rel)
    unsafe = snapshot.get("unsafe_files") or ()
    if unsafe:
        return _plan_result(compat, unsafe[0], hook_rel=hook_rel)
    seal_d, seal_err = _validate_plan_seal(snapshot)
    if seal_err is not None or seal_d is None:
        return _plan_result(compat, seal_err, hook_rel=hook_rel)
    retired_plan = _plan_retired(snapshot, seal_d)
    contract = _resolve_plan_contract(
        base_anc, seal_d, snapshot.get("src_anchors"), target_workflow, target_ref,
    )
    tr, switched = None, False
    if base_anc:
        rname = base_anc.get("repo") or repo_name or ""
        tr, switched, lock_probs = _check_plan_locks(
            snapshot, base_anc, contract, repo_name=rname, now=now,
            verify_sig_fn=verify_sig_fn, verify_attest_fn=verify_attest_fn,
        )
        if lock_probs:
            return _plan_result(
                compat, lock_probs[0], tr=tr, contract=contract, switched=switched,
                hook_rel=hook_rel, retired_plan=retired_plan,
            )
    migrated, mprobs = _plan_migrated_anchors(snapshot, contract, switched)
    if mprobs:
        return _plan_result(compat, mprobs[0], hook_rel=hook_rel, retired_plan=retired_plan)
    return _plan_result(
        compat, None, tr=tr, contract=contract, switched=switched,
        seal_data=seal_d, migrated=migrated,
        pre_hook_clean=_plan_pre_hook_clean(base_anc, snapshot.get("dst_local_scripts") or {}, hook_rel),
        hook_rel=hook_rel, retired_plan=retired_plan,
    )


def finalize_migrated_anchors(plan, *, post_local_scripts, hook_rel=None):
    """Apply post-refresh hash for exact `hook_rel` without laundering tampered `hook.py` or touching `knobs_sha256`."""
    base_mig = plan.get("base_migrated_anchors")
    if base_mig is None:
        return None, []
    out = dict(base_mig)
    ls = dict(out.get("local_scripts") or {})
    hrel = plan.get("hook_rel") if hook_rel is None else hook_rel
    if hook_rel is not None and plan.get("hook_rel") and hook_rel != plan.get("hook_rel"):
        return None, [M("approval.anchors_broken")]
    if (plan.get("pre_hook_clean") and isinstance(hrel, str) and hrel
            and hrel in ls and isinstance(post_local_scripts, dict) and hrel in post_local_scripts
            and post_local_scripts[hrel] != ls[hrel]):
        ls[hrel] = post_local_scripts[hrel]
    out["local_scripts"] = {k: ls[k] for k in sorted(ls)}
    return out, []


def eval_seal_files(expected_files, actual_hashes, expected_tree_sha=None):
    """Purely compare `SEAL.json` `files` map (`{rel: sha256}`) against disk hashes; return list of `Message`."""
    if not isinstance(expected_files, dict) or not expected_files:
        return [M("seal.broken", path=_SEAL_TARGET)]
    probs = []
    for rel in sorted(expected_files):
        entry = expected_files[rel]
        if not (isinstance(entry, str) and entry):
            return [M("seal.broken", path=_SEAL_TARGET)]
        got = actual_hashes.get(rel)
        if got is None:
            probs.append(M("seal.file_missing", file=rel))
        elif got != entry:
            probs.append(M("seal.file_tampered", file=rel))
    probs.extend(M("seal.unlisted_file", file=rel) for rel in sorted(actual_hashes) if rel not in expected_files)
    if expected_tree_sha and compute_tree_sha(expected_files) != expected_tree_sha:
        probs.append(M("seal.broken", path=_SEAL_TARGET))
    return probs


def eval_hash_map(expected_map, actual_map, *, receipt, repo_name, pub_b64,
                  pq_pub=None, revoked_ids=(), now=None, verify_sig_fn=None):
    """Verify a `{relpath: sha256}` anchor map strictly (rejects non-str/empty/dict values)."""
    exp = {} if expected_map is None else expected_map
    act = {} if actual_map is None else actual_map
    if not _is_valid_hash_map(exp) or not _is_valid_hash_map(act):
        return [M("approval.anchors_broken")]
    out = []
    for rel in sorted(set(exp) | set(act)):
        prev_sha = exp.get(rel, "NONE")
        cur_sha = act.get(rel, "DELETED")
        if prev_sha != cur_sha:
            out += verify_receipt(
                receipt, repo_name=repo_name, action=FILE_EDIT_ACTION, target=rel,
                prev_sha256=prev_sha, target_sha256=cur_sha,
                pub_b64=pub_b64, pq_pub=pq_pub, revoked_ids=revoked_ids, now=now, verify_sig_fn=verify_sig_fn)
    return out


def eval_question_entry(rel, prev, cur, *, receipt, repo_name, pub, revoked, verify_sig_fn,
                        pq_pub=None, now=None):
    """Authorize a change between two flat question sha256 string anchors."""
    if (prev is not None and not (isinstance(prev, str) and prev)) or (
        cur is not None and not (isinstance(cur, str) and cur)
    ):
        return [M("approval.anchors_broken")]
    if prev == cur:
        return []
    return verify_receipt(
        receipt, repo_name=repo_name, action=FILE_EDIT_ACTION, target=rel,
        prev_sha256=prev or "NONE", target_sha256=cur or "DELETED",
        pub_b64=pub, pq_pub=pq_pub, revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn)


def anchor_keys_digest(anc):
    """Canonical sha256 binding local signing keys (`approver_pub`, `pq_pub`)."""
    a = anc if isinstance(anc, dict) else {}
    return sha256_bytes(canonical_json({
        "approver_pub": a.get("approver_pub"),
        "pq_pub": a.get("pq_pub") or None,
    }))


def _anchors_header_probs(head_anchors, cur_anchors):
    if not isinstance(head_anchors, dict) or not isinstance(cur_anchors, dict):
        return [M("approval.anchors_broken")]
    h_schema, c_schema = head_anchors.get("schema", 1), cur_anchors.get("schema", 1)
    if (isinstance(h_schema, bool) or not isinstance(h_schema, int)
            or isinstance(c_schema, bool) or not isinstance(c_schema, int)
            or h_schema < 1 or c_schema < 1 or c_schema < h_schema):
        return [M("approval.anchors_broken")]
    h_rev, c_rev = head_anchors.get("revoked_ids"), cur_anchors.get("revoked_ids")
    if not _is_valid_revoked_ids(h_rev) or not _is_valid_revoked_ids(c_rev):
        return [M("approval.anchors_broken")]
    same_repo = (cur_anchors.get("repo") or "") == (head_anchors.get("repo") or "")
    ap = cur_anchors.get("approver_pub")
    has_pub = isinstance(ap, str) and bool(ap.strip())
    rev_ok = not (set(h_rev or ()) - set(c_rev or ()))
    old_seq = safe_int(head_anchors.get("suite_seq"), 0)
    new_seq = safe_int(cur_anchors.get("suite_seq"), 0)
    if not (same_repo and has_pub and rev_ok) or old_seq is None or new_seq is None:
        return [M("approval.anchors_broken")]
    return []


def eval_key_rotation(head_anchors, cur_anchors, *, receipt, repo_name, pub, pq_pub, revoked,
                      verify_sig_fn, now=None):
    """Require an owner-signed `key.rotate` receipt when trust roots change."""
    prev_k, cur_k = anchor_keys_digest(head_anchors), anchor_keys_digest(cur_anchors)
    if prev_k == cur_k:
        return []
    return verify_receipt(
        receipt, repo_name=repo_name, action=KEY_ROTATE_ACTION, target=ANCHORS_FILE,
        prev_sha256=prev_k, target_sha256=cur_k, pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn,
    )


def _eval_suite_switch_anchor(head_anchors, cur_anchors, *, receipt, repo_name, pub, pq_pub, revoked,
                              verify_sig_fn, now=None):
    tr = classify_suite_transition(head_anchors, cur_anchors, is_seal=False)
    if tr is None:
        return [M("approval.anchors_broken")]
    if tr["kind"] not in ("switch", "downgrade") or tr["prev_sw"] == tr["cur_sw"]:
        return []
    return verify_receipt(
        receipt, repo_name=repo_name, action=SUITE_SWITCH_ACTION, target=_SEAL_TARGET,
        prev_sha256=tr["prev_sw"], target_sha256=tr["cur_sw"], pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn,
    )


def eval_anchors_diff(head_anc, cur_anc, *, receipt, repo_name,
                      pub_b64=None, pq_pub=None, revoked_ids=(), now=None, verify_sig_fn=None):
    """Verify `cur_anc` was not weakened relative to `head_anc` (strict schema-2 diff)."""
    if head_anc is None:
        return []
    header_probs = _anchors_header_probs(head_anc, cur_anc)
    if header_probs:
        return header_probs
    pub = pub_b64 if pub_b64 is not None else head_anc.get("approver_pub")
    pq = pq_pub if pq_pub is not None else head_anc.get("pq_pub")
    revoked = revoked_ids or (head_anc.get("revoked_ids") or ())
    auth = {"receipt": receipt, "repo_name": repo_name, "pub": pub, "pq_pub": pq,
            "revoked": revoked, "now": now, "verify_sig_fn": verify_sig_fn}
    map_kw = {"receipt": receipt, "repo_name": repo_name, "pub_b64": pub, "pq_pub": pq,
              "revoked_ids": revoked, "now": now, "verify_sig_fn": verify_sig_fn}
    out = eval_key_rotation(head_anc, cur_anc, **auth) + _eval_suite_switch_anchor(head_anc, cur_anc, **auth)
    if cur_anc.get("knobs_sha256", "NONE") != head_anc.get("knobs_sha256", "NONE"):
        out += verify_receipt(
            action=FILE_EDIT_ACTION, target=_KNOBS_JSON,
            prev_sha256=head_anc.get("knobs_sha256", "NONE"),
            target_sha256=cur_anc.get("knobs_sha256", "NONE"), **map_kw)
    if "policy_files" in head_anc or "policy_files" in cur_anc:
        out += eval_hash_map(head_anc.get("policy_files"), cur_anc.get("policy_files"), **map_kw)
    if "local_scripts" in head_anc:
        out += eval_hash_map(head_anc.get("local_scripts"), cur_anc.get("local_scripts"), **map_kw)
    elif "local_scripts" in cur_anc and not _is_valid_hash_map(cur_anc.get("local_scripts")):
        out.append(M("approval.anchors_broken"))
    h_q, c_q = head_anc.get("questions", {}), cur_anc.get("questions", {})
    if not isinstance(h_q, dict) or not isinstance(c_q, dict):
        return out + [M("approval.anchors_broken")]
    return out + eval_hash_map(h_q, c_q, **map_kw)


# ---------------------------------------------------------------------------
# Selftests
# ---------------------------------------------------------------------------

_T_Q = "questions/01.md"
_T_ORG = "org/r"
_T_FILE = "zreflect/a.py"
_T_BROKEN = "approval.anchors_broken"


def _selftest_migration():
    v1 = {
        "schema": 1, "repo": "org/repo", "approver_pub": "PUB", "revoked_ids": ["r1"],
        "knobs_sha256": "aaa", "local_scripts": {"reflect-local/measure_app.py": "bbb"},
        "policy_files": {"secrets.json": "sss"}, "principles": {"principles_md_sha256": "ddd"},
        "questions": {_T_Q: {"sha256": "eee", "status": "ready-for-agent"}},
    }
    m1, p1 = migrate_anchors(v1, local_scripts={"reflect-local/hook.py": "hhh"}, suite_seq=2, suite_tree_sha="ttt")
    if (p1 or not m1 or m1["schema"] != 2 or m1["suite_seq"] != 2
            or m1.get("policy_files") != {"secrets.json": "sss"} or "principles" in m1
            or m1["questions"] != {_T_Q: "eee"}
            or set(m1["local_scripts"]) != {"reflect-local/measure_app.py", "reflect-local/hook.py"}):
        return False
    m2, p2 = migrate_anchors(m1)
    if p2 or m2 != m1:
        return False
    _, p_down = migrate_anchors(m1, suite_seq=1)
    if not p_down or p_down[0].code != "trust.suite_downgrade":
        return False
    m_sw, p_sw = migrate_anchors(
        dict(m1, upstream_workflow="old/wf.yml", upstream_ref="refs/heads/main"),
        suite_seq=1, suite_tree_sha="old_t", upstream_repo="fork/a", allow_switch=True,
    )
    if (p_sw or not m_sw or m_sw["suite_seq"] != 1 or m_sw.get("upstream_repo") != "fork/a"
            or m_sw.get("upstream_workflow") != "fork/a/.github/workflows/attest-suite.yml"
            or any(k.startswith("upstream_") and k.endswith("_pub") for k in m_sw)):
        return False
    bad_cases = (
        {"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "policy_files": ["secrets.json"]},
        {"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "questions": {_T_Q: 123}},
        {"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "local_scripts": ["a.py"]},
        {"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "revoked_ids": "abc"},
        {"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "revoked_ids": ["r1", 123]},
        {"schema": 1},
    )
    return all(
        (res := migrate_anchors(c))[0] is None and bool(res[1]) and res[1][0].code == _T_BROKEN
        for c in bad_cases
    )


def _fake_gh_entry(*, repo=TRUSTED_UPSTREAM_REPO, wf=DEFAULT_UPSTREAM_WORKFLOW, ref=DEFAULT_UPSTREAM_REF,
                   runner="github-hosted", digest="sealsha", ptype="https://slsa.dev/provenance/v1"):
    return {
        "attestation": {"dsseEnvelope": {"payload": "ok"}},
        "verificationResult": {
            "signature": {"certificate": {
                "RunnerEnvironment": runner, "SourceRepository": repo, "SourceRepositoryRef": ref,
                "BuildSignerURI": f"https://github.com/{wf}@{ref}",
            }},
            "statement": {
                "predicateType": ptype,
                "subject": [{"name": _SEAL_TARGET, "digest": {"sha256": digest}}],
            },
        },
    }


def _selftest_seal_and_receipt():
    files = {_T_FILE: sha256_text("a")}
    tree = compute_tree_sha(files)
    if (eval_seal_files(files, {_T_FILE: sha256_text("a")}, tree) != []
            or [p.code for p in eval_seal_files(files, {_T_FILE: "bad"}, tree)] != ["seal.file_tampered"]
            or [p.code for p in eval_seal_files(files, {_T_FILE: sha256_text("a"), "zreflect/x.py": "1"}, tree)] != ["seal.unlisted_file"]):
        return False
    seal_d = {"upstream_repo": TRUSTED_UPSTREAM_REPO, "suite_seq": 3, "tree_sha256": tree, "files": files}
    contract = upstream_static_contract({})
    good = lambda _s, _c, _b: (True, [_fake_gh_entry(digest="sealsha")])  # noqa: E731
    att_checks: tuple = (
        (seal_d, good, "sealsha", []),
        (seal_d, None, None, ["approval.crypto_unavailable"]),
        (dict(seal_d, tree_sha256="tampered"), good, None, ["approval.hash_mismatch"]),
        (seal_d, lambda *_a: (True, [_fake_gh_entry(digest="other")]), "sealsha", ["approval.hash_mismatch"]),
        (seal_d, lambda *_a: (True, [_fake_gh_entry(runner="self-hosted")]), "sealsha", ["approval.scope_mismatch"]),
        (seal_d, lambda *_a: (True, [_fake_gh_entry(wf="attacker/repo/.github/workflows/evil.yml")]), "sealsha", ["approval.scope_mismatch"]),
        (seal_d, lambda *_a: (True, [_fake_gh_entry(ref="refs/heads/feature")]), "sealsha", ["approval.scope_mismatch"]),
        (seal_d, lambda *_a: (True, [{"verificationResult": {"statement": _fake_gh_entry()["verificationResult"]["statement"]}}]), "sealsha", ["approval.scope_mismatch"]),
        (seal_d, lambda *_a: (True, [{"verificationResult": {"signature": _fake_gh_entry()["verificationResult"]["signature"]}}]), "sealsha", ["approval.hash_mismatch"]),
        (seal_d, lambda *_a: (False, "attestation_missing"), None, ["approval.receipt_required"]),
    )
    if not all([p.code for p in verify_suite_attestation(sd, contract, verify_attest_fn=fn, seal_sha256=sha)] == exp
               for sd, fn, sha, exp in att_checks):
        return False
    ok_sig = lambda _p, _s, _pub: (True, None)  # noqa: E731
    r_pay = {"id": "rec-1", "delegation_id": "del-1", "repo": _T_ORG, "action": FILE_EDIT_ACTION,
             "target_path": _KNOBS_JSON, "prev_sha256": "a", "target_sha256": "b",
             "expires_at": "2099-01-01T00:00:00+00:00"}
    r_args = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _KNOBS_JSON,
              "prev_sha256": "a", "target_sha256": "b", "pub_b64": "PUB"}
    sw_pay = {"id": "rec-sw-1", "delegation_id": "del-1", "repo": _T_ORG, "action": SUITE_SWITCH_ACTION,
              "target_path": _SEAL_TARGET,
              "prev_sha256": suite_switch_digest(TRUSTED_UPSTREAM_REPO, 19, "t19"),
              "target_sha256": suite_switch_digest("distro/a", 2, "t2"),
              "expires_at": "2099-01-01T00:00:00+00:00"}
    return (
        [p.code for p in verify_receipt({"payload": r_pay, "sig": "ok"}, revoked_ids=["del-1"], verify_sig_fn=ok_sig, **r_args)] == ["approval.revoked"]
        and [p.code for p in verify_receipt({"payload": {**r_pay, "expires_at": "2000-01-01T00:00:00+00:00"}, "sig": "ok"}, verify_sig_fn=ok_sig, **r_args)] == ["approval.expired"]
        and [p.code for p in verify_receipt({"payload": sw_pay, "sig": "ok"}, repo_name=_T_ORG, action=SUITE_SWITCH_ACTION,
                                            target=_SEAL_TARGET, prev_sha256=sw_pay["prev_sha256"],
                                            target_sha256=sw_pay["target_sha256"], pub_b64="PUB", verify_sig_fn=ok_sig)] == ["approval.scope_mismatch"]
        and [p.code for p in verify_receipt({"payload": r_pay, "sig": "ok"}, verify_sig_fn=lambda *_: (False, "bad"), **r_args)] == ["approval.signature_invalid"]
    )


def _selftest_anchors_integrity():
    base = {"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "revoked_ids": ["r1"],
            "suite_seq": 1, "knobs_sha256": "k1", "local_scripts": {}, "questions": {_T_Q: "q1"}}
    rec: dict[str, list[dict[str, object]]] = {"receipts": []}
    req = "approval.receipt_required"
    leg_q = dict(base, questions={_T_Q: {"sha256": "q1", "status": "ready-for-agent"}})
    bad_diffs = (
        (base, dict(base, questions={_T_Q: "tampered"}), [req]),
        (leg_q, base, [_T_BROKEN]),
        (base, leg_q, [_T_BROKEN]),
        (base, dict(base, questions={_T_Q: 123}), [_T_BROKEN]),
        (base, dict(base, local_scripts={"reflect-local/hook.py": None}), [_T_BROKEN]),
        (base, dict(base, revoked_ids="r1"), [_T_BROKEN]),
        (base, dict(base, revoked_ids=["r1", {"x": 1}]), [_T_BROKEN]),
        (base, dict(base, schema=1), [_T_BROKEN]),
        (base, dict(base, schema=True), [_T_BROKEN]),
        (base, dict(base, schema="2"), [_T_BROKEN]),
        (base, dict(base, repo="other/repo"), [_T_BROKEN]),
        (base, dict(base, revoked_ids=[]), [_T_BROKEN]),
        (base, dict(base, approver_pub=""), [_T_BROKEN]),
    )
    if (eval_anchors_diff(base, dict(base), receipt=rec, repo_name=_T_ORG) != []
            or not all([p.code for p in eval_anchors_diff(h, c, receipt=rec, repo_name=c["repo"])] == exp for h, c, exp in bad_diffs)
            or is_revoked({"id": "a"}, "abc") is not None or is_revoked({"id": "r1"}, 123) is not None
            or [p.code for p in eval_hash_map({"a.py": {"sha": "x"}}, {}, receipt=rec, repo_name=_T_ORG, pub_b64="PUB")] != [_T_BROKEN]
            or [p.code for p in eval_hash_map({}, {"a.py": 123}, receipt=rec, repo_name=_T_ORG, pub_b64="PUB")] != [_T_BROKEN]
            or parse_iso(1e30) is not None or safe_int("bad", 0) is not None
            or safe_int(True, 0) is not None or safe_int(1.5, 0) is not None):
        return False
    pq_base, pq_tamper = dict(base, pq_pub="PQ_PUB"), dict(base, pq_pub="OTHER_PQ")
    up_base = dict(base, upstream_repo="fork/e", upstream_workflow="fork/e/.github/workflows/attest-suite.yml", upstream_ref=DEFAULT_UPSTREAM_REF)
    rot_pay = {"id": "rec-rot", "repo": _T_ORG, "action": KEY_ROTATE_ACTION, "target_path": ANCHORS_FILE,
               "prev_sha256": anchor_keys_digest(pq_base), "target_sha256": anchor_keys_digest(pq_tamper),
               "expires_at": "2099-01-01T00:00:00+00:00"}
    dual_rot = _hybrid_dual_verify([])
    sw_head = dict(base, suite_seq=19, suite_tree_sha256="t19", upstream_repo=TRUSTED_UPSTREAM_REPO)
    sw_cur = dict(sw_head, suite_seq=2, suite_tree_sha256="t2", upstream_repo="distro/a",
                  upstream_workflow="distro/a/.github/workflows/attest-suite.yml", upstream_ref="refs/tags/v2.0")
    sw_rec = [{"payload": {"id": "rec-sw", "repo": _T_ORG, "action": SUITE_SWITCH_ACTION, "target_path": _SEAL_TARGET,
                           "prev_sha256": suite_switch_digest(TRUSTED_UPSTREAM_REPO, 19, "t19"),
                           "target_sha256": suite_switch_digest("distro/a", 2, "t2", "distro/a/.github/workflows/attest-suite.yml", "refs/tags/v2.0"),
                           "expires_at": "2099-01-01T00:00:00+00:00"}, "sig": "s1"}]
    return (
        eval_anchors_diff(pq_base, pq_tamper, receipt={"payload": rot_pay, "sig": "s1", "pq_sig": "pqs1"},
                          repo_name=_T_ORG, verify_sig_fn=dual_rot) == []
        and [p.code for p in eval_anchors_diff(pq_base, pq_tamper, receipt={"payload": {**rot_pay, "delegation_id": "del-1"}, "sig": "s1", "pq_sig": "pqs1"},
                                               repo_name=_T_ORG, verify_sig_fn=dual_rot)] == ["approval.scope_mismatch"]
        and eval_anchors_diff(sw_head, sw_cur, receipt={"receipts": sw_rec}, repo_name=_T_ORG, verify_sig_fn=dual_rot) == []
        and [p.code for p in eval_anchors_diff(pq_base, pq_tamper, receipt=rec, repo_name=_T_ORG)] == [req]
        and [p.code for p in eval_anchors_diff(pq_base, base, receipt=rec, repo_name=_T_ORG)] == [req]
        and [p.code for p in eval_anchors_diff(up_base, dict(up_base, upstream_workflow="fork/e/.github/workflows/evil.yml"), receipt=rec, repo_name=_T_ORG)] == [req]
        and [p.code for p in eval_anchors_diff(up_base, dict(up_base, upstream_ref="refs/heads/tamper"), receipt=rec, repo_name=_T_ORG)] == [req]
        and [p.code for p in eval_anchors_diff(up_base, dict(up_base, upstream_repo="other/e"), receipt=rec, repo_name=_T_ORG)] == [req]
        and [p.code for p in eval_anchors_diff(sw_head, dict(sw_head, suite_seq=2), receipt=rec, repo_name=_T_ORG)] == [req]
    )


def _selftest_classify_transition():
    head = {"schema": 2, "suite_seq": 10, "suite_tree_sha256": "t10", "upstream_repo": "fork/a",
            "upstream_workflow": "fork/a/.github/workflows/rel.yml", "upstream_ref": "refs/heads/release"}
    seal_same = {"upstream_repo": "fork/a", "suite_seq": 11, "tree_sha256": "t11"}
    tr_up = classify_suite_transition(head, seal_same, is_seal=True)
    tr_wf = classify_suite_transition(head, seal_same, target_workflow="fork/a/.github/workflows/evil.yml", is_seal=True)
    tr_ref = classify_suite_transition(head, seal_same, target_ref="refs/heads/evil", is_seal=True)
    tr_down = classify_suite_transition(head, {"upstream_repo": "fork/a", "suite_seq": 9, "tree_sha256": "t9"}, is_seal=True)
    tr_spoof = classify_suite_transition(head, {"schema": 2, "suite_seq": 10, "suite_tree_sha256": "t10", "upstream_repo": "fork/a", "tree_sha256": ""}, is_seal=False)
    tr_tree = classify_suite_transition(head, dict(head, suite_tree_sha256="t10_new", tree_sha256="t10"), is_seal=False)
    comp_wf = classify_compat(head, seal_same, dst_gates=(), src_gates=(), dst_knobs={}, src_registry=None,
                              off_gates=(), target_workflow="fork/a/.github/workflows/evil.yml")
    return (
        tr_up is not None and tr_up["kind"] == "upgrade" and tr_up["tree_changed"] is True
        and tr_wf is not None and tr_wf["kind"] == "switch"
        and tr_ref is not None and tr_ref["kind"] == "switch"
        and tr_down is not None and tr_down["kind"] == "downgrade"
        and tr_spoof is not None and tr_spoof["kind"] == "switch"
        and tr_tree is not None and tr_tree["tree_changed"] is True
        and classify_suite_transition(head, {"suite_seq": "nope"}, is_seal=True) is None
        and comp_wf["direction"] == "switch"
    )


def _hybrid_dual_verify(seen_pubs):
    def _fn(_p, sig, pub):
        seen_pubs.append(pub)
        return (True, None) if ((pub == "PUB" and sig == "s1") or (pub == "PQ_PUB" and sig == "pqs1")) else (False, "signature_invalid")
    return _fn


def _selftest_hybrid_pq():
    r_pay = {"id": "rec-pq", "repo": _T_ORG, "action": FILE_EDIT_ACTION, "target_path": _KNOBS_JSON,
             "prev_sha256": "a", "target_sha256": "b", "expires_at": "2099-01-01T00:00:00+00:00"}
    flat_single, flat_hybrid = {**r_pay, "sig": "s1"}, {**r_pay, "sig": "s1", "pq_sig": "pqs1"}
    if canonical_payload(flat_single) != canonical_payload(flat_hybrid):
        return False
    seen_pubs: list[str] = []
    r_kw = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _KNOBS_JSON,
            "prev_sha256": "a", "target_sha256": "b", "pub_b64": "PUB", "verify_sig_fn": _hybrid_dual_verify(seen_pubs)}
    if verify_receipt(flat_hybrid, **r_kw) != [] or seen_pubs != ["PUB"]:
        return False
    seen_pubs.clear()
    if verify_receipt(flat_hybrid, pq_pub="PQ_PUB", **r_kw) != [] or seen_pubs != ["PUB", "PQ_PUB"]:
        return False
    no_pqc = lambda _p, _s, pub: (True, None) if pub == "PUB" else (False, "crypto_unavailable")  # noqa: E731
    m_pq, p_pq = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "pq_pub": "PQ_PUB"})
    return (
        [p.code for p in verify_receipt(flat_single, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
        and [p.code for p in verify_receipt({**r_pay, "sig": "s1", "pq_sig": "wrong"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
        and [p.code for p in verify_receipt({**r_pay, "sig": "bad", "pq_sig": "pqs1"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
        and [p.code for p in verify_receipt({"payload": {**r_pay, "pq_sig": "pqs1"}, "sig": "s1"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
        and [p.code for p in verify_receipt(flat_single, pq_pub="PQ_PUB", **{**r_kw, "verify_sig_fn": no_pqc})] == ["approval.crypto_unavailable"]
        and not p_pq and bool(m_pq and m_pq.get("pq_pub") == "PQ_PUB")
    )


def _selftest_static_contract():
    return (
        upstream_static_contract({}) == (TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF)
        and upstream_static_contract({"upstream_repo": "distro/a"}) == ("distro/a", "distro/a/.github/workflows/attest-suite.yml", DEFAULT_UPSTREAM_REF)
        and upstream_static_contract({
            "upstream_repo": "distro/b", "upstream_workflow": "distro/b/.github/workflows/custom.yml",
            "upstream_ref": "refs/tags/v2.0.0",
        }) == ("distro/b", "distro/b/.github/workflows/custom.yml", "refs/tags/v2.0.0")
    )


def _selftest_bundle_candidate_selection():
    base = {"repo": _T_ORG, "action": FILE_EDIT_ACTION, "target_path": _T_Q,
            "prev_sha256": "p_cur", "target_sha256": "t1", "expires_at": "2099-01-01T00:00:00+00:00", "sig": "ok"}
    bad_items = [
        {**base, "id": "wrong-repo", "repo": "other/r"},
        {**base, "id": "stale-prev", "prev_sha256": "p_old", "sig": "bad"},
        {**base, "id": "revoked", "sig": "ok"},
        {**base, "id": "expired", "expires_at": "2000-01-01T00:00:00+00:00"},
        {**base, "id": "bad-sig", "sig": "wrong"},
    ]
    kw = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _T_Q,
          "prev_sha256": "p_cur", "target_sha256": "t1", "pub_b64": "PUB",
          "revoked_ids": ("revoked",), "verify_sig_fn": lambda _p, sig, _pub: (sig == "ok", None)}
    return (
        [p.code for p in verify_receipt({**base, "id": "wrong-act", "action": "seal.core"}, **kw)] == ["approval.scope_mismatch"]
        and verify_receipt({"receipts": [*bad_items, {**base, "id": "good"}]}, **kw) == []
        and [p.code for p in verify_receipt({"receipts": bad_items}, **kw)] == ["approval.revoked"]
        and [p.code for p in verify_receipt({"receipts": [bad_items[1]]}, **kw)] == ["approval.hash_mismatch"]
        and [p.code for p in verify_receipt({"receipts": [{**base, "id": "other-target", "target_path": _KNOBS_JSON}]}, **kw)] == ["approval.receipt_required"]
    )


def _selftest_upgrade_plan_hook():
    files = {_T_FILE: sha256_text("a")}
    seal_d = {"upstream_repo": TRUSTED_UPSTREAM_REPO, "suite_seq": 48, "tree_sha256": compute_tree_sha(files), "files": files}
    dst_anc = {
        "schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "upstream_repo": TRUSTED_UPSTREAM_REPO,
        "upstream_workflow": DEFAULT_UPSTREAM_WORKFLOW, "upstream_ref": DEFAULT_UPSTREAM_REF,
        "revoked_ids": [], "suite_seq": 19, "suite_tree_sha256": "t19", "knobs_sha256": "k19",
        "local_scripts": {"cfg-local/hook.py": "h_old"}, "questions": {},
    }
    snap: dict[str, object] = {
        "src_seal": seal_d, "src_seal_sha256": "s48", "src_files": files, "src_bundle_raw": None,
        "src_anchors": None, "src_registry": {"REFLECT_DOCS"}, "src_gates": {"check_facts.py"},
        "dst_anchors": dst_anc, "dst_head_anchors": dst_anc, "dst_head_err": None,
        "dst_knobs": {"REFLECT_DOCS": "AGENTS.md", "REFLECT_OLD_EMPTY": "", "REFLECT_OLD_BOOL": False, "REFLECT_OLD_ZERO": 0},
        "dst_gates": {"check_facts.py", "check_legacy.py"}, "dst_off_gates": ["check_legacy.py"],
        "dst_local_scripts": {"cfg-local/hook.py": "h_old"}, "hook_rel": "cfg-local/hook.py",
        "receipt_bundle": {"receipts": []}, "unsafe_files": (),
    }
    ok_att = lambda _s, _c, _b: (True, [_fake_gh_entry(digest="s48")])  # noqa: E731
    plan = plan_upgrade(snap, repo_name=_T_ORG, verify_attest_fn=ok_att)
    if (plan["blocking_errors"] or not plan["pre_hook_clean"]
            or plan["compat"]["retired_knobs"] != ["REFLECT_OLD_BOOL", "REFLECT_OLD_EMPTY", "REFLECT_OLD_ZERO"]
            or plan["compat"]["retired_carriers"] != ["REFLECT_OLD_BOOL=False", "REFLECT_OLD_ZERO=0"]):
        return False
    fin, _ = finalize_migrated_anchors(plan, post_local_scripts={"cfg-local/hook.py": "h_new"})
    if not fin or fin["local_scripts"]["cfg-local/hook.py"] != "h_new" or fin["knobs_sha256"] != "k19":
        return False
    dirty_plan = plan_upgrade({**snap, "dst_local_scripts": {"cfg-local/hook.py": "h_tampered"}}, repo_name=_T_ORG, verify_attest_fn=ok_att)
    dfin, _ = finalize_migrated_anchors(dirty_plan, post_local_scripts={"cfg-local/hook.py": "h_tampered"})
    # Custom hook path must match exact hook_rel (not any */hook.py).
    other_plan = plan_upgrade({**snap, "hook_rel": "reflect-local/hook.py"}, repo_name=_T_ORG, verify_attest_fn=ok_att)
    return (not dirty_plan["pre_hook_clean"] and bool(dfin)
            and dfin["local_scripts"]["cfg-local/hook.py"] == "h_old"
            and not other_plan["pre_hook_clean"])


def _selftest_legacy_shapes_and_upgrade_plan():
    pub_key_name = "upstream_" + "release_pub"
    shapes = [
        {"repo": _T_ORG, "approver_pub": "PUB", "suite_seq": "1", "custom_meta": "keep-me", "questions": {_T_Q: "q1"}},
        {"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "suite_seq": 1,
         "lock_core": True, "off_gates": ["doctor.py"], "questions_dir": "questions",
         "principles": {"principles_md_sha256": "p"},
         "questions": {_T_Q: {"sha256": "q1", "status": "resolved", "settling": "x"}}},
        {"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "suite_seq": 19,
         "policy_files": {"secrets.json": "s1"}, "questions": {_T_Q: {"sha256": "q1", "body_sha256": "b1"}}},
        {"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "suite_seq": 24,
         pub_key_name: "OLD", "upstream_repo": TRUSTED_UPSTREAM_REPO, "questions": {_T_Q: {"sha256": "q1"}}},
        {"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "suite_seq": 46,
         "upstream_repo": TRUSTED_UPSTREAM_REPO, "upstream_workflow": DEFAULT_UPSTREAM_WORKFLOW,
         "upstream_ref": DEFAULT_UPSTREAM_REF, "questions": {_T_Q: {"sha256": "q1"}}},
    ]
    rec: dict[str, list[dict[str, object]]] = {"receipts": []}
    for old in shapes:
        cur, probs = canonicalize_legacy_anchors(old)
        if probs or cur is None or is_legacy_anchor_shape(cur) or not isinstance(cur.get("suite_seq"), int):
            return False
        if verify_upgrade_commit(old, cur, repo_name=_T_ORG, receipt=rec) != []:
            return False
        if [p.code for p in verify_upgrade_commit(old, dict(cur, questions={_T_Q: "tampered"}), repo_name=_T_ORG, receipt=rec)] != ["approval.receipt_required"]:
            return False
    c0, _ = canonicalize_legacy_anchors(shapes[0])
    if not c0 or c0.get("custom_meta") != "keep-me" or c0.get("suite_seq") != 1:
        return False
    if [p.code for p in verify_upgrade_commit(shapes[0], shapes[1], repo_name=_T_ORG, receipt=rec)] != [_T_BROKEN]:
        return False
    return _selftest_upgrade_plan_hook()


def _selftest_retired_and_schema():
    old_f = {
        "zreflect/keep.py": "k1",
        "zreflect/unmod.py": "u1",
        "zreflect/mod.py": "m1",
        "zreflect/anch.py": "a1",
        "zreflect/absent.py": "x1",
        "../escape.py": "e1",
        "/abs/path.py": "e2",
        "C:\\win\\path.py": "e3",
        "zreflect/sym.py": "s1",
    }
    new_f = {"zreflect/keep.py": "k2"}
    disk = {"zreflect/unmod.py": "u1", "zreflect/mod.py": "m_dirty", "zreflect/anch.py": "a1", "zreflect/sym.py": "s1"}
    rp = plan_retired_files(old_f, new_f, anchored_paths=("zreflect/anch.py",), disk_hashes=disk, unsafe_paths=("zreflect/sym.py",))
    retired_ok = rp == {
        "delete": ["zreflect/unmod.py"],
        "skip_modified": ["zreflect/mod.py"],
        "skip_anchored": ["zreflect/anch.py"],
        "skip_unsafe": ["../escape.py", "/abs/path.py", "C:\\win\\path.py", "zreflect/sym.py"],
        "absent": ["zreflect/absent.py"],
    }
    rp_no_disk = plan_retired_files({"zreflect/a.py": "1"}, {})
    no_disk_ok = rp_no_disk["skip_modified"] == ["zreflect/a.py"] and rp_no_disk["delete"] == []
    schema_ok = (
        eval_seal_schema({"files": {}}) == []
        and eval_seal_schema({"seal_schema": 1, "suite_seq": 5, "min_upgrade_from": 3}) == []
        and [p.code for p in eval_seal_schema({"seal_schema": 99})] == ["seal.broken"]
        and [p.code for p in eval_seal_schema({"seal_schema": True})] == ["seal.broken"]
        and [p.code for p in eval_seal_schema({"min_upgrade_from": True, "suite_seq": 5})] == ["seal.broken"]
        and [p.code for p in eval_seal_schema({"min_upgrade_from": 6, "suite_seq": 5})] == ["seal.broken"]
    )
    files = {_T_FILE: sha256_text("a")}
    seal_d = {
        "seal_schema": 1, "min_upgrade_from": 20, "upstream_repo": TRUSTED_UPSTREAM_REPO,
        "suite_seq": 48, "tree_sha256": compute_tree_sha(files), "files": files,
    }
    dst_anc = {
        "schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "upstream_repo": TRUSTED_UPSTREAM_REPO,
        "upstream_workflow": DEFAULT_UPSTREAM_WORKFLOW, "upstream_ref": DEFAULT_UPSTREAM_REF,
        "revoked_ids": [], "suite_seq": 19, "suite_tree_sha256": "t19", "knobs_sha256": "k19",
        "local_scripts": {}, "questions": {},
    }
    too_old = plan_upgrade({
        "src_seal": seal_d, "src_seal_sha256": "s48", "src_files": files,
        "dst_anchors": dst_anc, "dst_head_anchors": dst_anc, "dst_seal": {"files": {"zreflect/old.py": "o1"}},
        "dst_retired_hashes": {"zreflect/old.py": "o1"},
    }, repo_name=_T_ORG)
    upgrade_old_ok = (
        [p.code for p in too_old["blocking_errors"]] == ["trust.upgrade_too_old"]
        and too_old["retired_plan"]["delete"] == ["zreflect/old.py"]
    )
    compat_explicit = classify_compat(
        dst_anc, dict(seal_d, retired_knobs={"REFLECT_EXP": None}),
        dst_gates=(), src_gates=(), dst_knobs={"REFLECT_EXP": "1", "REFLECT_OTHER": "2"},
        src_registry=set(), off_gates=(),
    )
    return retired_ok and no_disk_ok and schema_ok and upgrade_old_ok and compat_explicit["retired_knobs"] == ["REFLECT_EXP"]


def _selftest_attest_fail_closed():
    base_entry = _fake_gh_entry(digest="sealsha")
    base_cert = dict(base_entry["verificationResult"]["signature"]["certificate"])
    base_stmt = dict(base_entry["verificationResult"]["statement"])
    no_runner = {k: v for k, v in base_cert.items() if k != "RunnerEnvironment"}
    empty_signer = dict(base_cert, BuildSignerURI="")
    no_repo = {k: v for k, v in base_cert.items() if k != "SourceRepository"}
    no_ref = {k: v for k, v in base_cert.items() if k != "SourceRepositoryRef"}
    return (
        _attest_cert_probs(base_cert, TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF, _SEAL_TARGET) == []
        and [p.code for p in _attest_cert_probs(no_runner, TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF, _SEAL_TARGET)] == ["approval.scope_mismatch"]
        and [p.code for p in _attest_cert_probs(empty_signer, TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF, _SEAL_TARGET)] == ["approval.scope_mismatch"]
        and [p.code for p in _attest_cert_probs(no_repo, TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF, _SEAL_TARGET)] == ["approval.scope_mismatch"]
        and [p.code for p in _attest_cert_probs(no_ref, TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF, _SEAL_TARGET)] == ["approval.scope_mismatch"]
        and _attest_stmt_probs(base_stmt, "sealsha", _SEAL_TARGET) == []
        and [p.code for p in _attest_stmt_probs(base_stmt, None, _SEAL_TARGET)] == ["approval.hash_mismatch"]
        and [p.code for p in _attest_stmt_probs(base_stmt, "", _SEAL_TARGET)] == ["approval.hash_mismatch"]
    )


def _cases():
    return [
        ("★ trust_core.migrate_4_laws", _selftest_migration),
        ("★ trust_core.static_contract_defaults", _selftest_static_contract),
        ("★ trust_core.seal_and_attestation", _selftest_seal_and_receipt),
        ("★ trust_core.attest_fail_closed", _selftest_attest_fail_closed),
        ("★ trust_core.bundle_candidate_selection", _selftest_bundle_candidate_selection),
        ("★ trust_core.anchors_head_integrity", _selftest_anchors_integrity),
        ("★ trust_core.classify_suite_transition", _selftest_classify_transition),
        ("★ trust_core.hybrid_pq_dual_sig", _selftest_hybrid_pq),
        ("★ trust_core.legacy_shapes_and_upgrade_plan", _selftest_legacy_shapes_and_upgrade_plan),
        ("★ trust_core.retired_files_and_seal_schema", _selftest_retired_and_schema),
    ]


if __name__ == "__main__":
    raise SystemExit(main_selftest_or(
        sys.argv[1:], M("seal.title"), _cases, lambda _a: fatal(M("trust.unknown_command"))))
