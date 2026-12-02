# 49: 裁决并调整开源 PR 下的 `reflect-local/authors.py` 提交者校验策略

**What to build:** 当前 [reflect-local/principles.json](../reflect-local/principles.json) 要求每次提交运行 `python3 reflect-local/authors.py .`，其内硬编码的 4 个邮箱白名单会在 `.github/workflows/gates.yml` 的 `pull_request` 触发时拦截**所有外部贡献者 PR**（即使只改文档）。需人类裁决开放协作策略并落地：
- 方案 A：仅在非 PR 上下文（如 `push` 到 `main` / 合入后校验）或跳过 `HEAD` 对外部 PR 分支作者的硬拦截（或由维护者合入时署签/squash），不再阻断外部 PR CI；
- 方案 B：明确本仓仅接受特定授权名单合入，改写 CI / 文档说明外部协作路径（如 Issue 反馈而非直接 PR），并从消费仓模板彻底隔离。

**Blocked by:** None

**Status:** ready-for-human

**Settling:** python3 -c "import os,subprocess,sys,tempfile; d=tempfile.mkdtemp(); subprocess.run(['git','init','-q',d],check=True); subprocess.run(['git','-C',d,'config','user.email','ext@example.com'],check=True); subprocess.run(['git','-C',d,'config','user.name','Ext'],check=True); open(os.path.join(d,'a.txt'),'w').write('x'); subprocess.run(['git','-C',d,'add','a.txt'],check=True); subprocess.run(['git','-C',d,'commit','-q','-m','pr'],check=True); env=dict(os.environ,GITHUB_EVENT_NAME='pull_request'); sys.exit(subprocess.run([sys.executable,'reflect-local/authors.py',d],env=env).returncode)" -- rc=0 => pull_request context does not block external contributor commits; rc!=0 => authors.py still blocks external PR commits
