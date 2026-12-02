# <img src="icon.svg" width="28" height="28" alt=""> Einfacht

[![gates](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/gates.yml)
[![readme-sync](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml/badge.svg)](https://github.com/ArchivalEra/Einfacht/actions/workflows/readme-sync.yml)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![checked by mypy](https://img.shields.io/badge/checked_by-mypy-2A6DB2)](https://mypy-lang.org/)
![python](https://img.shields.io/badge/python-3.11+-3776AB)
![license](https://img.shields.io/github/license/ArchivalEra/Einfacht)

**MPL-2.0（零业务传染）：** 文件级弱开源协议仅约束你修改并对外再分发的 `zreflect/` 原文件。消费仓的业务代码以及写在 `reflect-local/` 下的自定义钩子、采集器与闸门，即使已通过 SHA256 锚定进 `ANCHORS.json`，也依然完全私有、零传染。

**语言：** [English](README.md) · **简体中文**（`README.zh.md`） · [Deutsch](README.de.md)

## 它防什么

仓库里的 Coding Agent 只要拥有写权限，就能一边改代码一边改测试、把未实测的“全绿”数字手写进文档、放宽校验命令，甚至直接改写本地 git hook 架空门禁。只靠 `AGENTS.md` 文字规范或未封缄的检查脚本，拦不住能改检查器本身的 Agent。

Einfacht 把事实陈述与检验脚本同时锁进可复跑与密码学封缄里：
- **核心与钩子封缄**：`zreflect/`（`zreflect/SEAL.json`）与 `reflect-local/*.py`（`ANCHORS.json`）在本地只读验签，任何未经带外 **Ed25519**（或 **Ed25519 + ML-DSA-65** 混签）批准回执的篡改都会被当场拦截。
- **命令与数字每次提交真跑**：`STATE.md` 与 `PRINCIPLES.md` 均由机器渲染；每次提交会逐字复跑 `FACTS.json` 与 `PRINCIPLES.md` 中的每条命令（`check_facts`、`check_facts_replay`），并拒绝无保护裸管道（`|`）静默吞错。
- **先能红才算闸门**：每道闸门自带红绿自证 `--selftest`（`★`），`harness.py` 会直接拒绝一条无法变红的常绿检查。

当 Agent 试图往 `STATE.md` 手写未测数字并顺手改动 `reflect-local/hook.py` 时，本地拦截输出如下：

```text
$ python3 zreflect/check_facts.py
Facts gate: 2 problem(s)
  · STATE.md:10 is hand-written: Measured coverage: 99% (all clean). -- both measured documents render everything; rules belong in the RULES table, and a one-off decision belongs to the commit message
  · out-of-band Ed25519 approval receipt required for seal.core on reflect-local/hook.py
```

当 Agent 试图把 `PRINCIPLES.md` 里的判定命令偷换成空过指令时，本地拦截输出如下：

```text
$ python3 zreflect/check_facts_replay.py
Replay gate: 1 problem(s)
  · out-of-band Ed25519 approval receipt required for principles.edit on PRINCIPLES.md
```

仓库内各文档的职责与对应判据如下：

| 载体 | 存放内容 | 判据来源 |
|---|---|---|
| `STATE.md` | 实测数字引用（`[[key]]`） | 由 `FACTS.json` 渲染；`facts.py --check` 逐字节比对 |
| `PRINCIPLES.md` | 设计规则表（一句话 + 一条命令） | `check_facts_replay.py` 每次提交逐字复跑全部命令 |
| `questions/` | 待办悬案与架构裁决 | `check_questions.py` 复跑每条可执行的 `Settling:` 命令 |
| `HISTORY.md` | 来历与历史说明 | `check_history.py` 校验存在性并保证其不进入任何扫描面 |
| `AGENTS.md` | 本仓协作者路由说明 | 纯路由文本（不得包含未测数字断言） |

## 快速开始

本 README 是面向人类的唯一说明书。若需让 Coding Agent 接管消费仓里的日常操作，请直接让它读取 [skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)。

**Level 1 —— 本地可验证基线（无需外部审批服务端）：**

```bash
cp -r <suite>/zreflect <suite>/ruff.toml <你的仓>/
cd <你的仓>
python3 zreflect/facts.py --init        # 生成骨架文档、ANCHORS.json 与干净的 reflect-local/hook.py（不覆盖已有文件）
python3 zreflect/facts.py               # 首次采集指标 -> FACTS.json
python3 zreflect/facts.py --render-doc  # 渲染 STATE.md 与 PRINCIPLES.md
python3 reflect-local/hook.py --chain   # 链入已有 .git/hooks/
python3 zreflect/registry.py --run commit
```

需要自定义指标采集模块 `REFLECT_MEASURE_MODULE`、README 名单或可选开关时，在仓库根目录放置 `knobs.json`：

```json
{
  "REFLECT_MEASURE_MODULE": "measure_app"
}
```

业务自定义的闸门（`check_*.py`，声明 `GATE = meta(..., scopes=...)`）与指标采集器（`measure_*.py`）均放在 `reflect-local/` 下，无需改动上游套件。

**Level 2 —— 完整带外审批闭环（`Einfacht-Approver` + 自主换钥）：**

`zreflect/trust.py` 出厂内置了作者本机测试公钥 `PINNED_APPROVER_PUB`。外部接入方部署时需自行启动配套的带外审批控制面 [PlumHelper/Einfacht-Approver](https://github.com/PlumHelper/Einfacht-Approver)（MPL-2.0；计划迁入 `ArchivalEra/Einfacht-Approver`），并使用 `--keygen`（或 `--keygen --pq` 生成 Ed25519 + ML-DSA-65 双密钥）替换为你自己的密钥对：

```bash
python3 zreflect/trust.py --keygen /etc/einfacht-approver
# 1) 将 signing_key.pem 设为仅属主可读并留在带外审批主机上
# 2) 将 signing_pub.pem 只读暴露在 /etc/einfacht-approver/signing_pub.pem（POSIX）
#    或 %ProgramData%\einfacht-approver\signing_pub.pem（Windows），也可通过 EINFACHT_APPROVER_PUB 传入
python3 zreflect/trust.py --init        # 若未运行过 facts.py --init，用于单独初始化 ANCHORS.json
```

**Windows 部署与 NTFS ACL 权限隔离：** 在 Windows 上请以 `SYSTEM` 或管理员身份运行 `Einfacht-Approver`，将配置与状态放在 `%ProgramData%\einfacht-approver\{config,state}`，并运行 `einfacht-approver --harden-win-acl` 通过语言中立 SID 的 `icacls` 强制 NTFS ACL 隔离（关闭继承并仅保留 `SYSTEM` 与 `BUILTIN\Administrators`，清除 `OWNER RIGHTS` 与 `Users` 访问）；同时只读公开 `%ProgramData%\einfacht-approver\signing_pub.pem` 供低权限 Agent 进程离线验签（由 `trust.default_system_pub_dir()` 自动定位）。

**CI 实测支持矩阵：** `Einfacht`（`gates` + `attest-suite`）与 `Einfacht-Approver`（`EINFACHT_ROOT` 联调 + 实机 Windows `icacls` NTFS ACL 自测）均在 `ubuntu-latest` 与 `windows-latest` × Python `3.11 / 3.12 / 3.13` 全绿通过。

此后每当改动触及 `knobs.json`、`reflect-local/*.py`、`PRINCIPLES.md`、`questions/` 或策略 JSON 时，本地门禁仅做只读校验并直接拒绝，直至你执行 `python3 zreflect/trust.py --submit`（提交到 `EINFACHT_APPROVER_URL`）、在审批 Web UI 放行，再运行 `python3 zreflect/trust.py --sync` 同步回执。

已有消费仓切版升级时，切勿手工拷贝覆盖，直接执行 `python3 zreflect/trust.py --upgrade <Einfacht路径>`（可先用 `--check-upgrade <路径>` 做无历史现态兼容检查与 `retired` Hint 提示）。同源同分支顺向升级自动凭 GitHub Actions OIDC 证明校验 `zreflect/SEAL.json`（`gh attestation verify`，优先离线 `SUITE.sig.jsonl` 或联网校验，绑定 `upstream_workflow` 与默认 `refs/heads/main` 的 `upstream_ref`）；任意降级或跨源/跨分支切换（`upstream_repo` / `upstream_workflow` / `upstream_ref` 变更）需消费仓 Owner 签批 `suite.switch` 回执（若同时轮换本地审批密钥则协同 `key.rotate`），随后临时目录原子替换 `zreflect/` + `ruff.toml`、支持回滚并保留 `reflect-local/`。

**运行期依赖：** 除 Python 标准库外，套件运行期唯一第三方依赖为未修改、未随仓打包的 `cryptography`（`Apache-2.0 OR BSD-3-Clause`，仅由 `zreflect/trust.py` 用于验签与 `--keygen` 生钥）；可选静检工具为 `ruff`（`check_lint.py`）与 `mypy`。

## 什么时候跑什么

```text
开工前       facts.py --check                   校验渲染文档与台账/锚点一致
             registry.py --run start-of-work    检查注释体积、HISTORY.md 边界与 doctor.py
提交时       reflect-local/hook.py commit       依次执行 commit 与 start-of-work 两个相位
             registry.py --run commit [--all]   按影响范围（或全量）执行 commit 闸门，禁止静默 OFF
推送时(CI)   GitHub Actions 工作流              Python 3.11-3.13 矩阵下跑 --all 闸门，
                                                并覆盖 ruff、mypy、examples 与三语 harness
```

如需手动按声明目标探测服务或端口活性，可直接运行 `python3 zreflect/doctor.py --probe`。

## 为什么闸门要先能红才值得信

每道闸门都内置红绿测试 `--selftest`（`★`）。`python3 zreflect/harness.py` 会在当前 `REFLECT_LANG` 下执行全部自证（并额外以 `REFLECT_LANG=""` 做零语言端到端检查；CI 则遍历 `en`、`zh`、`de` 三语），还会把全部载体路径环境变量覆写为非默认名、在临时仓库里重跑所有闸门以拒绝硬编码路径；任何无法被证伪（不能红）的检查都会被拒绝。每一条报错都必须指明具体文件与问题码，不允许含糊带过。

## 核心闸门准入线与退役规则

`zreflect/` 核心目录只保留不可再压缩的跨文件基础原语：台账对账（`check_facts`）、命令复跑（`check_facts_replay`）、AST 边界检查（`check_snapshots`、`check_layers`、`check_i18n`、`check_explain`）、悬案结算（`check_questions`）以及封缄与信任校验（`trust`、`trust_core`）。

具体业务规范一律收口到 `PRINCIPLES.md`（`reflect-local/principles.json`）或消费仓自己的 `reflect-local/check_*.py`，不再往 `zreflect/` 堆砌专有检查器。上游已退役的旧核心闸门或旋钮（`check_right`、`check_retractions`、`check_instruments`）在执行 `trust.py --check-upgrade` / `--upgrade` 时会对已移除门禁与 `stale_off_gates` 输出非阻断 Hint（对 `knobs.json` 里残留的已退役旋钮给出清理提示），配置在 `REFLECT_RETIRED` 中的退役名由 `check_stale.py` 拦截，规则变迁记录在 [HISTORY.md](HISTORY.md)。

## 仓库文件地图

- **核心活文档与协作者入口**：[STATE.md](STATE.md) · [PRINCIPLES.md](PRINCIPLES.md) · [HISTORY.md](HISTORY.md) · [questions/](questions/) · [AGENTS.md](AGENTS.md)
- **可运行示范（覆盖全部闸门与核心模块）**：[examples/README.md](examples/README.md)（`python3 zreflect/examples.py --all`）
- **三语语言包（`en` / `zh` / `de`）**：[docs/LANG-PACK-GLOSSARY.md](docs/LANG-PACK-GLOSSARY.md)
- **Agent 操作契约**：[skills/einfacht/SKILL.md](skills/einfacht/SKILL.md)
- **`secrets.json`**：明文秘密扫描路径清单与显式豁免理由配置 —— 本身**不含任何密钥或凭证**。
- **外部 PR（`reflect-local/authors.py`）**：提交外部 PR 时请一并将作者/提交邮箱加入 [reflect-local/authors.py](reflect-local/authors.py) 的 `ALLOW` 列表（受 `ANCHORS.json` 保护，由维护者审阅签批放行）；该脚本仅属本仓本地规则，不会装入消费仓。

## 许可协议

MPL-2.0
