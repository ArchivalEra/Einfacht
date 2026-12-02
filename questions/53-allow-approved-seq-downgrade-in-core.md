# 53: 允许经 `suite.switch` 授权的非单调 `suite_seq` 迁移与锚点校验

**What to build:** 解除 `zreflect/trust_core.py`（`migrate_anchors(..., allow_switch=False)`、`_anchors_seq_probs`、`eval_anchors_integrity`）对 `suite_seq` 单调递增的死锁：当具备由旧 `HEAD:ANCHORS.json["approver_pub"]`（及旧 `pq_pub`）签批的合法 `suite.switch` 回执（或显式 `allow_switch=True` 迁移调用）时，允许任意升降级（如 `seq=19 -> seq=2`、`seq=2 -> seq=3`）；未经授权的 `suite_seq` 下降仍保持拒绝（`approval.receipt_required` / `trust.suite_downgrade`）。

**Blocked by:** Q52

**Status:** ready-for-agent

**Settling:** python3 -c "import inspect,sys; sys.path.insert(0,'zreflect'); import trust_core; fn=getattr(trust_core,'migrate_anchors',None); sys.exit(1 if not fn or 'allow_switch' not in inspect.signature(fn).parameters else (0 if (lambda r: not r[1] and r[0] and r[0]['suite_seq']==2)(fn({'schema':2,'repo':'o/r','approver_pub':'P','suite_seq':19,'suite_tree_sha256':'a'}, suite_seq=2, suite_tree_sha='b', allow_switch=True)) else 1))" -- rc=0 => migrate_anchors permits authorized non-monotonic suite_seq switches (19 -> 2); rc!=0 => monotonic suite_seq constraint still blocks switching
