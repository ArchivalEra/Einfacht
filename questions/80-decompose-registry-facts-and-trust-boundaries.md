```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q80.py"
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
          "zreflect/examples.py",
          "--all"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/harness.py"
        ]
      }
    ],
    "on_zero": "platform modules, hook entrypoints, and disjoint GATE/MODULE declarations are cleanly separated and all gates/examples/harness pass",
    "on_nonzero": "role overlap, dual declarations, or dead helpers remain"
  }
}
```

# 80: 收拢 `registry` / `facts` / `trust` / `impact` / `harness` / `next` 越界职责与声明卫生

**What to build:** 按明确的单向职责重整非 `check_` 核心模块的跨界混淆与内部冗余：
1. **`registry` 与 `doc` / `facts` / `impact` 边界对齐**：将 `enforced_by` 从 `doc.py` 迁出到 `registry.py --enforce <script>`（并删除 `doc.py` 死常量 `STATE`、`trusted` 重复命令形检查与 `_cmd_shape_problems` 复用 `doc` 统一逻辑）；`registry.py` 合并 `gates()`/`modules()`/`selftest_modules()` 的多遍目录 AST 遍历为单遍发现，将 `FIXTURE_RENAMES` / `RENAMED_DEFAULTS` / `red_need` 夹具职责迁回 `harness.py`（只留 `--all-runnable` 供零语言探测），剥离 Seal CLI 转发给 `trust.py`（同步更新 CI 与 `doc.RULES`）；`facts.block_homes()` 只读 `registry.gates()` 渲染机器块，不再在每次 `--render-doc` / `--check` 捆绑跑多遍 `registry.problems()`；`impact.py` 根据 `knobs.REGISTRY` 自动生成路径映射，移除硬编码 15 旋钮表与 `impact.main()` 对 `registry` 的反向导入。
2. **`facts` / `trust` / `trust_core` 清理冗余与重复调用**：删除 `facts.py` 死符号（`fixture_env`、`HIST_MARK`、`_STATE_DOC`、`_OWN_CODE_DIRS`）及 `_init_skeleton` 中手写 `REFLECT_OFF_GATES` 列表（改由声明自动派生）；删除 `trust.py` 冗余 `ed25519_verify` 别名、重复 `sha256_file`（统一复用 `gate.sha256_file`）、`_strip_block`、重复 `_clean_legacy_pre_push` 与重复 `local_dir_name` / `questions_dir` 解析，并在单次提交阶段去重 `check_knobs_anchor()`（3 次 -> 1 次）与 `check_principles_repo()`（2 次 -> 1 次）；删除 `trust_core.py` 死公开符号（`select_receipt`、`CONTROLLED_PREFIXES`）。
3. **清理 `harness` / `next` / `hook.py` 与声明口径对齐**：`harness._has_summary` 统一使用 `i18n.is_summary()` 并合并 3 份重复 selftest  runner；`next.py` 将 `MODULE` 声明移回顶层、入口统一走 `gate.main_selftest_or`（删除 `_manual_entry_activates_pack` 源码反射）；移除 `reflect-local/hook.py` 与 `zreflect/hook.py.tmpl` 中误声明的 `GATE = meta(...)` 并改用 `knobs.off_gates()`；移除 `check_explain.py` 与 `check_history.py` 上多余的 `MODULE` 双重声明；以声明/AST 判定替换 `gate._is_ro_suite_call` 和 `trust._dir_gates` / `_symbolic_request` 中硬编码的 `startswith("check_")`（修复 `doctor.py` 被 `compat_report` 漏扫问题并更新 `doctor.py` 过时 docstring）。

**Blocked by:** [questions/78-purify-layer0-to-layer2-seams.md](78-purify-layer0-to-layer2-seams.md), [questions/79-unify-question-parser-and-check-consumers.md](79-unify-question-parser-and-check-consumers.md)
