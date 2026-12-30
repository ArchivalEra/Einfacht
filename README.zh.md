# <img src=".github/banner.svg" alt="Einfacht 字标，下方极简终端逐条回放本仓真实采集的 pre-commit 执行链路命令与原始输出，每条执行完毕后渐隐切换至下一条。">

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**语言：** [English](README.md) · **简体中文**（`README.zh.md`） · [Deutsch](README.de.md) — 结构由 `check_readme_sync.py` 强制同构。改一份就得三份一起改，否则 CI 当场找你算账。

Coding Agent 最擅长说“全部测试已通过”“数字已同步更新”。Einfacht 就是不再听它——也不听我们自己——嘴上说的那一套：把**测出来的数**、**不许破的规矩**和**还没结的账**拆开管，从 SHA256 封缄的核心（`zreflect/SEAL.json`、`ANCHORS.json`）运行，并且要求每道闸门先证明自己**真的会失败**，才配在通过时让人相信（`harness.py`）。如果你受够了文档抄着上个月的数字、或者“已修复”的 bug 还在现场活蹦乱跳，欢迎进来试试。

| 载体 | 存什么 | 怎么拦人 |
|---|---|---|
| `FACTS.json`（可选） | 实测值（`[[key]]`） | JSON 唯一真源（`value` + `steps`）；`check_facts_replay.py` 每次提交重跑 |
| `reflect-local/principles.json` | 本地规则 + `zreflect/doc.py` `RULES` | JSON 唯一真源；`check_facts_replay.py` 每次提交重跑结构化 `steps` |
| `questions/` | 待结算任务（第 0 字节 JSON 头 + `steps`/`argv`） | 只有 `check_questions.py` 在 `shell=False` 下跑出 `rc=0` 才算结案——光点 Close 不算数 |
| `HISTORY.md` | 设计记叙与翻车实录 | 全仓唯一允许讲故事的文件，关在全部扫描面之外 |

## 🚀 安装

需要 Python 3.11+（核心检查仅用标准库）。在目标仓库根目录执行：

```bash
# 1. 从 Einfacht 复制封缄核心
cp -r /path/to/Einfacht/zreflect .

# 2. 生成初始配置与 questions/（不覆盖已有文件）
python3 zreflect/facts.py --init

# 3. 复制可选 pre-commit 模板，按你自己的方式接入
#    （.git/hooks/pre-commit、husky、lefthook 或 pre-commit）
mkdir -p reflect-local && cp zreflect/hook.py.tmpl reflect-local/hook.py
# 例：printf '#!/bin/sh\nexec python3 "$(git rev-parse --show-toplevel)/reflect-local/hook.py"\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
```

可选：
- **启用签批与校验**：`pip install cryptography`，然后运行 `python3 zreflect/trust.py --init --pub /path/to/signing_pub.pem`
- **机器可读 JSON 导出**：`python3 zreflect/facts.py show --json` 输出 `{"facts": {...}, "rules": {...}}`，`python3 zreflect/harness.py --gates --json` 输出 `REFLECT_GATES` 扁平有序清单，供消费仓自写渲染脚本使用。
- **后续更新**：没有内置升级系统。可先用 `python3 zreflect/trust.py --verify-attest /path/to/Einfacht` 校验 GitHub OIDC 证明（需 `gh` CLI），再用新版 `zreflect/` 覆盖旧目录、跑门禁；启用了锚点时，对 `zreflect/SEAL.json` 的变更走正常审批（`file.edit`）即可。

## 📘 唯一手册与可插拔签批

核心检查只用 Python 3.11+ 标准库。CLI 规则与运维细节**故意不**在这里再抄一份——第二份手册早晚会腐烂。人类和 Coding Agent 共用的、我们会持续更新的唯一操作手册是 [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)：`continue` 步骤并发、直接覆盖式更新以及带外审批流程（包括 `zreflect/SEAL.json` 在内的受控文件走 `file.edit`，签名钥变更走 owner-only `key.rotate`），全在里面。想要自己的 Einfacht 版本？直接 fork 过去自己改，再把 `zreflect/` 复制进你的仓库即可。

审批后端也不是绑死在某一个实现上的。你完全可以照着 [zreflect/trust.py](zreflect/trust.py) 和 [zreflect/trust_core.py](zreflect/trust_core.py) 的接口，自己接硬件密钥、审批队列或各种定制玩法。[PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver) 只是其中一个可选参考实现（Ed25519 + ML-DSA-65；POSIX 以 `root` 运行，Windows 以 `SYSTEM`/管理员加 `icacls` NTFS ACL 隔离）。启用签批校验时运行期只依赖未修改、未随仓打包的 `cryptography`（可选静检：`ruff`、`mypy`）。

## 🧱 极简 `steps`：让 `raw -> result` 显式化

