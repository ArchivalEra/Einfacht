```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q91.py"
        ]
      }
    ],
    "on_zero": "Q01..Q45 archived to HISTORY.md, Q18/Q20/Q42 rewritten, and settler overlaps/fragile locks fixed",
    "on_nonzero": "Q91 archival or settler cleanup regression"
  }
}
```

# 91: 归档历史收据题单（`01..45`）、改写 `q18/q20/q42` 与收敛脆弱 settler

**Context:** 用户已拍板按 `HISTORY.md:126-135` 先例清理早期已被 CI/`RULES`/`harness.py` 常态吸收的历史收据型题单，并**一并改写 `questions/18`、`questions/20`、`questions/42`**，同时收敛后续题单中的重叠检查与脆弱散文锁。（注：旧格式双读收口仍由既有的 [questions/84-retire-question-dual-read-and-parser-reanchor.md](84-retire-question-dual-read-and-parser-reanchor.md) 独立追踪，不在本题单重复立项。）

**What to build:**

1. **归档 `questions/01..45` 中 22 道历史收据型 `resolved` 题单（另 3 道 `18/20/42` 改写保留）**：
   - 无独立 `settlers/q*.py`、仅重复跑 `--selftest` / `harness.py` / `examples.py --all` / `ruff check .` 的早期题单按 `HISTORY.md:126-135` 先例迁入 `HISTORY.md` 归档（含 `steps` 逐字完全相同的 `39` 与 `40`，且 `40` 的 `on_zero` 仍引用已删除的 `suite.release`）；
   - `questions/45` 对应的 `check_layers.py` 已在 Q88 裁决退役，随归档一并处理。
2. **改写 `questions/18`、`questions/20`、`questions/42`**：
   - 三者目前主要在重复调用已在 Q88 退役的 `check_ab` / `check_invariants` / `check_locks` / `check_pins` / `check_world` 及常驻 `check_secrets` / `doctor` 等模块的 `--selftest`（常驻模块全部已被 `harness.py` 常态强制覆盖）；
   - 改写为清晰的单一归档/行为契约（去掉对已退役闸门和常驻 `--selftest` 的冗余复读，避免打红 `check_questions.py`）。
3. **收敛 v1 `SUITE.sig` 退役四重重叠**：
   - 合并 `reflect-local/settlers/q51.py`、`q63.py`、`q65.py`、`q69.py` 中重复断言 `attest-suite.yml` 存在 / `SUITE.sig` 已删 / `verify_suite_sig` 已移除的逻辑（尤其 `q69.py:4` 仅做 `'resolved' in q51` 全文子串匹配）。
4. **替换脆弱散文子串锁**：
   - 改造 `reflect-local/settlers/q48.py`、`q58.py`、`q68.py`、`q77.py` 中锁死三语 `README*.md` / `SKILL.md` 英文关键词的脆弱检查（尤其修复 `q68.py:8` 将 4 文件拼成一段字符串后查关键词导致的“1 文件命中即全放行”假绿）。

**Verification criteria:**
- 归档后的 `HISTORY.md` 保留历史结论摘要，不丢失决策脉络；
- `questions/18`、`20`、`42` 改写后不再冗余复读已被 `harness.py` 强制覆盖的多闸门 `--selftest`，且 `check_questions.py` 全绿；
- `q51/q63/q65/q69` 与 `q48/q58/q68/q77` 无重复与拼接假绿；
- 所有涉及题单增删改与 `settlers/` 变动均走齐 `question.modify` / `question.delete` / `seal.core` 审批收据并同步 `ANCHORS.json`。

**Blocked by:** [questions/90-plugin-generalization-hygiene-and-docs-single-source.md](90-plugin-generalization-hygiene-and-docs-single-source.md)
