import sys

sys.path.insert(0,'zreflect')
import trust

sys.exit(0 if callable(getattr(trust, 'compat_report', None)) else 1)
