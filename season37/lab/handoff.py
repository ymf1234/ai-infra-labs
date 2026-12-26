"""用当前解释器和指定输出目录验收不同位置的工程副本。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from lab import HERE, write, load

def trip(out, models, isolate):
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)/'new desk'
        folder.mkdir()
        files=[p for p in HERE.iterdir() if p.is_file() and not p.name.startswith('.')]
        for file in files:
            shutil.copyfile(file,folder/file.name)
        def run(*args):
            return subprocess.check_output([sys.executable,'-B',*args],cwd=folder,timeout=800)
        report=dict(scope='同机新路径与新进程，未换物理电脑',python=sys.version.split()[0])
        run('-m','unittest','-v')
        report['replay_keys']=sorted(json.loads(run('lab.py','replay')))
        if models:
            run('lab.py','full',str(Path(d)/'full'),*(['--isolate'] if isolate else []))
            result=load(Path(d)/'full'/'run.json')
            report['checks']=result['740']['checks']
            report['network']=result['731']
            report['sources']=[r['source'] for r in result['727']['answers']]
        write(out,report)
        print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--models',action='store_true')
    parser.add_argument('--isolate',action='store_true')
    args=parser.parse_args()
    if args.out.exists() or args.isolate and not args.models:
        parser.error('输出文件应不存在，--isolate 需要 --models')
    trip(args.out,args.models,args.isolate)
