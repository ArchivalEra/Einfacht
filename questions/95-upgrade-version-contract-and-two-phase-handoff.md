```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/knobs.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 95: Add version contract, supervised two-phase upgrade handoff, and retired-knob tolerance (N+1)

**Context:** Over 37 days `suite_seq` reached 50 with zero git tags, and three incompatible refactors (`126db9c`, `612e7e1`, `169d905`) left `suite_seq` frozen at `50`. Meanwhile, `bb39371` added `_maybe_delegate_upgrade` and `126db9c` deleted it 45 minutes later. Current docs instruct running `<new>/zreflect/trust.py --upgrade`, which lets unverified new code grade its own provenance.

**What to build:**
1. **Minimal version contract in `zreflect/SEAL.json`:**
   - Add `seal_schema` (`int`, required; reconcile selftest `"schema": 2` vs `reseal()` drift) and `min_upgrade_from` (`int`).
   - Keep `tree_sha256` covering `files` only; top-level contract fields are bound by OIDC `seal_sha256`.
   - Enforce in `.github/workflows/attest-suite.yml` (at attestation time, not every dev PR): `tree_sha256 != base.tree_sha256` requires `suite_seq > base.suite_seq`, and `0 <= min_upgrade_from <= suite_seq` with monotonic `min_upgrade_from`.
   - Introduce git tags on attested releases going forward.
2. **Supervised two-phase handoff (verify-then-reexec, zero self-grading):**
   - **Phase 1 (caller's trusted verifier):** verifies `src/zreflect/SEAL.json` + OIDC provenance (+ `suite.switch` if switching/downgrading), checks `dst.suite_seq >= src.min_upgrade_from`, snapshots full rollback state, and spawns Phase 2 as a **supervised subprocess** (never `os.execv`).
   - **Phase 2 (`--upgrade-apply` pure applier):** swaps `new_seal["files"]`, deletes safe retired files per Q94, runs `steps`-based refresh; **never writes `ANCHORS.json`**.
   - **Phase 1 resumes:** validates disk state against `new_seal["files"]`, computes `finalize_migrated_anchors`, writes `ANCHORS.json` atomically, and owns full rollback on any Phase-2 crash, timeout, or verification failure (including removing `new_seal["files"] - old_seal["files"]`).
   - Lock the ~50-line handoff with a regression test so future slimming passes cannot silently drop it.
3. **Retired-knob tolerance in Rank-0 `zreflect/knobs.py`:**
   - Maintain a bounded `RETIRED_REGISTRY` (covering `[min_upgrade_from, suite_seq]`) in `zreflect/knobs.py` instead of `SEAL.json`.
   - `config_problems()` warns on retired keys (never auto-deletes) instead of failing with `knobs.phantom_token`, while real typos still fail.
4. **Honest bootstrap policy:** Document that invoking an external `<new>` upgrader directly is only allowed as an emergency bootstrap **after** out-of-band `gh attestation verify` against the pinned upstream contract.

**Verification criteria:**
- Phase-2 failure/timeout/crash triggers byte-exact rollback by Phase 1 with zero `.zreflect-stage-*` leftovers.
- Attestation workflow rejects a changed `tree_sha256` without a bumped `suite_seq`.
- Retired knob in `knobs.json` warns cleanly post-upgrade; misspelled knob still fails `phantom_token`.

**Blocked by:** [questions/94-upgrade-manifest-and-safe-retirement.md](94-upgrade-manifest-and-safe-retirement.md)

## Resolution
- Landed: `seal_schema: 1`, `min_upgrade_from: 48`, monotonicity check in `.github/workflows/attest-suite.yml`, supervised two-phase `--upgrade-apply` handoff, and `RETIRED_REGISTRY` in `zreflect/knobs.py`. Releases use rolling `main` keyless OIDC attestations without git tags.
