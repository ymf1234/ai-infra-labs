#!/usr/bin/env python3
"""查看本季样本或隔离运行一轮 CPU 实验。show 只依赖标准库。"""
import argparse, json, os, sys, subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmd=p.add_subparsers(dest="action",required=True)
    show=cmd.add_parser("show")
    show.add_argument("lesson",type=int,choices=range(601,621))
    show.add_argument("--input",type=Path,default=HERE/"results.json")
    run=cmd.add_parser("run")
    run.add_argument("--out",type=Path,required=True,help="不存在的新目录")
    args=p.parse_args()
    if args.action=="show":
        print(json.dumps(json.loads(args.input.read_text(encoding="utf8"))[str(args.lesson)],ensure_ascii=False,indent=2))
        return
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ, OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',TORCHINDUCTOR_COMPILE_THREADS='1',
             TORCHINDUCTOR_CACHE_DIR=str(out/'parent-cache'),TMPDIR=str(out),
             XDG_CACHE_HOME=str(out/'cache'),TORCH_HOME=str(out/'torch'),PYTHONDONTWRITEBYTECODE='1')
    subprocess.run([sys.executable,'-B',str(HERE/'measure.py'),str(out)],check=True,env=env,cwd=out)
    print(out/'results.json')

if __name__=='__main__':main()
