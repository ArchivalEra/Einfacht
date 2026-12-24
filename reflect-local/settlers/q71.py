import inspect
import sys

sys.path.insert(0,'zreflect')
import facts
import trust
import trust_core

ok=(not hasattr(trust,'pinned_upstream_repo') and not hasattr(trust,'_switch_diff_summary') and not hasattr(trust,'_switch_direction') and not hasattr(trust_core,'_verify_sig') and not hasattr(facts,'_doc') and 'default_upstream_repo' not in inspect.signature(trust_core.eval_anchors_integrity).parameters and 'default_upstream_repo' not in inspect.signature(trust_core.anchor_keys_digest).parameters)
sys.exit(0 if ok else 1)
