"""Q48 settler: --init isolates consumer reflect-local and docs avoid copying suite reflect-local."""
import pathlib
import sys
import tempfile

sys.path.insert(0, "zreflect")
import facts  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        sk = facts._init_skeleton(td, "STATE.md")
    leaked = [k for k in sk if k.startswith("reflect-local/") and k != "reflect-local/hook.py"]
    bad_docs = [
        f for f in ("README.md", "README.zh.md", "README.de.md", "skills/einfacht/SKILL.md")
        if "<suite>/reflect-local" in pathlib.Path(f).read_text(encoding="utf-8")
    ]
    miss_crypto = [
        f for f in ("README.md", "README.zh.md", "README.de.md")
        if "cryptography" not in pathlib.Path(f).read_text(encoding="utf-8")
    ]
    return 0 if (not leaked and pathlib.Path("zreflect/hook.py.tmpl").is_file() and not bad_docs and not miss_crypto) else 1


if __name__ == "__main__":
    raise SystemExit(main())
