```json
{
  "status": "ready-for-agent",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q82.py"
        ]
      }
    ],
    "on_zero": "Phase 1 complete with byte-0 JSON headers, shared gate.run_steps, and structured Rule commands",
    "on_nonzero": "Phase 1 migration incomplete"
  }
}
```

# 82: 一期——问题单定界 JSON 元数据头、公共 `run_steps`（`argv`/`shell=False`）与 `principles` 结构化命令迁移

**What to build:** 按「一期 → 二期分开走」基线落地问题单与原则命令结构化改造，彻底消除字段解析正则与重复引号剥离漏洞，同时为二期 `FACTS.json` 迁移准备公共执行器：
1. **保持一题一文件，改为第 0 字节定界 JSON 元数据头**：不合并成单文件 JSONL。每道 `questions/*.md` 从第 0 字节起为固定 ```` ```json\n ```` 围栏，经 `json.JSONDecoder(object_pairs_hook=...).raw_decode` 解析（拒绝重复键）并校验紧跟 `\n```\n` 零正则定界；围栏外 Markdown 正文即为 `body_sha256` 计算范围，保留单题锚定粒度与按题 Git diff。
2. **在 `zreflect/gate.py` 交付公共 `run_steps` 执行器**：复用 `zreflect/examples.py` 既有的 `steps` / `argv` / `rc` / `contains` / `not_contains` / `env` 形状契约，`shell=False`、顺序执行、首错即停、合并 stdout 供 principle 判空与 `off`/`skip` 扫描。显式承接现有 `_python_of` 的两条隐式语义并补单测：（a）`argv[0]` 为 `python`/`python3`/`{python}` 时替换为 `sys.executable`；（b）仅在 Python 调用下将参数 `zreflect/*.py` 解析到 `tool_repo()`。保留 `argv[0]` 白名单与 settler 脚本存在性的精确校验。
3. **迁移本仓 61 道存量题单并沉淀长 `-c` 脚本**：存量 61 题中 0 题依赖真实 shell 管道（`questions/68` 的 `|` 仅在 Python 字符串内）、28 题 `&&` 无损映射为多步 `steps`、0 题依赖 `cd`/`export`/反引号；对 29 道 >200 字符的 `python3 -c` 长内联脚本落成独立检查脚本文件（或模块函数），`argv` 仅引用路径，避免退化成 JSON `\"` 地狱。同步更新 `doc.parse_question`、`check_questions.py` 与 `trust_core.question_snapshot`（快照存 canonical 结构或 canonical JSON）。
4. **保持 `principles` 存放位置与信任机制，升级 `Rule` 命令结构**：仍以 `zreflect/doc.py` `RULES` + `reflect-local/principles.json` 为源，将 `Rule` 与本地规则改为结构化 `steps`/`argv`，`facts_of_rules` 与 `check_facts_replay.py` 直接消费结构化步骤。`PRINCIPLES.md` 用 `shlex.join`（转义 `\|`，多步以 ` && ` 拼接）仅作**单向展示**，严禁任何代码路径回流解析执行。
5. **分流双读与正规重锚通道**：消费方旧格式双读**按文件格式分流**，未迁移旧题单走未改动的旧解析路径，保证其快照逐字节不变（避免触发 `trust_core.py` 的 `anchors_broken`）；因 `_is_parser_reanchor_exempt` 硬要求 `sha256` 不变而无法豁免文件字节改写，本仓 61 题改写与 `PRINCIPLES.md` 哈希变更必须走正规 `question.modify` + `principles.edit` 签名 receipt 与 `ANCHORS.json` 重锚流程，不得新增豁免后门。
6. **边界声明**：本单不迁 `FACTS.json`（含 `calibrate`）、`world.json`、`pins.json`、`facts.py --accept`；保留 `gate.run_cmd` / `_python_of` / `_windows_argv`（仍服务字符串执行场景）与 `_is_parser_reanchor_exempt`（交由 Q84 评估）。

**Blocked by:** None
