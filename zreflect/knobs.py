#!/usr/bin/env python3
"""Knob registry, path/root helpers, and spec loading (`knobs.json > REGISTRY`)."""
from __future__ import annotations

import json
import math
import os
import sys
from typing import Any, NamedTuple


class KnobIssue(NamedTuple):
    """Structured Rank-0 diagnostic carrying `.code` and `.params` (rendered by `i18n.M`)."""

    code: str
    params: dict[str, Any]

    def __str__(self) -> str:
        if not self.params:
            return self.code
        flat = ", ".join(
            f"{k}={str(v).replace(chr(13), ' ').replace(chr(10), ' ')!r}"
            for k, v in sorted(self.params.items())
        )
        return f"{self.code}({flat})"


def _issue(code: str, **params: Any) -> KnobIssue:
    return KnobIssue(code, params)


ENV_ROOT = "GATE_REPO"
ENV_STEP = "EINFACHT_STEP"
ENV_REPLAY_DEPTH = "EINFACHT_REPLAY_DEPTH"

REGISTRY = {
    "REFLECT_FACTS": ("file", "FACTS.json", "knobs.sem.reflect_facts"),
    "REFLECT_DOCS": ("list", "AGENTS.md,README.md", "knobs.sem.reflect_docs"),
    "REFLECT_HISTORY_SECS": ("list", "", "knobs.sem.reflect_history_secs"),
    "REFLECT_RETIRED": ("list", "", "knobs.sem.reflect_retired"),
    "REFLECT_NAKED_MIN": ("positive_int", "100", "knobs.sem.reflect_naked_min"),
    "REFLECT_REPLAY_TIMEOUT": ("number", "10", "knobs.sem.reflect_replay_timeout"),
    "REFLECT_HARNESS_TIMEOUT": ("number", "600", "knobs.sem.reflect_harness_timeout"),
    "REFLECT_READMES": ("list", "README.md", "knobs.sem.reflect_readmes"),
    "REFLECT_QUESTIONS": ("dir", "questions", "knobs.sem.reflect_questions"),
    "REFLECT_HISTORY": ("path", "HISTORY.md", "knobs.sem.reflect_history"),
    "REFLECT_PARALLEL": ("bool", "false", "knobs.sem.reflect_parallel"),
    "REFLECT_DOCTOR": ("file", "doctor.json", "knobs.sem.reflect_doctor"),
    "REFLECT_DOCTOR_TIMEOUT": ("number", "2", "knobs.sem.reflect_doctor_timeout"),
    "REFLECT_LOCAL_DIR": ("dir", "reflect-local", "knobs.sem.reflect_local_dir"),
    "REFLECT_STEPS": ("path", "steps.json", "knobs.sem.reflect_steps"),
    "REFLECT_PRINCIPLES": ("path", "principles.json", "knobs.sem.reflect_principles"),
    "REFLECT_MEASURE_MODULE": ("value", "", "knobs.sem.reflect_measure_module"),
    "REFLECT_GATES": ("map", "", "knobs.sem.reflect_gates"),
    "REFLECT_LANG": ("value", "", "knobs.sem.reflect_lang"),
    "REFLECT_BASE_LANG": ("value", "en", "knobs.sem.reflect_base_lang"),
    "REFLECT_LANGS": ("list", "", "knobs.sem.reflect_langs"),
    "REFLECT_I18N": ("dir", "", "knobs.sem.reflect_i18n"),
    "REFLECT_I18N_ROOT": ("dir", "zreflect", "knobs.sem.reflect_i18n_root"),
    "REFLECT_SNAPSHOT_ROOT": ("dir", "", "knobs.sem.reflect_snapshot_root"),
    "REFLECT_SECRETS": ("file", "secrets.json", "knobs.sem.reflect_secrets"),
    "REFLECT_OFF_GATES": ("list", "", "knobs.sem.reflect_off_gates"),
    "REFLECT_RUFF": ("file", "", "knobs.sem.reflect_ruff"),
}

