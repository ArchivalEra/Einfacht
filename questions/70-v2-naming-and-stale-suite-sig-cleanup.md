```json
{
  "status": "resolved",
  "settling": {
    "kind": "command",
    "steps": [
      {
        "argv": [
          "{python}",
          "reflect-local/settlers/q70.py"
        ]
      }
    ],
    "on_zero": "v2 OIDC naming, parameters, principles text, and selftest labels match SUITE.sig.jsonl contract cleanly",
    "on_nonzero": "stale v1 SUITE.sig names or misleading parameter names remain"
  }
}
```

# 70: 清理 v2 OIDC 相关过时命名、参数遮蔽与误导性标识

**What to build:** 统一清理 v2 OIDC 改造后的命名债：（1）`zreflect/trust.py` 清除遗留的 `_try_suite_sig_lock`（后续在 `--upgrade` 外移除运行时 bundle 验证时连同 `_try_attest_bundle_lock` 一并退场），`verify_suite_switch(dst_anc, ...)` 参数 `dst_anc` 改名为 `head_anc`（对齐 `suite_switch_pairs`），`verify_gh_attestation(seal_path, ...)` 参数改名为 `seal_file` 并移除过时的 `# noqa: FBT002`，`_verify_seal_attestation` 实际使用传入的 `bundle_path` 并将含糊缩写 `sdata/ctr/bd/bdata` 展开为清晰命名；（2）`zreflect/trust_core.py` 将自测标签 `"★ trust_core.seal_and_suite_sig"` 改为 `"★ trust_core.seal_and_attestation"`，并在 `trust.py` 跨模块调用点以公开辅助函数替代私有 `_parse_attest_entries` / `_eval_key_rotation`；（3）将 `reflect-local/principles.json`（同步渲染 `PRINCIPLES.md`）与 `reflect-local/check_skill_sync.py` docstring 中的遗留 `SUITE.sig` 文案更新为 `SUITE.sig.jsonl`（可选对齐常量 `SUITE_SIG_REL` -> `ATTEST_BUNDLE_REL`）；（4）若存在伴生仓库 `Einfacht-approve-individual/approver/store.py`，同步清理首行 docstring 中已废弃的 `and atomic suite_seq concurrency control`。

**Blocked by:** None
