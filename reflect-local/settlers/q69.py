import pathlib
import sys

q51=pathlib.Path('questions/51-reissue-suite-sig-for-v1.md').read_text(encoding='utf-8').lower()
att=pathlib.Path('.github/workflows/attest-suite.yml').is_file()
legacy=pathlib.Path('zreflect/SUITE.sig').exists()
sys.exit(0 if att and not legacy and 'resolved' in q51 else 1)
