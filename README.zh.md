# Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**语言：** [English](README.md) · **简体中文**（`README.zh.md`） · [Deutsch](README.de.md) — 三份结构由 `check_readme_sync.py` 强制同构防漂移（见上方 `readme-sync` 实时徽章）。

Einfacht 把仓库事实拆成**状态**（`STATE.md`）、**原则**（`PRINCIPLES.md`）与**带结算点的悬案**（`questions/` —— 只有第 0 字节 JSON 头里的结构化 `settling` `steps`/`argv` 在 `shell=False` 下跑出 `rc=0` 才算结算，而不是点一下关闭 Issue）。所有门禁从 SHA256 封缄核心运行（`zreflect/SEAL.json`、`ANCHORS.json`）并自带红绿自证（`harness.py`），握有写权限的 Agent 也不能靠手写数字、放宽判据或改写本地 hook 过关。

| 载体 | 存什么 | 如何硬约束 |
|---|---|---|
| `STATE.md` | 实测指标引用（`[[key]]`） | 由 `FACTS.json`（schema 2 `steps`）机器渲染，`facts.py --check` 逐字节比对 |
| `PRINCIPLES.md` | 原则表（一句话 + 仅作展示的命令摘要） | `check_facts_replay.py` 每次提交经 `run_steps` 执行结构化步骤 |
| `questions/` | 待结算任务（第 0 字节 JSON 头 + `steps`/`argv`） | `check_questions.py` 以 `shell=False` 重跑 `steps` 决定收口 |
| `HISTORY.md` | 演进记叙与背景 | 物理隔离在全部扫描面之外 |

## 唯一操作手册与接入

人类读者与 Coding Agent 共用唯一事实源——[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)（README 不再抄录第二套 CLI 文档；初始化与旋钮注册表见 [AGENTS.md](AGENTS.md)）。直接看它就能掌握全部易错陷阱与闭环：`REFLECT_PARALLEL`、OIDC 升级（`main` 滚动主干发版：每次经 `gh attestation verify` 校验 `upstream_workflow` 的提交都可直接验证并升级，无需手动发 GitHub Releases；降级/换源走 `suite.switch`）以及 `--auto` / `--submit` / `--sync` 带外审批闭环。

配套带外审批后端见 [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver)：POSIX 以 `root` 运行，Windows 以 `SYSTEM` / 管理员运行并将 `%ProgramData%\einfacht-approver\{config,state}` 用 `icacls` 锁定为 **NTFS** 私有 ACL（`--harden-win-acl`）；运行期仅依赖未修改、未随仓打包的 `cryptography`（可选静检：`ruff`、`mypy`）。

## 演进历程（2026-09-26 → 2026-12-24）

`2026-09-26` 起步时还只是 `Octave-Full-Wasm` 内部的一套“事实系统”土特产，`2026-09-27` 摘出独立维护（`zcode-reflect` `v0.1.0`）；随后经历功能扩张带来的“无限腐烂”，最终收敛到模块职责刚性隔离、高性能执行与零密钥 OIDC 自由发版（完整背景见 [HISTORY.md](HISTORY.md)）：

| 阶段 | 关键演进 | 收口结果 |
|---|---|---|
| `2026-09-26`–`2026-10-01` | 事实系统 → 独立立规（`v0.1.0` → `Einfacht`） | `2026-09-26` 作为 `Octave-Full-Wasm` 事实系统起步，`2026-09-27` 拆库独立维护（`v0.1.0`）；确立 `FACTS.json` / `STATE.md`、`Settling:` 悬案结算、红绿 `--selftest` 框架，并于 `2026-10-01` 更名与确立三语 README 同构校验。 |
| `2026-10-02`–`2026-11-20` | 快速膨胀与架构腐烂 | 可插拔闸门族、钩子垫片、Trust v1 与多语言小分片叠加出跨层循环依赖、透传中间层与分钟级提交拖慢。 |
| `2026-10-07`–`2026-12-02` | 深化与铁腕裁剪 | 彻底清除旧 shell 垫片、语言包碎片及碎模块（`criteria`/`ledger`/`living`/`runner`/`machine`/`echoes`），收拢为单一旋钮表、AST 发现名录、`impact.py` 范围筛选、`check_layers`（`2026-12-02`）、`check_explain` 与单源 [`SKILL.md`](skills/einfacht/SKILL.md)。 |
| `2026-11-21`–`2026-12-02` | Trust v2 与自由发版 | 拆分纯验签代数（`trust_core.py`）与适配层（`trust.py`），将 Ed25519 + ML-DSA-65 签批隔离进外部 `Einfacht-Approver`，上游切换为无密钥 GitHub Actions OIDC 证明发版（`attest-suite.yml`、`--upgrade`、`suite.switch`）。 |
| `2026-12-03` | 单向分层与极速 CI | 用 [`PRINCIPLES.md`](PRINCIPLES.md) 新增 6 条 AST 原则锁死单向分层 DAG（`knobs < i18n < gate < trust_core/impact < doc < trust/next < registry < facts < harness/examples`），归档过时里程碑，全量 CI 降至 Linux 约 4 分钟 / Windows 约 7 分钟。 |
| `2026-12-23`–`2026-12-24` | 结构化 JSON 头与 `run_steps`（Q82–Q83） | 全部题单迁至第 0 字节定界 JSON 头，`Rule`、`principles.json` 与 `FACTS.json`（schema 2 + `calibrate`）统一迁至公共 `gate.run_steps`（`argv`、`shell=False`），长内联判据沉淀到 `reflect-local/settlers/`，移除 `_PIPE_*` 正则守卫，并保留按格式分流的双读兼容未迁移消费仓（撤除见 Q84）。 |
| `2026-12-25` | 统一并行池与并行 CI（Q86） | `knobs.json` 新增必填严格 JSON 布尔 `REFLECT_PARALLEL`（禁环境变量，`--init` 默认 `false`），全仓单一 `Local > Global` 归属物级并发池且 `steps` 内强制串行，修复线程隔离 `i18n.bind()` / `_INPROC_DEPTH`，新增 `reflect-local/check_parallel.py`，CI 拆为 3 并行 job（`gates` / `examples` / `harness` + 并发 `en`/`zh`/`de` 冒烟）。 |

## 仓库文件地图

- **核心载体与入口**：[STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **唯一操作规范**：[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **运行示范**：[examples/README.md](examples/README.md)
- **外部 PR 协作者**：提交 PR 时请同批将作者邮箱加入 [reflect-local/authors.py](reflect-local/authors.py) 的 `ALLOW`（仅属本仓，不会装入消费仓）；[secrets.json](secrets.json) 仅记录扫描路径与豁免理由，不含任何凭证。

## 开源协议

[MPL-2.0](LICENSE)
