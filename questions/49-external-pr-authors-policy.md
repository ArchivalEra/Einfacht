```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q49.py"
        ]
      },
      {
        "argv": [
          "{python}",
          "zreflect/check_readme_sync.py"
        ]
      }
    ],
    "on_zero": "external PRs adding contributor email to authors.py ALLOW pass while unapproved external commits remain blocked, and trilingual READMEs document the workflow",
    "on_nonzero": "authors policy, Settling, or trilingual README docs fail"
  }
}
```

# 49: 裁决并调整开源 PR 下的 `reflect-local/authors.py` 提交者校验策略

**What to build:** 维护者裁定采用显式白名单签批策略（方案 B）：保留 [reflect-local/authors.py](../reflect-local/authors.py) `ALLOW` 白名单拦截未知 AI/匿名提交，不单独放开 `pull_request` 豁免；外部贡献者提交 PR 时须在同次 PR 中将自身邮箱一并加入 `reflect-local/authors.py` 的 `ALLOW` 列表（受 `ANCHORS.json` `local_scripts` 保护，由维护者在审阅合入时签批放行）。在三语 README 补充该协作说明（消费仓模板已默认隔离 `authors.py`）。

**Blocked by:** None
