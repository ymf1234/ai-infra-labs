"""小型校准层。CPU 只做正确性验证，CUDA 才生成时间记录。"""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import argparse
import datetime
import json
import math
import platform
import statistics
import subprocess
import time

SIZES = (32768, 32771, 1048576)
CASES = ("base", "reuse", "fused")
PAIRS = (("base", "reuse"), ("reuse", "fused"))
WARM, REPEATS = 5, 20
ATOL, RTOL = 1e-6, 1e-5


def schedule():
    for a, b in PAIRS:
        for pair in range(REPEATS):
            order = (b, a) if pair % 2 else (a, b)
            for position, case in enumerate(order):
                yield a, b, pair, position, case


def stats(rows):
    if len(rows) != REPEATS or any(not math.isfinite(t) or t <= 0 for t in rows):
        raise ValueError("请求耗时缺失或无效")
    return {"n": len(rows), "median_us": statistics.median(rows),
            "p95_us": sorted(rows)[math.ceil(.95*len(rows))-1], "max_us": max(rows)}


def summarize(rows):
    expected = list(schedule())
    if [(r["a"], r["b"], r["pair"], r["position"], r["case"]) for r in rows] != expected:
        raise ValueError("配对顺序或条数不符")
    output = {}
    for a, b in PAIRS:
        group = [r for r in rows if r["a"] == a]
        if len({r["input_id"] for r in group}) != 1:
            raise ValueError("输入摘要不同")
        x, y = [[r["host_us"] for r in group if r["case"] == v] for v in (a, b)]
        output[f"{a}>{b}"] = {a: stats(x), b: stats(y),
            "win_pairs": sum(i > j for i, j in zip(x, y)),
            "paired_delta_median_us": statistics.median(i-j for i, j in zip(x, y)),
            "speedup_by_median": statistics.median(x)/statistics.median(y),
            "output_digests": {v: len({r["output_id"] for r in group if r["case"] == v})
                               for v in (a,b)}}
    return output


def signature(tensor):
    data = tensor.detach().cpu().contiguous().numpy()
    return sha256(data.tobytes()).hexdigest()


def check(t, result, ref):
    if result.shape != ref.shape or result.dtype != t.float32:
        raise ValueError("输出形状或类型不符")
    if not (t.isfinite(result).all() and t.isfinite(ref).all()):
        raise ValueError("有非有限值")
    diff = (result.double()-ref).abs()
    bad = diff > ATOL+RTOL*ref.abs()
    if bad.any():
        raise ValueError(f"超差位置 {int(bad.nonzero()[0].item())}")
    return {"output_id": signature(result), "max_abs_error": float(diff.max())}


class Layer:
    def __init__(self, t, n, on_gpu):
        self.t, self.gpu = t, on_gpu
        i = t.arange(n, dtype=t.int64)
        x = ((i % 257)-128).float()/128
        w = ((i % 23)-11).float()/7
        b = ((i % 19)-9).float()/13
        self.ids = {k: signature(v) for k,v in (("x",x),("w",w),("b",b))}
        self.ref = b.double()+x.double()*w.double()
        self.x = x.pin_memory() if on_gpu else x
        self.out = t.empty_like(x, pin_memory=on_gpu)
        dev = "cuda" if on_gpu else "cpu"
        self.w, self.b = w.to(dev), b.to(dev)
        self.unused, self.input = [t.empty_like(x,device=dev) for _ in range(2)]
        if on_gpu:
            self.events = [t.cuda.Event(enable_timing=True) for _ in range(4)]
            for e in self.events:
                e.record()
            t.cuda.synchronize()

    def request(self, case, markers=False):
        if case not in CASES:
            raise ValueError(case)
        t, gpu = self.t, self.gpu
        scope = t.cuda.nvtx.range if markers else lambda _: nullcontext()
        timers = {}
        # 正确性检查用哨兵，防止沿用旧输出。准备工作在主机计时区间外。
        self.out.fill_(float("nan"))
        if gpu:
            t.cuda.synchronize()
        with scope("request"):
            if gpu:
                begin = time.perf_counter_ns()
                self.events[0].record()
            with scope("h2d"):
                if case == "base":
                    self.unused.copy_(self.x, non_blocking=gpu)
                self.input.copy_(self.x, non_blocking=gpu)
            if gpu:
                self.events[1].record()
            with scope("compute"):
                if case == "fused":
                    y = t.addcmul(self.b, self.input, self.w)
                else:
                    y = self.input*self.w+self.b
            if gpu:
                self.events[2].record()
            with scope("d2h"):
                self.out.copy_(y, non_blocking=gpu)
            if gpu:
                self.events[3].record()
                self.events[3].synchronize()
                end = time.perf_counter_ns()
        if gpu:
            timers["host_us"] = (end-begin)/1000
            timers["stream_ms"] = [u.elapsed_time(v) for u,v in zip(self.events,self.events[1:])]
        return dict(case=case, input_id=self.ids["x"], **check(t,self.out,self.ref), **timers)


def snapshot():
    fields = "index,name,driver_version,power.limit,power.draw,temperature.gpu,clocks.sm,clocks.mem"
    return subprocess.check_output(["nvidia-smi","--query-gpu="+fields,
                  "--format=csv"], text=True, timeout=15).strip().splitlines()


def run(t,args):
    gpu = args.mode != "cpu"
    if gpu and not t.cuda.is_available():
        raise RuntimeError("当前无可用 CUDA 设备，未生成 GPU 数据。用 cpu 模式检查算术。")
    if gpu and t.cuda.device_count()!=1:
        raise RuntimeError("请用 CUDA_VISIBLE_DEVICES 选定一张卡")
    t.set_num_threads(1)
    meta = dict(mode=args.mode, torch=t.__version__, cuda=t.version.cuda,
                model="b+x*w", dtype="float32", atol=ATOL, rtol=RTOL, groups=[])
    if gpu:
        meta.update(start_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    gpu=t.cuda.get_device_name(), python=platform.python_version(),
                    capability=t.cuda.get_device_capability(), before=snapshot(),
                    source_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    with t.inference_mode():
        for n in ([args.size] if args.mode=="trace" else SIZES):
            m = Layer(t,n,gpu)
            rec = dict(n=n, ids=m.ids)
            meta["groups"].append(rec)
            if args.mode=="cpu":
                rec["correctness"] = [m.request(k) for k in CASES]
                continue
            tests = (args.case,) if args.mode=="trace" else CASES
            rec["warm"] = [m.request(k) for _ in range(WARM) for k in tests]
            if args.mode=="trace":
                rec["instrumented"] = m.request(args.case,markers=True)
                continue
            rows = []
            for a,b,p,pos,case in schedule():
                rows.append(dict(a=a,b=b,pair=p,position=pos,**m.request(case)))
            rec.update(rows=rows,summary=summarize(rows))
    if gpu:
        meta.update(after=snapshot(),end_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    return meta


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=("cpu","trace","bench"))
    ap.add_argument("case",nargs="?",choices=CASES)
    ap.add_argument("--size",type=int,choices=SIZES)
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    if a.mode=="trace":
        if not a.case:ap.error("trace 需要 base、reuse 或 fused")
        a.size=a.size or SIZES[0]
    elif a.case or a.size:
        ap.error("只有 trace 可指定版本与长度")
    if a.out and a.out.exists():ap.error("输出已存在，请换新的文件名")
    import torch
    data=run(torch,a)
    j=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)
    if a.out:
        with a.out.open("x",encoding="utf8") as f:f.write(j+"\n")
    else: print(j)


if __name__ == "__main__":
    main()
