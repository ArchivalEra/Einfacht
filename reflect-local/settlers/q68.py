"""Q68 settler: per-file check (no concatenation false green) for v2 OIDC docs."""
import pathlib
import re

BANNED_V1 = re.compile(r"upstream_release_pub|--release|SUITE\.sig(?!\.jsonl)")


def main() -> int:
    readmes = ("README.md", "README.zh.md", "README.de.md")
    all_docs = (*readmes, "skills/einfacht/SKILL.md")
    for f in all_docs:
        txt = pathlib.Path(f).read_text(encoding="utf-8")
        if BANNED_V1.search(txt):
            return 1
    for f in readmes:
        txt = pathlib.Path(f).read_text(encoding="utf-8")
        if "gh attestation" not in txt or "upstream_workflow" not in txt:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
