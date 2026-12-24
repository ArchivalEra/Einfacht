import inspect
import sys

sys.path.insert(0,'zreflect')
import trust_core

fn=getattr(trust_core,'migrate_anchors',None)
sys.exit(1 if not fn or 'allow_switch' not in inspect.signature(fn).parameters else (0 if (lambda r: not r[1] and r[0] and r[0]['suite_seq']==2)(fn({'schema':2,'repo':'o/r','approver_pub':'P','suite_seq':19,'suite_tree_sha256':'a'}, suite_seq=2, suite_tree_sha='b', allow_switch=True)) else 1))
