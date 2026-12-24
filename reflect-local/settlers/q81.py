import sys

sys.path.insert(0,'zreflect')
import doc

ids={r.id for r in doc.RULES}
need={'pure_knobs_config','pure_gate_platform','dag_no_upward_imports','layer_dag_acyclic','hook_not_a_gate','gate_and_module_disjoint'}
sys.exit(0 if need<=ids else 1)
