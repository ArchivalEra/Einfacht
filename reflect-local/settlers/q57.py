import sys

sys.path.insert(0, "zreflect")
import trust_core

sys.exit(0 if trust_core.SUITE_SWITCH_ACTION == "suite.switch" else 1)
