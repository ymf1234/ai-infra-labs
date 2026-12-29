"""Repeat in a separate copy. Does not contact an external reviewer."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import sys
import subprocess
import json
import hashlib

HERE=Path(__file__).resolve().parent

def compare(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob('*') if p.is_file()}

def main():
    with TemporaryDirectory() as base:
        copy=Path(base)/'lab'
        copy.mkdir()
        for p in HERE.iterdir():
            if p.is_file() and not p.name.startswith('.'):
                shutil.copyfile(p,copy/p.name)
        def call(*args,should_pass=True):
            run=subprocess.run([sys.executable,'-BS','lab.py',*args],cwd=copy,timeout=60,
                               capture_output=True,encoding='utf8')
            if (run.returncode==0)!=should_pass:
                raise ValueError(run.stderr)
            return json.loads(run.stdout) if should_pass else run.stderr
        data=call('check')
        if data['records']!=20:
            raise ValueError('missing lessons')
        a,b='first','second'
        for name in (a,b):
            call('replay',name)
            if call('verify',name)['passed']!=5:
                raise ValueError('expected five')
        before=compare(copy/a)
        if before!=compare(copy/b):
            raise ValueError('two output trees differ')
        target=copy/b/'synced'/'poster.html'
        shutil.copyfile(copy/b/'base'/'poster.html',target)
        if '海报错误' not in call('verify',b,should_pass=False):
            raise ValueError('poster fault not located')
        shutil.copyfile(copy/a/'synced'/'poster.html',target)
        final=call('verify',b)
        if before!=compare(copy/b):
            raise ValueError('repair failed')
        return {'runs':2,'files_per_run':len(before),'same_bytes':True,'fault':'海报错误',
                'restored':final['passed'],'scope':'同机复制与子进程复验，未由外部小组签收'}
if __name__=='__main__':
    print(json.dumps(main(),ensure_ascii=False,indent=2))
