# 65: 彻底下线 v1 `upstream_release_pub`、`upstream_pq_pub`、`SUITE.sig` 与 `--release`

**What to build:** 完全移除 v1 上游 Ed25519/ML-DSA 发版路线与遗留无用封装，不留双轨死代码：从 `zreflect/trust_core.py`、`zreflect/trust.py`、`zreflect/facts.py` 与 `ANCHORS.json`（含 `--init` / `--migrate` / `facts.measure`）清除 `upstream_release_pub`、`upstream_pq_pub`、`verify_suite_sig`、`SUITE.sig`、`_cmd_release`（`--release`）及 `EINFACHT_UPSTREAM_PUB` / `EINFACHT_UPSTREAM_PQ_PUB`；删除过时的 `zreflect/SUITE.sig` 并适配 `reflect-local/check_skill_sync.py` 与 `Q51` 闭环处理。

**Blocked by:** Q64

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,sys; sys.path.insert(0,'zreflect'); import trust,trust_core; tc=pathlib.Path('zreflect/trust_core.py').read_text(encoding='utf-8'); tr=pathlib.Path('zreflect/trust.py').read_text(encoding='utf-8'); ok=(not hasattr(trust_core,'verify_suite_sig') and not hasattr(trust,'_cmd_release') and 'upstream_release_pub' not in tc and 'upstream_release_pub' not in tr and not pathlib.Path('zreflect/SUITE.sig').exists()); sys.exit(0 if ok else 1)" -- rc=0 => all v1 upstream_release_pub, verify_suite_sig, --release, and SUITE.sig artifacts are retired; rc!=0 => v1 upstream release code still exists
