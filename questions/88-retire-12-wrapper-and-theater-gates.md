```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q88.py"
        ]
      }
    ],
    "on_zero": "all 12 retired gates, 14 knobs, and i18n orphans removed; next.py/impact.py and check_i18n pass",
    "on_nonzero": "Q88 regression: retired artifact or orphan key present, or core check failed"
  }
}
```

# 88: 批量退役 12 个过度封装/表演性闸门、划清消费仓边界与核心原语去重

**Context:** 用户裁决（2026-12-26，“杀光”）：
- 凡“套一层壳/专属 JSON schema/旋钮/三语键/示例，却不如直接写 `steps` 或标准工具”的检查器一律砍掉；
- **明确保留**：`zreflect/next.py`（`question` + `git` 联合上下文）、`zreflect/impact.py`（在带编译指令的大型验证仓里跳过无关检查很关键）、`check_facts.py`、`check_facts_replay.py`、`check_questions.py`、`check_secrets.py`、`check_readme_sync.py`、`reflect-local/check_parallel.py`、`reflect-local/authors.py`；
- **铁律（归属边界）**：**绝不把 Einfacht 自己的 `steps`（如 `ruff`、`forbid-run-steps-timeout`）塞进消费仓的 `PRINCIPLES.md` / 默认模板**！Einfacht 自检只留在本仓 CI（`.github/workflows/gates.yml`）或本仓私有 `reflect-local/`（不随 `zreflect/` 分发）；消费仓自己的工具/领域检查由消费仓写在自己的 `reflect-local/` 或 `questions/*.md` 里。

**What to build:**

### A. 批量退役 12 个闸门（及配套 `examples/`、旋钮、i18n 键）
1. **外部工具薄包装（5 个）**：
   - `zreflect/check_contracts.py` + `contracts/` + `examples/check_contracts/` + `.gitignore:31` `!/contracts/` + `secrets.json:9`
   - `zreflect/check_deadcode.py` + `examples/check_deadcode/`
   - `zreflect/check_arch.py` + `examples/check_arch/`
   - `zreflect/check_lint.py` + `examples/check_lint/`（Einfacht 自己仅在 `.github/workflows/gates.yml` 跑 `python -m ruff check .`；`ruff.toml` 保留为本仓及 CI 配置，不绑架消费仓业务代码）
   - `reflect-local/check_skill_sync.py` + `reflect-local/principles.json` 的 `sig_updates_skill` + `examples/check_skill_sync/`（联动更新 `reflect-local/settlers/q70.py:10`）
2. **小脚本 + 专属 JSON schema（5 个，原全在 `REFLECT_OFF_GATES`）**：
   - `zreflect/check_world.py` + `examples/check_world/`
   - `zreflect/check_pins.py` + `examples/check_pins/`
   - `zreflect/check_invariants.py` + `examples/check_invariants/`
   - `zreflect/check_ab.py` + `examples/check_ab/`
   - `zreflect/check_locks.py` + `examples/check_locks/`
3. **表演性 / 玩具闸门（2 个）**：
   - `zreflect/check_explain.py` + `examples/check_explain/`
   - `zreflect/check_layers.py` + `examples/check_layers/`（联动更新 `questions/45-*.md`）

### B. 清理全部引用点（`knobs.json` `REFLECT_OFF_GATES` 从 9 个降至仅剩 `doctor.py` 1 个）
4. `zreflect/knobs.py`：移除上述闸门对应的 ~14 个旋钮（`REFLECT_CONTRACTS`, `REFLECT_CONTRACTS_ENGINE`, `REFLECT_DEADCODE`, `REFLECT_DEADCODE_BASE`, `REFLECT_ARCH_CONFIG`, `REFLECT_LINT_CONFIG`, `REFLECT_WORLD`, `REFLECT_WORLD_LINE`, `REFLECT_PINS`, `REFLECT_INVARIANTS`, `REFLECT_AB`, `REFLECT_LOCKS`, `REFLECT_COMMENTS`, `REFLECT_LAYERS_ROOT`）。
5. `zreflect/trust_core.py:39-43` + `zreflect/facts.py:727`：精简 `POLICY_KNOBS`（保留 `REFLECT_SECRETS`、`REFLECT_DOCTOR` 等真实活跃项），删除 `facts.py:727` 的 `+ {"REFLECT_DEADCODE"}` 补丁。
6. `zreflect/impact.py:104-105`：仅移除已死的 `sgconfig.yml`/`contracts/*.yml` 特判（**保留 `impact.py` 主体**）；更新 `impact.py:246,272,283` 测试夹具改用常驻闸门名。
7. 替换借用被删闸门当测试靶子的核心自测夹具：
   - `zreflect/gate.py:1087,1190-1193`（`check_locks.py`）
   - `zreflect/registry.py:505`（`check_explain.py`）、`:575`（`check_ab.py`）
   - `zreflect/trust.py:2324,3509`、`zreflect/trust_core.py:834`（`check_ab.py`）
   - `zreflect/harness.py:597,607`（`check_lint.py`）
   - `zreflect/doc.py:542,574,876`（`check_layers.py`, `check_explain.py`, `check_lint.py`）
   - `.github/banner.svg:3,107-119`（更新展示中提到的 `check_ab.py` 示例）
8. 联动更新 `reflect-local/settlers/q85.py`（标注 Q85 所建三道闸门已按 Q88 裁决退役），以及 `questions/45-*.md`（联动 `check_layers.py` 退役）。

### C. 核心公共原语去重与 i18n 清理
9. **`zreflect/gate.py:655-667` vs `784-797`**：合并 `_acquire_memo_slot` 与 `_acquire_cache_slot` 两套 singleflight。
10. **`zreflect/examples.py:71-92,170-172,186-202`**：复用 `gate.py` 的 `step_shape_problems` / `_resolve_step_argv` / `_step_expect_mismatch`。
11. **`zreflect/knobs.py`**：新增 `local_dir_name()` 收口 7 处 `REFLECT_LOCAL_DIR` 手写默认值（**严禁**放宽 `trust.py:362` `allow_env=False` 边界）。
12. **统一 `load_json_dict()`**：收口 `doc.py:336`、`gate.py:129`、`i18n.py:192`、`knobs.py:141`、`trust.py:225` 等重复 JSON dict 读取封装（严守 DAG 层序）。
13. **`zreflect/check_i18n.py` + `zreflect/lang/{en,zh,de}.json`**：新增未引用孤儿键检测；清理 12 个既有孤儿键 + 本批 12 个退役闸门对应的全部三语键（预计精简 ~370+ 键）。

**Verification criteria:**
- 全仓零残留上述 12 个已退役闸门及其专属旋钮/示例/i18n 键（历史档案除外）；
- `next.py` 与 `impact.py`（含 `registry --affected-plan`）完整可用且自测全绿；
- `--init` 生成的新消费仓骨架不含 Einfacht 私有检查（如 `forbid-run-steps-timeout`、`ruff` 规则）；
- `check_i18n.py` 含孤儿键负例自测，三语包零孤儿；
- `knobs.json` 的 `REFLECT_OFF_GATES` 仅剩 `doctor.py`；
- 走 `trust.py --reseal` 与对应 `seal.core` / `gate.off` / `principles.edit` / `question.modify` 审批收据。

**Blocked by:** [questions/87-fix-p0-false-greens-and-ci-gaps.md](87-fix-p0-false-greens-and-ci-gaps.md)
