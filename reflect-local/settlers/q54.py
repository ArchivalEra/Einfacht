import sys

sys.path.insert(0,'zreflect')
import trust

sys.exit(0 if callable(getattr(trust, 'verify_suite_switch', None)) else 1)
