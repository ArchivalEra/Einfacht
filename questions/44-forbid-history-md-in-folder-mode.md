```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "-m",
          "ruff",
          "check",
          "."
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_history.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_i18n.py",
          "--selftest"
        ]
      }
    ],
    "on_zero": "folder mode forbids HISTORY.md and passes lint/i18n/history selftests",
    "on_nonzero": "Q44 incomplete or regression"
  }
}
```

# 44: 文件夹模式下禁止 `HISTORY.md` 并存

**What to build:** 在 `REFLECT_HISTORY_MODE=folder`（`fold`）模式下，禁止仓库根目录残留或新建 `HISTORY.md`（避免双载体歧义），并在 [skills/einfacht/SKILL.md](../skills/einfacht/SKILL.md) 明确说明 `REFLECT_HISTORY_MODE=folder` 文件夹模式与该约束：
1. `zreflect/check_history.py`：在 `mode == "folder"` 时检测目标根目录下是否出现 `HISTORY.md`，存在则报 `history.md_forbidden_in_folder_mode`；并在 `--selftest` 中补齐红绿测试。
2. `zreflect/lang/{en,zh,de}.json`：补齐 `history.md_forbidden_in_folder_mode` 三语词条。
3. `skills/einfacht/SKILL.md`：补全 `REFLECT_HISTORY_MODE=folder`（与 `HISTORY/` 目录模式、禁止 `HISTORY.md` 并存）的说明。

**Blocked by:** None
