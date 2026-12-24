```json
{
  "status": "ready-for-agent",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q83.py"
        ]
      }
    ],
    "on_zero": "FACTS.json and calibrate migrated to steps/argv and _PIPE_* regexes removed while run_cmd remains for shell callers",
    "on_nonzero": "Phase 2 migration incomplete or shell helpers removed prematurely"
  }
}
```

# 83: 二期——将 `FACTS.json`（含 `calibrate` 与插件契约）迁移至 `steps`/`argv` 并清理 `_PIPE_*` 正则

**What to build:** 在 Q82 交付公共 `gate.run_steps` 执行器之后，将测量账本侧剩余的命令字符串契约迁入结构化 `steps`/`argv`，同时严格守住字符串执行器的真实边界：
1. **迁移 `FACTS.json` 的 `cmd` 与 `calibrate`**：复用 Q82 的 `gate.run_steps`，将 `zreflect/facts.py` 中 `fact()` 与本仓 `FACTS.json` 的 `cmd`、`calibrate` 迁移至结构化 `steps`/`argv`（`check_facts_replay.py` 直接消费结构化步骤）。
2. **为 `_PROTECTED` 守卫提供显式迁移通道**：`cmd` 与 `calibrate` 位于 `facts.py` 的 `_PROTECTED` 保护集中，普通重测会触发拒绝写盘守卫；必须通过显式受控的迁移子命令/流程完成一次性契约切换，严禁削弱或绕过日常防悄悄改判据守卫。
3. **兼容 `REFLECT_MEASURE_MODULE` 插件契约**：外部消费方通过 `reflect-local/measure_<name>.py` 返回的 `fact()` 记录属于公共扩展契约；明确新旧返回格式的版本/过渡提示与报错语义，保证旧插件在过渡期获得清晰指导而非静默出错。
4. **精准清理失效正则，保留仍在用的字符串执行器**：迁移完成后删除 `zreflect/check_facts_replay.py` 中的 `_PIPE_QUOTED_RE` 与 `_PIPE_GUARD_RE`。**明确不删** `zreflect/gate.py` 中的 `run_cmd` / `_python_of` / `_windows_argv`（仍服务 `world.json` 含管道 stamp、`pins.json`、`facts.py --accept` 及 `gate.py` 字符串执行契约与自测）；`_is_parser_reanchor_exempt` 的去留由 Q84 单独评估。

**Blocked by:** [questions/82-structured-question-header-and-run-steps.md](82-structured-question-header-and-run-steps.md)
