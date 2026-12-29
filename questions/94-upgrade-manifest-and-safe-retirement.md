```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "zreflect/trust.py",
          "--verify-seal"
        ]
      }
    ]
  }
}
```

# 94: Enforce `zreflect/**`-only seal manifest and safe `old_dst_seal - new_src_seal` retirement (N+1)

**Context:** Moving root `ruff.toml` exposed that `_atomic_swap_upgrade()` never deletes retired non-`zreflect/` files while `_fs_verify_post()` treats leftovers as `seal.unlisted_file` and rolls back. `_read_upgrade_snapshot()` never reads `dst/zreflect/SEAL.json`, so upgrades have zero memory of what the previous suite installed.

**What to build:**
1. **Single-directory suite invariant:** Scope `zreflect/SEAL.json` strictly to `zreflect/**` (zero hardcoded root filenames once Q97 finishes the `ruff.toml` transition; keep `N+1` transitional tolerance for pre-existing root `ruff.toml` so old consumers can upgrade cleanly off `seq=50`).
2. **Safe differential retirement (no deletion list trusted from `src`):**
   - Load `dst/zreflect/SEAL.json` in `_read_upgrade_snapshot()`.
   - Compute retired candidates strictly as `set(old_dst_seal["files"]) - set(new_src_seal["files"])`.
   - Delete a retired file **only** if: relative path with no `..`, regular non-symlink, absent from `ANCHORS.json` (`local_scripts`, `policy_files`, `questions`), backed up in the rollback transaction token, and current disk SHA-256 equals `old_dst_seal["files"][rel]`.
   - If modified locally, leave the file untouched and emit a clear conflict warning instead of silently deleting consumer edits.
3. **Bug fixes caught during audit:**
   - Fix `_dir_gates(src_z)` reading `src/knobs.json` when computing `compat_report`'s `src_gates`.
   - Add `*.pyo` to `copytree(..., ignore=...)` in `_atomic_swap_upgrade()` to match `_collect_suite_relpaths()`.
4. **Keep refresh contract decoupled from Python:** Express post-upgrade refresh hooks via `steps` (`{"argv": [...], "rc"?: int}`) rather than assuming Python-only helper scripts or hardcoded `facts.py` CLI flags.

**Verification criteria:**
- Symmetric upgrade and downgrade tests prove unmodified retired files are removed and locally modified files survive with warnings.
- Symlink / `..` / anchored-path deletion attacks are rejected and rolled back cleanly.
- No hardcoded root-file assumptions remain in the manifest diff engine.

**Blocked by:** None

## Resolution
- Landed: `zreflect/SEAL.json` contains `zreflect/**` entries only; `trust.py` reads `dst/zreflect/SEAL.json` (`_probe_retired_candidates`, `_safe_non_z_retired`, `_fs_backup_tx`); `*.pyo` is ignored in `copytree`.
