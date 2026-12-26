"""Q77 settler: Windows CI matrix exists and each README documents Windows NTFS/ProgramData."""
import pathlib


def main() -> int:
    gates_yml = pathlib.Path(".github/workflows/gates.yml").read_text(encoding="utf-8")
    win_ci = "windows-latest" in gates_yml
    docs_ok = all(
        ("ProgramData" in d or "Windows" in d) and "NTFS" in d
        for d in (pathlib.Path(f).read_text(encoding="utf-8") for f in ("README.md", "README.zh.md", "README.de.md"))
    )
    return 0 if (win_ci and docs_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
