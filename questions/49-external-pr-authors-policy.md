# 49: 裁决并调整开源 PR 下的 `reflect-local/authors.py` 提交者校验策略

**What to build:** 维护者裁定采用显式白名单签批策略（方案 B）：保留 [reflect-local/authors.py](../reflect-local/authors.py) `ALLOW` 白名单拦截未知 AI/匿名提交，不单独放开 `pull_request` 豁免；外部贡献者提交 PR 时须在同次 PR 中将自身邮箱一并加入 `reflect-local/authors.py` 的 `ALLOW` 列表（受 `ANCHORS.json` `local_scripts` 保护，由维护者在审阅合入时签批放行）。在三语 README 补充该协作说明（消费仓模板已默认隔离 `authors.py`）。

**Blocked by:** None

**Status:** resolved

**Settling:** python3 -c "import pathlib,subprocess,sys,tempfile; td=tempfile.TemporaryDirectory(); d=td.name; subprocess.run(['git','init','-q',d],check=True); subprocess.run(['git','-C',d,'config','user.email','ext@example.com'],check=True); subprocess.run(['git','-C',d,'config','user.name','Ext'],check=True); open(pathlib.Path(d)/'a.txt','w',encoding='utf-8').write('x'); subprocess.run(['git','-C',d,'add','a.txt'],check=True); subprocess.run(['git','-C',d,'commit','-q','-m','pr'],check=True); mod=pathlib.Path('reflect-local/authors.py').read_text(encoding='utf-8').replace('\"noreply@github.com\",','\"noreply@github.com\", \"ext@example.com\",'); tmp_a=pathlib.Path(d)/'authors.py'; tmp_a.write_text(mod,encoding='utf-8'); r_bad=subprocess.run([sys.executable,'reflect-local/authors.py',d]); r_ok=subprocess.run([sys.executable,str(tmp_a),d]); docs_ok=all('reflect-local/authors.py' in pathlib.Path(f).read_text(encoding='utf-8') for f in ('README.md','README.zh.md','README.de.md')); td.cleanup(); sys.exit(0 if r_bad.returncode==1 and r_ok.returncode==0 and docs_ok else 1)" && python3 zreflect/check_readme_sync.py -- rc=0 => external PRs adding contributor email to authors.py ALLOW pass while unapproved external commits remain blocked, and trilingual READMEs document the workflow; rc!=0 => authors policy, Settling, or trilingual README docs fail
