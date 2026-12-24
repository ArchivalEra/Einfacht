import pathlib
import sys

sys.path.insert(0,'zreflect')
import trust
import trust_core

tc=pathlib.Path('zreflect/trust_core.py').read_text(encoding='utf-8')
tr=pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8')
ok=(not hasattr(trust_core,'verify_suite_sig') and not hasattr(trust,'_cmd_release') and 'upstream_release_pub' not in tc and 'upstream_release_pub' not in tr and not pathlib.Path('zreflect/SUITE.sig').exists())
sys.exit(0 if ok else 1)
