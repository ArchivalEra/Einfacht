# HISTORY

> The one carrier where prose is allowed. Everything here is an account of how a
> rule came to exist -- reproducible only under the conditions of that moment, so
> it is deliberately **outside the measured surface**. `check_history.py` proves
> that: if this file is ever declared in `REFLECT_DOCS`, its "as it was then"
> lines become live-state claims and every stale assertion in it turns red.

Path is configurable: `REFLECT_HISTORY` (default `HISTORY.md`, relative to the
audited repo root).

## Why prose is confined to this file

The suite has exactly two things that may claim "this is how it is": a rendered
machine block (from the ledger) and a judgement (a `RULES` entry with a command
that really runs). Everything else is narration, and narration rots: a sentence
written as true stays true-looking long after the code moved.

So narration gets one home and no others. When something needs explaining, the
explanation is either

* a criterion (it can be re-run, so it belongs in `RULES`), or
* history (it happened once, so it belongs here).

There is no third place, and the criteria keep it that way: `STATE.md` and
`PRINCIPLES.md` reject hand-written lines outside their title and intro
(`facts.hand_written_in_state`); every execution position must hold a command
(`criteria.exec_position_is_prose`); a near-copy of an assertion in two carriers
is a hand-copy (`echoes`).

## Entries

### Q46 + Q47: why mutating `upstream_release_pub` shifted from `anchors_broken` to `key.rotate`

Q46 initially locked `upstream_release_pub` / `upstream_repo` unconditionally with
`approval.anchors_broken`. Q47 immediately followed to introduce owner-signed
`key.rotate` receipts (`action='key.rotate'`), changing unsigned `upstream_*`
mutations from unconditional `approval.anchors_broken` to
`approval.receipt_required` while still blocking unapproved tampering. Q46's
settler was updated accordingly.

### `replay: false` never had a user

The ledger once had a per-fact opt-out: `replay: false` meant "do not re-run this
one". Its docstring called it "an exemption with a roster and a stated reason".
Nothing checked the reason, and measured over the whole ledger, **zero facts used
it**. It was a door, not a path -- and a door that makes "this fact stopped being
checkable" look exactly like "this fact passes".

First attempt at a cure was to require a reason field. That was worse: a prose
reason is unverifiable, so the ambiguity survived being documented. The tier was
deleted instead, together with `ledger.fact(replay=...)`. A value that cannot be
re-run in this environment does not belong in the ledger -- it belongs here.

### `why` fields were prose that nothing read

Six spec types required a `why` string. Four of them never put it in any output;
two did. Deleting the four and keeping the two was the first instinct, and it is
the wrong cut: the question is not "is this string printed" but "may free prose
live in a criterion file at all". It may not. All six were removed; the
information they were supposed to carry is carried by `evidence` (a command) and
`fixed_in` (a pointer to the correction).

### The 8-line window let rubbish through

`STATE.md` was allowed "up to 8 hand-written lines" before the rendered blocks.
The limit was meant to permit a title and a short intro. What it actually
permitted was seven lines of anything, at the top of the document whose whole
purpose is to render. The criterion is now positional: one `#` title, then a `>`
intro, then nothing but rendered blocks. Measured: a second `#` heading and a
`>` paragraph mid-document both used to pass.

### Similarity alone would have been noise on day one

The rule "the same assertion must not live in two carriers" started as a text
similarity check. Measured on this repo before shipping it: 44 texts across the
three carriers, 21 pairs at similarity 1.0 -- every one of them the ledger's
`principle.<id>` note quoting the rule's own sentence, because the rendered table
has to print it.

A gate that fires 21 times on its first run is a gate that gets switched off. So
the criterion became "similar texts **with no reference edge explaining the
overlap**", and the edge is granted only when the note is byte-identical to the
rule's sentence. Granting it on the key prefix alone was the second mistake: a
two-word paraphrase of that same note scored 0.916 and kept the edge, so the
copy went unreported -- precisely the case the module exists to catch.

### Three language packs, three ways to be wrong

Messages go through `M(code)` with three renders. Twice in one round a parameter
was deleted from the code but not from the templates: the English/latin packs
still interpolated `%(skipped)s` and `%(why)s`, raising `KeyError` at render
time. Because the repo's own carrier sets `REFLECT_LANG=zh`, the pre-commit hook
failed on every commit while a bare-environment run stayed green.

