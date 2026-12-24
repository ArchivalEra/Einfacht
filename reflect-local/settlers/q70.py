import inspect
import pathlib
import re
import sys

sys.path.insert(0,'zreflect')
import trust

p=pathlib.Path('reflect-local/principles.json').read_text(encoding='utf-8')
c=pathlib.Path('reflect-local/check_skill_sync.py').read_text(encoding='utf-8')
ok=(not hasattr(trust,'_try_suite_sig_lock') and not hasattr(trust,'_try_attest_bundle_lock') and 'dst_anc' not in inspect.signature(trust.verify_suite_switch).parameters and 'seal_path' not in inspect.signature(trust.verify_gh_attestation).parameters and 'FBT002' not in inspect.getsource(trust.verify_gh_attestation) and 'seal_and_suite_sig' not in pathlib.Path('zreflect/trust_core.py').read_text(encoding='utf-8') and not re.search(r'SUITE\.sig(?!\.jsonl)', p+'\n'+c))
sys.exit(0 if ok else 1)
