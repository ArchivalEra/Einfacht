# 52: 定义不可委派的套件切版回执契约（`suite.switch`）

**What to build:** 在 `zreflect/trust_core.py` 中定义 `SUITE_SWITCH_ACTION = "suite.switch"` 与规范摘要函数 `suite_switch_digest(upstream_repo, suite_seq, tree_sha256)`，用于精确绑定切换前后的 `(upstream_repo, suite_seq, suite_tree_sha256)`；并在 `_verify_envelope_meta` 中拒绝携带 `delegation_id` 的 `suite.switch` 回执（与 `key.rotate`、`suite.release` 同级禁委派）。

**Blocked by:** None

**Status:** ready-for-agent

**Settling:** python3 -c "import sys; sys.path.insert(0,'zreflect'); import trust_core; sys.exit(0 if getattr(trust_core, 'SUITE_SWITCH_ACTION', None) == 'suite.switch' else 1)" -- rc=0 => suite.switch action contract is defined; rc!=0 => suite.switch contract not yet implemented
