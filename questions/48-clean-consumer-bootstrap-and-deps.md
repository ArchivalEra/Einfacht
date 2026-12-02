# 48: 修正消费仓初始化拷贝指引并补充 `cryptography` 单依赖说明

**What to build:** 消除文档把本仓自用 `reflect-local/authors.py`、`principles.json` 与 `check_skill_sync.py` 误导进消费仓的问题，并明确唯一运行期外部依赖：
1. 更新 `README.md`、`README.zh.md`、`README.de.md` 与 `skills/einfacht/SKILL.md` 中的消费仓初始化指令：只拷贝 `<suite>/zreflect` 与 `<suite>/ruff.toml`（由 `python3 zreflect/facts.py --init` 仅自动生成干净的 `reflect-local/hook.py`，不再教人整目录 `cp -r <suite>/reflect-local`）。
2. 在三语 README 中补充说明：套件运行期唯一第三方依赖为未修改、未随仓打包的 `cryptography`（`Apache-2.0 OR BSD-3-Clause`，仅 `zreflect/trust.py` 验签/生钥使用），可选静检工具为 `ruff` 与 `mypy`。
3. 补强 `examples/quickstart` 或新增消费仓隔离自证，确保真实 `git init` 消费仓首次提交不触发 `FOREIGN` 作者白名单误报。

**Blocked by:** None

**Status:** resolved

**Settling:** python3 -c "import pathlib,sys; bad=[f for f in ('README.md','README.zh.md','README.de.md','skills/einfacht/SKILL.md') if '<suite>/reflect-local' in pathlib.Path(f).read_text(encoding='utf-8')]; miss=[f for f in ('README.md','README.zh.md','README.de.md') if 'cryptography' not in pathlib.Path(f).read_text(encoding='utf-8')]; sys.exit(1 if (bad or miss) else 0)" -- rc=0 => bootstrap docs no longer tell consumers to cp -r <suite>/reflect-local and document cryptography dependency; rc!=0 => consumer reflect-local leak or dependency note missing