The lesson is not "remember to update packs" -- it is that a message template and
its call site are two copies of one contract, and nothing reconciled them. That
gap is why `check_i18n` now also compares placeholder sets against the call site
rather than only checking that every code has a translation.

### macOS was never a target, and the comment said otherwise

The CI matrix runs Linux and Windows. The comment above it used to say macOS was
skipped because "its differences do not touch anything this repo uses". That
sentence was a guess, not a measurement, and it was wrong: the hooks read the
knob carrier through `sh -c '...; env -0'`, and `env -0` is a GNU extension. BSD
`env` rejects it, and the failure handler was a bare `return` -- so on that
platform the **entire carrier was dropped silently**, `REFLECT_LANG` and
`REFLECT_DOCS` fell back to their defaults, and a renamed repo went red inside
the hooks with nothing said.

Two lessons, and only one of them is about macOS.

The first: "no test means no difference" is not a claim a repo can make. The
platform was never in the matrix, so the comment had nothing behind it.

The second is why the fix stayed even though macOS is out of scope. `env -0` is
failing when anything other than GNU coreutils provides `env`, which is a
property of the host, not of macOS. The parser now tries NUL-separated output and
falls back to one `NAME=VALUE` per line -- so a host without the extension gets a
working carrier instead of a silent one. The self-test drives that fallback
directly: it feeds `_plugin_exports` a fake `_sh` that refuses `-0` and requires
both paths to agree.


### Overturned & Superseded Questions (moved out of `questions/` when `wontfix` was abolished)

The following questions were overturned or superseded by newer architecture (`check_explain` complexity budget and Trust v2 `trust_core.py`/`trust.py` + `reflect-local/`), and are preserved here as historical context rather than live-verified criteria:

- `03-strict-docstrings.md`: superseded by `04` (`check_explain.py` complexity budget `300 + 120*branches + 60*args`).
- `26-lock-questions-and-delegated-akr-approval.md`, `29-fix-receipt-bundle-gitignore-and-repo-id.md`, `30-require-approval-for-new-questions-and-core-seal.md`, `31-multi-passphrase-approver-and-multi-repo-e2e.md`, `32-close-review-security-and-impact-gaps.md`, `33-close-env-cache-and-depth-escapes.md`, `34-wire-seal-auto-sync-and-anchor-origin.md`, `36-close-knobs-seal-and-inproc-audit-gaps.md`: Trust v1 (`seal.py` + `approval.py` + `reflect-hooks/`) milestones, superseded by Trust v2 (`trust_core.py` + `trust.py` + `reflect-local/`).
- `51-reissue-suite-sig-for-v1.md`: Premise (reissuing v1 `SUITE.sig` via `--release` / `upstream_release_pub` / `suite.release`) overturned and superseded by v2 GitHub Actions OIDC build-provenance attestations (`.github/workflows/attest-suite.yml`, `SUITE.sig.jsonl`, `gh attestation verify` / `verify_suite_attestation`) under Q60–Q69; legacy `SUITE.sig` and `--release` were retired cleanly rather than reissued.
- `46-split-local-and-upstream-release-anchors.md`: Preserves the core invariant (splitting local `approver_pub` from upstream verification anchors), while its v1 `upstream_release_pub` / `upstream_pq_pub` key fields were superseded by the v2 GitHub OIDC static contract `(upstream_repo, upstream_workflow, upstream_ref)` under Q60–Q65; `Settling:` updated accordingly.
- `04-sealed-core-and-zero-handcopy.md`, `05-prune-carrier-ledger-and-hooks.md`, `06-deepen-modules-and-prune-bloat.md`, `14-harden-registry-seal-knobs-and-hooks.md`, `22-close-seal-and-registry-tampering-gaps.md`: v1 module/seal milestones (`seal.py`, `criteria.py`, `ledger.py`, `Einfacht.env`, `registry.py --verify-seal` / `--reseal`); their architecture was superseded by Trust v2 + Q78–Q81 (`registry` runs phases/declarations, `trust` owns sealing/verification), with living invariants preserved directly in `doc.RULES` (`PRINCIPLES.md`) and gate selftests.
- `07-improve-log-signal-and-prune-noise.md`, `08-fix-core-mypy-type-contracts.md`, `09-fix-gates-mypy-and-pass-act-ci.md`, `10-close-execution-loops.md`, `11-eliminate-silent-downgrades.md`: Early transition milestones whose assertions re-ran `registry.py --verify-seal`, `mypy`, `examples.py`, and `harness.py` via `check_questions`; runtime/type invariants are now enforced directly by CI workflows, module selftests, and `doc.RULES`.

