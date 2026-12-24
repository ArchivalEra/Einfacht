import pathlib
import sys

doc_src=pathlib.Path('zreflect/doc.py').read_text(encoding='utf-8')
removed=all(tok not in doc_src for tok in ('_FIELD_HDR_RE','_FIELD_STOP_RE','OUTCOME_SEP'))
sys.exit(0 if removed else 1)
