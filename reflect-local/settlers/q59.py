import sys

sys.path.insert(0,'zreflect')
import trust

sys.exit(0 if any('three_distro' in name for name, _ in trust._cases()) else 1)
