# 68: 同步更新 i18n 语言包、三语 README 与 `SKILL.md` 至 v2 OIDC 契约

**What to build:** 更新 `zreflect/lang/{en,zh,de}.json`、`README.md`、`README.zh.md`、`README.de.md` 与 `skills/einfacht/SKILL.md`：清除 v1 `upstream_release_pub`、`--release` 与旧版 `SUITE.sig` 说明，补充 GitHub Actions OIDC 发版契约（`upstream_workflow`、`upstream_ref` 默认 `refs/heads/main`、`gh attestation verify`、`SUITE.sig.jsonl` 以及跨源/跨分支 `suite.switch` 操作流程）。

**Blocked by:** Q65, Q67

**Status:** ready-for-agent

**Settling:** python3 -c "import pathlib,re,sys; files=['README.md','README.zh.md','README.de.md','skills/einfacht/SKILL.md']; txt='\n'.join(pathlib.Path(f).read_text(encoding='utf-8') for f in files); bad=re.search(r'upstream_release_pub|--release|SUITE\.sig(?!\.jsonl)', txt); sys.exit(0 if 'gh attestation' in txt and 'upstream_workflow' in txt and not bad else 1)" -- rc=0 => trilingual READMEs and SKILL.md document v2 OIDC contract cleanly; rc!=0 => docs still mention retired v1 release flow or lack v2 OIDC docs
