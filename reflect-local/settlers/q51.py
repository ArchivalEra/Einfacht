"""Q51 settler: canonical v1 SUITE.sig retirement marker (v2 OIDC replaces verify_suite_sig)."""
import pathlib
import sys

sys.path.insert(0, "zreflect")
import trust_core  # noqa: E402


def main() -> int:
    ok = (
        not pathlib.Path("zreflect/SUITE.sig").exists()
        and callable(getattr(trust_core, "verify_suite_attestation", None))
        and not hasattr(trust_core, "verify_suite_sig")
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