#### Archived Historical Receipt Questions (Q01–Q45, moved out under Q91)

The 22 resolved receipt-only questions below (no standalone `settlers/q*.py`; superseded by CI, `harness.py`, `doc.RULES`, or Q88 retirements) were archived from `questions/` under Q91 while keeping `18`, `20`, and `42` rewritten as concise behavioral contracts:

- `01-example.md`: Example question verifying both write guards block writes.
- `02-comment-triage.md`: Original `check_explain` function triage; superseded by complexity budget model (04) and later `check_explain` retirement (Q88).
- `12-spec-honesty-readme-and-history.md`: Removed `HIST_MARK` live-doc exemption, expanded `secrets` scan to `git ls-files`, aligned trilingual README structure, and validated `HISTORY` format.
- `13-wire-start-of-work-and-coverage-gaps.md`: Wired `start-of-work` into CI and closed `i18n`/`next`/`seal`/`knobs` blind spots.
- `15-harden-gate-wire-and-doc-exec.md`: Hardened `gate`/`i18n`/`doc`/`next` execution positions and wire protocol.
- `16-harden-facts-and-replay-integrity.md`: Hardened `facts`/`check_facts`/`check_facts_replay` ledger guards and verbatim replay.
- `17-harden-text-and-question-ledgers.md`: Hardened text, retraction, staleness, question, history, and README edge cases.
- `19-harden-python-static-gates-and-examples.md`: Closed Python static gate, `harness`, and `examples` coverage blind spots.
- `21-enforce-full-replay-of-questions-retractions-and-hooks.md`: Enforced full replay of resolved questions, retractions, and hook checks.
- `23-close-exec-position-and-i18n-wire-escapes.md`: Closed exec-position prose/newline escapes and `i18n` forged exemptions.
- `24-eliminate-handwritten-prose-in-living-docs-and-python.md`: Removed handwritten prose and line-level exemptions in living docs and Python.
- `25-close-static-spec-and-harness-remaining-gaps.md`: Closed `check_snapshots`, spec gate, `secrets` reason, `harness`, and `examples` gaps.
- `27-parallel-settling-replay-semantics.md`: Parallel settling field validation, sub-command dedup, and parallel replay semantics (later unified under Q86).
- `28-mechanical-affected-gate-rerun.md`: Pure mechanical affected-gate planner (`impact.py`), `registry --affected`, and run cache.
- `35-inprocess-selftest-and-perf.md`: In-process selftest dispatch, `_INPROC_CACHE` dedup, and red selftest `rc != 0`.
- `38-consolidate-trust-facts-and-impact.md`: Consolidated duplicate Trust, Facts/Replay, and `impact`/`harness` helpers.
- `39-unify-doc-seal-authorization.md`: Unified `doc.py` authorization under `SEAL.json`, retired `seal.doc`, and cleaned legacy `doc_py_sha256` (note: verbatim-identical `steps` with `40`).
- `40-decide-suite-signature-lifetime.md`: Decided v1 `suite.release` expiry handling (later retired with v1 signing under Q60–Q65; note: verbatim-identical `steps` with `39`, `on_zero` referenced deleted `suite.release`).
- `41-upgrade-retired-items-hint.md`: Added retired-items hint checks in `trust.py` `--upgrade`.
- `43-pqc-hybrid-crypto-agility.md`: Added `cryptography` multi-algorithm support and hybrid `Ed25519 + ML-DSA` signing.
- `44-forbid-history-md-in-folder-mode.md`: Forbade root `HISTORY.md` alongside folder history mode (mode dualism later slimmed in Q90).
- `45-no-middle-layers-gate.md`: Added `check_layers.py` middle-layer gate; retired under Q88.

### 2026-09-26 to 2026-12-03: From Anti-Hallucination Prototype & Structural Rot to Strict Layer Boundaries

