---
name: einfacht
description: >
  Trust v2 contract, out-of-band approvals (`trust.py --submit/--sync/--auto`),
  painless suite upgrades (`--upgrade` via GitHub Actions OIDC `gh attestation verify`
  & `SUITE.sig.jsonl`), extensions, knobs, and
  ledgers for Einfacht repos. Use whenever working with `zreflect/`, `ANCHORS.json`,
  `SEAL.json`, `FACTS.json`, `knobs.json`, or `approval.*`/`seal.*` gate errors.
disable-model-invocation: true
---

# Einfacht

Deterministic gate & fact-ledger suite (`rc=0` pass or `OFF:`, `rc=1` criterion fail / pending `--submit`, `rc=2` `FATAL:`). **`OFF:` is never a pass.** Prefix `REFLECT_LANG=en|zh|de` for human-readable `--help` and `knobs.py --list`.

## 1. Suite vs. Consumer Boundary

- **Sealed core (`zreflect/` + `ruff.toml`)**: Verified by `zreflect/SEAL.json`. Consumers **never** edit files inside `zreflect/`, never place custom scripts in `zreflect/`, and never run `trust.py --reseal` (upstream maintainer-only; `.github/workflows/attest-suite.yml` issues GitHub Actions OIDC build-provenance attestations for `zreflect/SEAL.json` on `main` pushes and `v*` tags, and repo-local gate `reflect-local/check_skill_sync.py` enforces staging `skills/einfacht/SKILL.md` whenever `zreflect/SUITE.sig.jsonl` is updated).
- **No middle layers (`no_middle_layers`, `check_layers.py`)**: Suite callers in `zreflect/*.py` invoke target functions directly; verbatim pass-through wrappers and single-use private forwarding wrappers are rejected.
- **Consumer extensions (`reflect-local/` or `REFLECT_LOCAL_DIR`)**: Put `measure_*.py` (`from facts import fact; def measure(): ...`), custom `check_*.py` (`GATE = meta(..., scopes=...)`), `principles.json`, and `hook.py` here. Custom gates do **not** need upstreaming and are guarded only by the consumer repo's `ANCHORS.json` (`local_scripts` -> `seal.core`), never `SUITE.sig.jsonl`.
- **Impact selection (`impact.py`)**: `zreflect/`, `reflect-local/`, `.github/`, `ANCHORS.json`, `knobs.json`, `SEAL.json`, and `git` errors fail-closed to all gates; normal project files only run gates matching their declared `knobs` or `scopes` (e.g. `"*"`, `"*.py"`).
- **Root carriers & config**: `knobs.json` · `ANCHORS.json` · `FACTS.json` · `STATE.md` · `PRINCIPLES.md` · `HISTORY.md` (or folder under `REFLECT_HISTORY_MODE=fold`) · `AGENTS.md` · `questions/*.md` · `secrets.json`.

## 2. Install & Upgrade Suite (`--upgrade` OIDC Verification + `suite.switch`)

- **Bootstrap a new consumer repo** (`facts.py --init` creates `ANCHORS.json` and a clean `reflect-local/hook.py` without copying upstream repo-local scripts):
  ```bash
  cp -r <suite>/zreflect <suite>/ruff.toml <repo>/
  python3 zreflect/facts.py --init && python3 zreflect/facts.py && python3 zreflect/facts.py --render-doc
  python3 reflect-local/hook.py --chain
  ```
