```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": ["{python}", "reflect-local/settlers/q90.py"]
      }
    ],
    "on_zero": "Q90 slimmed gates, clean --init secrets, retired leftovers removal, and single-source docs verified",
    "on_nonzero": "Q90 regression detected"
  }
}
```

# 90: 保留闸门去肥（`doctor`/`history`/`stale`/`snapshots`）、退役残余清理与文档单一源

**Context:** 在 Q88 退役 12 个过度封装/表演性闸门、Q89 瘦身核心元基建后，本批把**保留下来但仍臃肿**的 4 个核心组件削到精悍，同时清光已退役残余名称并统一全部文档/白名单（**`next.py` 与 `impact.py` 保持完整保留**）。

**What to build:**

1. **`zreflect/doctor.py` 瘦身**：保留真跨平台 `http` 与 `port-free` 探针（及 Q87 修复的 `_docker_probe`）；砍掉零调用方的 `--probe` / `classify_probe_result()` / `probe_report()` / `PROBE_STATES`、`_docker_shape_problems` 的单一合法值 `"state": "running"` 仪式字段及冗余 i18n 键。
2. **`zreflect/check_history.py` 瘦身**：仅保留 ~20 行 `is_exempt()` 扫描面互斥核心（评估并入 `knobs.config_problems`）；砍掉 `REFLECT_HISTORY_MODE` 的 `file`/`folder` 双模式与仅查 `#`+非空行的 `_content_problems`。
3. **`zreflect/check_stale.py` 瘦身**：删除零引用死函数 `_has_dated_record`、`_has_ledger_citation`、`_is_sourced`、`--list` 及冗余 `_ = doc`；`scopes=("*",)` 收窄至 `REFLECT_DOCS`/`FACTS.json`；保留完整 R1/age/R2 与自测（369 行）；修正陈旧 docstring。
4. **`zreflect/check_snapshots.py` 拆瘦**：将 `direct_environ_problems()`（`os.environ["REFLECT_*"]` 旁路检查，~20 行）拆出为独立简短检查；精简可变全局导入快照 AST 分析（移除过度复杂的调用图/原地变异花活）。
5. **`zreflect/facts.py:742-749`**：停止把 `check_secrets.py` 自测夹具白名单复制进每个 `--init` 消费仓的 `secrets.json`。
6. **已退役残余清理**：
   - `right.json`（`trust_core.py:674`）、`check_right.py`（`trust.py:3631,3639`）；
   - `custom_scripts` 运行时回退（`trust_core.py:587-588`、`trust.py:679,1208`）与 `doc_py_sha256` 非迁移断言（**严格保留** `migrate_anchors` 内的 schema 1→2 迁移与剥离路径以保障旧消费方升级）；
   - 确认无外部约定后清理 `i18n.ROWS` 中零生产零消费的 `note` 行（`i18n.py:39`）。
7. **文档与白名单单一源**：
   - 消除 `AGENTS.md` 与 `skills/einfacht/SKILL.md` 的重复与矛盾（`AGENTS.md` 瘦身至极简单一产地指针与常驻止步红线，去掉手抄目录树、接入教程与全部本机运维段落；`SKILL.md` 保持 `disable-model-invocation: true` 并仅留 failure delta）；
   - 更新 `HISTORY.md` 补齐 `2026-12-06`–`2026-12-26`（追平 `README*.md`，记录 12 个过度封装闸门退役裁决）；
   - 对齐 `examples/README.md:8`（与 Q89 后的 `examples.py` 规则一致）；
   - `.gitignore` 补充 `!/CODEOWNERS`；
   - 明确 `zreflect/hook.py.tmpl` 为唯一可编辑源码，`reflect-local/hook.py` 为同步安装产物（不删模板）。

**Verification criteria:**
- `doctor.py` 无 `--probe` 死分支；`check_stale.py` 无死函数与过宽 `scopes`；`--init` 新仓 `secrets.json` 不含自测夹具白名单；
- 全仓 grep 无 `right.json`/`check_right.py` 过期引用；
- `AGENTS.md` / `SKILL.md` / `examples/README.md` / `HISTORY.md` / `.gitignore` 一致且无已退役闸门残留；
- `trust.py --reseal` 与对应 `seal.core` 收据完备。

**Blocked by:** [questions/89-retire-skill-sync-decouple-rules-and-slim-examples.md](89-retire-skill-sync-decouple-rules-and-slim-examples.md)
