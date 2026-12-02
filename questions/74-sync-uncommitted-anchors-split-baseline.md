# 74: 消除 --submit 与 --sync 在工作区 ANCHORS.json 未提交时的基线裂脑（零 fallback）

**What to build:** 修复 `zreflect/trust.py` 中当工作区 `ANCHORS.json` 已通过早期 `--sync` 更新至 `mid_sha`（尚未 `git commit`）、之后又继续修改受控文件并重新 `--submit`（基于 `HEAD:ANCHORS.json` 生成 `HEAD_sha -> final_sha` 回执）时，再次 `--sync` 必定撞 `approval.hash_mismatch` 的基线裂脑问题（如 Q67 审批 `#236` 后改题再批 `#239` 的真实踩坑）：`_auto_sync_for_probs` 以 `HEAD:ANCHORS.json` 构单，而 `_run_anchor_gate` / `_sync_settled` 却拿尚未提交的 `working ANCHORS.json` 当第二跳 `prev_sha256`。改造必须在保持 `eval_anchors_integrity` 与 `verify_pr_base` 严格 fail-closed、零任何 `prev_sha256` fallback 的前提下：**仅当** `_check_integrity(head_anc, working_anc)` 先行全绿通过（证明工作区 `ANCHORS.json` 的中间改动本身持有合法未吊销签名、未被手工篡改）时，允许 `_sync_settled` 按 `HEAD:ANCHORS.json -> 当前磁盘状态` 完成收敛（并在 `trust._cases()` 新增覆盖正常收敛 + 篡改拒绝的 `split_baseline` 自检用例）。

**Blocked by:** Q72, Q73

**Status:** ready-for-agent

**Settling:** python3 -c "import sys; sys.path.insert(0,'zreflect'); import trust; cases=dict(trust._cases()); fn=next((v for k,v in cases.items() if 'split_baseline' in k or 'uncommitted_anchors' in k),None); sys.exit(0 if callable(fn) and fn() else 1)" -- rc=0 => split uncommitted ANCHORS.json baseline between --submit and --sync converges cleanly without fallback and passes selftest; rc!=0 => uncommitted ANCHORS.json split baseline remains unhandled or fails selftest
