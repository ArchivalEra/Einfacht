# 78: 清算 Layer 0–2 越界职责（knobs 去 AST、i18n 去检查策略、gate 回归纯执行链）

**What to build:** 按“配置表 / 零语言内核 / 纯执行链”职责边界清算基础三层模块的跨界与冗余：
1. **`zreflect/knobs.py` 回归纯配置解析**：移出 `direct_environ_problems` 及其私有 AST 扫描函数（迁入 `zreflect/check_snapshots.py` 在单次源码 AST 遍历中审计，并删除 `knobs.py` 顶层 `import ast`）；清理或补齐 `REFLECT_LINT_CONFIG` 幻影旋钮（统一 `check_lint.py`、`impact.py` 与 `knobs.REGISTRY`）；公开 `repo_root(root=None)` 替代 `knobs._repo_root()` 私有跨模块调用。
2. **`zreflect/i18n.py` 剥离单消费者检查策略**：将仅被 `check_i18n.py` 使用的 `PROSE_MARKS`、`PROSE_EXEMPT`、`non_ascii_prose` 与 `prose_exempt` 迁回 `zreflect/check_i18n.py`，同步清理 `i18n.py` 对 `knobs._repo_root()` 的私有调用。
3. **`zreflect/gate.py` 回归纯执行链与返回码契约**：删除零外部调用方的 `declares_itself`、`suite_sources`、`scanned_sources` 及 `import ast`，删除无实际生产读取方的 `_restore_cache_env` / `EINFACHT_RUN_CACHE` 死探测夹具；将命令形与执行位校验（`EXEC_PREFIXES`、`starts_with_interpreter`、`prose_in_exec_problems` 及通用字段校验，移除硬编码 `world.json`/`pins.json` 的 `EXEC_POSITIONS` 与私有 `_OUTCOME_SEP` 跨模块引用）迁入 `zreflect/doc.py`；清除 `gate.py` 内部对 `doc` 的延迟导入（`_ENFORCED_RE` / `_inproc_enforced_target` / `_exec_inproc_target`）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**Settling:** python3 -c "import ast,sys; k=ast.parse(open('zreflect/knobs.py',encoding='utf-8').read()); g=ast.parse(open('zreflect/gate.py',encoding='utf-8').read()); i=open('zreflect/i18n.py',encoding='utf-8').read(); imps=lambda t:[a.name.split('.')[0] for n in ast.walk(t) if isinstance(n,ast.Import) for a in n.names]+[n.module.split('.')[0] for n in ast.walk(t) if isinstance(n,ast.ImportFrom) and n.module]; g_src=open('zreflect/gate.py',encoding='utf-8').read(); ok=('ast' not in imps(k) and 'ast' not in imps(g) and 'doc' not in imps(g) and 'PROSE_EXEMPT' not in i and '_repo_root' not in i and 'declares_itself' not in g_src and 'suite_sources' not in g_src and 'scanned_sources' not in g_src and 'direct_environ_problems' not in open('zreflect/knobs.py',encoding='utf-8').read()); sys.exit(0 if ok else 1)" && python3 zreflect/registry.py --run commit && python3 zreflect/harness.py -- rc=0 => Layer 0-2 modules (knobs, i18n, gate) hold clean single boundaries with all commit gates and selftest harness green; rc!=0 => AST/audit/doc leakage or gate/harness regression remains