# Rank-0 single origin mapping retired REFLECT_* knob name -> replacement name or None,
# bounded by min_upgrade_from.
RETIRED_REGISTRY: dict[str, str | None] = {}

KINDS = ("file", "list", "dir", "path", "number", "positive_int", "bool", "map", "value")
CONFIG_NAME = "knobs.json"
PARALLEL_KNOB = "REFLECT_PARALLEL"
GATES_KNOB = "REFLECT_GATES"
CHANGED_PHASE = "changed"
RUNTIME_ENV_KNOBS = frozenset({"REFLECT_LANG"})
OPTIONAL_EMPTY_KNOBS = frozenset({
    "REFLECT_READMES",
    "REFLECT_HISTORY",
    "REFLECT_RETIRED",
    "REFLECT_HISTORY_SECS",
    "REFLECT_LANGS",
    "REFLECT_OFF_GATES",
    "REFLECT_RUFF",
})


def zdir() -> str:
    """Return the tool's `zreflect/` directory."""
    return os.path.dirname(os.path.abspath(__file__))


def tool_repo() -> str:
    """Return the parent directory of `zreflect/` (where bundled suite assets live)."""
    return os.path.dirname(zdir())


def repo_root(root: str | None = None) -> str:
    """Return explicit `root`, `ENV_ROOT` (`GATE_REPO`) env var, or tool repo root."""
    if root:
        return root
    return os.environ.get(ENV_ROOT) or tool_repo()


GATE_REPO = repo_root()


def repo(*parts: str) -> str:
    """Join path segments onto `repo_root()`."""
    return os.path.join(repo_root(), *parts)


def resolve_path(path: str, root: str | None = None) -> str:
    """Anchor relative `path` onto `root` (defaults to `repo_root()`); pass absolute paths through."""
    base = repo_root(root)
    return path if os.path.isabs(path) else os.path.join(base, path)


def py_sources(base: str) -> list[tuple[str, str]]:
    """Collect `[(relpath, source)]` for all `.py` files under `base` with forward slashes."""
    out: list[tuple[str, str]] = []
    if not os.path.isdir(base):
        return out
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in ("__pycache__", ".git"))
        for n in sorted(filenames):
            if not n.endswith(".py"):
                continue
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            try:
                with open(p, encoding="utf-8", errors="replace") as fh:
                    out.append((rel, fh.read()))
            except OSError:
                continue
    return out


def resolve_spec(argv: list[str] | tuple[str, ...], default: str) -> tuple[str, bool]:
    """Resolve spec path (`--spec` > `default`) and return `(path, was_explicit)`."""
    for i, a in enumerate(argv):
        if a == "--spec":
            return (argv[i + 1] if i + 1 < len(argv) else ""), True
        if a.startswith("--spec="):
            return a[len("--spec="):], True
    return default, False


def knobs_table(rows=None, *, translate=None) -> str:
    """Render the Markdown table of registered knobs (optional `translate(code)` callback)."""
    rows = REGISTRY if rows is None else rows
    lines = ["| knob | kind | default | meaning |", "|---|---|---|---|"]
    for name in sorted(rows):
        knd, dflt, sem = rows[name]
        desc = str(translate(sem)) if translate is not None else sem
        lines.append("| `%s` | %s | %s | %s |" % (name, knd, dflt or "--", desc))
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
    """Read optional `<repo>/knobs.json` string entries (skips `REFLECT_PARALLEL` / `REFLECT_GATES`)."""
    return {k: v.strip() for k, v in _config_data(root).items()
            if isinstance(k, str) and k not in (PARALLEL_KNOB, GATES_KNOB) and isinstance(v, str)}


