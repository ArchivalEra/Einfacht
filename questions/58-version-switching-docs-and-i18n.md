```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q58.py"
        ]
      }
    ],
    "on_zero": "all three READMEs and SKILL.md document approved version switching and compat hints",
    "on_nonzero": "version-switching docs missing"
  }
}
```

# 58: 补齐三语文档、Agent 契约与多语包里的自由切版 / Hint 说明

**What to build:** 更新 `README.md`、`README.zh.md`、`README.de.md`、`skills/einfacht/SKILL.md` 及 `zreflect/lang/{en,zh,de}.json`：说明已签名套件可通过 Owner 批准（`suite.switch`）任意升降级与跨发行版切换，且 `--check-upgrade` / `--upgrade` 会基于当前现场输出零历史包的兼容性 Hint；同步保证 `check_readme_sync`、`check_i18n` 与 `check_facts` 全绿。

**Blocked by:** Q54, Q55, Q56
