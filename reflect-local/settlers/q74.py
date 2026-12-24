import sys

sys.path.insert(0,'zreflect')
import trust

cases=dict(trust._cases())
fn=next((v for k,v in cases.items() if 'split_baseline' in k or 'uncommitted_anchors' in k),None)
sys.exit(0 if callable(fn) and fn() else 1)
