```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "python3",
          "reflect-local/settlers/q51.py"
        ]
      }
    ]
  }
}
```

# 51: 正式发版前重签 `zreflect/SEAL.json` 与配套 `zreflect/SUITE.sig`

**What to build:** 消除当前 `zreflect/SUITE.sig`（仍签名 `suite_seq=24` / `1f4553cf...`）与最新 `zreflect/SEAL.json`（`suite_seq=24` / `06fe8a33...`）的摘要脱节问题，确保消费仓 `trust.py --upgrade` 与 `_check_upgrade_lock` 验签一致通过：在 Q46 与 Q48 完成后，按递增 `suite_seq` 重封 `zreflect/SEAL.json` 并执行 `python3 zreflect/trust.py --release` 签发最新 `zreflect/SUITE.sig`。

**Blocked by:** Q46, Q48