def parallel_with_status(root=None) -> tuple[bool | None, KnobIssue | None]:
    """Return `(bool_or_None, err_or_None)` for `REFLECT_PARALLEL` (defaults to `False` if omitted)."""
    if PARALLEL_KNOB in os.environ:
        return None, _issue("knobs.env_forbidden", knob=PARALLEL_KNOB)
    path = os.path.join(repo_root(root), CONFIG_NAME)
    if not os.path.exists(path):
        return False, None
    data, err = load_json_dict(path)
    if err is not None or data is None:
        return None, _issue("knobs.config_corrupt", path=CONFIG_NAME, error=err)
    if PARALLEL_KNOB not in data:
        return False, None
    val = data[PARALLEL_KNOB]
    if not isinstance(val, bool):
        return None, _issue("knobs.config_invalid_bool", knob=PARALLEL_KNOB)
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


def is_set(name: str, root: str | None = None) -> bool:
    """Return True when knob `name` is configured to a non-blank value."""
    val = raw(name, root)
    return bool(val is not None and str(val).strip())


def get(name, root=None, *, overrides=None):
    """Read knob `name` (trimmed); empty/unset falls back to `REGISTRY[name][1]`."""
    val = overrides.get(name) if overrides is not None else raw(name, root)
    return ("" if val is None else str(val)).strip() or REGISTRY[name][1]


def positive_int(name: str, default: int | None = None, root: str | None = None) -> tuple[int, str | None]:
    """Parse knob `name` as a strict ASCII positive integer (`> 0`); return `(fallback, bad_raw)` when invalid."""
    fallback = int(default) if default is not None else int(REGISTRY[name][1])
    raw_val = raw(name, root)
    if raw_val is None or not str(raw_val).strip():
        return fallback, None
    s = str(raw_val).strip()
    if s.isascii() and s.isdigit() and int(s) > 0:
        return int(s), None
    return fallback, s


def positive_number(name, root=None) -> tuple[float, str | None]:
    """Parse knob `name` as a finite float > 0; return `(default, raw_val)` when invalid."""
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


def _gate_step_ok(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    argv = item.get("argv")
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) and a for a in argv)):
        return False
    if "parallel" in item and not isinstance(item["parallel"], bool):
        return False
    if "rc" in item:
        rc = item["rc"]
        if isinstance(rc, bool) or not isinstance(rc, int) or not (0 <= rc <= 255):
            return False
    return True


def _gates_entry_problems(val: object) -> list[KnobIssue]:
    if not isinstance(val, dict) or not val:
        return [_issue("knobs.config_invalid_value", knob=GATES_KNOB)]
    for phase, entries in val.items():
        if not isinstance(phase, str) or not phase.strip():
            return [_issue("knobs.config_invalid_value", knob=GATES_KNOB)]
        if not isinstance(entries, list) or not entries:
            return [_issue("knobs.config_invalid_value", knob=GATES_KNOB)]
        if not all(_gate_step_ok(it) for it in entries):
            return [_issue("knobs.config_invalid_value", knob=GATES_KNOB)]
    return []


def gates_map(root=None) -> dict[str, list[dict[str, Any]]]:
    """Return validated `REFLECT_GATES` (`{phase: [step_dict, ...]}`) from `knobs.json`, else `{}`."""
    raw_val = _config_data(root).get(GATES_KNOB)
    if raw_val is None or _gates_entry_problems(raw_val):
        return {}
    return {p: [dict(it) for it in entries] for p, entries in raw_val.items()}


def gate_entries(phase: str, root=None) -> list[dict[str, Any]]:
    """Return step entries declared for `phase` in `REFLECT_GATES`."""
    return list(gates_map(root).get(phase) or ())


def step_script_path(step: dict[str, Any]) -> str | None:
    """Extract the first `.py` script token from a step's `argv` (normalized forward slashes)."""
    argv = step.get("argv")
    if not isinstance(argv, list):
        return None
    for tok in argv:
        if isinstance(tok, str):
            norm = tok.replace("\\", "/")
            if norm.endswith(".py"):
                return norm.lstrip("./")
    return None


