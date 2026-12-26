```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q86.py"
        ]
      }
    ],
    "on_zero": "Unified owner-level parallel pool, strict REFLECT_PARALLEL boolean contract, and retirements verified",
    "on_nonzero": "Q86 parallel pool or retirement contract violated"
  }
}
```

# 86: 统一归属物级并发执行池、`REFLECT_PARALLEL` 必填布尔契约与退休清单

**Context:** 当前 `zreflect/` 存在四套各自为政的并发/预热机制（`gate.prewarm_cmds` / `gate.prewarm_steps`、`check_questions.py` 的 `_prewarm_for_one` + 独立 `par_items` 线程池、`harness.py` 6 处与 `examples.py` 1 处硬编码 `ThreadPoolExecutor`），外加 `registry.py` / `gate.default_runner` 在消费仓里全串行且不缓存 `reflect-local/check_*.py`。

此前在 `sci-workplace` 的只读实测（`ran=26, off=6`，总计 `31.79s`；注：对抗复核时该目录未在本机挂载，需在实施复测前确认路径）暴露了真实缺口：
- `zreflect/check_facts_replay.py` `14.25s`（其中 `82× reflect-local/measure_paper.py` 被 `max_workers=4` 卡住；内部还跑了 `reflect-local/check_raw_sources.py` `4.67s`）；
- `zreflect/check_secrets.py` `8.81s`（排在 `check_facts_replay.py` 之后串行等待）；
- `reflect-local/check_raw_sources.py` `4.72s` 等消费仓本地闸门在外层 `run_phase` **又跑了一遍**（合计多烧 `~6.7s`）；
- `check_questions.py` 仅 `0.39s`（但有 `18` 个多步悬案，旧 `prewarm` 拍平 `steps` 丢进并发池存在竞态隐患）。

此外，工作区现有 10 个未提交草稿文件（基于 `eb0c5b5`）引入了 `REFLECT_JOBS`、硬编码 `check_facts_replay.py` 的 `_run_selected_phase` 和第 3 份重入名单 `_ORCH_TOKENS`，均应在落地前清理。

**What to build（已对齐的 5 条铁律）:**

