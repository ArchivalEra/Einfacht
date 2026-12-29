# AGENTS.md

Single-origin pointers and always-on stop gates only. Do not copy module lists,
knob tables, schema prose, or tutorials here (`README.md` owns onboarding).

## Single Origins

- **Rules:** `zreflect/doc.py` `RULES` + `reflect-local/principles.json` (replayed by `check_facts_replay.py`).
- **State & numbers:** `FACTS.json` (view via `python3 zreflect/facts.py show`). Cite numbers only as `[[key]]`.
- **Gates:** `python3 zreflect/harness.py --gates` (never glob `check_*.py`).
- **Knobs:** `python3 zreflect/knobs.py --list` (`knobs.json > REGISTRY`; control-plane keys forbidden from `os.environ`).
- **Rank-0 foundation:** `zreflect/knobs.py` (`REGISTRY`, `knobs.json`, env bans, `REFLECT_GATES`), `zreflect/steps.py` (stateless `steps.json`, AND-skip, `SingleFlight`, `run_step`, `run_steps_diag`, `run_steps_serial`, `run_owners`).
- **Hook template:** `zreflect/hook.py.tmpl` only (copy to `<REFLECT_LOCAL_DIR>/hook.py` and wire it via your own `.git/hooks/pre-commit`, husky, lefthook, or pre-commit; no `zreflect/hook.py`, no `--chain` / `--uninstall`).
- **Rank-1 i18n:** `zreflect/i18n.py` (catalogs, CLI/summary output, selftest runner).
- **Resume context:** `python3 zreflect/next.py` (stdout only, never persisted; host-agnostic).
- **Onboarding & trilingual docs:** `README.md` / `README.zh.md` / `README.de.md` (synced by `check_readme_sync.py`; change all three together).

## Always-On Stop Gates

- Do **not** hand-run `harness.py --run-all` before committing: `git commit` runs it via your wired `<REFLECT_LOCAL_DIR>/hook.py` (copied from `zreflect/hook.py.tmpl`). Run a single gate only when diagnosing a hook failure.
- Never hand-edit `ANCHORS.json` or `FACTS.json` (use `trust.py` / `facts.py`).
- Customize commit lifecycle inside your own `<REFLECT_LOCAL_DIR>/hook.py` (copied from `zreflect/hook.py.tmpl`; never overwritten on upgrade).
- Never hand-copy `zreflect/` to upgrade a consumer; prefer the caller's `python3 zreflect/trust.py --upgrade <new> --repo <consumer>` (verifies OIDC provenance before supervised two-phase handoff); invoking `<new>/zreflect/trust.py --upgrade <new> --repo <consumer>` directly requires out-of-band `gh attestation verify` first (retired knobs warn via `RETIRED_REGISTRY`, never auto-deleted).
- `docs/` is outside the suite's scan surface; keep `REFLECT_DOCS` non-empty.
- `REFLECT_GATES` is one flat ordered `steps` list (`argv`, optional `rc`, optional strict-bool `continue` where omitted/`false` is a barrier; `REFLECT_PARALLEL` is retired via `RETIRED_REGISTRY`).
- After editing `reflect-local/settlers/q*.py` or `zreflect/`, run `python3 zreflect/trust.py --reseal=<paths> --bump-seq` (core changes only) and `python3 zreflect/trust.py --auto` (out-of-band approval) before committing.
