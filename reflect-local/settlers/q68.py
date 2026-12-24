import pathlib
import re
import sys

files=['README.md','README.zh.md','README.de.md','skills/einfacht/SKILL.md']
txt='\n'.join(pathlib.Path(f).read_text(encoding='utf-8') for f in files)
bad=re.search(r'upstream_release_pub|--release|SUITE\.sig(?!\.jsonl)', txt)
sys.exit(0 if 'gh attestation' in txt and 'upstream_workflow' in txt and not bad else 1)
