```json
{
  "status": "ready-for-agent",
  "settling": {
    "kind": "none",
    "first_deliverable": "Close the CI attestation drift in attest-suite.yml, tighten fail-closed offline attestation checks, clean zombie v1/v2 compatibility code, and reconcile AGENTS.md, trilingual READMEs, SKILL.md, and i18n CLI usage strings with actual behavior."
  }
}
```

# 99: Close CI attestation drift, prune zombie compat code, and sync docs with reality

**Context:** The 6-agent upgrade audit caught multiple silent drifts outside `ruff.toml`: `169d905` quietly dropped `readme-sync` from `attest-suite.yml`, offline attestation helpers skip missing/empty checks when fields are falsy, dead v1/v2 compatibility code lingers without callers, and `AGENTS.md` / `README*.md` / `SKILL.md` / `en.json` disagree with actual code.

**What to build:**
1. **CI attestation hardening (`.github/workflows/attest-suite.yml`):**
   - Restore or explicitly document the `readme-sync` gate removed in `169d905` so attested releases cannot bypass trilingual doc sync.
   - Ensure `workflow_run` only attests commits that passed all required gates (including Q96's cross-version upgrade matrix).
2. **Fail-closed attestation checks (`zreflect/trust_core.py`):**
   - Tighten `_attest_cert_probs()` and `_attest_stmt_probs()` so empty/omitted `seal_sha256` or signer identity fields fail closed instead of silently passing when falsy.
3. **Prune verified zombie compatibility code (once Q94-Q96 replace them cleanly):**
   - Remove or formalize unused `cmd_migrate` / `--migrate`, dead `_has_legacy_meta_fn`, and stale `SUITE.sig.jsonl` runtime leftovers; verify whether `bb39371` half-deleted helpers still have live callers.
4. **Reconcile docs, manuals, and CLI usage strings (all three READMEs together):**
   - `AGENTS.md`: fix the `hook.py --chain` instruction (matches Q98) and the upgrade command / bootstrap rule (matches Q95); clarify that retired `REFLECT_*` keys warn post-upgrade (matches Q95).
   - `README.md`, `README.zh.md`, `README.de.md`: drop `ruff.toml` from install copy (coordinated with Q97), list `gh` (plus `cryptography`) as `--upgrade` prerequisites, and promise only what `SKILL.md` actually documents.
   - `skills/einfacht/SKILL.md`: document `REFLECT_PARALLEL`, OIDC `gh attestation verify` (`upstream_workflow`, `upstream_ref`), `--check-upgrade`, and the safe two-step / out-of-band upgrade rule.
   - `zreflect/lang/{en,zh,de}.json`: update `trust.unknown_command` usage string to include `--repo`, `--auto`, `--upstream-workflow`, and `--upstream-ref`.

**Verification criteria:**
- `check_readme_sync.py` and `check_i18n.py` pass cleanly.
- Negative unit tests prove `_attest_cert_probs` / `_attest_stmt_probs` reject missing `seal_sha256` and empty signer URI.
- Every command documented in `AGENTS.md`, `README*.md`, and `SKILL.md` matches the live CLI flags and behavior.

**Blocked by:** None