def gate_scripts(root=None, *, include_changed: bool = True) -> list[str]:
    """Return unique ordered `.py` script paths referenced across `REFLECT_GATES`."""
    seen: list[str] = []
    for phase, entries in gates_map(root).items():
        if not include_changed and phase == CHANGED_PHASE:
            continue
        for st in entries:
            rel = step_script_path(st)
            if rel and rel not in seen:
                seen.append(rel)
    return seen


def phases(root=None) -> tuple[str, ...]:
    """Return declared runnable phase names from `REFLECT_GATES` (excluding `changed`)."""
    return tuple(p for p in gates_map(root) if p != CHANGED_PHASE)


def repo_path(name, root=None):
    """Resolve knob `name` relative to `root` (or current audited repo); empty returns `None`.

    `REFLECT_PRINCIPLES` is resolved relative to `REFLECT_LOCAL_DIR` unless absolute.
    """
    rel = get(name, root)
    if not rel:
        return None
    if os.path.isabs(rel):
        return rel
    base = repo_root(root)
    if name == "REFLECT_PRINCIPLES":
        base = os.path.join(base, dir_name("REFLECT_LOCAL_DIR", root))
    return os.path.join(base, rel)


def _check_path_target(base, k, val, knd):
    if os.path.isabs(val):
        target = val
    elif k == "REFLECT_PRINCIPLES":
        target = os.path.join(base, dir_name("REFLECT_LOCAL_DIR", base), val)
    else:
        target = os.path.join(base, val)
    if knd == "file" and not os.path.isfile(target):
        return [_issue("knobs.config_missing_target", knob=k, target=val)]
    if knd == "dir" and not os.path.isdir(target):
        return [_issue("knobs.config_missing_target", knob=k, target=val)]
    if knd == "path" and not os.path.exists(target):
        return [_issue("knobs.config_missing_target", knob=k, target=val)]
    return []


def _config_kind_problem(base, k, val):
    knd = REGISTRY[k][0]
    if knd == "positive_int":
        ok = val.isascii() and val.isdigit() and int(val) > 0
        return [] if ok else [_issue("knobs.config_invalid_value", knob=k)]
    if knd == "number":
        try:
            num = float(val)
            ok = math.isfinite(num) and num > 0
        except ValueError:
            ok = False
        return [] if ok else [_issue("knobs.config_invalid_value", knob=k)]
    if knd in ("dir", "file", "path") and ".." in val.replace("\\", "/").split("/"):
        return [_issue("knobs.config_invalid_value", knob=k)]
    return _check_path_target(base, k, val, knd)


def _list_entry_problems(k, v):
    if any(not isinstance(item, str) or not item.strip() for item in v):
        return [_issue("knobs.config_invalid_value", knob=k)]
    if not v and k not in OPTIONAL_EMPTY_KNOBS:
        return [_issue("knobs.config_invalid_value", knob=k)]
    return []


def _config_entry_problems(base, k, v):
    if k not in REGISTRY:
        if k in RETIRED_REGISTRY:
            return []
        return [_issue("knobs.phantom_token", token=k)]
    if k == PARALLEL_KNOB:
        return [] if isinstance(v, bool) else [_issue("knobs.config_invalid_bool", knob=k)]
    if k == GATES_KNOB:
        return _gates_entry_problems(v)
    if REGISTRY[k][0] == "list" and isinstance(v, list):
        return _list_entry_problems(k, v)
    if not isinstance(v, str):
        return [_issue("knobs.config_invalid_value", knob=k)]
    val = v.strip()
    if not val:
        return [] if k in OPTIONAL_EMPTY_KNOBS else [_issue("knobs.config_invalid_value", knob=k)]
    return _config_kind_problem(base, k, val)


def retired_knob_warnings(root=None) -> list[KnobIssue]:
    """Return `knobs.retired_knob` warnings for configured keys listed in `RETIRED_REGISTRY`."""
    data = _config_data(root)
    return [
        _issue("knobs.retired_knob", knob=k, replacement=RETIRED_REGISTRY[k] or "none")
        for k in sorted(data)
        if k in RETIRED_REGISTRY
    ]


