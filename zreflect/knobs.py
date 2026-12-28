#!/usr/bin/env python3
"""Knob registry and resolution (`knobs.json > REGISTRY`; control-plane keys forbidden from `os.environ`)."""
from __future__ import annotations

import json
import os
import sys


class _RawMsg:
    def __init__(self, code, **params):
        self.code = code
        self.params = params

    def __str__(self):
        if not self.params:
            return self.code
        flat = ", ".join(f"{k}={str(v).replace(chr(13), ' ').replace(chr(10), ' ')!r}"
                         for k, v in sorted(self.params.items()))
        return f"{self.code}({flat})"


def _msg_fn():
    mod = sys.modules.get("i18n") or sys.modules.get("zreflect.i18n")
    return getattr(mod, "M", _RawMsg) if mod is not None else _RawMsg


REGISTRY = {
    "REFLECT_FACTS": ("file", "FACTS.json", "knobs.sem.reflect_facts"),
    "REFLECT_DOCS": ("list", "AGENTS.md,README.md", "knobs.sem.reflect_docs"),
    "REFLECT_HISTORY_SECS": ("list", "", "knobs.sem.reflect_history_secs"),
    "REFLECT_RETIRED": ("list", "", "knobs.sem.reflect_retired"),
    "REFLECT_NAKED_MIN": ("number", "100", "knobs.sem.reflect_naked_min"),
    "REFLECT_REPLAY_TIMEOUT": ("number", "10", "knobs.sem.reflect_replay_timeout"),
    "REFLECT_READMES": ("list", "README.md", "knobs.sem.reflect_readmes"),
    "REFLECT_QUESTIONS": ("dir", "questions", "knobs.sem.reflect_questions"),
    "REFLECT_HISTORY": ("path", "HISTORY.md", "knobs.sem.reflect_history"),
    "REFLECT_PARALLEL": ("bool", "false", "knobs.sem.reflect_parallel"),
    "REFLECT_DOCTOR": ("file", "doctor.json", "knobs.sem.reflect_doctor"),
    "REFLECT_DOCTOR_TIMEOUT": ("number", "2", "knobs.sem.reflect_doctor_timeout"),
    "REFLECT_LOCAL_DIR": ("dir", "reflect-local", "knobs.sem.reflect_local_dir"),
    "REFLECT_MEASURE_MODULE": ("value", "", "knobs.sem.reflect_measure_module"),
    "REFLECT_PHASES": ("list", "", "knobs.sem.reflect_phases"),
    "REFLECT_LANG": ("value", "", "knobs.sem.reflect_lang"),
    "REFLECT_LANGS": ("list", "", "knobs.sem.reflect_langs"),
    "REFLECT_I18N": ("dir", "", "knobs.sem.reflect_i18n"),
    "REFLECT_I18N_ROOT": ("dir", "", "knobs.sem.reflect_i18n_root"),
    "REFLECT_SNAPSHOT_ROOT": ("dir", "", "knobs.sem.reflect_snapshot_root"),
    "REFLECT_SECRETS": ("file", "secrets.json", "knobs.sem.reflect_secrets"),
    "REFLECT_OFF_GATES": ("list", "", "knobs.sem.reflect_off_gates"),
}

KINDS = ("file", "list", "dir", "path", "number", "bool", "value")
CONFIG_NAME = "knobs.json"
PARALLEL_KNOB = "REFLECT_PARALLEL"
RUNTIME_ENV_KNOBS = frozenset({"REFLECT_LANG"})
BUILTIN_PHASES = ("commit", "start-of-work")
OPTIONAL_EMPTY_KNOBS = frozenset({
    "REFLECT_READMES",
    "REFLECT_HISTORY",
    "REFLECT_RETIRED",
    "REFLECT_HISTORY_SECS",
    "REFLECT_PHASES",
    "REFLECT_LANGS",
    "REFLECT_OFF_GATES",
})


def _tool_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def repo_root(root=None):
    """Return explicit `root`, live `gate.GATE_REPO`, `GATE_REPO` env, or tool repo root."""
    if root:
        return root
    g = sys.modules.get("gate") or sys.modules.get("zreflect.gate")
    if g is not None and getattr(g, "GATE_REPO", None):
        return g.GATE_REPO
    return os.environ.get("GATE_REPO") or _tool_root()


