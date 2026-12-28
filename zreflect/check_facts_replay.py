#!/usr/bin/env python3
"""Replay gate: run ledger fact and principle steps/commands verbatim with deduplication."""
from __future__ import annotations

import os
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc  # noqa: E402
import facts as ledger_mod  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import steps as steps_mod  # noqa: E402
from i18n import (  # noqa: E402
    Catalog,
    M,
    bind,
    fatal,
    finish,
    load_pack,
    main_selftest_or,
)


def quote(s, n=60):
    """Truncate and repr-quote command output for diagnostics."""
    return repr(s if len(s) <= n else s[:n] + "...")


def _is_fail_hit(kind, ln):
    return kind in ("fatal", "fail", "down") or (
        kind == "machine_summary" and int(ln.split()[4]) > 0
    )


def _first_hit(hits, predicate):
    for _i, kind, ln in hits:
        if predicate(kind, ln):
            return ln
    return None


def _judge_ok(k, entry, cmd, stdout, out, stats, rule_keys=()):
    if entry.get("kind") == "principle" and k in rule_keys:
        got = stdout.strip()
        if not got:
            out.append(M("replay.principle_said_nothing", key=k, command=cmd))
            return
        hits = i18n.scan(got)
        bad_line = _first_hit(hits, _is_fail_hit)
        if bad_line is not None:
            out.append(M("replay.command_failed", key=k, return_code=0,
                         command=cmd, detail=quote(bad_line[:200], 200)))
            return
        off_line = _first_hit(hits, lambda kind, _ln: kind in ("off", "skip"))
        if off_line is not None:
            out.append(M("replay.principle_is_off", key=k, command=cmd, detail=quote(off_line[:120], 120)))
            return
        stats["ok"] += 1
        return
    expected = str(ledger_mod.value_of(entry))
    if not expected.strip():
        out.append(M("replay.empty_value", key=k))
        return
    if stdout.strip() != expected:
        out.append(M("replay.mismatch", key=k, command=cmd,
                     actual=quote(stdout.strip()), expected=quote(expected)))
        return
    stats["ok"] += 1


def _replay_steps(k, entry, steps, runner, seconds, out, stats, rule_keys=(), *, dedup_cache=None):
    steps_file = knobs.get("REFLECT_STEPS")
    shape_errs = steps_mod.step_shape_problems(steps, root=knobs.repo(), steps_file=steps_file)
    display = doc.format_steps_display(steps) if not shape_errs else str(steps)[:60]
    if shape_errs:
        out.append(M("replay.command_failed", key=k, return_code=2,
                     command=display, detail=quote("; ".join(shape_errs)[:120])))
        return
    stats["attempts"] += 1
    if runner is not None:
        rc, stdout = runner(display)
    else:
        rc, stdout = steps_mod.run_steps_serial(
            steps,
            timeout=seconds,
            cwd=knobs.repo(),
            root=knobs.repo(),
            tool_root=knobs.tool_repo(),
            steps_file=steps_file,
            dedup=dedup_cache,
        )
    if rc is None:
        out.append(M("replay.timeout", key=k, seconds=seconds, command=display))
        return
    if rc != 0:
        out.append(M("replay.command_failed", key=k, return_code=rc,
                     command=display, detail=quote(stdout.strip()[-200:], 200)))
        return
    stats["ran"] += 1
    _judge_ok(k, entry, display, stdout, out, stats, rule_keys=rule_keys)


def _replay_one(k, entry, seconds, out, stats, rule_keys=(), *, raw_runner=None, dedup_cache=None):
    if entry.get("replay") is False:
        out.append(M("replay.skip_is_gone", key=k))
        return
    if "steps" not in entry:
        out.append(M("replay.no_steps", key=k))
        return
    if not (entry.get("kind") == "principle" and k in rule_keys) and "value" not in entry:
        out.append(M("replay.command_failed", key=k, return_code=2,
                     command="entry", detail=quote("missing 'value'")))
        return
    _replay_steps(
        k, entry, entry.get("steps"), raw_runner, seconds, out, stats,
        rule_keys=rule_keys, dedup_cache=dedup_cache,
    )


