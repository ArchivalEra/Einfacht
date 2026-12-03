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

### 2026-09-26 to 2026-12-03: From Anti-Hallucination Prototype & Structural Rot to Strict Layer Boundaries

1. **Fact System -> Standalone (`2026-09-26`–`2026-10-01`)**: Started on `2026-09-26` as `Octave-Full-Wasm`'s local "fact system" (`事实系统`) after recurring multi-agent failures where summaries claimed green while ledger counts drifted and checks passed vacuously; split out on `2026-09-27` into a standalone repository (`zcode-reflect` `v0.1.0`). Established measured facts (`FACTS.json` -> `STATE.md`), runnable `Settling:` questions, red-first `--selftest` gates, configurable repo knobs, and trilingual README sync (`2026-10-01`, `README.md` / `README.zh.md` / `README.de.md`).
2. **Sprawl ("infinite rot", `2026-10-02`–`2026-11-20`)**: Adding pluggable policy gates, hooks, Trust v1 modules (`seal.py`, `approval.py`), wrapper layers (`criteria.py`, `ledger.py`, `living.py`, `runner.py`, `machine.py`, `echoes.py`), `Einfacht.env`, and fragmented language packs accumulated cross-layer cycles, duplicate parsers, and slow commits.
3. **Pruning & Single-Origin Consolidation (`2026-10-07`–`2026-12-02`)**: Deleted shell shims and redundant micro-modules; consolidated `knobs.REGISTRY`, AST-discovered gates (`registry.py`), `doc.RULES`, 3 single-file language packs, `impact.py` scope selection, AST complexity budgets (`check_explain.py`), middle-layer enforcement (`check_layers.py`, `2026-12-02`), and a unified operator spec (`skills/einfacht/SKILL.md`).
4. **Trust v2 & Keyless OIDC Releases (`2026-11-21`–`2026-12-02`)**: Split `trust_core.py` pure algebra from `trust.py` I/O ports; isolated human out-of-band signing (Ed25519 + hybrid ML-DSA-65) in `Einfacht-Approver`; replaced v1 release signing with keyless GitHub Actions OIDC provenance (`attest-suite.yml`, `SUITE.sig.jsonl`, `--upgrade` via `gh attestation verify`, plus owner-signed `suite.switch`).
5. **Boundary Enforcement & CI Speedup (`2026-12-03`, Q78–Q81)**: Eliminated the final `knobs <-> i18n` and `check_questions <-> trust` cycles, moved `--verify-seal`/`--reseal` out of `registry.py` into `trust.py`, removed dual `GATE`/`MODULE` declarations, locked 6 AST layer/boundary rules directly into `doc.RULES` (`PRINCIPLES.md`), and brought full CI down to ~4 min on Linux (3m47s) and ~7 min on Windows (6m39s).
