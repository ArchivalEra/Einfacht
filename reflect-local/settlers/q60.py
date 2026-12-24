import sys

sys.path.insert(0,'zreflect')
import trust_core

sys.exit(0 if callable(getattr(trust_core, 'upstream_static_contract', None)) and hasattr(trust_core, 'DEFAULT_UPSTREAM_WORKFLOW') and hasattr(trust_core, 'DEFAULT_UPSTREAM_REF') and getattr(trust_core, 'ATTEST_BUNDLE_NAME', None) == 'SUITE.sig.jsonl' else 1)
