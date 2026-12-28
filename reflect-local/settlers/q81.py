import sys

sys.path.insert(0,'zreflect')
import doc

ids={r.id for r in doc.RULES}
need=('module_boundaries','hook_not_a_gate','gate_and_module_disjoint','no_direct_reflect_env')
ok=set(need)<=ids and all(not doc.boundary_problems(k) for k in need)
sys.exit(0 if ok else 1)
