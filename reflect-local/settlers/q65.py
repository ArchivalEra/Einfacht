"""Q65 settler: v1 upstream key/CLI/env-var symbols are removed from runtime modules."""
import pathlib
import sys

sys.path.insert(0, "zreflect")
import trust  # noqa: E402


def main() -> int:
    banned = (
        "upstream_release_pub",
        "upstream_pq_pub",
        "EINFACHT_UPSTREAM_PUB",
        "EINFACHT_UPSTREAM_PQ_PUB",
    )
    sources = [
        pathlib.Path(p).read_text(encoding="utf-8")
        for p in ("zreflect/trust_core.py", "zreflect/trust.py", "zreflect/facts.py")
    ]
    ok = not hasattr(trust, "_cmd_release") and all(tok not in src for src in sources for tok in banned)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
