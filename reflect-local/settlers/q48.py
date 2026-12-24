import pathlib
import sys

bad=[f for f in ('README.md','README.zh.md','README.de.md','skills/einfacht/SKILL.md') if '<suite>/reflect-local' in pathlib.Path(f).read_text(encoding='utf-8')]
miss=[f for f in ('README.md','README.zh.md','README.de.md') if 'cryptography' not in pathlib.Path(f).read_text(encoding='utf-8')]
sys.exit(1 if (bad or miss) else 0)
