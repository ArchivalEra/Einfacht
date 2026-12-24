```json
{
  "status": "ready-for-human",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q84.py"
        ]
      }
    ],
    "on_zero": "legacy question dual-read regexes retired from doc.py after consumer migration window closed",
    "on_nonzero": "legacy markdown question parser regexes still present"
  }
}
```

# 84: 收尾——关闭问题单旧格式双读窗口并评估移除 `_is_parser_reanchor_exempt`

**What to build:** 在 Q82 的结构化 JSON 头上线并经消费方仓库完成迁移后，收口过渡期兼容债务：
1. **确认双读窗口关闭条件**：确认所有受管消费方仓库的 `questions/*.md` 与 `ANCHORS.json` 均已迁至第 0 字节定界 JSON 头及 canonical `settling` 快照，不再存在旧 `**Settling:**` 题单或旧快照。
2. **移除旧格式分流双读路径**：清理 Q82 保留的旧 Markdown 字段解析兼容分支、`parse_local_rules` 的旧 `principles.json` `"cmd"` 双读分支、`facts.py` 对外部旧 `"cmd"` 测量插件的过渡路径（待消费方迁完后），并从 `zreflect/doc.py` 彻底移除 `_FIELD_HDR_RE`、`_FIELD_STOP_RE`、`OUTCOME_SEP` 等旧字段/分隔符正则。
3. **单独评估 `_is_parser_reanchor_exempt` 去留**：`zreflect/trust_core.py` 的 `_is_parser_reanchor_exempt`（及 `trust.parser_drift_upgrade_reanchor` 自测）属于 anchor 授权豁免而非解析正则。在双读窗口关闭且存量 anchor 全量重锚完成后，由维护者明确裁决移除或写明继续保留的新不变式边界（例如仅用于未来结构化 schema 规范化升级）。

**Blocked by:** [questions/82-structured-question-header-and-run-steps.md](82-structured-question-header-and-run-steps.md)