def config_problems(root=None) -> list[KnobIssue]:
    """Validate `<repo>/knobs.json` structure, keys, strict-bool `REFLECT_PARALLEL`, `REFLECT_GATES`, targets, and env bans."""
    probs = [_issue("knobs.env_forbidden", knob=k) for k in sorted(REGISTRY)
             if k not in RUNTIME_ENV_KNOBS and k in os.environ]
    base = repo_root(root)
    path = os.path.join(base, CONFIG_NAME)
    if not os.path.exists(path):
        return probs
    data, err = load_json_dict(path)
    if err is not None or data is None:
        return probs + [_issue("knobs.config_corrupt", path=CONFIG_NAME, error=err)]
    return probs + [p for k, v in sorted(data.items()) for p in _config_entry_problems(base, k, v)]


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
        ("REFLECT_HARNESS_TIMEOUT", ("0", "-1", "nan", "inf")),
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
        for knob, traversal in (
            ("REFLECT_QUESTIONS", "../outside"),
            ("REFLECT_FACTS", "../outside.json"),
            ("REFLECT_STEPS", "../steps.json"),
        ):
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({knob: traversal}) + "\n")
            if [x.code for x in config_problems(d)] != ["knobs.config_invalid_value"]:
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
        err = parallel_with_status(d)[1]
        if err is None or err.code != "knobs.env_forbidden":
            return False
    return True


def _parallel_values_ok(d, p):
    if parallel_with_status(d) != (False, None):
        return False
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    if config_problems(d) != [] or parallel_with_status(d) != (False, None):
        return False
    for bad in ('"true"', '"false"', "1", "0", "null"):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write('{"%s": %s}\n' % (PARALLEL_KNOB, bad))
        err = parallel_with_status(d)[1]
        if ([x.code for x in config_problems(d)] != ["knobs.config_invalid_bool"]
                or err is None or err.code != "knobs.config_invalid_bool"):
            return False
    with open(p, "w", encoding="utf-8") as fh:
        fh.write('{"%s": true}\n' % PARALLEL_KNOB)
    if config_problems(d) != [] or parallel_default(d) is not True or PARALLEL_KNOB in repo_config(d):
        return False
    with open(p, "w", encoding="utf-8") as fh:
        fh.write('{"%s": false}\n' % PARALLEL_KNOB)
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


def _gates_knob_case(d, cfg_p):
    with open(cfg_p, "w", encoding="utf-8") as fh:
        json.dump({
            "REFLECT_GATES": {
                "commit": [{"argv": ["{python}", "zreflect/check_a.py"], "parallel": False}],
                "lab": [{"argv": ["{python}", "reflect-local/check_l.py"]}],
                "changed": [{"argv": ["{python}", "zreflect/check_a.py", "--changed", "{changed}"]}],
            },
        }, fh)
    if (config_problems(d) != []
            or phases(d) != ("commit", "lab")
            or gate_scripts(d) != ["zreflect/check_a.py", "reflect-local/check_l.py"]
            or gate_scripts(d, include_changed=False) != ["zreflect/check_a.py", "reflect-local/check_l.py"]
            or len(gate_entries("commit", d)) != 1
            or gate_entries("commit", d)[0]["parallel"] is not False):
        return False
    bad_gates: tuple[object, ...] = (
        {},
        {"commit": []},
        {"commit": [{"argv": []}]},
        {"commit": [{"argv": ["{python}"], "parallel": "false"}]},
        {"commit": [{"argv": ["{python}"], "rc": True}]},
        "commit",
    )
    for bad in bad_gates:
        with open(cfg_p, "w", encoding="utf-8") as fh:
            json.dump({"REFLECT_GATES": bad}, fh)
        if not any(p.code == "knobs.config_invalid_value" and p.params.get("knob") == GATES_KNOB
                   for p in config_problems(d)):
            return False
    return True


