import sys

sys.path.insert(0,'zreflect')
import trust

sys.exit(0 if callable(getattr(trust, 'format_compat_hints', None)) else 1)
