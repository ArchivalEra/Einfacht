"""Q58 settler: suite.switch contract exists in core and each doc individually."""
import pathlib
import sys

sys.path.insert(0, "zreflect")
import trust_core  # noqa: E402


def main() -> int:
    core_ok = (
        trust_core.SUITE_SWITCH_ACTION == "suite.switch"
        and "suite.switch" in trust_core._NON_DELEGABLE_ACTIONS
    )
    docs = ("README.md", "README.zh.md", "README.de.md", "skills/einfacht/SKILL.md")
    docs_ok = all("suite.switch" in pathlib.Path(d).read_text(encoding="utf-8") for d in docs)
    return 0 if (core_ok and docs_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
