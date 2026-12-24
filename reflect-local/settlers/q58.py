import pathlib
import sys

docs=('README.md','README.zh.md','README.de.md','skills/einfacht/SKILL.md')
sys.exit(0 if all('suite.switch' in pathlib.Path(d).read_text(encoding='utf-8') for d in docs) else 1)
