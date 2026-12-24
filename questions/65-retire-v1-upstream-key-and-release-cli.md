```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q65.py"
        ]
      }
    ],
    "on_zero": "all v1 upstream_release_pub, verify_suite_sig, --release, and SUITE.sig artifacts are retired",
    "on_nonzero": "v1 upstream release code still exists"
  }
}
```

# 65: 彻底下线 v1 `upstream_release_pub`、`upstream_pq_pub`、`SUITE.sig` 与 `--release`

**What to build:** 完全移除 v1 上游 Ed25519/ML-DSA 发版路线与遗留无用封装，不留双轨死代码：从 `zreflect/trust_core.py`、`zreflect/trust.py`、`zreflect/facts.py` 与 `ANCHORS.json`（含 `--init` / `--migrate` / `facts.measure`）清除 `upstream_release_pub`、`upstream_pq_pub`、`verify_suite_sig`、`SUITE.sig`、`_cmd_release`（`--release`）及 `EINFACHT_UPSTREAM_PUB` / `EINFACHT_UPSTREAM_PQ_PUB`；删除过时的 `zreflect/SUITE.sig` 并适配 `reflect-local/check_skill_sync.py` 与 `Q51` 闭环处理。

**Blocked by:** Q64
