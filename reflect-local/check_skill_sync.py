#!/usr/bin/env python3
"""Repo-local commit gate: updating `zreflect/SUITE.sig.jsonl` requires staging `skills/einfacht/SKILL.md`."""
from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "zreflect"))
import gate  # noqa: E402
from gate import fatal, finish, main_selftest_or, meta  # noqa: E402
from i18n import M  # noqa: E402

ATTEST_BUNDLE_REL = "zreflect/SUITE.sig.jsonl"
SKILL_MD_REL = "skills/einfacht/SKILL.md"


def problems(changed, sig_rel=ATTEST_BUNDLE_REL, skill_rel=SKILL_MD_REL):
    """Return `[Message]` if `sig_rel` is in `changed` without `skill_rel`."""
    normed = {(s[2:] if s.startswith("./") else s) for line in changed if (s := line.strip().strip('"'))}
    if sig_rel in normed and skill_rel not in normed:
        return [M("skill_sync.sig_without_skill", sig=sig_rel, skill=skill_rel)]
    return []


def _staged_paths(root):
    try:
        p = subprocess.run(
            ["git", "-C", root, "diff", "--cached", "--name-only"],
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    if p.returncode != 0:
        return False, (p.stderr or p.stdout or f"rc={p.returncode}").strip()
    return True, p.stdout.splitlines()


def _check_repo(root):
    if not os.path.isfile(os.path.join(root, SKILL_MD_REL)):
        return finish(M("skill_sync.title"), [], M("skill_sync.not_applicable", skill=SKILL_MD_REL))
    if not os.path.exists(os.path.join(root, ".git")):
        return fatal(M("skill_sync.not_git_repo", repo=root))
    ok, val = _staged_paths(root)
    if not ok:
        return fatal(M("skill_sync.git_failed", error=val))
    return finish(M("skill_sync.title"), problems(val), M("skill_sync.ok"))


def _changed_mode(argv):
    src = argv[1] if len(argv) > 1 else "-"
    if src == "-":
        lines = sys.stdin.read().splitlines()
    elif not os.path.exists(src):
        return fatal(M("skill_sync.changed_file_missing", name=src))
    else:
        lines = open(src, encoding="utf-8", errors="replace").read().splitlines()
    return finish(M("skill_sync.title"), problems(lines), M("skill_sync.ok"))


def run(argv=None):
    """Check staged commit paths (or `--changed`) for paired `SUITE.sig.jsonl` and `SKILL.md` updates."""
    args = list(argv or ())
    if args and args[0] == "--changed":
        return _changed_mode(args)
    if args:
        return fatal(M("skill_sync.unknown_arg", arg=args[0]))
    return _check_repo(gate.GATE_REPO)


def _git_staged_case():
    import io  # noqa: PLC0415
    import shutil  # noqa: PLC0415
    import tempfile  # noqa: PLC0415
    from contextlib import redirect_stderr, redirect_stdout  # noqa: PLC0415

    d = tempfile.mkdtemp()
    try:
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "config", "user.email", "a@b"], check=True)
        subprocess.run(["git", "-C", d, "config", "user.name", "a"], check=True)
        sig_p = os.path.join(d, ATTEST_BUNDLE_REL)
        skill_p = os.path.join(d, SKILL_MD_REL)
        os.makedirs(os.path.dirname(sig_p), exist_ok=True)
        open(sig_p, "w", encoding="utf-8").write('{"suite_seq": 1}\n')
        subprocess.run(["git", "-C", d, "add", ATTEST_BUNDLE_REL], check=True)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            if _check_repo(d) != 0:
                return False
            os.makedirs(os.path.dirname(skill_p), exist_ok=True)
            open(skill_p, "w", encoding="utf-8").write("# skill\n")
            if _check_repo(d) != 1:
                return False
            subprocess.run(["git", "-C", d, "add", SKILL_MD_REL], check=True)
            return _check_repo(d) == 0
    finally:
        shutil.rmtree(d, True)


def _cases():
    return [
        ("skill_sync.unrelated_or_paired_ok",
         lambda: problems(["README.md"]) == []
         and problems([SKILL_MD_REL]) == []
         and problems([ATTEST_BUNDLE_REL, SKILL_MD_REL]) == []),
        ("★ skill_sync.sig_without_skill_rejected",
         lambda: [p.code for p in problems([ATTEST_BUNDLE_REL])] == ["skill_sync.sig_without_skill"]),
        ("★ skill_sync.git_staged_sig_rejected_and_paired_passes", _git_staged_case),
    ]


GATE = meta(
    "Skill sync gate",
    "every commit updating zreflect/SUITE.sig.jsonl must also stage skills/einfacht/SKILL.md",
    knobs=(),
    scopes=("zreflect/SUITE.sig.jsonl", "skills/einfacht/SKILL.md"),
)

if __name__ == "__main__":
    raise SystemExit(main_selftest_or(sys.argv[1:], M("skill_sync.title"), _cases, run))
