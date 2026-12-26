```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": ["{python}", "reflect-local/settlers/q89.py"]
      }
    ],
    "on_zero": "Q89 rules decoupling, core_sealed removal, examples/harness slimming, and ruff TID251/TID253 verified",
    "on_nonzero": "Q89 regression detected"
  }
}
```

# 89: 解耦 `RULES`/`gates`、瘦身核心基建与 `examples`/`harness`、落盘 `TID251/TID253`

**Context:** Q88 批量退役 12 个过度封装/表演性闸门后，本批对保留下来的核心元基建做去赘肉瘦身（**明确保留 `next.py` 与 `impact.py`**），并落实已拍板裁决（保留 `FACTS.json` `core_seal` 删除重复 `RULES` `core_sealed`；为本仓 `ruff.toml` 的 `TID251/TID253` 补齐真实规则并让 `q85.py` 校验非空）。

**What to build:**

1. **`zreflect/doc.py` `RULES` 收口**：
   - 删除剩余 `commit` 阶段 `_enforced("check_*.py")` 单行套壳重复执行（改声明式绑定，由 `registry.py --run commit` 单轨执行；`check_facts_replay.py` 耗时直降）；
   - 删除空心规则 `machine_rows`（`L529`，同时让 `i18n._SHARP` 直接从 `ROWS` 派生）与 `style_is_not_a_rule`（`L575`）；
   - 4 条重叠 import 边界规则（`L585-596`）合为 **1 张声明式边界矩阵**（**100% 保留 `doctor.py` 与 `ast` 覆盖，不制造空洞**）；
   - **删除 `RULES` 中重复的 `core_sealed`（`L582`）**，统一保留 `FACTS.json` 的 `core_seal`（含当前哈希值）与 CI 前置 `trust.py --verify-seal`。
2. **`zreflect/check_facts_replay.py:408`**：补全 `scopes`（纳入 `FACTS.json` 与 `reflect-local/principles.json`）。
3. **`zreflect/registry.py`**：保留 `--run` / `--gates` / `--affected-plan`（服务 `impact.py`）；清理仅服务旧套壳的 `enforced_by()` 与多余的 `REFLECT_PHASES` 仪式。
4. **`zreflect/knobs.py`**：清理无意义的 `_RawMsg`/`_Semantic` 过度包装，保持 `--list` 清晰简洁。
5. **`zreflect/check_i18n.py`**：解除 `DEFAULT_ROOTS` 对消费仓 `reflect-local/` 的强制零非 ASCII 管制，清理硬编码中文豁免正则。
6. **`zreflect/examples.py:124` 与 `examples/` 瘦身**：
   - 取消对内部核心模块的强制 1:1 `--selftest` 壳示范要求（`harness.py` 已强制覆盖）；
   - 删除剩余纯 `--selftest` 复读壳目录（`doc`, `examples`, `gate`, `harness`, `trust`, `trust_core`），仅保留少数真实端到端示范（如 `quickstart`, `custom_gate`, `custom_measure`, 保留的 `check_*`, 及 `impact`/`registry` CLI smoke）。
7. **`zreflect/harness.py`**：保留发现式 fail-first `--selftest`；砍掉 `run_configurable`（~140 行硬编码改名假仓双倍执行）及与 `check_i18n` 重复的 `run_zero_language`。
8. **本仓 `ruff.toml:59`**：
   - 补齐真实的 `[lint.flake8-tidy-imports]` 配置（使 `TID251`/`TID253` 真正生效而非 100% 空操作）；
   - 同步更新 `reflect-local/settlers/q85.py:11`，校验 `[lint.flake8-tidy-imports]` 配置非空；
   - 清理死豁免（`ARG005`, `S603`, `S607`, `S103`, `S310`, `RUF001`）。

**Verification criteria:**
- `registry.py --gates` 与 `check_facts_replay.py` 不再双跑任何 `commit` 阶段闸门；
- `doc.py` 边界矩阵实证覆盖 `knobs/gate → ast`、非 `check_*`（含 `doctor.py`）→ `check_*`、及 `_LAYER_RANK` 单向分层；
- `ruff check --config ruff.toml --show-settings` 中 `banned_api` / `banned_module_level_imports` 非空；
- `next.py`、`impact.py`、`examples.py --all` 与 `harness.py` 全绿；
- `trust.py --reseal` 与 `principles.edit` / `seal.core` / `question.modify` 收据完备。

**Blocked by:** [questions/88-retire-12-wrapper-and-theater-gates.md](88-retire-12-wrapper-and-theater-gates.md)
