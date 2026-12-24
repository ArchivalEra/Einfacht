import ast
import sys

k=ast.parse(open('zreflect/knobs.py',encoding='utf-8').read())
g=ast.parse(open('zreflect/gate.py',encoding='utf-8').read())
i=open('zreflect/i18n.py',encoding='utf-8').read()
imps=lambda t:[a.name.split('.')[0] for n in ast.walk(t) if isinstance(n,ast.Import) for a in n.names]+[n.module.split('.')[0] for n in ast.walk(t) if isinstance(n,ast.ImportFrom) and n.module]
g_src=open('zreflect/gate.py',encoding='utf-8').read()
ok=('ast' not in imps(k) and 'ast' not in imps(g) and 'doc' not in imps(g) and 'PROSE_EXEMPT' not in i and '_repo_root' not in i and 'declares_itself' not in g_src and 'suite_sources' not in g_src and 'scanned_sources' not in g_src and 'direct_environ_problems' not in open('zreflect/knobs.py',encoding='utf-8').read())
sys.exit(0 if ok else 1)
