import pathlib
import sys

y=pathlib.Path('.github/workflows/gates.yml').read_text(encoding='utf-8')
sys.exit(0 if 'github.base_ref' in y else 1)