def _run_entry_replay(k, entry, run, seconds, rule_keys, runner_is_mock, dedup_cache):
    probs: list[i18n.Message] = []
    st = {"ok": 0, "attempts": 0, "ran": 0}
    if not isinstance(entry, dict):
        probs.append(M("replay.command_failed", key=k, return_code=2,
                       command="entry", detail=quote(repr(entry)[:60])))
        return probs, st
    if "parallel" in entry and not isinstance(entry.get("parallel"), bool):
        probs.append(M("replay.command_failed", key=k, return_code=2,
                       command="parallel", detail=quote(repr(entry.get("parallel"))[:60])))
        return probs, st
    _replay_one(k, entry, seconds, probs, st, rule_keys=rule_keys,
                raw_runner=(run if runner_is_mock else None),
                dedup_cache=dedup_cache)
    return probs, st


def _entry_par_of(item):
    entry = item[1]
    if isinstance(entry, dict) and isinstance(entry.get("parallel"), bool):
        return entry["parallel"]
    return None


def _dedup_runner(fn):
    seen: dict[str, tuple[int | None, str]] = {}

    def _run(cmd):
        if cmd not in seen:
            seen[cmd] = fn(cmd)
        return seen[cmd]

    return _run


def _replay_body(f, rule_keys, run, *, runner_is_mock=False, default_parallel=None):
    stats: dict[str, Any] = {
        "ok": 0, "attempts": 0, "ran": 0, "problems": [],
    }
    out: list[i18n.Message] = []
    seconds = knobs.positive_number("REFLECT_REPLAY_TIMEOUT")[0]
    base_par = (False if runner_is_mock else knobs.parallel_default()) if default_parallel is None else default_parallel
    dedup_cache: dict[str, tuple[int | None, str]] = {}
    items = [(k, f[k]) for k in sorted(f)]
    results = steps_mod.run_owners(
        items,
        lambda it: _run_entry_replay(
            it[0], it[1], run, seconds, rule_keys, runner_is_mock, dedup_cache,
        ),
        parallel_of=_entry_par_of,
        default_parallel=base_par,
    )
    for probs, st in results:
        out.extend(probs)
        stats["ok"] += st["ok"]
        stats["attempts"] += st["attempts"]
        stats["ran"] += st["ran"]
    if stats["attempts"] and stats["ran"] == 0:
        out.append(M("replay.none_ran", attempts=stats["attempts"]))
    stats["problems"] = out
    return stats


def replay_all(ledger, runner=None, *, include_principles=False):
    """Replay ledger entries and optionally active rules via unified owner pool."""
    f, rule_keys = ledger_mod.facts_with_principles(ledger, include_principles=include_principles)
    if runner is None:
        depth, too_deep = steps_mod.check_replay_depth()
        if too_deep:
            return {"problems": [M("replay.too_deep", depth=depth, limit=steps_mod.MAX_DEPTH)],
                    "ok": 0, "attempts": 0, "ran": 0}
    if not f:
        return {"problems": [M("replay.empty_ledger")],
                "ok": 0, "attempts": 0, "ran": 0}
    if runner is None:
        return _replay_body(f, rule_keys, None)
    return _replay_body(f, rule_keys, _dedup_runner(runner), runner_is_mock=True)


def run(argv):
    _ = argv
    _seconds, bad_timeout = knobs.positive_number("REFLECT_REPLAY_TIMEOUT")
    if bad_timeout is not None:
        return fatal(M("replay.bad_timeout", value=bad_timeout))
    name = knobs.get("REFLECT_FACTS")
    p = knobs.repo(name)
    has_collector = knobs.is_set("REFLECT_MEASURE_MODULE")
    if not os.path.exists(p):
        if has_collector:
            return fatal(M("replay.ledger_missing", name=name))
        led: dict[str, object] = {"facts": {}}
    else:
        led = ledger_mod.load_or_fatal(p)
    import trust  # noqa: PLC0415
    pre_probs = doc.local_rules_problems(knobs.repo()) + trust.check_knobs_anchor(knobs.repo())
    if pre_probs:
        return finish(M("replay.title"), pre_probs, M("replay.ok", count=0))
    r = replay_all(led, include_principles=True)
    return finish(M("replay.title"), r["problems"], M("replay.ok", count=r["ok"]))


