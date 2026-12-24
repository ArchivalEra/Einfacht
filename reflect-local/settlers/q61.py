import inspect
import sys

sys.path.insert(0,'zreflect')
import trust_core

fn=getattr(trust_core,'suite_switch_digest',None)
sig=inspect.signature(fn) if fn else None
sys.exit(0 if sig and 'upstream_workflow' in sig.parameters and 'upstream_ref' in sig.parameters else 1)
