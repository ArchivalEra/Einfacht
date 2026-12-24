import pathlib
import sys

t=pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8')
sys.exit(0 if 'SUITE.sig.jsonl' in t and 'verify_suite_attestation' in t and 'verify_gh_attestation' in t else 1)
