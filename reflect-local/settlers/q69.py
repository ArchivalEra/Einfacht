"""Q69 settler: Q51 JSON header is resolved and gates.yml enforces --verify-seal."""
import json
import pathlib


def main() -> int:
    q51_lines = pathlib.Path("questions/51-reissue-suite-sig-for-v1.md").read_text(encoding="utf-8").splitlines()
    if not q51_lines or q51_lines[0].strip() != "```json":
        return 1
    end = q51_lines.index("```", 1)
    hdr = json.loads("\n".join(q51_lines[1:end]))
    gates_yml = pathlib.Path(".github/workflows/gates.yml").read_text(encoding="utf-8")
    ok = hdr.get("status") == "resolved" and "--verify-seal" in gates_yml
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
