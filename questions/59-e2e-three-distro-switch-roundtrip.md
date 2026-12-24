```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q59.py"
        ]
      }
    ],
    "on_zero": "E2E three-distro (19 -> 2 -> 3 -> 19) switch selftest is registered and passes",
    "on_nonzero": "three-distro switch selftest missing"
  }
}
```

# 59: 端到端三发行版往返切版自证（官方 `sig19` ↔ 版 A `sig2` ↔ 版 B `sig3`）

**What to build:** 在 `zreflect/trust.py` 增加端到端红绿自证用例（函数名与标签含 `three_distro`），使用真实 Ed25519 密钥模拟消费仓从「官方 `seq=19` -> 发行版 A `seq=2`（降级+换源）-> 发行版 B `seq=3`（换源）-> 官方 `seq=19`（回到上游）」完整往返：验证每一步的兼容 Hint 输出、无 `suite.switch` 批准时拒绝切版、有合法 `suite.switch`（+ `key.rotate`）与目标 `SUITE.sig` 时无需历史升级表即干净切换成功。

**Blocked by:** Q54, Q56