1. **Fact System -> Standalone (`2026-09-26`–`2026-10-01`)**: Started on `2026-09-26` as `Octave-Full-Wasm`'s local "fact system" (`事实系统`) after recurring multi-agent failures where summaries claimed green while ledger counts drifted and checks passed vacuously; split out on `2026-09-27` into a standalone repository (`zcode-reflect` `v0.1.0`). Established measured facts (`FACTS.json` -> `STATE.md`), runnable `Settling:` questions, red-first `--selftest` gates, configurable repo knobs, and trilingual README sync (`2026-10-01`, `README.md` / `README.zh.md` / `README.de.md`).
2. **Sprawl ("infinite rot", `2026-10-02`–`2026-11-20`)**: Adding pluggable policy gates, hooks, Trust v1 modules (`seal.py`, `approval.py`), wrapper layers (`criteria.py`, `ledger.py`, `living.py`, `runner.py`, `machine.py`, `echoes.py`), `Einfacht.env`, and fragmented language packs accumulated cross-layer cycles, duplicate parsers, and slow commits.
3. **Pruning & Single-Origin Consolidation (`2026-10-07`–`2026-12-02`)**: Deleted shell shims and redundant micro-modules; consolidated `knobs.REGISTRY`, AST-discovered gates (`registry.py`), `doc.RULES`, 3 single-file language packs, `impact.py` scope selection, AST complexity budgets (`check_explain.py`), middle-layer enforcement (`check_layers.py`, `2026-12-02`), and a unified operator spec (`skills/einfacht/SKILL.md`).
4. **Trust v2 & Keyless OIDC Releases (`2026-11-21`–`2026-12-02`)**: Split `trust_core.py` pure algebra from `trust.py` I/O ports; isolated human out-of-band signing (Ed25519 + hybrid ML-DSA-65) in `Einfacht-Approver`; replaced v1 release signing with keyless GitHub Actions OIDC provenance (`attest-suite.yml`, `SUITE.sig.jsonl`, `--upgrade` via `gh attestation verify`, plus owner-signed `suite.switch`).
5. **Boundary Enforcement & CI Speedup (`2026-12-03`, Q78–Q81)**: Eliminated the final `knobs <-> i18n` and `check_questions <-> trust` cycles, moved `--verify-seal`/`--reseal` out of `registry.py` into `trust.py`, removed dual `GATE`/`MODULE` declarations, locked 6 AST layer/boundary rules directly into `doc.RULES` (`PRINCIPLES.md`), and brought full CI down to ~4 min on Linux (3m47s) and ~7 min on Windows (6m39s).

### 2026-12-06 to 2026-12-26: Structured Execution, Parallel Safety & Major Gate Slimming

1. **Structured `shell=False` Execution & Trust v2/OIDC Hardening (Q82–Q85)**: Replaced string-shell question headers and `FACTS.json` `cmd`/`calibrate` fields with structured `steps` (`argv`, `shell=False`) executed through `gate.run_steps`; tightened keyless OIDC attestation and Windows/POSIX compatibility across `trust.py` and CI.
2. **Unified Owner-Level Parallel Pool & `check_parallel.py` (Q86)**: Consolidated parallel execution under a strict JSON-only `REFLECT_PARALLEL` knob in `knobs.json` (env forbidden), serialized orchestrator gates (`parallel=False`), added `reflect-local/check_parallel.py`, and parallelized `gates.yml` (gating `attest-suite.yml` on `gates` + `readme-sync`).
3. **P0 False-Green & CI Gap Fixes (Q87)**: Closed false-green paths (including `doctor._docker_probe` reporting nonzero `returncode`/`stderr`), aligned companion settlers, and fixed CI gaps.
4. **Retirement of 12 Wrapper & Theater Gates (Q88)**: Removed `check_ab`, `check_arch`, `check_contracts`, `check_deadcode`, `check_explain`, `check_invariants`, `check_layers`, `check_lint`, `check_locks`, `check_pins`, `check_skill_sync`, and `check_world` (plus `contracts/` and obsolete knobs/i18n keys) while keeping `next.py`, `impact.py`, and core gates intact.
5. **Decoupling, Examples Slimming & Retained-Gate Hygiene (Q89–Q90)**: Decoupled `RULES`, removed `core_sealed`, slimmed `examples.py`/`harness.py` (coverage enforced for declared gates plus end-to-end flows rather than internal `--selftest` shells), added ruff `TID251`/`TID253` rules, slimmed `doctor.py`, `check_history.py`, `check_stale.py`, and `check_snapshots.py`, stripped `check_secrets.py`'s fixture allowlist from `--init`, cleaned retired leftovers (`right.json`, `check_right.py`, runtime `custom_scripts` fallback, unused `i18n.ROWS` `note` row), and aligned `AGENTS.md`, `SKILL.md`, `examples/README.md`, `HISTORY.md`, and `.gitignore` (`!/CODEOWNERS`).
6. **Decoupled Companion-Repo Checks**: Archived `76-windows-ci-for-approver-and-e2e-integration.md` (and removed `reflect-local/settlers/q76.py`), dropped all `EINFACHT_APPROVER_ROOT` / companion-repo assertions from `q57.py`, `q66.py`, `q75.py`, `q87.py`, and removed the pinned `Einfacht-Approver` checkout from `.github/workflows/gates.yml`. Einfacht now validates only its own API and core.

