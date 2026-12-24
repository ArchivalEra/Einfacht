import pathlib
import sys

docs=[pathlib.Path(f).read_text(encoding='utf-8') for f in ('README.md','README.zh.md','README.de.md')]
ok=all(('ProgramData' in d or 'Windows' in d) and 'NTFS' in d for d in docs)
sys.exit(0 if ok else 1)
