#!/usr/bin/env python3
"""Committer roster: every identity on HEAD must be in the allowlist.

The allowlist below is the whole policy. Granting amnesty to a new collaborator
means adding their email here (and updating `principles.json` if the roster
description changes) -- there is no second place to edit.
"""

import re
import subprocess
import sys

ALLOW = frozenset({
    "archivalera@users.noreply.github.com",
    "yaochenli083@gmail.com",
    "356470020+plumhelper@users.noreply.github.com",
    "noreply@github.com",
})

_EMAIL = re.compile(r"<([^>]+)>")
_GIT_TIMEOUT = 15


def identities(fmt_repo="."):
    """Return every lowercased email in author, committer and `Co-authored-by` fields."""
    fmt = "%ae%n%ce%n%(trailers:key=Co-authored-by,valueonly)"
    try:
        r = subprocess.run(["git", "-C", fmt_repo, "log", "HEAD", "--format=" + fmt],
                           capture_output=True, text=True, timeout=_GIT_TIMEOUT,
                           encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"git log timed out after {e.timeout}s") from e
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip() or f"rc={r.returncode}"
        raise RuntimeError(f"git log failed: {detail}")
    out = set()
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = _EMAIL.search(line)
        out.add((m.group(1) if m else line).strip().lower())
    return out


def violations(root="."):
    """Return the sorted identities on HEAD that the allowlist does not cover."""
    return sorted(identities(root) - ALLOW)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    target = args[0] if args else "."
    try:
        ids = identities(target)
    except (OSError, RuntimeError) as e:
        print(f"FATAL: {e}", file=sys.stderr)
        return 2
    bad = sorted(ids - ALLOW)
    if bad:
        print("FOREIGN: " + ", ".join(bad))
        return 1
    print("roster ok: %d identities" % len(ids))
    return 0


if __name__ == "__main__":
    sys.exit(main())
