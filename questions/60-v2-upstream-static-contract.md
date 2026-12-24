```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q60.py"
        ]
      }
    ],
    "on_zero": "v2 static contract model and default constants exist in trust_core",
    "on_nonzero": "v2 static contract model not yet defined"
  }
}
```

# 60: 定义 v2 上游静态契约模型与默认锚点常量

**What to build:** 在 `zreflect/trust_core.py` 中为 v2 上游发版契约引入纯数据字段与常量：`DEFAULT_UPSTREAM_WORKFLOW`（默认 `ArchivalEra/Einfacht/.github/workflows/attest-suite.yml`）、`DEFAULT_UPSTREAM_REF`（默认 `refs/heads/main`，满足 Beta 期每日高频推进）、`ATTEST_BUNDLE_NAME = "SUITE.sig.jsonl"`，以及读取与规范化 `(upstream_repo, upstream_workflow, upstream_ref)` 的 `upstream_static_contract(anchors, ...)`。

**Blocked by:** None
