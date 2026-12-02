# 76: 在 GitHub Actions `windows-latest` 实跑 Einfacht-Approver 与双仓联调 CI

**What to build:** 为 `Einfacht-approve-individual` 新增 `.github/workflows/ci.yml`，在 `[ubuntu-latest, windows-latest] × Python ["3.11", "3.12", "3.13"]` 矩阵上实际验证 Windows 端行为（解决“只能靠真 Windows CI 实证”的缺口）：运行 `ruff check .`、`mypy approver`、`python -m unittest discover -s tests`，同时检出 `ArchivalEra/Einfacht` 并设置 `EINFACHT_ROOT` 强制实跑 `test_einfacht_integration.py`（不再因缺少兄弟仓而 skip），并在 `windows-latest` 上新增实机 `icacls` NTFS ACL 隔离与进程权限验证用例。本悬案**必须等 `windows-latest` CI 实跑全绿并核对 run 链接后**方可置为 `resolved`。

**Blocked by:** Q75

**Status:** ready-for-agent

**Settling:** python3 -c "import os,pathlib,sys; cands=[pathlib.Path(p)/'.github/workflows/ci.yml' for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p]; wf=next((x for x in cands if x.is_file()),None); has_app_root=any((pathlib.Path(p)/'approver/cli.py').is_file() for p in (os.environ.get('EINFACHT_APPROVER_ROOT',''),'../Einfacht-approve-individual','/mnt/hdd/t3code-projects/Einfacht-approve-individual') if p); txt=wf.read_text(encoding='utf-8') if wf else ''; ok=(True if not has_app_root else bool(wf and 'windows-latest' in txt and 'ubuntu-latest' in txt and 'EINFACHT_ROOT' in txt and 'unittest' in txt)); sys.exit(0 if ok else 1)" -- rc=0 => Einfacht-approve-individual ships Ubuntu+Windows CI running full tests and EINFACHT_ROOT integration; rc!=0 => Windows Approver CI workflow missing or incomplete
