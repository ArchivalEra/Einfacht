#!/usr/bin/env python3
"""Settler for Q86: unified owner-level parallel pool, optional strict-bool REFLECT_PARALLEL, and retirements."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "zreflect"))

import check_facts_replay  # noqa: E402
import check_questions  # noqa: E402
import doc  # noqa: E402
import harness  # noqa: E402
import i18n  # noqa: E402
import knobs  # noqa: E402
import steps  # noqa: E402


def _check_retirements():
    for gone in ("prewarm_cmds", "prewarm_steps", "jobs_with_status", "resolve_workers"):
        if hasattr(steps, gone):
            return f"steps.{gone} still exists"
    if "REFLECT_JOBS" in knobs.REGISTRY or "REFLECT_PARALLEL" not in knobs.REGISTRY:
        return "knobs registry mismatch"
    for gone_q in ("_prewarm_for_one", "_collect_prewarm_items", "is_parallel"):
        if hasattr(check_questions, gone_q):
            return f"check_questions.{gone_q} still exists"
    for gone_r in ("_ORCH_TOKENS", "_prewarm_with_orchestrators", "_collect_replay_cmds"):
        if hasattr(check_facts_replay, gone_r):
            return f"check_facts_replay.{gone_r} still exists"
    return None


def _check_knob_values(d):
    if knobs.config_problems(d) or knobs.parallel_default(d) is not False:
        return "missing knobs.json did not default to false"
    kp = os.path.join(d, "knobs.json")
    open(kp, "w", encoding="utf-8").write("{}\n")
    if knobs.config_problems(d) or knobs.parallel_default(d) is not False:
        return "empty knobs.json did not default to false"
    for raw in ('{"REFLECT_PARALLEL": "true"}', '{"REFLECT_PARALLEL": 1}', '{"REFLECT_PARALLEL": null}'):
        open(kp, "w", encoding="utf-8").write(raw + "\n")
        if not knobs.config_problems(d):
            return f"bad knobs.json accepted: {raw}"
    open(kp, "w", encoding="utf-8").write('{"REFLECT_PARALLEL": true}\n')
    if knobs.config_problems(d) or knobs.parallel_default(d) is not True:
        return "valid true rejected"
    open(kp, "w", encoding="utf-8").write('{"REFLECT_PARALLEL": false}\n')
    if knobs.config_problems(d) or knobs.parallel_default(d) is not False:
        return "valid false rejected"
    return None


def _check_strict_parallel_knob():
    with unittest.mock.patch.dict(os.environ, clear=True):
        with tempfile.TemporaryDirectory() as d:
            err = _check_knob_values(d)
            if err:
                return err
            for env_v in ("true", "false", "True", "1", ""):
                os.environ[knobs.PARALLEL_KNOB] = env_v
                if not knobs.config_problems(d):
                    return f"env override accepted: {env_v!r}"
        return None


def _check_question_parallel_strict():
    q_false = (doc.JSON_HDR_OPEN
               + json.dumps({"status": "ready-for-agent", "parallel": False,
                             "settling": {"kind": "none", "first_deliverable": "x"}})
               + "\n```\n# q\n")
    if check_questions.parallel_pref(q_false) is not False:
        return "question JSON parallel failed"
    q_bad = (doc.JSON_HDR_OPEN
             + json.dumps({"status": "ready-for-agent", "parallel": "false",
                           "settling": {"kind": "none", "first_deliverable": "x"}})
             + "\n```\n# q\n")
    if check_questions.parallel_pref(q_bad) is not None:
        return "question JSON string parallel not rejected"
    return None


def _check_four_owner_schemas():
    # 1. doc.Rule / principles.json
    rules, probs = doc.parse_local_rules([{"id": "ok_rule", "text": "t", "steps": [{"argv": ["{python}", "-V"]}], "parallel": False}])
    if probs or not rules or rules[0].parallel is not False:
        return "principles.json bool parallel failed"
    _, bad_p = doc.parse_local_rules([{"id": "bad_rule", "text": "t", "steps": [{"argv": ["{python}", "-V"]}], "parallel": "true"}])
    if not bad_p:
        return "principles.json non-bool parallel accepted"
    # 2. knobs.json REFLECT_GATES strict-bool parallel validation
    with tempfile.TemporaryDirectory() as td:
        kp = os.path.join(td, "knobs.json")
        json.dump(
            {"REFLECT_GATES": {"commit": [{"argv": ["{python}", "zreflect/check_ok.py"], "parallel": True}]}},
            open(kp, "w", encoding="utf-8"),
        )
        g_ok = knobs.gates_map(td)
        if knobs.config_problems(td) or g_ok["commit"][0]["parallel"] is not True:
            return "knobs.REFLECT_GATES valid parallel failed"
        json.dump(
            {"REFLECT_GATES": {"commit": [{"argv": ["{python}", "zreflect/check_bad.py"], "parallel": "true"}]}},
            open(kp, "w", encoding="utf-8"),
        )
        if not knobs.config_problems(td) or knobs.gates_map(td):
            return "knobs.REFLECT_GATES non-bool parallel not rejected"
    # 3. questions JSON strict bool
    err = _check_question_parallel_strict()
    if err:
        return err
    # 4. FACTS.json non-bool parallel rejected
    res = check_facts_replay.replay_all(
        {"facts": {"bad": {"value": "1", "steps": [{"argv": ["{python}", "-V"]}], "parallel": "yes"}}},
        runner=lambda _c: (0, "1"),
    )
    if not res["problems"]:
        return "FACTS.json non-bool parallel accepted"
    return None


def _check_multi_step_serial():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "seq.txt")
        m = os.path.join(d, "after_fail.txt")
        seq = [
            {"argv": ["{python}", "-c", f"open({f!r},'w').write('1')"]},
            {"argv": ["{python}", "-c", f"import sys; sys.exit(0 if open({f!r}).read()=='1' else 9)"]},
        ]
        for st in seq:
            rc, _ = steps.run_step(st, root=d)
            if rc != 0:
                return f"multi-step owner failed rc={rc}"
        fail_seq = [
            {"argv": ["{python}", "-c", "import sys; sys.exit(7)"]},
            {"argv": ["{python}", "-c", f"open({m!r},'w').write('bad')"]},
        ]
        last_rc: int | None = 0
        for st in fail_seq:
            last_rc, _ = steps.run_step(st, root=d)
            if last_rc != 0:
                break
        if last_rc != 7 or os.path.exists(m):
            return f"serial short-circuit failed rc={last_rc}"
    return _check_local_gates_follow_local_over_global()


def _check_local_over_global_and_steps_serial():
    rows = [
        (True, None, True), (True, True, True), (True, False, False),
        (False, None, False), (False, False, False), (False, True, True),
    ]
    if any(steps.resolve_parallel(loc, glob) is not want for glob, loc, want in rows):
        return "Local > Global truth table mismatch"
    lock = threading.Lock()
    active = 0
    overlap = False
    log: list[str] = []
    barrier = threading.Barrier(2, timeout=5)
    owners = [{"id": "p1", "p": True}, {"id": "s1", "p": False}, {"id": "p2", "p": True}]

    def _run(it):
        nonlocal active, overlap
        with lock:
            if not it["p"] and active > 0:
                overlap = True
            active += 1
            log.append(f"start:{it['id']}")
        try:
            if it["p"]:
                barrier.wait()
            return it["id"]
        finally:
            with lock:
                active -= 1
                log.append(f"end:{it['id']}")

    out = steps.run_owners(owners, _run, parallel_of=lambda x: bool(x["p"]), default_parallel=False)
    if overlap or out != ["p1", "s1", "p2"] or log.index("end:s1") > log.index("start:p1"):
        return f"barrier/order failed: overlap={overlap} out={out} log={log}"
    return _check_multi_step_serial()


def _check_local_gates_follow_local_over_global():
    if hasattr(steps, "_is_suite_gate_path"):
        return "steps._is_suite_gate_path should not exist (single Local > Global rule)"
    p_log: list[str] = []
    p_lock = threading.Lock()
    p_bar = threading.Barrier(2, timeout=5)
    p_gates = [
        {"file": "reflect-local/check_s.py", "runs_at": "commit", "parallel": False},
        {"file": "reflect-local/check_a.py", "runs_at": "commit"},
        {"file": "zreflect/check_p.py", "runs_at": "commit"},
    ]

    def _p_run(gf):
        with p_lock:
            p_log.append(f"s:{gf}")
        if not gf.endswith("check_s.py"):
            p_bar.wait()
        with p_lock:
            p_log.append(f"e:{gf}")
        return 0, ""

    ph = harness.run_phase("commit", p_gates, runner=_p_run, default_parallel=True)
    if (ph["ran"] != 3
            or p_log.index("e:reflect-local/check_s.py") > p_log.index("s:reflect-local/check_a.py")
            or p_log.index("e:reflect-local/check_s.py") > p_log.index("s:zreflect/check_p.py")):
        return f"Local > Global gate scheduling failed: {p_log}"
    return None


def _check_ci_and_orphans():
    wf = open(os.path.join(ROOT, ".github/workflows/gates.yml"), encoding="utf-8").read()
    if "EINFACHT_RUN_CACHE" in wf:
        return "EINFACHT_RUN_CACHE still in gates.yml"
    for lang in ("en", "zh", "de"):
        pack = json.load(open(os.path.join(ROOT, f"zreflect/lang/{lang}.json"), encoding="utf-8"))
        for dead in ("gate.title.right", "replay.bare_pipe_unprotected", "gate.bad_jobs", "knobs.sem.reflect_jobs"):
            if dead in pack:
                return f"{dead} still in {lang}.json"
    return None


def _check_thread_isolation_and_timeout_cache():
    cat_a = i18n.Catalog.load("ta", {"ta": {"k": "A"}})
    cat_b = i18n.Catalog.load("tb", {"tb": {"k": "B"}})
    seen: list[str] = []
    bar = threading.Barrier(2, timeout=5)

    def _w(cat):
        with i18n.bind(cat):
            bar.wait()
            seen.append(str(i18n.current().msg("k")))

    t1 = threading.Thread(target=_w, args=(cat_a,))
    t2 = threading.Thread(target=_w, args=(cat_b,))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    if sorted(seen) != ["A", "B"]:
        return f"i18n bind leaked across threads: {seen}"
    if hasattr(steps, "with_run_cache") or hasattr(steps, "run_cmd_cached"):
        return "hidden run cache still exists in steps"
    return None


def main():
    checks = [
        _check_retirements,
        _check_strict_parallel_knob,
        _check_four_owner_schemas,
        _check_local_over_global_and_steps_serial,
        _check_ci_and_orphans,
        _check_thread_isolation_and_timeout_cache,
    ]
    for fn in checks:
        err = fn()
        if err:
            print(f"FAIL: {fn.__name__}: {err}")
            return 1
    print("q86=ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
