```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q81.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_facts_replay.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/registry.py",
          "--run",
          "commit"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/harness.py"
        ]
      }
    ],
    "on_zero": "all 6 boundary principles registered in doc.RULES, rendered, and enforced cleanly via check_facts_replay",
    "on_nonzero": "missing principle rule or architectural regression detected"
  }
}
```

# 81: 将平台模块职责边界与单向分层防线写入 `doc.py` 原则表防止回归

**What to build:** 在前序边界收敛完毕后，于 [zreflect/doc.py](file:///mnt/hdd/zcode-projects/Einfacht/zreflect/doc.py) 的 `RULES` 表新增机器可判红的防回归原则，经 `facts.py --render-doc` 同步落盘到 [PRINCIPLES.md](file:///mnt/hdd/zcode-projects/Einfacht/PRINCIPLES.md)，确保每次 `check_facts_replay.py` 实时跑通：
1. **`pure_knobs_config`**：`knobs.py` 只负责旋钮注册与解析，严禁导入 `ast`；
2. **`pure_gate_platform`**：`gate.py` 只负责执行链与返回码契约，严禁导入 `ast`、`trust`、`doc` 或任何 `check_*` 模块；
3. **`dag_no_upward_imports`**：所有 `zreflect/` 非 `check_*` 模块严禁导入任何 `check_*` 门禁；
4. **`layer_dag_acyclic`**：核心平台模块生产路径严格遵守单向依赖分层 `knobs < i18n < gate < doc/trust_core/impact < registry/trust/next < facts`（排除 `_cases*`/`_selftest`/`__main__`）；
5. **`hook_not_a_gate`**：`reflect-local/hook.py` 不得声明 `GATE = meta(...)`；
6. **`gate_and_module_disjoint`**：每个核心文件至多声明 `GATE` 或 `MODULE` 其一，不得双重声明。

**Blocked by:** [questions/78-purify-layer0-to-layer2-seams.md](78-purify-layer0-to-layer2-seams.md), [questions/79-unify-question-parser-and-check-consumers.md](79-unify-question-parser-and-check-consumers.md), [questions/80-decompose-registry-facts-and-trust-boundaries.md](80-decompose-registry-facts-and-trust-boundaries.md)
