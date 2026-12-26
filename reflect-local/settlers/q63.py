"""Q63 settler: attest-suite.yml OIDC provenance permissions and trigger safety."""
import pathlib


def main() -> int:
    p = pathlib.Path(".github/workflows/attest-suite.yml")
    if not p.is_file():
        return 1
    t = p.read_text(encoding="utf-8")
    ok = (
        "attest-build-provenance" in t
        and "id-token: write" in t
        and "attestations: write" in t
        and "contents: read" in t
        and "pull_request" not in t
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
