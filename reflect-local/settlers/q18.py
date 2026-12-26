"""Q18 settler: behavioral invariants of retained spec gates/probes (check_secrets + doctor)."""
import sys

sys.path.insert(0, "zreflect")
import check_secrets  # noqa: E402
import doctor  # noqa: E402


def main() -> int:
    ok_secrets = (
        not check_secrets.PLACEHOLDER.fullmatch("secret")
        and not check_secrets.PLACEHOLDER.fullmatch("password")
        and not check_secrets.PLACEHOLDER.fullmatch("token")
        and bool(check_secrets._allow_problems({"path": "a.py", "rule": "aws-access-key"}, set()))
        and check_secrets._allow_problems({"path": "a.py", "rule": "aws-access-key", "reason": "fixture"}, set()) == []
    )
    ok_doctor = (
        bool(doctor._http_shape_problems({"kind": "http", "url": "file:///etc/passwd"}))
        and doctor._http_shape_problems({"kind": "http", "url": "https://example.com"}) == []
        and doctor._docker_shape_problems({"kind": "docker", "container": "c"}) == []
        and callable(getattr(doctor, "_docker_probe_rc_nonzero_ok", None))
        and doctor._docker_probe_rc_nonzero_ok()
    )
    return 0 if (ok_secrets and ok_doctor) else 1


if __name__ == "__main__":
    raise SystemExit(main())
