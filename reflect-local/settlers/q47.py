import sys

sys.path.insert(0,'zreflect')
import trust_core

sys.exit(0 if getattr(trust_core, 'KEY_ROTATE_ACTION', None) == 'key.rotate' else 1)
