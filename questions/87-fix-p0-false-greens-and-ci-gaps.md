```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q87.py"
        ]
      }
    ],
    "on_zero": "Q87 Parts B & C verified (false-green fixes, companion settler guards, question alignment, CI fixes)",
    "on_nonzero": "Q87 regression or incomplete item"
  }
}
```

# 87: P0 假绿止血、伴生仓前置兼容与 CI 缺口修复

**Context:** 全仓两轮多代理对抗审计（基线 `c6846e3` + 伴生仓 `Einfacht-approve-individual` `2324eb0`）发现了一批比“工具重复”更危险的 P0 假绿、静默绕过与跨仓硬阻断。必须在做任何结构减法前先止住这些假绿。

**What to build:**

### A. 伴生仓联调夹具同步（`Einfacht-approve-individual`，生产代码零专有适配）
1. **（不改 `approver/server.py`）**：Approver 保持版本无关的带外签批后端职责，仅校验内容哈希（`norm_content_sha256`）；JSON 题单头 schema 校验完全归属 `Einfacht`（`doc.py` / `check_questions.py` / `trust.py`），不在 Approver 复制解析器。
2. `tests/test_einfacht_integration.py`：将 3 处临时夹具里的空 `knobs.json` `"{}\n"` 改为 `'{"REFLECT_PARALLEL": false}\n'`。

### B. 主仓 P0 假绿与真 Bug 修复
3. **`zreflect/trust.py:370-372`**：`local_dir_name()` 将 `allow_env=True` 改为 `allow_env=False`（与 `REFLECT_QUESTIONS` 对齐，堵住环境变量劫持 `ANCHORS.json["local_scripts"]`）；同步更新 `trust.py:2485-2486` 自测断言 env 覆写被忽略。
4. **`zreflect/doctor.py:145`**：`_docker_probe()` 检查 `r.returncode` 与 `r.stderr`（避免 Docker daemon 故障/无权限被误报为 `container_not_running(actual="")`）。（注：`check_explain.py` 已裁决在 Q88 直接退役，不再修其 `GATE_REPO`。）
5. **`zreflect/check_facts_replay.py:31-41`**：`_judge_ok` 在 `rc == 0` 时同样拦截 `FATAL:` / `fail |` / `DOWN:`（防止异常输出被计入 `stats["ok"]`）。
6. **`reflect-local/authors.py:26-29`**：检查 `r.returncode != 0`（失败报 `rc=2` FATAL，绝不静默返回 `roster ok: 0 identities`）；同步更新 `L5-6` 注释（2 → 4 个邮箱）。
7. **`reflect-local/check_parallel.py:19,50-53,85,104-110`**：同时扫描 `reflect-local/` 自定义插件闸门；JSON 损坏或 `OSError` 改为显式报错而非静默返回 `{}`；`cmd.split()` 改为 `shlex.split()`。
8. **`zreflect/facts.py:533,851-870`**：修复 `cmd_accept` 硬编码 `{"schema": 1}` 与写入旧 `cmd` 字段导致 `FACTS.json` 从 schema 2 静默降级回 schema 1 的问题（默认新建 schema 2 并写入 `steps`）。
9. **`zreflect/check_facts.py:20,72,79-88`**：统一 `_cite_problems` 与 `_line_unaccounted` 的反引号剥离逻辑；`_copied_fact_problems` 改为词边界匹配（防 `100` 误伤 `1000`）；删除零引用死正则 `_FENCE`。
10. **`reflect-local/settlers/q57.py:11`、`q66.py:11`、`q75.py:16`、`q76.py:9`**：移除硬编码宿主机路径 `/mnt/hdd/t3code-projects/Einfacht-approve-individual` 缺失时静默 `return True` 的假绿逻辑（改由环境变量显式传入并明示跳过/未覆盖，禁止 `q76` 无伴生仓直接报绿）。
11. **题单状态对齐**：将 `questions/86-*.md` 头部接通已存在于磁盘的 `reflect-local/settlers/q86.py`（9815 字节），核验并更新 `questions/82`、`83`、`86` 状态为 `resolved`（三份 settler 实测均 `rc=0`）。

### C. CI 覆盖缺口与漂移修复
12. **`.github/workflows/gates.yml`**：
    - `L41`：push/PR 恢复 `ubuntu-latest`（不再仅靠手动 `workflow_dispatch`）；
    - `L91`：`mypy` 文件清单纳入 `reflect-local/settlers/*.py`；
    - `L76`：删除与 `check_facts.py` 重复的 `facts.py --check`（保留 `L72` 前置信任自举 `trust.py --verify-seal` 与 `L87` 全仓 `ruff check .`）；
    - `L33`：删除多余空覆盖 `REFLECT_QUESTIONS: ""`；
    - `L10-12`：修正过期规则族数与“706 函数 0 返回注解”陈旧注释；
    - 统一 `gates.yml` / `readme-sync.yml` / `attest-suite.yml` 的 Python 版本与 `check-latest: true`。

**Verification criteria:**
- 以上每项修补均配有会先红后绿的负例自测（尤其是 `authors.py` git 失败、`trust.py` env 注入、`doctor.py` docker inspect 失败、`cmd_accept` 保 schema 2、`check_parallel` 损坏 JSON 与 `reflect-local/` 编排器）；
- 伴生仓与主仓 CI 全绿；改动 `zreflect/` 与 `reflect-local/` 走 1 次 `trust.py --reseal` 与对应 `seal.core` / `question.modify` 审批收据。

**Blocked by:** None (highest priority, execute first).