def _primitives_case():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as d:
        cfg_p = os.path.join(d, CONFIG_NAME)
        dflt_timeout = float(default("REFLECT_REPLAY_TIMEOUT"))
        if (positive_number("REFLECT_REPLAY_TIMEOUT", d) != (dflt_timeout, None)
                or kind("REFLECT_REPLAY_TIMEOUT") != "number"
                or kind("REFLECT_NAKED_MIN") != "positive_int"
                or "flag" in KINDS
                or "flag" in globals()):
            return False
        with open(cfg_p, "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_REPLAY_TIMEOUT": "2.5"}\n')
        if positive_number("REFLECT_REPLAY_TIMEOUT", d) != (2.5, None):
            return False
        for bad in ("0", "-1", "nan", "inf", "abc"):
            with open(cfg_p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_REPLAY_TIMEOUT": bad}))
            if positive_number("REFLECT_REPLAY_TIMEOUT", d) != (dflt_timeout, bad):
                return False
        with open(cfg_p, "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_REPLAY_TIMEOUT": "  "}\n')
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
        return _gates_knob_case(d, cfg_p)


def _positive_int_and_runtime_case():
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as d:
        cfg_p = os.path.join(d, CONFIG_NAME)
        if (ENV_ROOT != "GATE_REPO"
                or ENV_STEP != "EINFACHT_STEP"
                or ENV_REPLAY_DEPTH != "EINFACHT_REPLAY_DEPTH"
                or default("REFLECT_STEPS") != "steps.json"
                or default("REFLECT_PRINCIPLES") != "principles.json"
                or default("REFLECT_BASE_LANG") != "en"
                or default("REFLECT_HARNESS_TIMEOUT") != "600"
                or default("REFLECT_I18N_ROOT") != "zreflect"
                or positive_int("REFLECT_NAKED_MIN", root=d) != (100, None)
                or positive_int("REFLECT_NAKED_MIN", default=7, root=d) != (7, None)
                or is_set("REFLECT_MEASURE_MODULE", d)):
            return False
        with open(cfg_p, "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_NAKED_MIN": "42", "REFLECT_MEASURE_MODULE": "m"}\n')
        if positive_int("REFLECT_NAKED_MIN", root=d) != (42, None) or not is_set("REFLECT_MEASURE_MODULE", d):
            return False
        for bad in ("0", "-1", "100.0", "1e2", "1_000", "nan", "inf", "²"):
            with open(cfg_p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_NAKED_MIN": bad}))
            if positive_int("REFLECT_NAKED_MIN", default=11, root=d) != (11, bad):
                return False
        os.makedirs(os.path.join(d, "sub", "__pycache__"))
        with open(os.path.join(d, "sub", "a.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        with open(os.path.join(d, "sub", "__pycache__", "skip.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 2\n")
        os.makedirs(os.path.join(d, "reflect-local"))
        with open(os.path.join(d, "reflect-local", "principles.json"), "w", encoding="utf-8") as fh:
            fh.write("{}\n")
        with open(cfg_p, "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_PRINCIPLES": "principles.json"}\n')
        return (
            config_problems(d) == []
            and repo_path("REFLECT_PRINCIPLES", d) == os.path.join(d, "reflect-local", "principles.json")
            and resolve_path("a/b", "/root") == os.path.join("/root", "a/b")
            and resolve_path("/abs/x", "/root") == "/abs/x"
            and resolve_spec(["--spec", "x.json"], "d.json") == ("x.json", True)
            and resolve_spec(["--spec=foo.json"], "d.json") == ("foo.json", True)
            and resolve_spec([], "d.json") == ("d.json", False)
            and py_sources(d) == [("sub/a.py", "x = 1\n")]
            and py_sources(os.path.join(d, "nope")) == []
            and os.path.isabs(zdir())
            and os.path.dirname(zdir()) == tool_repo()
        )


def _semantic_case():
    sem = [w for _k, _d, w in REGISTRY.values() if isinstance(w, str) and w.startswith("knobs.sem.")]
    if len(sem) != len(REGISTRY):
        return False
    null_tbl = knobs_table()
    if not all(w in null_tbl for w in sem):
        return False
    tr_tbl = knobs_table(translate=lambda code: f"SENTENCE {code}")
    return all(f"SENTENCE {w}" in tr_tbl for w in sem)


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
            with open(cfg_p, "w", encoding="utf-8") as fh:
                fh.write('{"REFLECT_LOCAL_DIR": "/cfg-local/"}\n')
            os.environ["REFLECT_LOCAL_DIR"] = "env-local"
            local_no_env_ok = dir_name("REFLECT_LOCAL_DIR", d) == "cfg-local"
            with open(cfg_p, "w", encoding="utf-8") as fh:
                fh.write("[]\n")
            json_dict_ok = load_json_dict(cfg_p)[0] is None and load_json_dict(cfg_p)[1] is not None
    finally:
        _restore_env(saved)
    return (
        defaults_ok and local_no_env_ok and json_dict_ok
        and isinstance(repo_config(), dict)
        and config_problems() == []
        and isinstance(get_list("REFLECT_HISTORY_SECS"), list)
        and "\n" not in str(KnobIssue("c", {"err": "a\nb"}))
        and len(knobs_table().splitlines()) > 10
    )


def _retired_and_ruff_case():
    import tempfile  # noqa: PLC0415
    saved = dict(RETIRED_REGISTRY)
    try:
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, CONFIG_NAME)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_BOGUS_TYPO": "1"}) + "\n")
            typo_ok = [x.code for x in config_problems(d)] == ["knobs.phantom_token"]

            RETIRED_REGISTRY["REFLECT_OLD_TEST"] = "REFLECT_DOCS"
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_OLD_TEST": "legacy"}) + "\n")
            warns = retired_knob_warnings(d)
            retired_ok = (
                config_problems(d) == []
                and len(warns) == 1
                and warns[0].code == "knobs.retired_knob"
                and warns[0].params == {"knob": "REFLECT_OLD_TEST", "replacement": "REFLECT_DOCS"}
            )

            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_RUFF": ""}) + "\n")
            ruff_empty_ok = config_problems(d) == []

            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"REFLECT_RUFF": "missing_ruff.toml"}) + "\n")
            ruff_missing_ok = [x.code for x in config_problems(d)] == ["knobs.config_missing_target"]
            return typo_ok and retired_ok and ruff_empty_ok and ruff_missing_ok
    finally:
        RETIRED_REGISTRY.clear()
        RETIRED_REGISTRY.update(saved)


