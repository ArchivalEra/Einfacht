```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q50.py"
        ]
      }
    ],
    "on_zero": "gates.yml verifies pull_request anchors and seal diff against github.base_ref",
    "on_nonzero": "CI lacks base_ref baseline verification"
  }
}
```

# 50: 为 CI `pull_request` 补齐基于 `base_ref` 的 `ANCHORS.json` 与 `SEAL.json` 防篡改校验

**What to build:** `.github/workflows/gates.yml` 在 `pull_request` 事件下检出的是 PR merge commit，导致 `trust.py` 内的 `_baseline_anchors` 与 `_head_seal_file_sha` 实际上是在拿 PR 自身和 PR 自身对比；若外部 PR 修改 `ANCHORS.json`（如关掉 `lock_core`）或以 `bump_seq=False` 改写 `SEAL.json`，CI 里的 `--verify-seal` 会放行。在 `gates.yml`（及可复用的校验函数）中为 `pull_request` 增加针对 `origin/${{ github.base_ref }}` 的基线比对，拒绝未经维护者授权修改 `ANCHORS.json` 或回退/平号篡改 `zreflect/SEAL.json` 的 PR。

**Blocked by:** None