def _selftest_principles_loaded_once():
    from unittest.mock import patch  # noqa: PLC0415

    import trust  # noqa: PLC0415
    name = "principle.only_measured"
    rules = {name: {"value": "rule", "steps": [{"argv": ["python3", "-c", "print('ok')"]}], "kind": "principle"}}
    with (patch.object(doc, "facts_of_rules", return_value=rules) as load,
          patch.object(doc, "local_rules_problems", return_value=[]),
          patch.object(trust, "check_knobs_anchor", return_value=[]),
          patch.object(os.path, "exists", return_value=True),
          patch.object(ledger_mod, "load_or_fatal", return_value={"facts": {}}),
          patch.object(steps_mod, "run_steps_serial", return_value=(0, "measured")) as run_serial):
        ok = run([]) == 0 and load.call_count == 1 and run_serial.call_count == 1
        return ok and isinstance(run_serial.call_args.kwargs.get("dedup"), dict)


def _selftest_ledger_extracted_once():
    from unittest.mock import patch  # noqa: PLC0415

    import facts  # noqa: PLC0415
    ledger = {"facts": {"n": {"value": 12, "steps": [{"argv": ["c"]}]}}}
    calls: list[str] = []
    real_facts = facts.facts_of

    def count_facts(*a, **k):
        calls.append("facts")
        return real_facts(*a, **k)

    with (patch.object(facts, "facts_of", count_facts),
          patch.object(doc, "facts_of_rules", return_value={})):
        stats = replay_all(ledger, runner=lambda _c: (0, "12"), include_principles=True)
    if stats["problems"] or calls != ["facts"]:
        return False
    calls.clear()
    with patch.object(facts, "facts_of", count_facts):
        stats = replay_all(ledger, runner=lambda _c: (0, "12"))
    return not stats["problems"] and calls == ["facts"]