这不是要和 YAML 竞争的工作流 DSL，只是 `FACTS.json`、`principles.json`、`questions/` 共用的极简 JSON 步骤格式：把一条原始命令调用显式映射为“预期退出码结果”。每个 step 只认**三个键**：

```json
[
  { "argv": ["python3", "scripts/check.py"] },
  { "argv": ["node", "scripts/smoke.mjs"] },
  { "argv": ["grep", "-q", "TODO", "src/main.rs"], "rc": 1 }
]
```

- **`argv`**（必填）：参数数组，任意可执行程序都行（无白名单——`python3`、`bash`、`node`、`cargo`、`uv`、`zig` 等均可）。`python3` / `python` 会自动映射到当前解释器（`sys.executable`），`"{python}"` 仍作为别名兼容。
- **`rc`**（可选，`0..255`，默认 `0`）：期望退出码——`steps` 按**声明顺序**执行，首错即停。
- **`continue`**（可选严格 JSON 布尔，默认 `false`）：`"continue": true` 把当前 step 立刻拉起进调用栈局部 `pending` 列表并继续跑下一条；普通 step（`false`/省略）作为天然屏障，先按声明顺序等待前面全部 `pending` 结束（无全局并发预算、零重排）。
- **默认拒收多余键**：出现未知字段直接报错。可选仓级 `steps.json`（`{"fields": {"<name>": [{"argv": [...], "rc": 0?}]}}`，纳入 `ANCHORS.json`，禁止嵌套、无 `after`）通过 `zreflect/steps.py`（`run_step`、`run_steps_diag`、`run_steps_serial`）挂载同步前置守卫：每个守卫接收完整已校验 step JSON（`rc` 缺省补 `0`）的 `EINFACHT_STEP`，内核不解释自定义字段值；挂载字段**全返回 `0`** 时跳过 `execute`；首个失败/超时/硬错误立即短路，原因（`<field>!=0` / `<field>=timeout` / `<field>=error`）写入 `stderr`，随后移除 `EINFACHT_STEP` 并执行 `execute`（无隐式运行缓存）。需要环境变量、输出断言或分支逻辑？写进脚本里，再由 `argv` 调用。

## 🏗️ 锁定的 Rank-0 底座

两个仅依赖标准库、零套件导入的 rank-0 模块构成锁定的底层契约：

| 模块 | 层级 | 契约 |
|---|---|---|
| [zreflect/knobs.py](zreflect/knobs.py) | 仓级配置与闸门编排 | 单一 `REGISTRY`（`file`、`list`、`dir`、`path`、`number`、`positive_int`、`bool`、`map`、`value`）、`knobs.json` 解析与环境变量禁令（`RUNTIME_ENV_KNOBS = {"REFLECT_LANG"}`）、带 `continue` 的扁平 `REFLECT_GATES`、`positive_number`、`get_list`、`get_optional` 及 `dir_name` |
| [zreflect/steps.py](zreflect/steps.py) | 单步执行器 | 无状态 `{argv, rc?, continue?}` 与扁平 `steps.json` AND-skip 解释器，导出调用方持有的 `SingleFlight`、`run_step`、`run_steps_diag` 与 `run_steps_serial`（零模块级可变状态、`Popen(shell=False)`、超时、杀进程树、内核深度守卫、无临时文件、无隐式运行缓存） |

## 🧭 演进历程

更早的背景（包括 `2026-09-26` 在 `Octave-Full-Wasm` 里的前身）在 [HISTORY.md](HISTORY.md)。下面只列本仓 git 历史里真实发生过的阶段：

