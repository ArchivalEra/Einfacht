# 71: 折叠 v2 遗留透传与重复中间层（守住 ruff C901 <= 8）

**What to build:** 在不触碰 `ruff.toml` `max-complexity = 8` 预算（保留 `_try_attest_bundle_lock`、`_eval_*`、`_parse_json_lines` 等结构化拆分函数）的前提下，删掉确认多余的中转层与重复读取：（1）`zreflect/trust_core.py` 移除 `eval_anchors_integrity` → `_eval_suite_switch_anchor` / `_eval_key_rotation` → `anchor_keys_digest` 四层无意义透传参数 `default_upstream_repo`，并将单处调用的 `_verify_sig` 内联进 `verify_receipt`；（2）`zreflect/trust.py` 将单调链 `pinned_upstream_repo` 合并入 `pinned_upstream_contract(root=None, seal_d=None)` 并在 `_build_anchors` 传入 `seal_d`（消除 1 次构造连读 3 次 `SEAL.json`），去掉 `_verify_seal_attestation` 内的 `_wrap` + `lambda` 闭包套娃，消除 `_switch_diff_summary` 与 `build_requests` / `verify_suite_switch` 中对 `suite_switch_pairs` 的重复计算，并将单处调用的 `_switch_direction` 内联进 `compat_report`；（3）`zreflect/facts.py` 删掉已被同函数 `import doc` 重复的单行包装 `_doc()`。

**Blocked by:** Q70

**Status:** ready-for-agent

**Settling:** python3 -c "import inspect,sys; sys.path.insert(0,'zreflect'); import facts,trust,trust_core; ok=(not hasattr(trust,'pinned_upstream_repo') and not hasattr(trust,'_switch_diff_summary') and not hasattr(trust,'_switch_direction') and not hasattr(trust_core,'_verify_sig') and not hasattr(facts,'_doc') and 'default_upstream_repo' not in inspect.signature(trust_core.eval_anchors_integrity).parameters and 'default_upstream_repo' not in inspect.signature(trust_core.anchor_keys_digest).parameters); sys.exit(0 if ok else 1)" -- rc=0 => redundant pass-throughs and single-use wrapper layers collapsed while keeping C901 within budget; rc!=0 => redundant middle-layer wrappers still present
