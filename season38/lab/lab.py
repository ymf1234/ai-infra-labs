"""按课号读取记录或重跑标准库练习。"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import argparse
import json

import practice

ROOT=Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))


def replay(n):
    results=[]
    for i in range(1,6):
        out=StringIO()
        with redirect_stdout(out):
            getattr(practice,f"step_{n}_{i}")()
        results.append(out.getvalue().strip())
    return results


def verify(n,record):
    actual=replay(n)
    expected=[s["输出"] for s in record["五步复算"]]
    if actual!=expected:
        raise ValueError(f"{n} 复算不符，预期 {expected!r}，实际 {actual!r}")
    return actual


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=["show","run","verify"])
    ap.add_argument("n",type=int,nargs="?",choices=range(741,761))
    a=ap.parse_args()
    data=read("results.json")
    if a.mode=="verify":
        for n in ([a.n] if a.n else range(741,761)):
            verify(n,data[str(n)])
        print(f"标准库复算通过，共 {5 if a.n else 100} 格。本机无 CUDA 性能数据。")
        return
    if not a.n: ap.error("请指定课号")
    r=data[str(a.n)]
    if a.mode=="run":
        print(r["证据范围"])
        for step,out in zip(r["五步复算"],replay(a.n)):
            print(step["操作"],out,sep="\n")
    else:
        print(json.dumps(r,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