### 2026-12-29: Retiring the Upgrade, Compatibility, and `suite.switch` Subsystem (Keeping Minimal OIDC)

Because replacing `zreflect/` already goes through `ANCHORS.json` + approval (`file.edit` for `zreflect/SEAL.json`, owner-only `key.rotate` for signing keys), maintaining a rolling upgrade protocol, backward-compatibility layers, and cross-version CI matrix duplicated the trust boundary and drove most of the repository's churn.

Removed `--upgrade`, `--upgrade-apply`, `--check-upgrade`, `--migrate`, `RETIRED_REGISTRY`, `min_upgrade_from`, `seal_schema`, `suite_seq`, `upstream_*` anchor fields, `suite.switch`, `reflect-local/verify_upgrade.py`, and the associated upgrade/compat code in `trust.py`, `trust_core.py`, and `knobs.py`. `SEAL.json` is now strictly `{files, tree_sha256}`. Keyless GitHub Actions OIDC attestation stays in minimal form: `.github/workflows/attest-suite.yml` (trimmed of version-monotonicity checks) and read-only `python3 zreflect/trust.py --verify-attest [dir]`.

Archived superseded questions and their settlers (`q46`, `q51`–`q71`, `q94`–`q96`, `q99`):
- `46-split-local-and-upstream-release-anchors.md`, `51-reissue-suite-sig-for-v1.md`
- `52-suite-switch-action-contract.md` through `59-e2e-three-distro-switch-roundtrip.md` (`suite.switch` / compat / downgrade)
- `60-v2-upstream-static-contract.md` through `71-collapse-v2-middle-layers-under-c901.md` (v2 OIDC attestation pipeline)
- `94-upgrade-manifest-and-safe-retirement.md`, `95-upgrade-version-contract-and-two-phase-handoff.md`, `96-real-cross-version-upgrade-ci-matrix.md`, `99-fix-ci-attestation-drift-and-docs-sync.md`

Also archived 18 completed/superseded/duplicate milestone questions (and removed `q77`–`q86`, `q88`–`q91` settlers) so `questions/` retains only live behavioral contracts plus open work:
- `77-trilingual-docs-and-release-readiness-checklist.md` (first-release checklist; duplicated `check_readme_sync.py`)
- `78`–`81` (Layer 0–2 seam / parser / boundary milestones; superseded by later `gate`/`registry`/`impact`/`meta` retirements)
- `82`–`84` (completed `steps` migration phases and dual-read closure)
- `85-pluggable-arch-contract-deadcode-gates.md` (gates retired in Q88), `86-unified-owner-parallel-pool-and-retirement.md` (`REFLECT_PARALLEL` / pool replaced by `continue: true`)
- `88`–`91` (one-off retirement, slimming, hygiene, and Q01–Q45 archival tickets)
- `92-pure-steps-lifecycle-and-remove-run-cache.md`, `100-steps-continue-drop-pool-budget-and-phase.md` (duplicated `steps.py --selftest`, already covered by `harness.py`/CI)
- `93-extract-pure-meta-literal-dict-contract.md` (explicitly superseded), `97-move-ruff-toml-to-reflect-local.md` (one-off file move enforced by `gates.yml`)
- Removed the redundant `check_readme_sync.py` step from `49-external-pr-authors-policy.md` (`REFLECT_GATES` already runs it every commit).
