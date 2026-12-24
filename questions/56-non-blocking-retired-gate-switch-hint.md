```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q56.py"
        ]
      }
    ],
    "on_zero": "compat hints are surfaced on upgrade/downgrade instead of hard-blocking clean cross-version switches",
    "on_nonzero": "cross-version switches remain blocked on retired gate lists"
  }
}
```

# 56: 升降级切版时对 `retired` 项改为 Hint 提示而不阻断合法切换

**What to build:** 在 `zreflect/trust.py` 切版/升降级流程中引入 `format_compat_hints` 并接入多语 `i18n`（`zreflect/lang/{en,zh,de}.json`）：由于 `--upgrade` 已原子整目录替换 `dst/zreflect/`，跨版或降级遇到目标源中已移除的旧 `zreflect/check_*.py`、失效的 `off_gates` 名称或新增/变更的开关时，输出清晰的 Hint 提示（附 `knobs.json` 建议清理清单）并允许已完成签批的切版继续落地，不再被纯门禁列表差集卡死（同时仍对未清理且破坏门禁运行的冲突载体给出明确操作提示）。

**Blocked by:** Q54, Q55
