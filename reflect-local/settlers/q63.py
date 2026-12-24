import pathlib
import sys

p=pathlib.Path('.github/workflows/attest-suite.yml')
t=p.read_text(encoding='utf-8') if p.is_file() else ''
sys.exit(0 if p.is_file() and 'attest-build-provenance' in t and 'id-token: write' in t and 'attestations: write' in t and 'pull_request' not in t else 1)
