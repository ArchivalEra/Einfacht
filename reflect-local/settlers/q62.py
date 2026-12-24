import inspect
import sys

sys.path.insert(0,'zreflect')
import trust
import trust_core

fn=getattr(trust,'verify_gh_attestation',None)
core=getattr(trust_core,'verify_suite_attestation',None)
sys.exit(0 if callable(core) and callable(fn) and {'repo','workflow','source_ref','bundle_path'}.issubset(inspect.signature(fn).parameters) else 1)
