# 69: 审计 `.github/workflows/gates.yml` 与全套门禁的 v2 收口验收

**What to build:** 审计 `.github/workflows/gates.yml`（Linux + Windows 矩阵下的 `gh` 可用性与 `--verify-seal` / `--verify-pr-base`）、`zreflect/check_layers.py`（零新增中转包装层）、`zreflect/knobs.py`（无幻影/孤儿旋钮）、`zreflect/FACTS.json` 与 `STATE.md`，并正式将已被 v2 取代的 `questions/51-reissue-suite-sig-for-v1.md` 标定收口。

**Blocked by:** Q63, Q64, Q65, Q67, Q68

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,sys; q51=pathlib.Path('questions/51-reissue-suite-sig-for-v1.md').read_text(encoding='utf-8').lower(); att=pathlib.Path('.github/workflows/attest-suite.yml').is_file(); legacy=pathlib.Path('zreflect/SUITE.sig').exists(); sys.exit(0 if att and not legacy and 'resolved' in q51 else 1)" -- rc=0 => v2 workflow exists, legacy SUITE.sig retired, and Q51 closed cleanly; rc!=0 => v2 finalization incomplete
