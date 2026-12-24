```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "-m",
          "ruff",
          "check",
          "."
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_layers.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_layers.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/examples.py",
          "check_layers"
        ]
      }
    ],
    "on_zero": "no_middle_layers gate, example, and suite scan pass",
    "on_nonzero": "Q45 incomplete or middle-layer regression"
  }
}
```

# 45: 官方套件禁用中间层门禁与 `no_middle_layers` 原则

**What to build:** 鉴于 `ruff`（`0.17.6`）仅提供 `PLW0108`（`unnecessary-lambda`），没有对普通 `def` 转发壳/单用中间层包装函数的静态检查，新增官方套件结构门禁 `zreflect/check_layers.py` 并立入 `zreflect/doc.py` `RULES`（`no_middle_layers`），清零套件内现存纯转发壳（`check_questions._replay_depth`、`check_stale.scanned_docs`、`trust.ed25519_verify` 函数壳改直绑别名），确保调用方与最终执行函数之间不允许无实质职责的中间层。

**Blocked by:** None