def _cases():
    return [
        ("knobs.registry_entry_shape",
         lambda: all(k in KINDS and isinstance(d, str) and w.strip()
                     for k, d, w in REGISTRY.values()) and len(REGISTRY) >= 24),
        ("★ knobs.semantic_code_and_pack", _semantic_case),
        ("★ knobs.primitives_contract", _primitives_case),
        ("★ knobs.positive_int_and_runtime", _positive_int_and_runtime_case),
        ("★ knobs.docs_names_follow_registry", _docs_follow_case),
        ("★ knobs.config_problems_detected", _config_problems_case),
        ("★ knobs.retired_and_ruff_contract", _retired_and_ruff_case),
        ("★ knobs.parallel_strict_contract", _parallel_strict_case),
        ("knobs.get_and_helpers", _get_helpers_case),
    ]


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from i18n import M, main_selftest_or  # noqa: PLC0415

    def _run(argv):
        if "--list" in argv:
            print(knobs_table(translate=M))
            return 0
        if argv and argv[0] in ("--help", "-h"):
            print(M("knobs.usage"), file=sys.stderr)
            return 0
        print(M("knobs.module_only"), file=sys.stderr)
        print(M("knobs.usage"), file=sys.stderr)
        return 2

    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.knobs"), _cases, _run))
