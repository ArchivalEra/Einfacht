```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q85.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_arch.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_contracts.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_deadcode.py",
          "--selftest"
        ]
      }
    ],
    "on_zero": "check_arch, check_contracts, check_deadcode, ruff TID251/TID253, forbid-run-steps-timeout rule, examples, and impact scopes all landed and green",
    "on_nonzero": "missing pluggable gate, rule, example, or impact scoping regression"
  }
}
```

# 85: 面向大型重包袱仓库的可插拔架构边界、调用点契约与增量死代码闸门

**Context:** Einfacht 的核心目标仓库是像 Octave 那样历史包袱重、分层复杂、间接依赖与构建极其难办的大型工程，而不是自身 30 个文件的便携套件。现有 [zreflect/check_layers.py](../zreflect/check_layers.py)（纯 Python `ast`）只覆盖单文件、顶层、无默认参数透传和同模块单次调用私有薄壳，且不扫 `reflect-local/`；它无法发现本次真实 CI 超时事故的根因（`check_facts_replay.py` 显式传 `timeout=seconds` 静默绕过 `gate.py` 进程内快路径、两套缓存键 `CMD|`/`ARGV|` 分裂），也无法扛住大仓的间接依赖链、重导出、延迟 `import` 与跨模块单调用点包装。

Einfacht 的两大优势正好解开“重型引擎”与“便携/快速交付”的矛盾：
1. **闸门可显式关闭（`OFF:` + `REFLECT_OFF_GATES` + `ANCHORS.json`）**：小仓或未装引擎的机器显式打印 `OFF:`（绝不静默假绿），重仓按需开启；
2. **`impact` 裁剪执行面**：每道重闸门必须声明精确的 `knobs` 与 `scopes`，配合引擎自身的增量/文件级过滤，把日常 commit 交付时间压下来。

**What to build:**
1. **诚实收缩并保留 `check_layers.py`**：定位为零依赖保底闸门（单文件原样透传/私有单调用薄壳），不再宣称覆盖大仓架构分层与跨模块中转治理；在文档与说明中写清覆盖边界。
2. **补充零依赖 `Ruff` 规则**：在 [ruff.toml](../ruff.toml) 启用 `TID251`–`TID255`（禁止 API、顶层/延迟 import 纪律），无需新增外部依赖。
3. **新增三道可插拔闸门**（与 `check_lint.py` 调 `ruff` 同构：统一 `rc=0/1/2` 契约、缺引擎显式 `OFF:`、单一产地策略文件、配套 `--selftest` 与 `examples/` 示范、精确 `knobs`/`scopes` 接入 `impact.py`）：
   - **`check_arch.py`（默认引擎 `import-linter` / `grimp`，BSD-2）**：全量 import 图（含间接链、函数内延迟 `import`、`layers` / `forbidden` / `private_modules`）；仅在源码依赖相关路径或 `.importlinter` 变更时触发；大仓存量债支持带理由豁免。
   - **`check_contracts.py`（默认引擎 `Opengrep` 原生 CLI，LGPL-2.1 仅子进程调用、不引入其归档规则库；可选快轨 `ast-grep`）**：
     - 规则单一产地（仓内自维护 YAML），**首批必落两条**：① 禁止 `run_steps(...)` 显式传入 `timeout=` 绕过默认快路径；② 单/双行薄包装与跨文件入度 `0/1`（基于 `dump-interfile-graph`）；
     - 分层与 `impact` 对接：commit 快轨仅扫变更文件，重轨（跨文件入度图）在结构/导出变更或 CI / `act` 全量时执行。
   - **`check_deadcode.py`（默认引擎 `Skylos`，Apache-2.0）**：增量模式 `done --base <ref>`，只拦截本次变更引入的 0 引用/失活/仅测试调用符号，避免被大仓十年存量淹没。
4. **多语言重仓扩展位（接口预留）**：闸门封装协议不绑死 Python-only，为后续按语言插拔编译器级工具（如 JS/TS `dependency-cruiser` / `knip`、Java `ArchUnit`、Rust `cargo-modules`、Go `arch-go`）保持一致的 `rc=0/1/2` + `OFF:` + `impact` 契约。

**Verification criteria (when ready to implement):**
- 每道新闸门必须提供正反自测与 `examples/` 临时仓真 CLI 示范，并证明缺引擎时输出 `OFF:`（受 `ANCHORS.json` / `REFLECT_OFF_GATES` 约束）而非静默通过；
- `check_contracts.py` 的 `forbid-run-steps-timeout` 规则必须能精准判红 `6db8374` 之前 `check_facts_replay.py` 的 `gate.run_steps(steps, timeout=seconds, cached=True)` 回归；
- `impact.affected_plan` 对无关文档改动（如 `README.md`）不得触发重闸门，对规则/策略文件改动只触发对应闸门；
- 如修改 `zreflect/` 核心，按流程走 `trust.py --reseal` 与 Approver 审批收据。

**Blocked by:** None (can start immediately; references 2026-12 tool survey: `import-linter` v2.17, `Opengrep` v2.2.0, `Skylos` v5.12.1, `Ruff` v0.17.8, `ast-grep` 0.51.x, `tach` v0.35.3)
