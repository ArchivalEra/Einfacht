```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q79.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/registry.py",
          "--run",
          "commit"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/harness.py"
        ]
      }
    ],
    "on_zero": "unified question parser, one-way DAG without check_questions back-imports, single run cache, and cleaned check_* consumers pass commit gates and harness",
    "on_nonzero": "circular imports, duplicated parser/caches, or gate regressions remain"
  }
}
```

# 79: 统一问题单解析与 `check_*` 消费端收口（打破 `check_questions ↔ trust` 循环）

**What to build:** 收口所有由门禁反向充当工具库或各自重复扫描引起的交叉耦合与双份解析：
1. **统一问题单 Markdown 解析并打破反向依赖**：将 `CLOSED_STATUS`、`NONE_LIKE`、`VALID_STATUS`、单遍字段提取与换行延续语法、`status_of`、`is_resolved`、`is_none_like`、`sort_key` 统一收口到下层（`zreflect/doc.py` / `zreflect/trust_core.py`，合并 `不存在` 与 `n/a` 判定漂移，删除 `trust_core` 平行重复的 `_SETTLING_HDR_RE` / `_FIELD_STOP_RE` / `strip_status_settling`，并将 `facts.py` 的 `living_lines`、`section_is_living`、`DATED_RECORD`、`CITE_RE` 一并迁入 `doc.py`）；改由 `doc.py`、`next.py`、`trust.py` 直接消费统一下层接口，彻底删除非 `check_` 模块对 `check_questions` 的全部导入，打破 `check_questions ↔ trust` 循环。
2. **合并重复缓存与递归深度基准**：删除 `check_questions.py` 与 `check_facts_replay.py` 各自重叠的局部 `cache` 字典与并发预热壳，统一走 `gate.with_run_cache` / `gate.run_cmd_cached`（保证主线程复用重入型命令如 `Q04` 的 `_INPROC_CACHE`，非重入重任务由统一运行期预热并发调度）；`check_facts_replay.py` 改用 `gate.trusted_replay_depth()`，清理全部残余的已退役 `check_retractions` 字面量。
3. **清扫单个 `check_*` 重复读取与样板**：`check_i18n.py` 的 `run()` 直接从已读 `paths` 单遍提取并喂给 `pack_coverage_problems`（消除 `used_codes()` 二次扫描与死常量 `_CODE_RE`）；`check_explain.py` 删除 `_suite_sources()` 改用 `gate.py_sources()`；`check_stale.py` 将导入期冻结的 `HIST_SECS = knobs.history_secs()` 改为运行期读取；`check_facts.py` 删除重复 `rendered_docs()` 直接复用 `facts` 公开接口；清理 `check_secrets.py` 死常量 `DEFAULT_SPEC`、`check_ab.py` `_load`、`check_readme_sync.py` 透传 `lang_names()`，将 `check_invariants` / `check_secrets` / `check_world` 对齐统一 `run_spec_gate` 入口并清理重复的 `resolve_spec` 自测。

**Blocked by:** [questions/78-purify-layer0-to-layer2-seams.md](78-purify-layer0-to-layer2-seams.md)
