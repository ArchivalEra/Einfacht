# STATE · 此刻是什么样

> Every line below is rendered from the ledger. Never copy a number into prose.
> Unchanging rules: [`PRINCIPLES.md`](PRINCIPLES.md).

<!-- AUTO:FACTS -->
> This block is rendered by `zreflect/facts.py --render-doc` from `FACTS.json`; **do not edit by hand** (pre-commit recomputes and `git add`s it).
> 'Measured numbers' in the prose are produced only here: to cite one, write `[[key]]`; never copy the number by hand.

| key | value | measured at | replay cmd |
|---|---|---|---|
| `core_seal` | `4747e4a98a2bfe8b...` | 2026-12-26T16:35:16+0800 | `python3 zreflect/trust.py --verify-seal` |
| `md_files` | **69** | 2026-12-26T16:35:16+0800 | `python3 zreflect/facts.py --count -files .md` |
| `md_lines` | **2120** | 2026-12-26T16:35:16+0800 | `python3 zreflect/facts.py --count -md` |
| `py_files` | **84** | 2026-12-26T16:35:16+0800 | `python3 zreflect/facts.py --count -files .py` |
| `py_lines` | **18641** | 2026-12-26T16:35:16+0800 | `python3 zreflect/facts.py --count -lines .py` |

5 facts.
<!-- /AUTO:FACTS -->

<!-- AUTO:GATES -->
> This block is rendered by `zreflect/facts.py --render-doc` from the discovered roster; **do not hand-edit**.
> The execution plane (hooks / CI) reads `registry --run <phase>` -- the phase is a declared field (`runs_at`), not a file name.

| Gate | Phase | What it guards | Knobs consumed | Why it may be off |
|---|---|---|---|---|
| `check_parallel.py`（Parallel safety gate） | commit | orchestrator gates and entries invoking them must explicitly declare parallel=False | `REFLECT_FACTS`, `REFLECT_LOCAL_DIR` | -- |
| `check_facts.py`（Facts gate） | commit | block agreement / bare numbers / bad citations | `REFLECT_DOC`, `REFLECT_DOCS`, `REFLECT_FACTS`, `REFLECT_NAKED_MIN`, `REFLECT_QUESTIONS` | -- |
| `check_facts_replay.py`（Replay gate） | commit | ledger fact and principle steps re-run verbatim (bare-value contract: stdout must equal the value) | `REFLECT_FACTS`, `REFLECT_QUESTIONS`, `REFLECT_REPLAY`, `REFLECT_REPLAY_TIMEOUT` | closes only when REFLECT_REPLAY=off is explicitly set |
| `check_i18n.py`（language coverage gate） | commit | zero-language core output via M(code) and optional language pack sync/coverage | `REFLECT_I18N_ROOT`, `REFLECT_I18N`, `REFLECT_LANGS` | -- |
| `check_questions.py`（Question ledger gate） | commit | an unresolved question must carry a runnable settler | `REFLECT_QUESTIONS` | -- |
| `check_readme_sync.py`（Trilingual README gate） | commit | language versions are three copies of one assertion: structural cross-links + same-batch on every push | `REFLECT_READMES` | a repo that sets REFLECT_READMES to an empty list states it has no README group; unset is different and uses the registry default |
| `check_secrets.py`（Secrets gate） | commit | plain-text credential detection with explicit paths and justified exact exemptions | `REFLECT_SECRETS` | a repo that declares no credential-scanning spec keeps this gate off; a spec named explicitly but absent is a configuration error, never a disable |
| `check_snapshots.py`（module-level snapshot gate） | commit | a mutable global imported across modules is a value copy (stale snapshot): switch to importing the module and reading the attribute | `REFLECT_SNAPSHOT_ROOT` | -- |
| `check_stale.py`（Stale-assertion gate） | commit | sha provenance / retired names / age check | `REFLECT_DOCS`, `REFLECT_FACTS`, `REFLECT_HISTORY_SECS`, `REFLECT_RETIRED`, `REFLECT_STALE_DAYS` | -- |
| `check_history.py`（History document） | start-of-work | the one carrier where prose is allowed: must exist and stay off every scan surface | `REFLECT_HISTORY`, `REFLECT_DOCS`, `REFLECT_READMES`, `REFLECT_QUESTIONS`, `REFLECT_FACTS` | a repo that keeps no history document states so by pointing REFLECT_HISTORY at nothing; the exemption then has no subject |
| `doctor.py`（start-of-work doctor） | start-of-work | process / port liveness (probes things that can die => runs_at=start-of-work, not in pre-commit) | `REFLECT_DOCTOR`, `REFLECT_DOCTOR_TIMEOUT` | this repo has no doctor.json spec: no process/port liveness is checked => state it is off |

11 gates; 5 may be disabled.
<!-- /AUTO:GATES -->
