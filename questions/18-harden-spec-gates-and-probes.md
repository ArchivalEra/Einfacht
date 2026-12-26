```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q18.py"
        ]
      }
    ],
    "on_zero": "retained spec gate and probe invariants hold (check_secrets + doctor)",
    "on_nonzero": "check_secrets or doctor invariant regression"
  }
}
```

# 18: 保留 Spec 闸门与探针契约（`check_secrets` / `doctor`）

**What to build:** 保留 `check_secrets.py` 与 `doctor.py` 的核心安全/探针不变量（去掉 `harness.py` 已强制覆盖的 `--selftest` 冗余复读）：
- `check_secrets.py`：拒绝把孤立词 `"secret"` / `"password"` / `"token"` 视为占位符放行，并强制豁免条目携带 `reason`。
- `doctor.py`：拒绝非 `http://` / `https://` URL，`_docker_shape_problems` 接受精简结构且 `_docker_probe` 报告非零退出码/错误输出。

> 说明：原题单涉及的 `check_ab`、`check_invariants`、`check_locks`、`check_pins`、`check_world` 已在 Q88 退役；`check_instruments` 已于更早期退役。

**Blocked by:** None
