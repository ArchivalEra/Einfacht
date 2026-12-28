#!/usr/bin/env python3
"""Pure Layer-2 trust logic: canonical hashing, 4-law anchor migration, and offline receipt/seal evaluation."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone

from gate import fatal, main_selftest_or
from i18n import M

MODULE = {"selftest": True}

ANCHOR_SCHEMA = 2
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
CONTROLLED_FILES = frozenset({_KNOBS_JSON, "steps.json", "ruff.toml"})
POLICY_KNOBS = ("REFLECT_SECRETS", "REFLECT_DOCTOR")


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


_SIG_FIELDS = frozenset({"sig", "pq_sig"})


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


TRUSTED_UPSTREAM_REPO = "ArchivalEra/Einfacht"
DEFAULT_UPSTREAM_WORKFLOW = f"{TRUSTED_UPSTREAM_REPO}/.github/workflows/attest-suite.yml"
DEFAULT_UPSTREAM_REF = "refs/heads/main"
ATTEST_BUNDLE_NAME = "SUITE.sig.jsonl"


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
    if wf_part != norm_exp:
        return False
    return (not ref_part) or (ref_part == exp_ref)


def _attest_cert_probs(cert, exp_repo, exp_wf, exp_ref, target):
    if not isinstance(cert, dict) or not cert:
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    runner = cert.get("RunnerEnvironment")
    if runner and str(runner).lower() != "github-hosted":
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    src_repo = cert.get("SourceRepository")
    if src_repo and src_repo != exp_repo:
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    src_ref = cert.get("SourceRepositoryRef")
    if src_ref and src_ref != exp_ref:
        return [M("approval.scope_mismatch", action=_SUITE_ATTEST, target=target)]
    signer_uri = cert.get("BuildSignerURI") or cert.get("SubjectAlternativeName") or ""
    if signer_uri and not _workflow_matches(str(signer_uri), exp_wf, exp_ref):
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
    if seal_sha256:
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
    if isinstance(raw, str):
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
    return []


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


def _match_verified_entries(entries, exp_repo, exp_wf, exp_ref, seal_sha256, target):
    first_probs = None
    for entry in entries:
        vr = entry.get("verificationResult") if isinstance(entry.get("verificationResult"), dict) else entry
        cert = ((vr.get("signature") or {}).get("certificate") or {}) if isinstance(vr.get("signature"), dict) else {}
        probs = _attest_cert_probs(cert, exp_repo, exp_wf, exp_ref, target) or _attest_stmt_probs(vr.get("statement"), seal_sha256, target)
        if not probs:
            return []
        first_probs = first_probs or probs
    return first_probs or [M("approval.signature_invalid", target=target)]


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
    entries = parse_attest_entries(verified_out)
    return _match_verified_entries(entries, exp_repo, exp_wf, exp_ref, seal_sha256, target)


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


def _validate_migrate_header(raw, suite_seq, *, allow_switch=False):
    if not isinstance(raw, dict) or not isinstance(raw.get("repo"), str) or not raw.get("repo"):
        return None, [M("approval.anchors_broken")]
    old_schema = raw.get("schema", 1)
    if not isinstance(old_schema, int) or isinstance(old_schema, bool) or old_schema < 1 or old_schema > ANCHOR_SCHEMA:
        return None, [M("approval.anchors_broken")]
    old_seq = safe_int(raw.get("suite_seq"), 0)
    new_seq = safe_int(suite_seq, 0) if suite_seq is not None else old_seq
    if old_seq is None or new_seq is None:
        return None, [M("approval.anchors_broken")]
    if new_seq < old_seq and not allow_switch:
        return None, [M("trust.suite_downgrade", old_seq=old_seq, new_seq=new_seq)]
    return new_seq, []


def _merged_local_scripts(raw, local_scripts):
    merged: dict[str, str] = {}
    if isinstance(raw.get("local_scripts"), dict):
        merged.update(raw["local_scripts"])
    if isinstance(local_scripts, dict):
        merged.update(local_scripts)
    return {k: merged[k] for k in sorted(merged)}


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


def _is_valid_hash_map(val):
    return isinstance(val, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in val.items())


def _copy_optional_anchor_fields(raw, out, pf, up_tuple):
    if isinstance(pf, dict):
        out["policy_files"] = {k: pf[k] for k in sorted(pf)}
    if raw.get("pq_pub"):
        out["pq_pub"] = raw["pq_pub"]
    for key, val in zip(("upstream_repo", "upstream_workflow", "upstream_ref"), up_tuple, strict=True):
        if val:
            out[key] = val


def _clean_question_entry(val):
    if isinstance(val, dict):
        sha = val.get("sha256")
        return sha if isinstance(sha, str) and sha else None
    return val if isinstance(val, str) and val else None


def _migrate_questions(raw_questions):
    if raw_questions is None:
        return {}, []
    if not isinstance(raw_questions, dict):
        return None, [M("approval.anchors_broken")]
    out = {}
    for k, v in sorted(raw_questions.items()):
        cleaned = _clean_question_entry(v)
        if not isinstance(k, str) or not k or cleaned is None:
            return None, [M("approval.anchors_broken")]
        out[k] = cleaned
    return out, []


def migrate_anchors(raw, *, local_scripts=None, suite_seq=None, suite_tree_sha=None,
                    upstream_repo=None, upstream_workflow=None, upstream_ref=None,
                    allow_switch=False):
    """4-law migration algebra (schema 1 -> 2): total, scope-preserving, idempotent, monotonic unless `allow_switch`."""
    new_seq, probs = _validate_migrate_header(raw, suite_seq, allow_switch=allow_switch)
    if probs or new_seq is None:
        return None, probs
    pf = raw.get("policy_files")
    if "policy_files" in raw and pf is not None and not _is_valid_hash_map(pf):
        return None, [M("approval.anchors_broken")]
    raw_ls = raw.get("local_scripts")
    if "local_scripts" in raw and raw_ls is not None and not _is_valid_hash_map(raw_ls):
        return None, [M("approval.anchors_broken")]
    rev = raw.get("revoked_ids")
    if "revoked_ids" in raw and not _is_valid_revoked_ids(rev):
        return None, [M("approval.anchors_broken")]
    questions, q_probs = _migrate_questions(raw.get("questions"))
    if q_probs or questions is None:
        return None, q_probs
    if local_scripts is not None and not _is_valid_hash_map(local_scripts):
        return None, [M("approval.anchors_broken")]
    ls_merged = _merged_local_scripts(raw, local_scripts)
    out = {
        "schema": ANCHOR_SCHEMA,
        "repo": raw["repo"],
        "approver_pub": raw.get("approver_pub"),
        "revoked_ids": list(rev or ()),
        "suite_seq": new_seq,
        "suite_tree_sha256": suite_tree_sha if suite_tree_sha is not None else raw.get("suite_tree_sha256", ""),
        "knobs_sha256": raw.get("knobs_sha256", "NONE"),
        "local_scripts": ls_merged,
        "questions": questions,
    }
    up_tuple = _migrated_upstream_fields(raw, upstream_repo, upstream_workflow, upstream_ref, allow_switch)
    _copy_optional_anchor_fields(raw, out, pf, up_tuple)
    return out, []


def eval_seal_files(expected_files, actual_hashes, expected_tree_sha=None):
    """Purely compare `SEAL.json` `files` map (`{rel: sha256}`) against disk hashes; return list of `Message`."""
    if not isinstance(expected_files, dict) or not expected_files:
        return [M("seal.broken", path=_SEAL_TARGET)]
    probs = []
    for rel in sorted(expected_files):
        entry = expected_files[rel]
        exp_sha = entry if isinstance(entry, str) and entry else None
        if not exp_sha:
            return [M("seal.broken", path=_SEAL_TARGET)]
        got = actual_hashes.get(rel)
        if got is None:
            probs.append(M("seal.file_missing", file=rel))
        elif got != exp_sha:
            probs.append(M("seal.file_tampered", file=rel))
    probs.extend(M("seal.unlisted_file", file=rel) for rel in sorted(actual_hashes) if rel not in expected_files)
    if expected_tree_sha and compute_tree_sha(expected_files) != expected_tree_sha:
        probs.append(M("seal.broken", path=_SEAL_TARGET))
    return probs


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


def _eval_questions_anchor(head_anc, cur_anc, *, receipt, repo_name, pub, revoked, verify_sig_fn,
                           pq_pub=None, now=None):
    h_q = head_anc.get("questions", {})
    c_q = cur_anc.get("questions", {})
    if not isinstance(h_q, dict) or not isinstance(c_q, dict):
        return [M("approval.anchors_broken")]
    return eval_hash_map(
        h_q, c_q, receipt=receipt, repo_name=repo_name, pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn)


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
    h_schema = head_anchors.get("schema", 1)
    c_schema = cur_anchors.get("schema", 1)
    if (isinstance(h_schema, bool) or not isinstance(h_schema, int)
            or isinstance(c_schema, bool) or not isinstance(c_schema, int)
            or h_schema < 1 or c_schema < 1 or c_schema < h_schema):
        return [M("approval.anchors_broken")]
    h_rev = head_anchors.get("revoked_ids")
    c_rev = cur_anchors.get("revoked_ids")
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


def eval_key_rotation(head_anchors, cur_anchors, *, receipt, repo_name, pub, pq_pub, revoked,
                      verify_sig_fn, now=None):
    """Require an owner-signed `key.rotate` receipt when trust roots change."""
    prev_k = anchor_keys_digest(head_anchors)
    cur_k = anchor_keys_digest(cur_anchors)
    if prev_k == cur_k:
        return []
    return verify_receipt(
        receipt, repo_name=repo_name, action=KEY_ROTATE_ACTION, target=ANCHORS_FILE,
        prev_sha256=prev_k, target_sha256=cur_k, pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn,
    )


def _eval_local_anchor(head_anchors, cur_anchors, *, receipt, repo_name, pub, pq_pub, revoked,
                       verify_sig_fn, now=None):
    if "local_scripts" not in head_anchors:
        if "local_scripts" not in cur_anchors or _is_valid_hash_map(cur_anchors.get("local_scripts")):
            return []
        return [M("approval.anchors_broken")]
    return eval_hash_map(
        head_anchors.get("local_scripts"), cur_anchors.get("local_scripts"),
        receipt=receipt, repo_name=repo_name, pub_b64=pub, pq_pub=pq_pub,
        revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn)


def _eval_knobs_and_policy(head_anc, cur_anc, *, receipt, repo_name, pub, pq_pub, revoked,
                           verify_sig_fn, now=None):
    out = []
    if cur_anc.get("knobs_sha256", "NONE") != head_anc.get("knobs_sha256", "NONE"):
        out += verify_receipt(
            receipt, repo_name=repo_name, action=FILE_EDIT_ACTION, target=_KNOBS_JSON,
            prev_sha256=head_anc.get("knobs_sha256", "NONE"),
            target_sha256=cur_anc.get("knobs_sha256", "NONE"),
            pub_b64=pub, pq_pub=pq_pub, revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn)
    if "policy_files" in head_anc or "policy_files" in cur_anc:
        out += eval_hash_map(
            head_anc.get("policy_files"), cur_anc.get("policy_files"),
            receipt=receipt, repo_name=repo_name, pub_b64=pub, pq_pub=pq_pub,
            revoked_ids=revoked, now=now, verify_sig_fn=verify_sig_fn)
    return out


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
    return (
        eval_key_rotation(head_anc, cur_anc, **auth)
        + _eval_suite_switch_anchor(head_anc, cur_anc, **auth)
        + _eval_knobs_and_policy(head_anc, cur_anc, **auth)
        + _eval_local_anchor(head_anc, cur_anc, **auth)
        + _eval_questions_anchor(head_anc, cur_anc, **auth)
    )


_T_Q = "questions/01.md"
_T_ORG = "org/r"
_T_FILE = "zreflect/a.py"
_T_BROKEN = "approval.anchors_broken"


def _selftest_migration():
    v1 = {
        "schema": 1,
        "repo": "org/repo",
        "approver_pub": "PUB",
        "revoked_ids": ["r1"],
        "knobs_sha256": "aaa",
        "local_scripts": {"reflect-local/measure_app.py": "bbb"},
        "policy_files": {"secrets.json": "sss"},
        "principles": {"principles_md_sha256": "ddd"},
        "questions": {_T_Q: {"sha256": "eee", "status": "ready-for-agent"}},
    }
    m1, p1 = migrate_anchors(v1, local_scripts={"reflect-local/hook.py": "hhh"}, suite_seq=2, suite_tree_sha="ttt")
    if (p1 or not m1 or m1["schema"] != 2 or m1["suite_seq"] != 2
            or m1.get("policy_files") != {"secrets.json": "sss"}
            or "principles" in m1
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
        suite_seq=1, suite_tree_sha="old_t",
        upstream_repo="fork/a", allow_switch=True,
    )
    if (p_sw or not m_sw or m_sw["suite_seq"] != 1 or m_sw.get("upstream_repo") != "fork/a"
            or m_sw.get("upstream_workflow") != "fork/a/.github/workflows/attest-suite.yml"
            or any(k.startswith("upstream_") and k.endswith("_pub") for k in m_sw)):
        return False
    bad_pf, p_pf = migrate_anchors({"schema": 2, "repo": _T_ORG, "approver_pub": "PUB", "policy_files": ["secrets.json"]})
    bad_q, p_bq = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "questions": {_T_Q: 123}})
    bad_ls, p_ls = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "local_scripts": ["a.py"]})
    bad_rev_s, p_rs = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "revoked_ids": "abc"})
    bad_rev_i, p_ri = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "revoked_ids": ["r1", 123]})
    bad, p_bad = migrate_anchors({"schema": 1})
    return (bad is None and bad_pf is None and bad_q is None
            and bad_ls is None and bad_rev_s is None and bad_rev_i is None
            and bool(p_bad) and bool(p_pf) and bool(p_bq)
            and bool(p_ls) and bool(p_rs) and bool(p_ri)
            and p_bad[0].code == _T_BROKEN and p_pf[0].code == _T_BROKEN and p_bq[0].code == _T_BROKEN
            and p_ls[0].code == _T_BROKEN and p_rs[0].code == _T_BROKEN and p_ri[0].code == _T_BROKEN)


def _selftest_receipt_checks(ok_sig):
    r_pay = {"id": "rec-1", "delegation_id": "del-1", "repo": _T_ORG, "action": FILE_EDIT_ACTION,
             "target_path": _KNOBS_JSON, "prev_sha256": "a", "target_sha256": "b",
             "expires_at": "2099-01-01T00:00:00+00:00"}
    r_args = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _KNOBS_JSON,
              "prev_sha256": "a", "target_sha256": "b", "pub_b64": "PUB", "verify_sig_fn": ok_sig}
    if [p.code for p in verify_receipt({"payload": r_pay, "sig": "ok"}, revoked_ids=["del-1"], **r_args)] != ["approval.revoked"]:
        return False
    if [p.code for p in verify_receipt({"payload": {**r_pay, "expires_at": "2000-01-01T00:00:00+00:00"}, "sig": "ok"}, **r_args)] != ["approval.expired"]:
        return False
    sw_pay = {
        "id": "rec-sw-1", "delegation_id": "del-1", "repo": _T_ORG, "action": SUITE_SWITCH_ACTION,
        "target_path": _SEAL_TARGET,
        "prev_sha256": suite_switch_digest(TRUSTED_UPSTREAM_REPO, 19, "t19"),
        "target_sha256": suite_switch_digest("distro/a", 2, "t2"),
        "expires_at": "2099-01-01T00:00:00+00:00",
    }
    sw_ok = [p.code for p in verify_receipt(
        {"payload": sw_pay, "sig": "ok"}, repo_name=_T_ORG, action=SUITE_SWITCH_ACTION,
        target=_SEAL_TARGET, prev_sha256=sw_pay["prev_sha256"], target_sha256=sw_pay["target_sha256"],
        pub_b64="PUB", verify_sig_fn=ok_sig,
    )] == ["approval.scope_mismatch"]
    return sw_ok and (
        [p.code for p in verify_receipt({"payload": r_pay, "sig": "ok"}, verify_sig_fn=lambda *_: (False, "bad"),
                                        **{k: v for k, v in r_args.items() if k != "verify_sig_fn"})]
        == ["approval.signature_invalid"]
    )


def _fake_gh_entry(*, repo=TRUSTED_UPSTREAM_REPO, wf=DEFAULT_UPSTREAM_WORKFLOW, ref=DEFAULT_UPSTREAM_REF,
                   runner="github-hosted", digest="sealsha", ptype="https://slsa.dev/provenance/v1"):
    return {
        "attestation": {"dsseEnvelope": {"payload": "ok"}},
        "verificationResult": {
            "signature": {"certificate": {
                "RunnerEnvironment": runner,
                "SourceRepository": repo,
                "SourceRepositoryRef": ref,
                "BuildSignerURI": f"https://github.com/{wf}@{ref}",
            }},
            "statement": {
                "predicateType": ptype,
                "subject": [{"name": _SEAL_TARGET, "digest": {"sha256": digest}}],
            },
        },
    }


def _selftest_suite_attestation_checks(tree):
    seal_d = {"upstream_repo": TRUSTED_UPSTREAM_REPO, "suite_seq": 3, "tree_sha256": tree, "files": {_T_FILE: sha256_text("a")}}
    contract = upstream_static_contract({})
    good = lambda _s, _c, _b: (True, [_fake_gh_entry(digest="sealsha")])  # noqa: E731
    if verify_suite_attestation(seal_d, contract, verify_attest_fn=good, seal_sha256="sealsha") != []:
        return False
    if [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=None)] != ["approval.crypto_unavailable"]:
        return False
    if [p.code for p in verify_suite_attestation(dict(seal_d, tree_sha256="tampered"), contract, verify_attest_fn=good)] != ["approval.hash_mismatch"]:
        return False
    bad_digest = lambda _s, _c, _b: (True, [_fake_gh_entry(digest="other")])  # noqa: E731
    if [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=bad_digest, seal_sha256="sealsha")] != ["approval.hash_mismatch"]:
        return False
    bad_runner = lambda _s, _c, _b: (True, [_fake_gh_entry(runner="self-hosted")])  # noqa: E731
    bad_wf = lambda _s, _c, _b: (True, [_fake_gh_entry(wf="attacker/repo/.github/workflows/evil.yml")])  # noqa: E731
    bad_ref = lambda _s, _c, _b: (True, [_fake_gh_entry(ref="refs/heads/feature")])  # noqa: E731
    no_cert = lambda _s, _c, _b: (True, [{"verificationResult": {"statement": _fake_gh_entry()["verificationResult"]["statement"]}}])  # noqa: E731
    no_stmt = lambda _s, _c, _b: (True, [{"verificationResult": {"signature": _fake_gh_entry()["verificationResult"]["signature"]}}])  # noqa: E731
    return (
        [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=bad_runner, seal_sha256="sealsha")] == ["approval.scope_mismatch"]
        and [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=bad_wf, seal_sha256="sealsha")] == ["approval.scope_mismatch"]
        and [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=bad_ref, seal_sha256="sealsha")] == ["approval.scope_mismatch"]
        and [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=no_cert, seal_sha256="sealsha")] == ["approval.scope_mismatch"]
        and [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=no_stmt, seal_sha256="sealsha")] == ["approval.hash_mismatch"]
        and [p.code for p in verify_suite_attestation(seal_d, contract, verify_attest_fn=lambda *_a: (False, "attestation_missing"))] == ["approval.receipt_required"]
    )


def _selftest_seal_and_receipt():
    files = {_T_FILE: sha256_text("a")}
    tree = compute_tree_sha(files)
    if eval_seal_files(files, {_T_FILE: sha256_text("a")}, tree) != []:
        return False
    if [p.code for p in eval_seal_files(files, {_T_FILE: "bad"}, tree)] != ["seal.file_tampered"]:
        return False
    if [p.code for p in eval_seal_files(files, {_T_FILE: sha256_text("a"), "zreflect/x.py": "1"}, tree)] != ["seal.unlisted_file"]:
        return False
    ok_sig = lambda _p, _s, _pub: (True, None)  # noqa: E731
    return _selftest_suite_attestation_checks(tree) and _selftest_receipt_checks(ok_sig)


def _selftest_anchors_strict_checks(base, rec, req_code):
    co_q = dict(base, questions={_T_Q: "tampered"})
    leg_q = dict(base, questions={_T_Q: {"sha256": "q1", "status": "ready-for-agent"}})
    bad_q = dict(base, questions={_T_Q: 123})
    bad_ls = dict(base, local_scripts={"reflect-local/hook.py": None})
    return (
        eval_anchors_diff(base, dict(base), receipt=rec, repo_name=_T_ORG) == []
        and [p.code for p in eval_anchors_diff(base, co_q, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(leg_q, base, receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, leg_q, receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, bad_q, receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, bad_ls, receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, revoked_ids="r1"), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, revoked_ids=["r1", {"x": 1}]), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, schema=1), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, schema=True), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, schema="2"), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and is_revoked({"id": "a"}, "abc") is None
        and is_revoked({"id": "r1"}, 123) is None
        and [p.code for p in eval_hash_map({"a.py": {"sha": "x"}}, {}, receipt=rec, repo_name=_T_ORG, pub_b64="PUB")] == [_T_BROKEN]
        and [p.code for p in eval_hash_map({}, {"a.py": 123}, receipt=rec, repo_name=_T_ORG, pub_b64="PUB")] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(base, dict(base, repo="other/repo"), receipt=rec, repo_name="other/repo")] == [_T_BROKEN]
        and parse_iso(1e30) is None
        and safe_int("bad", 0) is None
        and safe_int(True, 0) is None
        and safe_int(1.5, 0) is None
    )


def _selftest_anchors_integrity():
    base = {
        "schema": 2, "repo": _T_ORG, "approver_pub": "PUB",
        "revoked_ids": ["r1"], "suite_seq": 1, "knobs_sha256": "k1",
        "local_scripts": {},
        "questions": {_T_Q: "q1"},
    }
    rec: dict[str, list[dict[str, object]]] = {"receipts": []}
    req_code = "approval.receipt_required"
    if not _selftest_anchors_strict_checks(base, rec, req_code):
        return False
    shrunk_rev = dict(base, revoked_ids=[])
    pq_base = dict(base, pq_pub="PQ_PUB")
    pq_tamper = dict(pq_base, pq_pub="OTHER_PQ")
    pq_drop = dict(base)
    up_base = dict(base, upstream_repo="fork/e", upstream_workflow="fork/e/.github/workflows/attest-suite.yml", upstream_ref=DEFAULT_UPSTREAM_REF)
    up_bad_wf = dict(up_base, upstream_workflow="fork/e/.github/workflows/evil.yml")
    up_bad_ref = dict(up_base, upstream_ref="refs/heads/tamper")
    up_bad_repo = dict(up_base, upstream_repo="other/e")
    rot_pay = {
        "id": "rec-rot", "repo": _T_ORG, "action": KEY_ROTATE_ACTION, "target_path": ANCHORS_FILE,
        "prev_sha256": anchor_keys_digest(pq_base), "target_sha256": anchor_keys_digest(pq_tamper),
        "expires_at": "2099-01-01T00:00:00+00:00",
    }
    dual_rot = _hybrid_dual_verify([])
    rot_ok = eval_anchors_diff(
        pq_base, pq_tamper,
        receipt={"payload": rot_pay, "sig": "s1", "pq_sig": "pqs1"},
        repo_name=_T_ORG, verify_sig_fn=dual_rot,
    ) == []
    rot_deleg = [p.code for p in eval_anchors_diff(
        pq_base, pq_tamper,
        receipt={"payload": {**rot_pay, "delegation_id": "del-1"}, "sig": "s1", "pq_sig": "pqs1"},
        repo_name=_T_ORG, verify_sig_fn=dual_rot,
    )] == ["approval.scope_mismatch"]
    sw_head = dict(base, suite_seq=19, suite_tree_sha256="t19", upstream_repo=TRUSTED_UPSTREAM_REPO)
    sw_cur = dict(sw_head, suite_seq=2, suite_tree_sha256="t2", upstream_repo="distro/a",
                  upstream_workflow="distro/a/.github/workflows/attest-suite.yml", upstream_ref="refs/tags/v2.0")
    sw_rec = [
        {"payload": {"id": "rec-sw", "repo": _T_ORG, "action": SUITE_SWITCH_ACTION, "target_path": _SEAL_TARGET,
                     "prev_sha256": suite_switch_digest(TRUSTED_UPSTREAM_REPO, 19, "t19"),
                     "target_sha256": suite_switch_digest("distro/a", 2, "t2", "distro/a/.github/workflows/attest-suite.yml", "refs/tags/v2.0"),
                     "expires_at": "2099-01-01T00:00:00+00:00"}, "sig": "s1"},
    ]
    sw_ok = eval_anchors_diff(sw_head, sw_cur, receipt={"receipts": sw_rec}, repo_name=_T_ORG, verify_sig_fn=dual_rot) == []
    return (
        rot_ok
        and rot_deleg
        and sw_ok
        and [p.code for p in eval_anchors_diff(base, shrunk_rev, receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN]
        and [p.code for p in eval_anchors_diff(pq_base, pq_tamper, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(pq_base, pq_drop, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(up_base, up_bad_wf, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(up_base, up_bad_ref, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(up_base, up_bad_repo, receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(sw_head, dict(sw_head, suite_seq=2), receipt=rec, repo_name=_T_ORG)] == [req_code]
        and [p.code for p in eval_anchors_diff(base, dict(base, approver_pub=""), receipt=rec, repo_name=_T_ORG)] == [_T_BROKEN])


def _selftest_classify_transition():
    head = {
        "schema": 2, "suite_seq": 10, "suite_tree_sha256": "t10",
        "upstream_repo": "fork/a",
        "upstream_workflow": "fork/a/.github/workflows/rel.yml",
        "upstream_ref": "refs/heads/release",
    }
    seal_same = {"upstream_repo": "fork/a", "suite_seq": 11, "tree_sha256": "t11"}
    tr_up = classify_suite_transition(head, seal_same, is_seal=True)
    tr_wf = classify_suite_transition(head, seal_same, target_workflow="fork/a/.github/workflows/evil.yml", is_seal=True)
    tr_ref = classify_suite_transition(head, seal_same, target_ref="refs/heads/evil", is_seal=True)
    tr_down = classify_suite_transition(head, {"upstream_repo": "fork/a", "suite_seq": 9, "tree_sha256": "t9"}, is_seal=True)
    tr_bad = classify_suite_transition(head, {"suite_seq": "nope"}, is_seal=True)
    anc_spoof = {
        "schema": 2, "suite_seq": 10, "suite_tree_sha256": "t10",
        "upstream_repo": "fork/a", "tree_sha256": "",
    }
    tr_spoof = classify_suite_transition(head, anc_spoof, is_seal=False)
    tr_tree_spoof = classify_suite_transition(head, dict(head, suite_tree_sha256="t10_new", tree_sha256="t10"), is_seal=False)
    return (
        tr_up is not None and tr_up["kind"] == "upgrade" and tr_up["tree_changed"] is True
        and tr_up["t_contract"] == tr_up["h_contract"]
        and tr_wf is not None and tr_wf["kind"] == "switch"
        and tr_ref is not None and tr_ref["kind"] == "switch"
        and tr_down is not None and tr_down["kind"] == "downgrade"
        and tr_spoof is not None and tr_spoof["kind"] == "switch"
        and tr_tree_spoof is not None and tr_tree_spoof["tree_changed"] is True
        and tr_bad is None
    )


def _hybrid_dual_verify(seen_pubs):
    def _fn(_p, sig, pub):
        seen_pubs.append(pub)
        if (pub == "PUB" and sig == "s1") or (pub == "PQ_PUB" and sig == "pqs1"):
            return True, None
        return False, "signature_invalid"
    return _fn


def _selftest_hybrid_pq():
    r_pay = {"id": "rec-pq", "repo": _T_ORG, "action": FILE_EDIT_ACTION,
             "target_path": _KNOBS_JSON, "prev_sha256": "a", "target_sha256": "b",
             "expires_at": "2099-01-01T00:00:00+00:00"}
    flat_single = {**r_pay, "sig": "s1"}
    flat_hybrid = {**r_pay, "sig": "s1", "pq_sig": "pqs1"}
    if canonical_payload(flat_single) != canonical_payload(flat_hybrid):
        return False
    seen_pubs: list[str] = []
    dual_fn = _hybrid_dual_verify(seen_pubs)
    r_kw = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _KNOBS_JSON,
            "prev_sha256": "a", "target_sha256": "b", "pub_b64": "PUB", "verify_sig_fn": dual_fn}
    if verify_receipt(flat_hybrid, **r_kw) != [] or seen_pubs != ["PUB"]:
        return False
    seen_pubs.clear()
    if verify_receipt(flat_hybrid, pq_pub="PQ_PUB", **r_kw) != [] or seen_pubs != ["PUB", "PQ_PUB"]:
        return False
    miss_pq = [p.code for p in verify_receipt(flat_single, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
    bad_pq = [p.code for p in verify_receipt({**r_pay, "sig": "s1", "pq_sig": "wrong"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
    bad_sig = [p.code for p in verify_receipt({**r_pay, "sig": "bad", "pq_sig": "pqs1"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
    env_inj = [p.code for p in verify_receipt({"payload": {**r_pay, "pq_sig": "pqs1"}, "sig": "s1"}, pq_pub="PQ_PUB", **r_kw)] == ["approval.signature_invalid"]
    no_pqc = lambda _p, _s, pub: (True, None) if pub == "PUB" else (False, "crypto_unavailable")  # noqa: E731
    unavail = [p.code for p in verify_receipt(flat_single, pq_pub="PQ_PUB", **{**r_kw, "verify_sig_fn": no_pqc})] == ["approval.crypto_unavailable"]
    m_pq, p_pq = migrate_anchors({"schema": 1, "repo": _T_ORG, "approver_pub": "PUB", "pq_pub": "PQ_PUB"})
    return miss_pq and bad_pq and bad_sig and env_inj and unavail and (not p_pq) and bool(m_pq and m_pq.get("pq_pub") == "PQ_PUB")


def _selftest_static_contract():
    d_repo, d_wf, d_ref = upstream_static_contract({})
    if (d_repo, d_wf, d_ref) != (TRUSTED_UPSTREAM_REPO, DEFAULT_UPSTREAM_WORKFLOW, DEFAULT_UPSTREAM_REF):
        return False
    f_repo, f_wf, f_ref = upstream_static_contract({"upstream_repo": "distro/a"})
    if (f_repo, f_wf, f_ref) != ("distro/a", "distro/a/.github/workflows/attest-suite.yml", DEFAULT_UPSTREAM_REF):
        return False
    c_repo, c_wf, c_ref = upstream_static_contract({
        "upstream_repo": "distro/b",
        "upstream_workflow": "distro/b/.github/workflows/custom.yml",
        "upstream_ref": "refs/tags/v2.0.0",
    })
    return (c_repo, c_wf, c_ref) == ("distro/b", "distro/b/.github/workflows/custom.yml", "refs/tags/v2.0.0")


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
    good = {**base, "id": "good"}
    fn = lambda _p, sig, _pub: (sig == "ok", None)  # noqa: E731
    kw = {"repo_name": _T_ORG, "action": FILE_EDIT_ACTION, "target": _T_Q,
          "prev_sha256": "p_cur", "target_sha256": "t1", "pub_b64": "PUB",
          "revoked_ids": ("revoked",), "verify_sig_fn": fn}
    other = {**base, "id": "other-target", "target_path": _KNOBS_JSON, "action": FILE_EDIT_ACTION}
    wrong_act = {**base, "id": "wrong-act", "action": "seal.core"}
    return (
        [p.code for p in verify_receipt(wrong_act, **kw)] == ["approval.scope_mismatch"]
        and verify_receipt({"receipts": [*bad_items, good]}, **kw) == []
        and [p.code for p in verify_receipt({"receipts": bad_items}, **kw)] == ["approval.revoked"]
        and [p.code for p in verify_receipt({"receipts": [bad_items[1]]}, **kw)] == ["approval.hash_mismatch"]
        and [p.code for p in verify_receipt({"receipts": [other]}, **kw)] == ["approval.receipt_required"]
    )


def _cases():
    return [
        ("★ trust_core.migrate_4_laws", _selftest_migration),
        ("★ trust_core.static_contract_defaults", _selftest_static_contract),
        ("★ trust_core.seal_and_attestation", _selftest_seal_and_receipt),
        ("★ trust_core.bundle_candidate_selection", _selftest_bundle_candidate_selection),
        ("★ trust_core.anchors_head_integrity", _selftest_anchors_integrity),
        ("★ trust_core.classify_suite_transition", _selftest_classify_transition),
        ("★ trust_core.hybrid_pq_dual_sig", _selftest_hybrid_pq),
    ]


if __name__ == "__main__":
    raise SystemExit(main_selftest_or(
        sys.argv[1:], M("seal.title"), _cases, lambda _a: fatal(M("trust.unknown_command"))))
