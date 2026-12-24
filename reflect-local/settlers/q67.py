import sys

sys.path.insert(0,'zreflect')
import trust

sys.exit(0 if any('oidc' in n or 'attest' in n for n,_ in trust._cases()) else 1)
