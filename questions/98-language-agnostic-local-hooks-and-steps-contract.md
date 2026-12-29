```json
{
  "status": "ready-for-agent",
  "settling": {
    "kind": "none",
    "first_deliverable": "Decouple suite extension points, local anchoring, hook installation, post-upgrade refresh, and compatibility metadata from Python-only assumptions by standardizing on frozen steps syntax ({\"argv\": [...]})."
  }
}
```

# 98: Decouple suite contracts from Python lock-in using frozen `steps` syntax

**Context:** `zreflect/steps.py` already established frozen, language-agnostic `steps` (`{"argv": [...], "rc"?: int}`) as the single execution primitive (Q92, replaceable by Go/C/Rust/Node/shell). Yet surrounding layers remain welded to Python: `local_scripts_map` skips all non-`.py` files, `hook.py.tmpl` copies a Python script into consumer-owned `reflect-local/` and never refreshes it on upgrade, `_post_upgrade_refresh` hardcodes `python3 zreflect/facts.py --accept-changes --allow-drop`, and `compat_report` AST-parses `knobs.py`.

**What to build:**
1. **Language-agnostic executable anchoring:** Stop treating `.py` as the sole local script format in `ANCHORS.json`. Anchor executable/policy assets explicitly via configured `steps` targets / `policy_files` entries regardless of runtime (Python, shell, Node, Go/Rust/C binaries) instead of hardcoding `endswith(".py")`.
2. **Eliminate the `hook.py.tmpl` -> `reflect-local/hook.py` split-brain:** Stop copying a suite-owned Python template into consumer-owned `reflect-local/`. Point `.git/hooks/pre-commit` directly at the suite's own hook entry under `zreflect/` (or an explicit `steps` command) while chaining consumer hooks via `.einfacht-prev`, so `zreflect/**` upgrades atomically and `reflect-local/` stays 100% consumer-owned.
3. **Explicit `steps`-driven upgrade refresh (no silent ledger drops):**
   - Replace hardcoded `facts.py --accept-changes --allow-drop` and `hook.py --chain` subprocess calls with an explicit, declarative `steps` invocation (any executable/language).
   - Never silently drop `FACTS.json` keys during upgrade unless explicitly opted in; fail loud and roll back on unexpected dropped keys.
4. **Manifest-driven compat metadata (no Python AST scraping):** Stop relying on AST-parsing `src/zreflect/knobs.py` `REGISTRY` and scanning `def meta():` in `zreflect/*.py` as the primary compatibility source. Drive knob/gate compatibility from declarative JSON metadata so a non-Python suite implementation satisfies the exact same contract.

**Verification criteria:**
- Non-Python local hook/check (e.g. a shell script or binary invoked via `{"argv": [...]}`) works end-to-end across init, anchoring, commit gate, and upgrade with zero `.py` requirement.
- Upgrading a suite removes zero consumer-customized files and refreshes hook wiring atomically without leaving a stale copy in `reflect-local/`.
- Dropped ledger key during upgrade fails loudly instead of being silently accepted by `--allow-drop`.

**Blocked by:** [questions/94-upgrade-manifest-and-safe-retirement.md](94-upgrade-manifest-and-safe-retirement.md), [questions/95-upgrade-version-contract-and-two-phase-handoff.md](95-upgrade-version-contract-and-two-phase-handoff.md)
