```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "reflect-local/verify_upgrade.py",
          "--selftest"
        ]
      }
    ]
  }
}
```

# 96: Replace self-cloned upgrade selftests with a real 3-OS cross-version CI upgrade matrix

**Context:** Every current upgrade test clones `HEAD` as both old and new suite (`_mk_suite_copy`), mocks `gh`, skips real `_post_upgrade_refresh`, shares in-process `sys.modules`, and silently returns `True` in 8 tests when `cryptography` is absent. `.github/workflows/gates.yml` runs `--verify-pr-base` only and never executes a real `base -> HEAD` upgrade.

**What to build:**
1. **Compact cross-version upgrade harness (~150-200 LOC, invoked via `steps` `{"argv": [...]}` in `gates.yml` on `ubuntu-latest`, `macos-latest`, `windows-latest`):**
   - Extract real frozen git snapshots via `git archive`:
     - `oldest_supported` pinned historical commit (e.g. `53c8f64` or current supported floor);
     - `origin/${{ github.base_ref }}` on every PR (blocks upgrade-breaking PRs before merge);
     - `last_release` tag once release tags exist.
   - Overlay a realistic consumer repo: `knobs.json` (incl. a retired knob with falsy value and a retired `REFLECT_OFF_GATES` entry), customized `reflect-local/` extensions, `questions/01.md`, a `policy_files` entry, the snapshot's original `hook.py` and `FACTS.json`, `.git/hooks/pre-commit`, and any legacy root suite files (e.g. `ruff.toml`).
   - Run **isolated subprocesses** (clean env, no shared `sys.modules`) covering both caller's old upgrader (Mode A) and out-of-band-verified new upgrader (Mode B).
2. **Hard assertions (no mocked refresh ports):**
   - Exit 0, zero `.zreflect-stage-*` leftovers, `--verify-seal` passes.
   - Custom consumer files remain byte-identical with preserved anchor hashes.
   - Unmodified retired suite files are removed cleanly; locally modified ones survive with conflict warnings.
   - Full Phase-2 failure rollback test on a populated consumer (6 items restored byte-for-byte + POSIX mode preserved).
3. **Eliminate silent-pass guards:** Stop returning `True` silently in the 8 `trust.py` selftests when `cryptography` is absent (emit explicit `SKIP` locally and fail in CI where `cryptography` is installed).
4. **Live attestation smoke check:** Run one real `gh attestation verify` check on `main` push where GitHub OIDC provenance exists.

**Verification criteria:**
- Intentionally removing a file outside `zreflect/` or deleting the Phase-2 handoff turns the PR CI matrix red before merge.
- Runs in under ~20s per OS in `.github/workflows/gates.yml` without network flakiness.

**Blocked by:** [questions/94-upgrade-manifest-and-safe-retirement.md](94-upgrade-manifest-and-safe-retirement.md), [questions/95-upgrade-version-contract-and-two-phase-handoff.md](95-upgrade-version-contract-and-two-phase-handoff.md)

## Resolution
- Landed: `reflect-local/verify_upgrade.py` runs across the 3-OS `.github/workflows/gates.yml` matrix (incl. `fc910cd` and `gh attestation verify` smoke check on `main`), and `_crypto_unavailable_ok()` fails under `CI` while emitting `SKIP` locally.
