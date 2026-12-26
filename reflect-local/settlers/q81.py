import sys

sys.path.insert(0,'zreflect')
import doc

ids={r.id for r in doc.RULES}
need={'module_boundaries','hook_not_a_gate','gate_and_module_disjoint'}
sub=('pure_knobs_config','pure_gate_platform','dag_no_upward_imports','layer_dag_acyclic')
ok=need<=ids and all(not doc.boundary_problems(k) for k in ('module_boundaries',)+sub)
sys.exit(0 if ok else 1)