| 日期 | 阶段 | 干了什么（顺带抓到自己什么） |
|---|---|---|
| `2026-09-27`–`2026-10-01` | 拆仓与更名（`v0.1.0` → `Einfacht`） | 从 `Octave-Full-Wasm` 里的事实脚本拆成独立仓库 `zcode-reflect` `v0.1.0`；搭起 `FACTS.json` / `STATE.md`、可重跑悬案和先证会失败的自测框架，随后更名 `Einfacht` 并立下三语 README 同构规矩。 |
| `2026-10-02`–`2026-11-17` | 扩张与现场抓包 | 加上可插拔闸门、AST 发现名录、`ruff`/`mypy` CI、可运行 `examples/` 和 `HISTORY.md`。顺手抓出一堆自己的笑话：当家门面 `check_i18n` 一直静默没跑、`replay: false` 豁免档零人使用、必填 `why` 字段没人读取，以及 macOS 上 `env -0` 把整份配置悄悄吞掉。 |
| `2026-11-18` | 大扫除 | 一把删掉旧 shell 垫片、env 脚本、碎片化语言包和单用途碎模块；语言包收拢成 3 个单文件（`en`/`zh`/`de`），大幅瘦身 `SKILL.md`，协议从 MIT 换到 MPL-2.0。 |
| `2026-11-19`–`2026-11-20` | 加固与按影响面运行 | 补漏洞审计，加上 `impact.py` 影响范围筛选，并落地 Trust v1 离线 Ed25519 审批验签。 |
| `2026-11-21`–`2026-12-06` | Trust v2、退役与无密钥 OIDC | 把纯验签代数（`trust_core.py`）和适配层（`trust.py`）拆开，参考签批后端独立成 `Einfacht-Approver`；废除 `wontfix`；`check_right.py` 上线 5 天就被请走；用 GitHub Actions OIDC 证明（`attest-suite.yml`）替代旧版发版签名；用 6 条 AST 规则锁死单向分层 DAG，并清掉 58 个废弃 i18n 键。 |
| `2026-12-18`–`2026-12-25` | `shell=False`、可插拔闸门与并行 CI | 加上 `--auto` 轮询与 `macos-latest` CI；题单、原则和台账统一迁到第 0 字节 JSON 头和公共 `gate.run_steps`（`shell=False`）；新增可插拔 `check_arch` / `check_contracts` / `check_deadcode`；并行执行收口为 `knobs.json` 必填 `REFLECT_PARALLEL`，`gates.yml` 拆成 3 个并行 job，OIDC 发版证明改为等 `gates` 和 `readme-sync` 全绿再签。 |
| `2026-12-26` | 精简退役与可选并行旋钮 | 批量退役 12 个封装/表演性闸门（Q88），并将 `REFLECT_PARALLEL` 改为可选严格 JSON 布尔值（缺省默认 `false`）。 |
| `2026-12-27` | `file.edit`、定格 `steps` 与纯 JSON 状态 | 控制面收归 `knobs.json`，`suite.switch` 升为 owner-only；普通审批收拢为 `file.edit`（保留旧名兼容）；`steps` 定格为 `[{argv, rc?}]` 并移除 `contains`/`not_contains`/`env` 与白名单；`{python}` 迁为 `python3`；砍掉时间戳等死字段，并退役 `STATE.md`/`PRINCIPLES.md` 渲染视图，只留 JSON 唯一真源。 |
| `2026-12-28` | 一日拆迁：连斩 `impact`、`gate`、`registry`、`meta` | 锁定 `knobs.py` 与独立 `steps.py`（`run_step`/`run_steps_serial`、扁平 AND-skip `steps.json`、单飞去重、删隐式运行缓存，Q92），删掉 `impact.py`、`gate.py`、`registry.py`（收归 `i18n.py`、`steps.py`、`harness.py`），随后把刚拆出来的 `meta.py`（Q93）连同 `GATE`/`MODULE` 声明与 `REFLECT_PHASES` 一并退役——编排收归 `knobs.json`（`REFLECT_GATES`，复用 `steps` 语法），`harness.py` 从 1,072 行砍到 [[harness_lines]] 行。 |
| `2026-12-29`–`2026-12-30` | 刚冻上就拆掉、砍掉升级系统与全仓 `steps` 去重 | 将 `ruff.toml` 迁至 `reflect-local/ruff.toml`；把 `hook.py` 挪进 `zreflect/` 后过了 4h04m33s 连同 `--chain`/`--uninstall` 一并删除（恢复 `hook.py.tmpl` → `reflect-local/hook.py`）；当天新增并删掉 `check_cache.py` / `steps.json`；新增 `REFLECT_MAX_DEPTH` 及 `check_act.py` 失败日志落盘；拆除升级/兼容/`suite.switch` 子系统（`--upgrade`、`--migrate`、`RETIRED_REGISTRY`、`verify_upgrade.py`），仅保留无密钥 OIDC 证明（`attest-suite.yml` + 加固后的 `--verify-attest`），回归“验签 + 复制覆盖 + 审批（`file.edit` / `key.rotate`）”；重写 `check_duplicate.py`（清除 `parallel` 语义）为全仓 `steps` 块发现与去重；将历史/重复悬案归档进 `HISTORY.md`（57 → 13 题）；修复 `--verify-attest` 对 `gh attestation verify --format json` 小写/URI 证书字段的校验；并新增 `facts.py show --json` 与 `harness.py --gates --json` 导出。 |

## 🗂️ 仓库文件地图

- **唯一操作手册**：[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **实测状态、原则与悬案**：[FACTS.json](FACTS.json) · [reflect-local/principles.json](reflect-local/principles.json) · [questions/](questions/)
- **背景与本仓备注（非使用手册）**：[HISTORY.md](HISTORY.md) · [AGENTS.md](AGENTS.md)
- **想提 PR？** 仓库暂时还没有 `CONTRIBUTING.md`，但欢迎提 issue、报 bug、交短小精悍的补丁。提 PR 时顺手把提交邮箱加进 [reflect-local/authors.py](reflect-local/authors.py) 的 `ALLOW`，省得门禁把你当可疑陌生人拦在门外（仅本仓使用，不会装进消费仓）。[secrets.json](secrets.json) 只列扫描路径和豁免理由，不含任何凭证。

## ⚖️ 开源协议

[MPL-2.0](LICENSE)