- **Upgrade or switch suite versions (`gh attestation verify` + optional `suite.switch`)** (**never hand-copy `zreflect/`**):
  ```bash
  python3 zreflect/trust.py --check-upgrade <path-to-Einfacht>   # stateless compat report + retired hints
  python3 zreflect/trust.py --upgrade <path-to-Einfacht>
  # Bridging from a v1 (`sig19`/`sig20`) repo where old `trust.py` lacks OIDC: run the target suite's `trust.py` directly from the consumer repo (or pass `--repo <dst>`):
  python3 <path-to-Einfacht>/zreflect/trust.py --upgrade <path-to-Einfacht>
  ```
  Same-upstream forward upgrades (`new_seq >= old_seq`) verify `<suite>/zreflect/SEAL.json` during `--upgrade` via `gh attestation verify` (preferring offline `<suite>/zreflect/SUITE.sig.jsonl` when present on source, or live GitHub lookup when omitted) pinned to `ANCHORS.json`'s static contract: `upstream_repo` (default `ArchivalEra/Einfacht`), `upstream_workflow` (default `<repo>/.github/workflows/attest-suite.yml`), and `upstream_ref` (default `refs/heads/main`, configurable via `EINFACHT_UPSTREAM_WORKFLOW` / `EINFACHT_UPSTREAM_REF`), requiring `github-hosted` runner provenance. OIDC verification runs only at `--upgrade` time (`SUITE.sig.jsonl` is never written to or trusted at runtime in the target repo); landing upgraded `zreflect/` / `PRINCIPLES.md` changes into a `lock_core` repo goes through `--submit` / `--sync` (`seal.core` and, when rules changed, `principles.edit`). Arbitrarily switching versions, branches, or distros (downgrades `new_seq < old_seq`, or changing `upstream_repo` / `upstream_workflow` / `upstream_ref`) requires an owner-signed non-delegable `suite.switch` receipt alongside valid target GitHub OIDC attestation. `--upgrade` atomically swaps `zreflect/` + `ruff.toml`, emits non-blocking retired gate/knob hints (`format_compat_hints`), preserves `reflect-local/`, cleans stale `pre-push` wrappers and `doc_py_sha256`, refreshes `FACTS.json` / `STATE.md` / `PRINCIPLES.md` / `hook.py --chain`, and updates `ANCHORS.json` with zero upgrade history table.

## 3. Filing & Landing Approval Requests (`--submit` / `--sync` / `--auto`)

Gates and git hooks verify **purely read-only** (`auto_sync=False`) and never contact the approver. Re-running gates on `approval.*` or `seal.*` errors never files a request. Use the explicit 3-step loop (or `--auto` to run all three in one command):

```bash
python3 zreflect/trust.py --submit    # 1. POST missing requests; rc=1 while pending is expected
# 2. Approver approves out-of-band (Web UI or authorized approver thread for this repo)
python3 zreflect/trust.py --sync      # 3. GET /receipts?repo=<id> -> .git/einfacht-receipt.json, verify locally & advance ANCHORS.json
python3 zreflect/registry.py --run commit

# Or one-shot: submit, poll until pending_count == 0 (default & min 120s), then sync uninterrupted:
python3 zreflect/trust.py --auto      # or --auto 180 / --auto=180
```

- **`--auto [sec]`**: Independent top-level flag (mutually exclusive with other action flags; `< 120` or non-integer -> `approval.auto_bad_timeout`, `rc=2`). Runs `--submit`, then polls `GET /receipts?repo=<id>` every `2s` until `pending_count == 0` (refuses older approvers missing `pending_count` with `approval.auto_unsupported`, `rc=2`; timeout -> `approval.auto_timeout`, `rc=1`). Once `pending_count == 0`, `--sync` runs uninterrupted (not cut off by timeout; main-thread `SIGINT`/`SIGTERM` deferred until writes finish; denied/withdrawn items still sync approved receipts and exit `2`).

- **`rc=1` on `--submit` is normal**: `--submit` prints `approval.request_submitted` (`req-...`, URL) and exits `1` whenever requests stay `pending` (only zero changes or auto-delegated `delegate_30m` hits exit `0`). Do not fall back to manual `POST /requests`. Re-running `--submit` atomically reconciles the repo's pending queue (`POST /requests/reconcile`, preserving unchanged IDs and superseding reverted/orphan pending requests, with `404` fallback); denied targets still trigger `approval.request_rejected_duplicate`.
- **Preflight traps before `--submit` can file**:
  - `seal.file_tampered` / `seal.unlisted_file`: `--submit` validates `zreflect/SEAL.json` on disk first and aborts if anything in `zreflect/` changed or is unlisted. Restore `zreflect/` (`--upgrade` or git checkout) and move custom code to `reflect-local/`.
  - `approval.anchors_broken`: never hand-edit or `git rm ANCHORS.json` (`HEAD:ANCHORS.json` enforces unchanged `repo`, `lock_core`, monotonic `revoked_ids`; key changes require non-delegable `key.rotate` by old keys, downgrades / cross-distro switches require non-delegable `suite.switch`, and `questions_dir` may change only alongside an approved `knobs.json` `gate.off` receipt). Only `--init`, `--migrate`, `--upgrade`, and `--sync` modify `ANCHORS.json`.
