import pathlib
import sys

sys.path.insert(0,'zreflect')
import trust_core

att=pathlib.Path('.github/workflows/attest-suite.yml').is_file()
legacy=pathlib.Path('zreflect/SUITE.sig').exists()
ok=att and not legacy and callable(getattr(trust_core,'verify_suite_attestation',None)) and not hasattr(trust_core,'verify_suite_sig')
sys.exit(0 if ok else 1)
