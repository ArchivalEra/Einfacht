# <img src="icon.svg" width="28" height="28" alt=""> Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![attest-suite](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/attest-suite.yml)
[![approver-ci](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml/badge.svg)](https://github.com/PlumHelper/Einfacht-Approver/actions/workflows/ci.yml)
![platform](https://img.shields.io/badge/platform-linux%20%7C%20windows-2A6DB2)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**语言：** [English](README.md) · **简体中文**（`README.zh.md`） · [Deutsch](README.de.md) — 三份结构由 `check_readme_sync.py` 强制同构防漂移（见上方 `readme-sync` 实时徽章）。

Einfacht 把仓库事实拆成**状态**（`STATE.md`）、**原则**（`PRINCIPLES.md`）与**带结算点的悬案**（`questions/` —— 只有可执行 `Settling:` 命令跑出 `rc=0` 才算结算，而不是点一下关闭 Issue）。所有门禁从 SHA256 封缄核心运行（`zreflect/SEAL.json`、`ANCHORS.json`）并自带红绿自证（`harness.py`），握有写权限的 Agent 也不能靠手写数字、放宽判据或改写本地 hook 过关。

| 载体 | 存什么 | 如何硬约束 |
|---|---|---|
| `STATE.md` | 实测指标引用（`[[key]]`） | 由 `FACTS.json` 机器渲染，`facts.py --check` 逐字节比对 |
| `PRINCIPLES.md` | 原则表（一句话 + 一条命令） | `check_facts_replay.py` 每次提交逐字真跑 |
| `questions/` | 待结算任务（必须带 `Settling:` 命令） | `check_questions.py` 重跑结算命令决定收口 |
| `HISTORY.md` | 演进记叙与背景 | 物理隔离在全部扫描面之外 |

## 唯一操作手册与接入

人类读者与 Coding Agent 共用唯一事实源——[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)（README 不再抄录第二套 CLI 文档）。直接看它就能掌握 Agent 的全部动作边界：消费仓初始化（`facts.py --init`）、`knobs.json`、OIDC 升级（`--upgrade` 经 `gh attestation verify` 校验 `upstream_workflow`，降级/换源走 `suite.switch`）以及 `--submit` / `--sync` 带外审批闭环。

配套带外审批后端见 [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver)（计划迁入 `ArchivalEra/Einfacht-Approver`）：POSIX 以 `root` 运行，Windows 以 `SYSTEM` / 管理员运行并将 `%ProgramData%\einfacht-approver\{config,state}` 用 `icacls` 锁定为 **NTFS** 私有 ACL（`--harden-win-acl`）；运行期仅依赖未修改、未随仓打包的 `cryptography`（可选静检：`ruff`、`mypy`）。

## 仓库文件地图

- **核心载体与入口**：[STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **唯一操作规范**：[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md) · **运行示范**：[examples/README.md](examples/README.md) · **语言包**：[docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **外部 PR 协作者**：提交 PR 时请同批将作者邮箱加入 [reflect-local/authors.py](reflect-local/authors.py) 的 `ALLOW`（仅属本仓，不会装入消费仓）；[secrets.json](secrets.json) 仅记录扫描路径与豁免理由，不含任何凭证。

## 开源协议

[MPL-2.0](LICENSE)