- **Automatic target-to-action mapping in `--submit`**:
  - `ANCHORS.json` (key changes) -> `key.rotate` *(non-delegable)*
  - `knobs.json`, or added `REFLECT_OFF_GATES` basenames (`check_*.py`, `doctor.py`) -> `gate.off`
  - `REFLECT_NO_PRINCIPLES` -> `principles.disable`
  - `reflect-local/*.py` & `reflect-local/principles.json` -> `seal.core`
  - `PRINCIPLES.md` -> `principles.edit` *(`zreflect/doc.py` covered solely by `SEAL.json`)*
  - `questions/*.md` -> `question.create` / `question.modify` / `question.delete` *(exempt: settling -> `resolved`, or toggling `ready-for-human` <-> `ready-for-agent` with identical body & `Settling:`)*
  - `zreflect/SEAL.json` -> `suite.switch` *(non-delegable, on downgrades / cross-origin / cross-branch switches)* or `seal.core` *(local core edit or post-`--upgrade` landing)*
- **Env & paths**: `EINFACHT_APPROVER_URL` (default `http://127.0.0.1:18443`), `EINFACHT_APPROVAL_RECEIPT` (default `<git-common-dir>/einfacht-receipt.json`, shared across worktrees), `EINFACHT_APPROVER_PUB` / `/etc/einfacht-approver/signing_pub.pem` (POSIX) or `%ProgramData%\einfacht-approver\signing_pub.pem` (Windows, via `trust.default_system_pub_dir()`). `ANCHORS.json["repo"]` (`<owner>/<repo>` from `origin`, else dirname) must match the bound approver keychain.

## 4. Facts, Knobs & Ledgers

- **Facts (`guard.refuse_changed`)**: Never hand-edit `FACTS.json` or `<!-- AUTO:* -->`. Run `python3 zreflect/facts.py --accept-changes[=k1,k2]` (`--allow-drop` when changing keys), then `python3 zreflect/facts.py --render-doc`. Set `"REFLECT_MEASURE_MODULE": "measure_<name>"` in `knobs.json`.
- **Knobs (`os.environ > knobs.json > REGISTRY`)**: `knobs.json` rejects `""` except `"REFLECT_READMES": ""` (off). Use `"REFLECT_READMES": "README.md"` for single-README; `"REFLECT_NO_PRINCIPLES": "1"` to disable principles (with approval).
- **Questions (`questions/NN-slug.md`)**: `**Status:**` in `{ready-for-agent, ready-for-human, resolved}` (never delete to close); `**Settling:**` must start with a runnable command/path (never prose; or `none`/`does not exist` while unbuilt). If an older question's filing premise is overturned by later architecture changes, document the overturned rationale and outcome in `HISTORY.md` (or inside `HISTORY/` when `REFLECT_HISTORY_MODE=folder`, where root `HISTORY.md` is forbidden) before retiring or updating it (with `question.modify` / `question.delete` approval via `--submit`).
- **Policy JSONs (`ANCHORS.json["policy_files"]`)**: Active policy files (`secrets.json`, `invariants.json`, `right.json`, `upstream-lock.json`, `pins.json`, `ab.json`, `world.json`, `doctor.json`) are SHA-256 anchored and require `seal.core` approval via `--submit` on add/edit/delete.
- **Distribution & License Contracts**: `check_right` / `right.json` is retired; for license compliance, attribution, and release contracts, use `Static-Contract` (`l2` `licenses.json` + ORT + `v2` Immutable Releases / Sigstore).
- **Verification**: `registry.py --run commit` · `registry.py --run start-of-work` · `harness.py` · `examples.py --all` · `trust.py --migrate` (schema v1 -> v2). Report suite bugs upstream (`ArchivalEra/Einfacht`), never patch core locally.
