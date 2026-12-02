# 61: 锁死 v2 `upstream_workflow` / `upstream_ref` 锚点并扩展 `suite.switch` 摘要

**What to build:** 在 `zreflect/trust_core.py` 中将 `upstream_workflow` 与 `upstream_ref` 纳入 `suite_switch_digest`、`anchors_key_digest`、`migrate_anchors(..., allow_switch=...)` 与 `eval_anchors_integrity` 的篡改锁定边界；未经 `suite.switch` 回执签批不得在工作树中私自改写 `upstream_repo`、`upstream_workflow` 或 `upstream_ref`。

**Blocked by:** Q60

**Status:** ready-for-agent

**Settling:** python3 -c "import inspect,sys; sys.path.insert(0,'zreflect'); import trust_core; fn=getattr(trust_core,'suite_switch_digest',None); sig=inspect.signature(fn) if fn else None; sys.exit(0 if sig and 'upstream_workflow' in sig.parameters and 'upstream_ref' in sig.parameters else 1)" -- rc=0 => suite_switch_digest and anchor locks cover upstream_workflow and upstream_ref; rc!=0 => static contract fields not yet bound in switch digest