def knobs_table(rows=None):
    """Render the Markdown table of registered knobs."""
    rows = REGISTRY if rows is None else rows
    msg = _msg_fn()
    lines = ["| knob | kind | default | meaning |", "|---|---|---|---|"]
    for name in sorted(rows):
        kind, default, sem = rows[name]
        desc = sem if msg is _RawMsg else str(msg(sem))
        lines.append("| `%s` | %s | %s | %s |" % (name, kind, default or "--", desc))
    return "\n".join(lines)


def default(name) -> str:
    """Return the registered default string for knob `name`."""
    return REGISTRY[name][1]


def kind(name) -> str:
    """Return the registered kind for knob `name`."""
    return REGISTRY[name][0]


def load_json_dict(path):
    """Load a JSON object file as `(dict, None)` or `(None, error)`."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, exc
    if not isinstance(data, dict):
        return None, "not a JSON object"
    return data, None


def _config_data(root=None):
    path = os.path.join(repo_root(root), CONFIG_NAME)
    if not os.path.isfile(path):
        return {}
    data, err = load_json_dict(path)
    if err is not None or data is None:
        return {}
    return data


def repo_config(root=None):
    """Read optional `<repo>/knobs.json` string entries (skips strict-bool `REFLECT_PARALLEL`)."""
    return {k: v.strip() for k, v in _config_data(root).items()
            if isinstance(k, str) and k != PARALLEL_KNOB and isinstance(v, str)}


def parallel_with_status(root=None):
    """Return `(bool_or_None, err_or_None)` for `REFLECT_PARALLEL` (defaults to `False` if omitted)."""
    msg = _msg_fn()
    if PARALLEL_KNOB in os.environ:
        return None, msg("knobs.env_forbidden", knob=PARALLEL_KNOB)
    path = os.path.join(repo_root(root), CONFIG_NAME)
    if not os.path.exists(path):
        return False, None
    data, err = load_json_dict(path)
    if err is not None or data is None:
        return None, msg("knobs.config_corrupt", path=CONFIG_NAME, error=err)
    if PARALLEL_KNOB not in data:
        return False, None
    val = data[PARALLEL_KNOB]
    if not isinstance(val, bool):
        return None, msg("knobs.config_invalid_bool", knob=PARALLEL_KNOB)
    return val, None


def parallel_default(root=None):
    """Return strict JSON bool `REFLECT_PARALLEL` from `knobs.json` (raises ValueError if invalid)."""
    val, err = parallel_with_status(root)
    if err is not None or val is None:
        raise ValueError(str(err))
    return val


def raw(name, root=None):
    """Resolve raw knob string (`knobs.json > None`; `RUNTIME_ENV_KNOBS` may come from `os.environ`)."""
    if name in RUNTIME_ENV_KNOBS and name in os.environ:
        return os.environ[name]
    return repo_config(root).get(name)


def get(name, root=None, *, overrides=None):
    """Read knob `name` (trimmed); empty/unset falls back to `REGISTRY[name][1]`."""
    val = overrides.get(name) if overrides is not None else raw(name, root)
    return ("" if val is None else str(val)).strip() or REGISTRY[name][1]


def positive_number(name, root=None) -> tuple[float, str | None]:
    """Parse knob `name` as a finite float > 0; return `(default, raw_val)` when invalid."""
    import math  # noqa: PLC0415
    fallback = float(REGISTRY[name][1])
    raw_val = raw(name, root)
    if raw_val is None or not str(raw_val).strip():
        return fallback, None
    try:
        num = float(str(raw_val).strip())
    except ValueError:
        return fallback, raw_val
    if not math.isfinite(num) or num <= 0:
        return fallback, raw_val
    return num, None


def _parse_list_val(val, fallback, empty_means_off) -> list[str]:
    if isinstance(val, list):
        if any(not isinstance(item, str) for item in val):
            return fallback
        items = [item.strip() for item in val if item.strip()]
    elif isinstance(val, str):
        items = [item.strip() for item in val.split(",") if item.strip()]
    else:
        return fallback
    if not items:
        return [] if empty_means_off else fallback
    return items


def get_list(name, root=None, *, empty_means_off=False, overrides=None) -> list[str]:
    """Read a comma-separated string or JSON string-array list knob; optionally treat empty as `[]`."""
    if overrides is not None:
        val = overrides.get(name)
    elif name in RUNTIME_ENV_KNOBS and name in os.environ:
        val = os.environ[name]
    else:
        val = _config_data(root).get(name)
    fallback = [item.strip() for item in REGISTRY[name][1].split(",") if item.strip()]
    if val is None:
        return fallback
    return _parse_list_val(val, fallback, empty_means_off)


def get_optional(name, root=None, *, overrides=None) -> str:
    """Read a knob where unset uses the default and explicit empty stays `""`."""
    val = overrides.get(name) if overrides is not None else raw(name, root)
    return (REGISTRY[name][1] if val is None else str(val)).strip()


def dir_name(name, root=None) -> str:
    """Read a directory-name knob from `knobs.json` only, stripping outer slashes."""
    cfg_val = repo_config(root).get(name)
    cleaned = str(cfg_val).strip().strip("/\\") if isinstance(cfg_val, str) else ""
    return cleaned or REGISTRY[name][1]


def phases(root=None) -> tuple[str, ...]:
    """Return built-in phases plus unique declared extra phases in order."""
    out = list(BUILTIN_PHASES)
    for name in get_list("REFLECT_PHASES", root):
        if name not in out:
            out.append(name)
    return tuple(out)


def phases_problems(root=None) -> list:
    """Report built-in phase names repeated in `REFLECT_PHASES`."""
    dup = [p for p in get_list("REFLECT_PHASES", root) if p in BUILTIN_PHASES]
    if not dup:
        return []
    msg = _msg_fn()
    return [msg("knobs.builtin_phase_repeated", phases=", ".join(sorted(set(dup))))]


def repo_path(name, root=None):
    """Resolve knob `name` relative to `root` (or current audited repo); empty returns `None`."""
    rel = get(name, root)
    if not rel:
        return None
    base = repo_root(root)
    return rel if os.path.isabs(rel) else os.path.join(base, rel)


def _check_path_target(base, k, val, kind, msg):
    target = os.path.join(base, val)
    if kind == "file" and not os.path.isfile(target):
        return [msg("knobs.config_missing_target", knob=k, target=val)]
    if kind == "dir" and not os.path.isdir(target):
        return [msg("knobs.config_missing_target", knob=k, target=val)]
    if kind == "path" and not os.path.exists(target):
        return [msg("knobs.config_missing_target", knob=k, target=val)]
    return []


def _config_kind_problem(base, k, val, msg):
    import math  # noqa: PLC0415
    kind = REGISTRY[k][0]
    if kind == "number":
        if k == "REFLECT_NAKED_MIN":
            ok = val.isascii() and val.isdigit() and int(val) > 0
        else:
            try:
                num = float(val)
                ok = math.isfinite(num) and num > 0
            except ValueError:
                ok = False
        return [] if ok else [msg("knobs.config_invalid_value", knob=k)]
    if kind == "dir" and ".." in val.replace("\\", "/").split("/"):
        return [msg("knobs.config_invalid_value", knob=k)]
    return _check_path_target(base, k, val, kind, msg)


def _config_entry_problems(base, k, v, msg):
    if k not in REGISTRY:
        return [msg("knobs.phantom_token", token=k)]
    if k == PARALLEL_KNOB:
        return [] if isinstance(v, bool) else [msg("knobs.config_invalid_bool", knob=k)]
    if REGISTRY[k][0] == "list" and isinstance(v, list):
        if any(not isinstance(item, str) or not item.strip() for item in v):
            return [msg("knobs.config_invalid_value", knob=k)]
        if not v:
            return [] if k in OPTIONAL_EMPTY_KNOBS else [msg("knobs.config_invalid_value", knob=k)]
        return []
    if not isinstance(v, str):
        return [msg("knobs.config_invalid_value", knob=k)]
    val = v.strip()
    if not val:
        return [] if k in OPTIONAL_EMPTY_KNOBS else [msg("knobs.config_invalid_value", knob=k)]
    return _config_kind_problem(base, k, val, msg)


def config_problems(root=None):
    """Validate `<repo>/knobs.json` structure, keys, strict-bool `REFLECT_PARALLEL`, targets, and env bans."""
    msg = _msg_fn()
    probs = [msg("knobs.env_forbidden", knob=k) for k in sorted(REGISTRY)
             if k not in RUNTIME_ENV_KNOBS and k in os.environ]
    base = repo_root(root)
    path = os.path.join(base, CONFIG_NAME)
    if not os.path.exists(path):
        return probs
    data, err = load_json_dict(path)
    if err is not None or data is None:
        return probs + [msg("knobs.config_corrupt", path=CONFIG_NAME, error=err)]
    return (probs
            + [p for k, v in sorted(data.items()) for p in _config_entry_problems(base, k, v, msg)]
            + phases_problems(root))


def _docs_follow_case():
    import tempfile  # noqa: PLC0415
    registered = [s.strip() for s in REGISTRY["REFLECT_DOCS"][1].split(",") if s.strip()]
    prev = os.environ.pop("REFLECT_DOCS", None)
    try:
        with tempfile.TemporaryDirectory() as d:
            if get_list("REFLECT_DOCS", d) != registered:
                return False
            with open(os.path.join(d, CONFIG_NAME), "w", encoding="utf-8") as fh:
                fh.write('{"REFLECT_DOCS": "cfg.md"}\n')
            if get_list("REFLECT_DOCS", d) != ["cfg.md"]:
                return False
            os.environ["REFLECT_DOCS"] = "env.md"
            return (get_list("REFLECT_DOCS", d) == ["cfg.md"]
                    and any(x.code == "knobs.env_forbidden" and x.params.get("knob") == "REFLECT_DOCS"
                            for x in config_problems(d)))
    finally:
        os.environ.pop("REFLECT_DOCS", None)
        if prev is not None:
            os.environ["REFLECT_DOCS"] = prev


def _config_number_cases_ok(d, p):
    for knob, vals in (
        ("REFLECT_NAKED_MIN", ("0", "-1", "100.0", "1e2", "1_000", "nan", "inf")),
        ("REFLECT_REPLAY_TIMEOUT", ("0", "-1", "nan", "inf")),
    ):
        for bad in vals:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({knob: bad}) + "\n")
            if [x.code for x in config_problems(d)] != ["knobs.config_invalid_value"]:
                return False
    return True


def _config_list_cases_ok(d, p):
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"REFLECT_DOCS": ["a.md", "b.md"], "REFLECT_RETIRED": []}) + "\n")
    if (config_problems(d) != []
            or get_list("REFLECT_DOCS", d) != ["a.md", "b.md"]
            or get_list("REFLECT_RETIRED", d, empty_means_off=True) != []):
        return False
    bad_lists: tuple[dict[str, object], ...] = (
        {"REFLECT_DOCS": []},
        {"REFLECT_DOCS": ["a.md", 1]},
        {"REFLECT_DOCS": ["a.md", " "]},
    )
    for bad_list in bad_lists:
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(bad_list) + "\n")
        if [x.code for x in config_problems(d)] != ["knobs.config_invalid_value"]:
            return False
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({PARALLEL_KNOB: ["true"]}) + "\n")
    return [x.code for x in config_problems(d)] == ["knobs.config_invalid_bool"]


def _config_problems_case():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as d:
        if config_problems(d) != []:
            return False
        p = os.path.join(d, CONFIG_NAME)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("{broken")
        if [x.code for x in config_problems(d)] != ["knobs.config_corrupt"]:
            return False
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict.fromkeys(OPTIONAL_EMPTY_KNOBS, "")) + "\n")
        if (config_problems(d) != []
                or not _config_number_cases_ok(d, p)
                or not _config_list_cases_ok(d, p)):
            return False
        ghost = "REFLECT_" + "GHOST"
        with open(p, "w", encoding="utf-8") as fh:
            fh.write('{"%s": "1", "REFLECT_FACTS": "missing.json"}\n' % ghost)
        return [x.code for x in config_problems(d)] == [
            "knobs.config_missing_target", "knobs.phantom_token"]


def _parallel_env_forbidden_ok(d):
    for env_val in ("true", "false", "True", "1", ""):
        os.environ[PARALLEL_KNOB] = env_val
        if [x.code for x in config_problems(d)] != ["knobs.env_forbidden"]:
            return False
        if parallel_with_status(d)[1].code != "knobs.env_forbidden":
            return False
    return True


def _parallel_values_ok(d, p):
    if parallel_with_status(d) != (False, None):
        return False
    open(p, "w", encoding="utf-8").write("{}\n")
    if config_problems(d) != [] or parallel_with_status(d) != (False, None):
        return False
    for bad in ('"true"', '"false"', "1", "0", "null"):
        open(p, "w", encoding="utf-8").write('{"%s": %s}\n' % (PARALLEL_KNOB, bad))
        if ([x.code for x in config_problems(d)] != ["knobs.config_invalid_bool"]
                or parallel_with_status(d)[1].code != "knobs.config_invalid_bool"):
            return False
    open(p, "w", encoding="utf-8").write('{"%s": true}\n' % PARALLEL_KNOB)
    if config_problems(d) != [] or parallel_default(d) is not True or PARALLEL_KNOB in repo_config(d):
        return False
    open(p, "w", encoding="utf-8").write('{"%s": false}\n' % PARALLEL_KNOB)
    return config_problems(d) == [] and parallel_default(d) is False


def _parallel_strict_case():
    import tempfile  # noqa: PLC0415
    prev = os.environ.pop(PARALLEL_KNOB, None)
    try:
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, CONFIG_NAME)
            return _parallel_values_ok(d, p) and _parallel_env_forbidden_ok(d)
    finally:
        if prev is None:
            os.environ.pop(PARALLEL_KNOB, None)
        else:
            os.environ[PARALLEL_KNOB] = prev


def _primitives_case():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as d:
        cfg_p = os.path.join(d, CONFIG_NAME)
        dflt_timeout = float(default("REFLECT_REPLAY_TIMEOUT"))
        if (positive_number("REFLECT_REPLAY_TIMEOUT", d) != (dflt_timeout, None)
                or kind("REFLECT_REPLAY_TIMEOUT") != "number"
                or "flag" in KINDS
                or "flag" in globals()):
            return False
        open(cfg_p, "w", encoding="utf-8").write('{"REFLECT_REPLAY_TIMEOUT": "2.5"}\n')
        if positive_number("REFLECT_REPLAY_TIMEOUT", d) != (2.5, None):
            return False
        for bad in ("0", "-1", "nan", "inf", "abc"):
            open(cfg_p, "w", encoding="utf-8").write(json.dumps({"REFLECT_REPLAY_TIMEOUT": bad}))
            if positive_number("REFLECT_REPLAY_TIMEOUT", d) != (dflt_timeout, bad):
                return False
        open(cfg_p, "w", encoding="utf-8").write('{"REFLECT_REPLAY_TIMEOUT": "  "}\n')
        if positive_number("REFLECT_REPLAY_TIMEOUT", d) != (dflt_timeout, None):
            return False
        if (get_list("REFLECT_READMES", d, empty_means_off=True, overrides={}) != ["README.md"]
                or get_list("REFLECT_READMES", d, empty_means_off=True, overrides={"REFLECT_READMES": ""}) != []
                or get_list("REFLECT_DOCS", d, overrides={"REFLECT_DOCS": ""}) != ["AGENTS.md", "README.md"]
                or get_optional("REFLECT_HISTORY", d, overrides={}) != "HISTORY.md"
                or get_optional("REFLECT_HISTORY", d, overrides={"REFLECT_HISTORY": ""}) != ""
                or get("REFLECT_FACTS", d, overrides={"REFLECT_FACTS": "other.json"}) != "other.json"
                or get("REFLECT_FACTS", d, overrides={"REFLECT_FACTS": " "}) != default("REFLECT_FACTS")):
            return False
        open(cfg_p, "w", encoding="utf-8").write('{"REFLECT_PHASES": "custom, commit, custom, deploy"}\n')
        probs = config_problems(d)
        return (phases(d) == ("commit", "start-of-work", "custom", "deploy")
                and len(phases_problems(d)) == 1
                and phases_problems(d)[0].code == "knobs.builtin_phase_repeated"
                and phases_problems(d)[0].params.get("phases") == "commit"
                and any(p.code == "knobs.builtin_phase_repeated" for p in probs))


def _semantic_case():
    from i18n import NULL, Catalog, bind  # noqa: PLC0415
    sem = [w for _k, _d, w in REGISTRY.values() if isinstance(w, str) and w.startswith("knobs.sem.")]
    if len(sem) != len(REGISTRY):
        return False
    with bind(NULL):
        null_tbl = knobs_table()
        if not all(w in null_tbl for w in sem):
            return False
    fake = {w: "SENTENCE %s" % w for w in sem}
    with bind(Catalog.load("xx", {"xx": fake})):
        tr_tbl = knobs_table()
        return all("SENTENCE %s" % w in tr_tbl for w in sem)


def _restore_env(saved):
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def _get_helpers_case():
    import tempfile  # noqa: PLC0415
    watched = (
        "REFLECT_FACTS", "REFLECT_QUESTIONS", "REFLECT_MEASURE_MODULE",
        "REFLECT_HISTORY", "REFLECT_LOCAL_DIR",
    )
    saved = {k: os.environ.pop(k, None) for k in watched}
    try:
        with tempfile.TemporaryDirectory() as d:
            cfg_p = os.path.join(d, CONFIG_NAME)
            defaults_ok = (
                get("REFLECT_FACTS", d) == default("REFLECT_FACTS")
                and get("REFLECT_QUESTIONS", d) == default("REFLECT_QUESTIONS")
                and dir_name("REFLECT_LOCAL_DIR", d) == default("REFLECT_LOCAL_DIR")
                and repo_path("REFLECT_FACTS", d) == os.path.join(d, default("REFLECT_FACTS"))
                and repo_path("REFLECT_MEASURE_MODULE", d) is None
            )
            open(cfg_p, "w", encoding="utf-8").write('{"REFLECT_LOCAL_DIR": "/cfg-local/"}\n')
            os.environ["REFLECT_LOCAL_DIR"] = "env-local"
            local_no_env_ok = dir_name("REFLECT_LOCAL_DIR", d) == "cfg-local"
            open(cfg_p, "w", encoding="utf-8").write('[]\n')
            json_dict_ok = load_json_dict(cfg_p)[0] is None and load_json_dict(cfg_p)[1] is not None
    finally:
        _restore_env(saved)
    return (
        defaults_ok and local_no_env_ok and json_dict_ok
        and isinstance(repo_config(), dict)
        and config_problems() == []
        and isinstance(get_list("REFLECT_HISTORY_SECS"), list)
        and "\n" not in str(_RawMsg("c", err="a\nb"))
        and len(knobs_table().splitlines()) > 10
    )


def _cases():
    return [
        ("knobs.registry_entry_shape",
         lambda: all(k in KINDS and isinstance(d, str) and w.strip()
                     for k, d, w in REGISTRY.values()) and len(REGISTRY) >= 20),
        ("★ knobs.semantic_code_and_pack", lambda: _semantic_case()),
        ("★ knobs.primitives_contract", _primitives_case),
        ("★ knobs.docs_names_follow_registry", lambda: _docs_follow_case()),
        ("★ knobs.config_problems_detected", lambda: _config_problems_case()),
        ("★ knobs.parallel_strict_contract", lambda: _parallel_strict_case()),
        ("knobs.get_and_helpers", _get_helpers_case),
    ]


MODULE = {"selftest": True}

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gate import main_selftest_or  # noqa: PLC0415
    from i18n import M  # noqa: PLC0415

    def _run(argv):
        if "--list" in argv:
            print(knobs_table())
            return 0
        if argv and argv[0] in ("--help", "-h"):
            print(M("knobs.usage"), file=sys.stderr)
            return 0
        print(M("knobs.module_only"), file=sys.stderr)
        print(M("knobs.usage"), file=sys.stderr)
        return 2

    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.knobs"), _cases, _run))
