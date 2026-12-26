import pathlib
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as d:
    subprocess.run(['git','init','-q',d],check=True)
    subprocess.run(['git','-C',d,'config','user.email','ext@example.com'],check=True)
    subprocess.run(['git','-C',d,'config','user.name','Ext'],check=True)
    open(pathlib.Path(d)/'a.txt','w',encoding='utf-8').write('x')
    subprocess.run(['git','-C',d,'add','a.txt'],check=True)
    subprocess.run(['git','-C',d,'commit','-q','-m','pr'],check=True)
    mod=pathlib.Path('reflect-local/authors.py').read_text(encoding='utf-8').replace('"noreply@github.com",','"noreply@github.com", "ext@example.com",')
    tmp_a=pathlib.Path(d)/'authors.py'
    tmp_a.write_text(mod,encoding='utf-8')
    r_bad=subprocess.run([sys.executable,'reflect-local/authors.py',d])
    r_ok=subprocess.run([sys.executable,str(tmp_a),d])
docs_ok=all('reflect-local/authors.py' in pathlib.Path(f).read_text(encoding='utf-8') for f in ('README.md','README.zh.md','README.de.md'))
sys.exit(0 if r_bad.returncode==1 and r_ok.returncode==0 and docs_ok else 1)