1. **`steps` 内部永远强制串行**：同一归属物（fact / principle / question / gate）自己的 `steps` 序列 `[s1, s2, ...]` 绝不拆开并发，结构上根除多步拍平竞态。
2. **可选 `parallel`（`true` | `false`）= 归属物级并发许可**：仅回答“该归属物是否允许与**其他同类型归属物**并发跑”。四类归属物统一支持可选严格布尔字段 `parallel`：
   - `FACTS.json` 条目（`entry.get("parallel")`）
   - `principles.json` / `doc.Rule`（[zreflect/doc.py:327](../zreflect/doc.py#L327)）
   - `questions/*.md`（JSON 头 / legacy `Parallel:`）
   - `GATE = meta(...)`（[zreflect/gate.py:874](../zreflect/gate.py#L874)）
   - 不强加、不鼓励到处手写；若出现但不是严格布尔值（`true` / `false`），直接校验报错。
3. **`knobs.json` 强制显式必填 `REFLECT_PARALLEL`（严格 JSON 布尔 `true` | `false`，拒绝环境变量第二套旋钮）**：
   - `knobs.json` 不存在、缺 `REFLECT_PARALLEL` 键、值不是 JSON 原生布尔值 `true`/`false`（含字符串 `"true"`、`1`/`0`/`yes`/`no`/`on`/`off`/空字符串/`null`），或进程环境变量设置了 `REFLECT_PARALLEL`（拒绝接受第二套旋钮），一律 `FATAL`（`rc=2`）；
   - 仅 `facts.py --init` 在目标仓尚无 `knobs.json` 时允许自举创建，并默认写入 `"REFLECT_PARALLEL": false`。
4. **优先级 = 局部大于总体（Local > Global）**：

   | `REFLECT_PARALLEL`（总体） | 归属物可选 `parallel`（局部） | 最终行为 |
   |---|---|---|
   | `true` | 省略 | **并发**（沿用总体） |
   | `true` | `true` | **并发** |
   | `true` | `false` | **串行**（局部覆盖总体） |
   | `false` | 省略 | **串行**（沿用总体） |
   | `false` | `false` | **串行** |
   | `false` | `true` | **并发**（局部覆盖总体） |

5. **统一执行池 + 同轮缓存（单一 `Local > Global` 逻辑，不造第二套；判据面保持分离）**：
   - `--init` 默认写入 `REFLECT_PARALLEL: false`；开启 `true` 的仓是明确选择了并发，**`reflect-local/` 自定义闸门同样继承该规则**（在 `skills/einfacht/SKILL.md` 写明继承事实；有副作用的自定义闸门显式标 `parallel=False` 退出即可，不单造第二套例外逻辑）；
   - 同一类型归属物按最终 `parallel` 分为 `parallel_group`（进全局共享池并发跑，共用同一并发预算 `os.cpu_count() or 4`）与 `serial_group`（逐条串行，不与同类型条目重叠），输出与错误按确定性原顺序归并；**先 `serial_group` 后 `parallel_group`**，并保留 `check_questions.py`“先全量校验头与锚点、再跑已解决悬案 settler”的双趟 fail-fast 语义；
   - 单次进程内缓存覆盖 `zreflect/` 与消费仓 `reflect-local/check_*.py`（子进程结果缓存，不放宽进程内 `runpy` 边界），根除 `check_raw_sources.py` 类双跑；
   - `STATE` / `PRINCIPLES` / `QUESTIONS` / `GATES` 四个纯判据函数保持分离，不合并 schema；
   - 保持 `check_snapshots.py:374-440` 约束：非 `knobs.py` 生产模块不得直读 `os.environ["REFLECT_PARALLEL"]`，必须经 `knobs.py` 读取。

---

## 退休清单（Retirement Inventory）

### A. 现有生产代码中要退休 / 合并的项
- `zreflect/gate.py`：
  - 退休 `prewarm_cmds()`（L827）、`prewarm_steps()`（L850）、`_cache_has()`（L822）、`_exec_phase_targets()`（L1014）及内部对应 `ThreadPoolExecutor`（L846, L870, L1018）；
  - 合并重复的 `_inproc_step_target`（L407）与 `_inproc_suite_argv`（L722）、`_run_plain_step_cached`（L484）与 `run_cmd_cached`（L797）、`_norm_cache_argv`（L423）与 `_resolve_step_argv`（L319）；
  - 移除 `run_phase` 多余的 `max_workers=` 参数（如仅草稿/自测用），但**保留**对 `{"file": ..., "runs_at": None}` 字典项的兼容（`registry.py:211-232` `enforced_by` 在用）。
- `zreflect/check_questions.py`：
  - 退休 `_prewarm_for_one()`（L316）、`_collect_prewarm_items()`（L332）、`par_items` 独立 `ThreadPoolExecutor` 块（L350–354）、重复的内联 `reentrant` 名单（L382，收口到 `_REENTRANT_SUB` L375）；
  - 将 `is_parallel()`（L244）的旧 `is True` 语义改为三态解析（`True`/`False`/`None`）；
  - 清理死参数 `_qdir` / `_all_resolved`（L378）与零引用 CLI flag `--all-resolved`（L406, L416）；
  - 把 `run()` 中两次 `problems(...)` 调用（L414, L423）收进同一个 `with_run_cache`，但**保留两趟 fail-fast 顺序**（先校验全部头/路径，再执行 resolved settler）。
- `zreflect/check_facts_replay.py`：
  - 退休 `_append_entry_cmds()`（L170）、`_collect_replay_cmds()`（L189）、`_replay_body` 的 `prewarm` 参数（L231）、`raw_runner` 透传参数（L76, L125, L153, L231）；
  - 评估 `_dedup_runner()`（L220）是否收窄为仅给测试 mock `runner` 使用或并入统一去重。
- `zreflect/harness.py`（6 处 `ThreadPoolExecutor`：L177, L214, L244, L330, L352, L523）与 `zreflect/examples.py`（L298）：收口到 `gate.py` 的统一并发预算/池；并复用 `gate.py` 的 `steps` 校验/参数解析/匹配核心（`examples.py` L71–92, L170–172, L186–202）。
- `zreflect/knobs.py`：放宽 `_config_entry_problems()`（L280–288，L283 为 `isinstance(v, str)` 检查）中“全部键必须是 `str`”的假设（对 `REFLECT_PARALLEL` 放行严格 JSON 布尔 `true`/`false`，严禁 `1`/`0`/`yes`/`no`/空值）；退休 `REFLECT_PARALLEL` 的“可选/默认兜底”规则。
- `.github/workflows/gates.yml:37`：清理全仓零引用的旧环境变量 `EINFACHT_RUN_CACHE: ""`。
- `zreflect/lang/{en,zh,de}.json`（三份行号一致）：清理孤儿键 `replay.bare_pipe_unprotected`（L503）与 `gate.title.right`（L227），更新 `knobs.config_invalid_value`（L330）关于“non-string”的旧描述。
- `examples/custom_measure/reflect-local/measure_demo.py:5`：迁到 `steps=[...]`。

### B. 当前 10 个未提交草稿中要回滚 / 作废的项
- `zreflect/registry.py`：`_merge_phase_results`、`_run_selected_phase`（硬编码 `check_facts_replay.py`）、`gate.bad_jobs` 检查。
- `zreflect/check_facts_replay.py`：`_ORCH_TOKENS`（L158）、`_is_orchestrator_entry`（L161）、`_prewarm_with_orchestrators`（L199，含 `bg_pool` L212，且丢弃了编排器问题输出）。
- `zreflect/knobs.py` / `zreflect/gate.py` / `zreflect/lang/*.json`：`REFLECT_JOBS`、`jobs_with_status`、`resolve_workers`（含 `cap=`）、`gate.bad_jobs`、`knobs.sem.reflect_jobs`、`_case_resolve_workers`、`_case_prewarm_inproc_and_stats_threadsafe`（含 L1242 线程池）。
- 草稿中唯一值得保留并带入新实现的改动：`gate._bump_cache_stat` 与 `_INFLIGHT` 判存在加锁。

---

## 必须同步修复的并发陷阱

1. `gate.with_run_cache`（L648–658）无锁无引用计数；`_run_plain_step_cached` / `run_cmd_cached` 在锁外读取 `_INPROC_CACHE is None`。
2. `i18n._DEFAULT`（L320）是进程全局可变 list，多线程 `bind()` 互串语言包（改 `ContextVar` / `threading.local`）。
3. `gate._INPROC_DEPTH`（L636，在 L762–771 变更）是进程全局整数，多线程会误触发 `replay.too_deep`。
4. `_exec_inproc_target`（L744，改 `sys.argv` 于 L747–748）与 `_run_inproc_script`（L757，`redirect_stdout`/`redirect_stderr` 于 L767）依赖全局状态；当前靠 `current_thread() is main_thread()` 躲开，在统一线程池里会静默永不命中。
5. 缓存键缺 `timeout`（明确 `timeout=None` 与显式 `timeout` 如何入键），且瞬态超时 `(None, "")` 在 `gate.py:499-501` 与 `gate.py:812-814` 被无条件写入 `_INPROC_CACHE`。
6. `knobs.repo_config()`（L140–150）把 JSON `bool`/`int`/`float` 转为 `str(v)`（JSON `true` → `"True"` 大写 T）；既不能用 `raw == "true"` 判 JSON bool，也不能误走接受 `1/0/yes/no/on/off` 的 `knobs.flag()`。
7. `gate.inproc_memo`（L662–668）持 `_MEMO_LOCK`（`threading.RLock()`，L639）执行 `fn()`；虽不会同线程自死锁，但在文件 I/O 或可选 HTTP POST（`trust.py:816-837`）期间会阻塞其他线程（锁竞争），应缩短持锁范围。
8. `check_questions._parallel_problems` 与 `_prewarm_for_one` 对 legacy `**Parallel:**` 存在大小写不一致（已收紧为严格小写 `"true"` / `"false"`，拒绝 `"False"` / `"FALSE"`）。
9. `gate.default_runner`（L967–980）排除了消费仓 `reflect-local/check_*.py`，导致无法命中同轮子进程结果缓存。
10. 自测隔离约束：多模块 `--selftest` 原地改 `gate.GATE_REPO` / `os.environ`，`harness.py` 当前已按独立子进程隔离，后续不得改为进程内并发。

---

## 已逐条核验的承重项（Verdict）

- **真承重（`resolved` 且实时运行/锚定）**：
  - `gate.trusted_replay_depth()` + `check_facts_replay.py:253`：`reflect-local/settlers/q79.py:13` 钉死（Q79 `resolved`），同时被 `check_questions.py:403`、`gate.py:776,976,1058` 调用。
  - 分层边界（`_LAYER_RANK` `doc.py:390-396`、`boundary_problems()` `doc.py:469-484`、6 条边界 `Rule` **`doc.py:583-600`**）：被 `q78.py:9`、`q80.py:12`、`q81.py:6-7` 钉死（全部 `resolved`）。
  - `zreflect/hook.py.tmpl` ↔ `reflect-local/hook.py` 字节一致（18164 字节）：`facts.py:1035-1044`（`_hook_tmpl_synced`）强制校验。
  - `trust.check_questions_against_anchor` 先于悬案执行：`check_questions.py:412` 先于 L414 / L423，由 `_anchor_before_exec_case`（L583–601）验证。
  - `gate.inproc_memo`：`gate.py:688`（`_sealed_files`）与 `trust.py:1230,1256` 实时使用。
  - `contracts/forbid-run-steps-timeout.yml`：`q85.py:9,12-13,20`（`resolved`）与 `check_contracts.py:218,222` 钉死。（注：`gate.py:871` 的 `prewarm_steps` 调的是 `_run_plain_step_cached` 且该规则 `ignores: ["zreflect/gate.py"]`，所以它违背的是快路径**精神**，不是规则字面。）
- **真承重（`ready-for-agent`，锚定但 `check_questions` 暂不自动重跑）**：
  - `gate.run_cmd` / `gate._python_of` / `gate._windows_argv`：`q83.py:12` 钉死，且服务于 `check_pins.py:64`、`check_world.py:96,248,268`、`facts.py:858` 等 shell 调用方（与 Q84 无直接关系）。
  - `gate.run_steps` / `doc.Rule.steps`：`q82.py:9,17` 钉死（`q82.py:15` 同时要求本仓全部 `questions/*.md` 使用 JSON 头）。
- **需纠正认知（Q84 状态）**：
  - `Q84` 状态为 `ready-for-human`；`reflect-local/settlers/q84.py:5` 断言的是 `_FIELD_HDR_RE` / `_FIELD_STOP_RE` / `OUTCOME_SEP` **已被移除**（不是钉死保留！）。目前因兼容未迁移消费仓暂留 legacy 双读（`doc.py:26-27,51,115,206,212,641-645` `_validate_local_entry`、`facts.py` L35-36,112-139,235,543,599-635,855-858、`check_facts.py:192,194`、`check_facts_replay.py:84-98,130-150`、`check_questions.py:55,111,134,253`）。

---

## 强制 `REFLECT_PARALLEL` 后的仓、夹具与密封影响面

- **根 `knobs.json` + `ANCHORS.json` + `SEAL.json`**：根 `knobs.json` 需新增 `"REFLECT_PARALLEL"`（改它会变更 `ANCHORS.json` 的 `knobs_sha256`，且 `impact.py:17` 对 `knobs.json` 全量回退）；改动 `zreflect/hook.py.tmpl`、`zreflect/lang/{en,zh,de}.json` 等 `SEAL.json` 内 38 个文件均需 reseal。
- **消费仓**：`sci-workplace/knobs.json`（待确认挂载路径）、`Einfacht-approve-individual`（当前无 `knobs.json`）。
- **夹具与模板**（`activate_or_fatal()` 每次必跑 `knobs.config_problems()`）：
  - `facts.py:756` (`_init_skeleton`)
  - 4 个 `"init": false` 且无 `knobs.json` 的示例：`examples/check_questions/example.json`、`examples/custom_gate/example.json`、`examples/custom_measure/example.json`、`examples/quickstart/example.json`
  - `harness.py`（`_configurable_fixture` / `_fixture`）
  - `reflect-local/hook.py:431` + `zreflect/hook.py.tmpl:431`（必须字节一致）
  - `knobs.py:317,332,389` 自测夹具
  - `trust.py` 临时仓夹具（至少 12 处：L2287, 2323, 2430, 2480, 2763, 2812, 2847, 3008, 3062, 3178, 3532, 3630）
  - （注：已核实 `check_questions.py:570` **不**写 `knobs.json`，已从清单移除；`impact.py:281-287` 自测硬编码 `"reflect-local/settlers/q81.py"`。）
- **文档**：`AGENTS.md`（若 `knobs.json` 不再完全可选）、`skills/einfacht/SKILL.md:46`、`questions/27-*.md`（保留历史，由 Q86 标注取代）。

---

## 必备红例（`q86.py` + 自测）

1. `knobs.json` 中 `"REFLECT_PARALLEL": "true"`（字符串而非 JSON bool）、`1`/`0`/`null` 均被拒绝。
2. `os.environ["REFLECT_PARALLEL"]` 设为 `"True"` / `"False"` / `"1"` / `"0"` / `"yes"` / `"no"` / `"on"` / `"off"` / `""` 均被拒绝。
3. 显式验证 `os.environ["REFLECT_PARALLEL"]="true"` 且 `knobs.json` 缺该键 / 缺文件时的既定行为。
4. 四类归属物（`FACTS.json`、`principles.json`、`questions/*.md`、`GATE = meta(...)`）传入非 bool `parallel`（`"true"` / `1` / `null`）均报错，且验证完整 `Local > Global` 6 行真值表。
5. 屏障/活跃计数测试证明 `serial_group` 永不与同类型 `parallel_group` 重叠。
6. 多步归属物（`[s1, s2]`）即使在 `REFLECT_PARALLEL=true` + `parallel: true` 下也严格串行。
7. 瞬态超时 `(None, "")` 不进缓存（第二次调用重新执行）。
8. 消费仓 `reflect-local/check_*.py` 命中同轮子进程缓存，同时不放宽 `_sealed_files` 的进程内 `runpy` 边界。
9. 多线程下 `i18n.bind()` 与 `gate._INPROC_DEPTH` 互不串染。
10. Legacy `**Parallel:** False` / `FALSE` 必须被拒绝（严格小写 `"true"` / `"false"`，在 Q84 关闭前与 JSON 层保持同一严度）。
11. `check_questions.py` 仍先校验全部头与锚点、再并发跑 resolved settler。
12. `gate.inproc_memo` 执行慢 `fn()` 时不阻塞无关 key 的读取/写入。

---

## 已拍板的 4 个开关

1. 新仓 `facts.py --init` 默认写入 `"REFLECT_PARALLEL": false`（本仓 `knobs.json` 设为 `true` 以启用并发池验证）。
2. `knobs.json` 缺失、缺 `REFLECT_PARALLEL` 键、非原生布尔值、或设置 `os.environ["REFLECT_PARALLEL"]`：**一律 `FATAL`**（不接受环境变量作为第二套旋钮；仅 `facts.py --init` 在无 `knobs.json` 时允许自举）。
3. `harness.py` / `examples.py` 均受 `REFLECT_PARALLEL` 控制（`serial_group` 先于 `parallel_group`，保持确定性输出顺序）。
4. 本批顺手清理孤儿 i18n 键（`replay.bare_pipe_unprotected`、`gate.title.right`）、`.github/workflows/gates.yml:37` 的 `EINFACHT_RUN_CACHE` 与 `examples/custom_measure/reflect-local/measure_demo.py:5`。

**Blocked by:** None (实施中；完成后按流程跑全量闸门、自检与示例，并如实报告 `SEAL.json` / `ANCHORS.json` 变动).

> **Option 2 addendum (2026-12-26):** `REFLECT_PARALLEL` now defaults to `false` when omitted from `knobs.json` (or when `knobs.json` is absent). When set in `knobs.json`, it remains a strict native JSON bool (`true` / `false`), and `os.environ["REFLECT_PARALLEL"]` remains `FATAL`.