def _cases():
    led = {"facts": {"n": {"value": 12, "steps": [{"argv": ["c"]}]}}}
    two = {"facts": {"a": {"value": 1, "steps": [{"argv": ["x"]}]}, "b": {"value": 2, "steps": [{"argv": ["y"]}]}}}
    seen = []
    dup_led = {"facts": {"a": {"value": 1, "steps": [{"argv": ["same"]}]}, "b": {"value": 1, "steps": [{"argv": ["same"]}]}}}

    def trace_run(c):
        seen.append(c)
        return (0, "1")

    pack_lang = i18n.a_pack_lang()
    real_pack = load_pack(pack_lang) if pack_lang else {}

    def hint_has(runner, *anchors):
        if not pack_lang:
            return True
        with bind(Catalog.load(pack_lang, {pack_lang: real_pack})):
            return any(all(a in str(p) for a in anchors)
                       for p in replay_all(led, runner=runner)["problems"])

    none_ran = "replay.none_ran"
    return [
        ("replay.principle_snapshot_loaded_once", _selftest_principles_loaded_once),
        ("★ replay.ledger_extracted_once", _selftest_ledger_extracted_once),
        ("replay.ok_trailing_newline",
         lambda: replay_all(led, runner=lambda c: (0, "12\n"))["problems"] == []),
        ("replay.deduplicates_identical_cmds",
         lambda: replay_all(dup_led, runner=trace_run)["problems"] == [] and len(seen) == 1),
        ("★ replay.mismatch_repair_hint",
         lambda: [p.code for p in replay_all(led, runner=lambda c: (0, "13"))["problems"]]
         == ["replay.mismatch"] and hint_has(lambda c: (0, "13"), "accept-changes", "facts.py")),
        ("★ replay.command_failed",
         lambda: [p.code for p in replay_all(led, runner=lambda c: (1, ""))["problems"]]
         == ["replay.command_failed", none_ran]),
        ("★ replay.timeout_cold_start_hint",
         lambda: [p.code for p in replay_all(led, runner=lambda c: (None, ""))["problems"]]
         == ["replay.timeout", none_ran]
         and hint_has(lambda c: (None, ""), "REFLECT_REPLAY_TIMEOUT")),
        ("★ replay.no_steps",
         lambda: [p.code for p in replay_all({"facts": {"n": {"value": 1}}}, lambda c: (0, "1"))["problems"]]
         == ["replay.no_steps"]),
        ("★ replay.missing_value_rejected",
         lambda: [p.code for p in replay_all(
             {"facts": {"n": {"steps": [{"argv": ["c"]}]}}},
             runner=lambda _c: (0, "1"))["problems"]] == ["replay.command_failed"]),
        ("★ replay.empty_ledger",
         lambda: [p.code for p in replay_all({"facts": {}}, lambda c: (0, ""))["problems"]]
         == ["replay.empty_ledger"]),
        ("★ replay.none_ran",
         lambda: [p.code for p in replay_all(two, runner=lambda c: (1, ""))["problems"]][-1]
         == none_ran),
        ("★ replay.skip_is_gone",
         lambda: [p.code for p in replay_all({"facts": {"a": {"value": 1, "steps": [{"argv": ["x"]}], "replay": False}}},
                                             lambda c: (0, "1"))["problems"]] == ["replay.skip_is_gone"]),
        ("★ replay.bad_timeout_fatals", lambda: _bad_timeout_fatals_ok()),
        ("★ replay.principle_skip_rejected", lambda: (
            [p.code for p in replay_all(
                {"facts": {"principle.only_measured": {"value": "ok", "steps": [{"argv": ["c"]}], "kind": "principle"}}},
                runner=lambda _c: (0, "SKIP: nope\n"))["problems"]] == ["replay.principle_is_off"])),
        ("★ replay.principle_failure_rows_rejected", lambda: _principle_failure_rows_rejected_ok()),
        ("★ replay.steps_contract", lambda: (
            replay_all(
                {"facts": {"lit": {"value": "a|b", "steps": [{"argv": ["python3", "-c", "import sys; print(sys.argv[1])", "a|b"]}]}}},
                runner=lambda _c: (0, "a|b"))["ok"] == 1
            and [p.code for p in replay_all(
                {"facts": {"lit": {"value": "ok", "steps": [{"argv": ["python3", "-c", "print('ok')"]}]}}},
                runner=lambda _c: (0, "bad"))["problems"]] == ["replay.mismatch"])),
    ]


def _principle_failure_rows_rejected_ok():
    led = {"facts": {"principle.only_measured": {"value": "ok", "steps": [{"argv": ["c"]}], "kind": "principle"}}}
    for bad in ("FATAL: boom\n", "fail | broken\n", "DOWN: svc\n", "=== 2 PASS / 1 FAIL ===\n"):
        res = replay_all(led, runner=lambda _c, out=bad: (0, out))
        if res["ok"] != 0 or [p.code for p in res["problems"]] != ["replay.command_failed"]:
            return False
    ok_res = replay_all(led, runner=lambda _c: (0, "=== 2 PASS / 0 FAIL ===\n"))
    return ok_res["ok"] == 1 and ok_res["problems"] == []


def _bad_timeout_fatals_ok():
    import contextlib  # noqa: PLC0415
    import io  # noqa: PLC0415
    import tempfile  # noqa: PLC0415
    from unittest.mock import patch  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "knobs.json"), "w", encoding="utf-8") as fh:
            fh.write('{"REFLECT_REPLAY_TIMEOUT": "abc"}\n')
        with patch.dict(os.environ, {knobs.ENV_ROOT: d}), contextlib.redirect_stderr(io.StringIO()):
            return run([]) == 2


GATE = {
    "knobs": ("REFLECT_FACTS", "REFLECT_REPLAY_TIMEOUT", "REFLECT_STEPS"),
    "optional": True,
    "parallel": False,
    "orchestrator": True,
}

if __name__ == "__main__":
    sys.exit(main_selftest_or(sys.argv[1:], M("gate.title.facts_replay"), _cases, run))
