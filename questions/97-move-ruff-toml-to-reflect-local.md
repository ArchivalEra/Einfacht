```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "-c",
          "import json, pathlib; assert not pathlib.Path('ruff.toml').exists() and pathlib.Path('reflect-local/ruff.toml').is_file() and 'reflect-local/ruff.toml' in json.loads(pathlib.Path('ANCHORS.json').read_text(encoding='utf-8')).get('policy_files', {})"
        ]
      }
    ]
  }
}
```

# 97: Move `ruff.toml` to `reflect-local/ruff.toml` and remove it from suite sealing and distribution (N+2)

**Context:** `ruff.toml` is the sole non-`zreflect/` file sealed in `zreflect/SEAL.json`. Q88 retired `check_lint.py` and ruled `ruff.toml` is Einfacht-internal CI config, not consumer suite code. Simply moving it into `reflect-local/` without explicit policy anchoring would drop it out of **both** `SEAL.json` and `ANCHORS.json` (since `local_scripts_map` skips non-`.py` files), and leaving root config discovery implicit risks rogue root `ruff.toml` shadowing.

**What to build:**
1. Move `ruff.toml` -> `reflect-local/ruff.toml`.
2. **Preserve integrity without re-sealing into `zreflect/`:** Anchor `reflect-local/ruff.toml` explicitly in Einfacht's `ANCHORS.json["policy_files"]` (via an optional policy knob/entry; do NOT widen `.py`-only script discovery into arbitrary blobs).
3. **Close root-shadowing permanently:** Update `.github/workflows/gates.yml` to run `ruff check --config reflect-local/ruff.toml .` and remove `'ruff.toml'` from `git archive`.
4. **Clean every residual coupling:**
   - Remove `"ruff.toml"` from `zreflect/SEAL.json`, `zreflect/trust_core.py` (`CONTROLLED_FILES`), `zreflect/trust.py` (`_RUFF_TOML`, backup/copy/symlink/selftests), `zreflect/facts.py` (`_consumer_bootstrap_ok`), `zreflect/hook.py.tmpl` (and synced hook), `.gitignore` root whitelist, and `secrets.json`.
   - Update `reflect-local/settlers/q42.py`, `q85.py`, and `q89.py` to read `reflect-local/ruff.toml`.
   - Update `README.md`, `README.zh.md`, and `README.de.md` install commands to copy `zreflect/` only (no `ruff.toml`).
5. **Rollout rule:** Ship as `N+2` **after** Q94-Q96 land on an attested `N+1` release, so consumers on `N+1` upgrade seamlessly using their own `trust.py` with zero self-verification shortcut.

**Verification criteria:**
- `zreflect/SEAL.json` contains `zreflect/**` entries only.
- A rogue root `ruff.toml` placed in a test checkout cannot shadow `reflect-local/ruff.toml` during CI `ruff check`.
- Q96 upgrade matrix passes from `N+1` (with root `ruff.toml`) to `N+2` (without root `ruff.toml`).

**Blocked by:** [questions/94-upgrade-manifest-and-safe-retirement.md](94-upgrade-manifest-and-safe-retirement.md), [questions/95-upgrade-version-contract-and-two-phase-handoff.md](95-upgrade-version-contract-and-two-phase-handoff.md), [questions/96-real-cross-version-upgrade-ci-matrix.md](96-real-cross-version-upgrade-ci-matrix.md)

## Resolution
- Landed: `ruff.toml` moved to `reflect-local/ruff.toml`, anchored in `ANCHORS.json["policy_files"]`, CI uses explicit `--config reflect-local/ruff.toml`, and `_RUFF_TOML` / root `ruff.toml` seal couplings are removed.
