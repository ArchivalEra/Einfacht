import sys

sys.path.insert(0,'zreflect')
import trust_core

sys.exit(0 if getattr(trust_core, 'SUITE_SWITCH_ACTION', None) == 'suite.switch' else 1)
