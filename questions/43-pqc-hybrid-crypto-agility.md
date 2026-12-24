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
          "zreflect/trust_core.py",
          "--selftest"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/trust.py",
          "--selftest"
        ]
      }
    ],
    "on_zero": "PQC hybrid signing & multi-algorithm verification pass lint and selftests",
    "on_nonzero": "Q43 incomplete or regression"
  }
}
```

# 43: `cryptography` 多算法兼容与后量子混合双签（`Ed25519 + ML-DSA`）

**What to build:** 基于项目唯一依赖 `cryptography`（`50.0.1` + `OpenSSL 3.5.8` 已原生内置 `mldsa` / `Ed448` / `ECDSA` / `Ed25519`），在不引入任何新依赖、不破坏现有纯 `Ed25519` 仓库的前提下，完成多算法与抗量子混合双签兼容：
1. **`zreflect/trust_core.py`**：
   - `canonical_payload` 改为剔除 `{"sig", "pq_sig"}`，避免混合签名字段污染待签载荷；
   - `verify_receipt` / `verify_suite_sig` 在存在 `pq_pub` 时同时校验 `sig` 与 `pq_sig`（双签均通过才放行；缺少 PQC 后端时明确报 `approval.crypto_unavailable`）。
2. **`zreflect/trust.py`**：
   - 验签器扩展为支持 `Ed25519`、`Ed448`、`ECDSA`（SHA-256）及 `MLDSA44/65/87` PEM 公钥；
   - `ANCHORS.json` 支持可选 `pq_pub`；`--keygen` 支持可选 `--pq` 一键生成 `Ed25519 + ML-DSA-65` 混合密钥对。
3. **`Einfacht-approve-individual/approver/crypto.py`**：
   - `load_or_create_keypair` 与 `sign_receipt` 支持加载/签发多种 PEM 私钥及可选 `pq_signing_key.pem`（混合模式下同时输出 `sig` 与 `pq_sig`）。

**Blocked by:** None
