"""Collect CPU or Ascend evidence. No implicit backend fallback."""
import argparse
import importlib.metadata
import math
from pathlib import Path
import platform
import statistics
import sys
from time import perf_counter_ns
from lab import (B, E, W, DATA, TOL, compare, digest, encode, read, write)


def collect(args):
    import torch
    ref = read("reference.json")
    dev = torch.device("cpu")
    versions = dict(python=platform.python_version(), torch=str(torch.__version__),
                    system=platform.system(), machine=platform.machine())
    sync = lambda: None
    if args.backend == "npu":
        import torch_npu
        if not torch.npu.is_available() or args.index not in range(torch.npu.device_count()):
            raise RuntimeError("NPU not visible to this process")
        torch.npu.set_device(args.index)
        dev = torch.device(f"npu:{args.index}")
        versions.update(torch_npu=importlib.metadata.version("torch_npu"),
                        device=torch.npu.get_device_name(args.index), count=torch.npu.device_count())
        sync = torch.npu.synchronize
    else:
        torch.set_num_threads(1)
        versions["threads"] = torch.get_num_threads()

    def check(x):
        if x.device != dev:
            raise RuntimeError(f"expected {dev}, got {x.device}")
        return x

    def tensor(x, dtype):
        return check(torch.tensor(x, dtype=dtype).to(dev))

    with torch.inference_mode():
        a = tensor([[1.,2.]], torch.float32)
        b = tensor([[3.],[4.]], torch.float32)
        v = check(a @ b)
        sync()
        probe = v.cpu().item()
        if probe != 11.:
            raise ValueError("matrix probe")
        report = dict(backend=args.backend, versions=versions, isolated=sys.prefix!=sys.base_prefix,
                      probe=probe, reference=digest(ref), placement={}, bench=[])
        x = tensor([encode(text) for text in DATA], torch.long)
        t = x.t()
        report["layout"] = dict(shape=list(t.shape),stride=list(t.stride()),contiguous=t.is_contiguous(),
                                after=list(t.contiguous().stride()),before=list(x.stride()))
        # Deliberate CPU-only error. Do not poison an accelerator context.
        if args.backend == "cpu":
            try:
                a @ b.double()
            except RuntimeError as err:
                report["negative"] = {"stage":"mm", "dtypes":["float32","float64"],
                                      "error":str(err).splitlines()[0]}
            else:
                raise AssertionError("expected a dtype mismatch")

        def weights(dtype):
            return tuple(tensor(obj,dtype) for obj in (E,W,B))

        def forward(ids, params, variant="mm", debug=False):
            table,w,bias = params
            layers = {}
            def capture(name, val):
                if debug:
                    try:
                        check(val)
                        sync()
                    except Exception as exc:
                        raise RuntimeError(f"failed after {name}") from exc
                    layers[name] = val
                return val
            capture("ids",ids)
            z = torch.nn.functional.embedding(ids, table)
            if variant == "swapped":
                z = z.flip(-1)
            z = capture("embedding", z)
            pooled = capture("sum", z.sum(dim=1))
            if variant == "addmm":
                scores = torch.addmm(bias,pooled,w)
            else:
                scores = capture("mm", pooled @ w) + bias
            scores = capture("logits",scores)
            p = capture("prob",torch.softmax(scores,dim=-1))
            pred = capture("choice",p.argmax(dim=-1))
            return layers if debug else (p,pred)

        main = weights(torch.float32)
        for name in ("float32","swapped","addmm","float16"):
            if name=="float16" and args.skip_half:
                continue
            params = weights(torch.float16) if name=="float16" else main
            layers = forward(x, params, name, True)
            ids = tuple(layers)
            actual = {k:str(v.dtype) for k,v in layers.items()}
            dtype = "float16" if name=="float16" else "float32"
            for k in ids:
                expected = "int64" if k in ("ids","choice") else dtype
                if actual[k] != "torch."+expected:
                    raise ValueError(f"{k} type {actual[k]}, expected {expected}")
            if name=="float32":
                report["placement"] = {k:str(v.device) for k,v in layers.items()}
            values = {k:v.cpu().tolist() for k,v in layers.items()}
            rows = {f"T{i+1}": dict(text=text, **{k:v[i] for k,v in values.items()})
                    for i,text in enumerate(DATA)}
            report[name] = dict(rows=rows,actual_types=actual,stages=ids,dtype=dtype,
                                comparison=compare(rows,dtype,ids))
        valid = (report["float32"]["comparison"]["passed"] and report["addmm"]["comparison"]["passed"]
                 and not report["swapped"]["comparison"]["passed"])
        if not valid:
            report["status"]="float32 or negative control failed, benchmark skipped"
            return report

        report["timing_protocol"] = dict(warmup=10, samples=50, unit="microseconds", sync="each batch",
                                          order="alternate mm/addmm", input="T1..T9 prefix, resident",
                                          window="forward + wait, no input encoding, H2D or readback")
        for batch in (1,3,9):
            sub = x[:batch]
            times = {"mm":[], "addmm":[]}
            for k in range(60):
                for kind in (["mm","addmm"] if k%2==0 else ["addmm","mm"]):
                    sync()
                    begin = perf_counter_ns()
                    p,choice = forward(sub,main,kind)
                    sync()
                    duration = (perf_counter_ns()-begin)/1000
                    if k >= 10:
                        times[kind].append(duration)
                    if k in (0,59):
                        pd,cd=check(p).cpu().tolist(),check(choice).cpu().tolist()
                        for i in range(batch):
                            row = ref[f"T{i+1}"]
                            atol,rtol = TOL["float32"]
                            if (cd[i]!=row["choice"] or len(pd[i])!=len(row["prob"]) or
                                any(not math.isfinite(u) or abs(u-v)>atol+rtol*abs(v)
                                    for u,v in zip(pd[i],row["prob"]))):
                                raise RuntimeError("batch result mismatch")
            for kind, vals in times.items():
                report["bench"].append(dict(batch=batch,variant=kind,median_us=statistics.median(vals),
                                             p95_us=sorted(vals)[47], samples_per_s=round(batch*50e6/sum(vals),2),
                                             raw_us=vals))
        if args.profile:
            sample = x[:args.profile_batch]
            prof = torch_npu.profiler
            trace = Path(args.profile).resolve()
            trace.mkdir(parents=True, exist_ok=False)
            with prof.profile(activities=[prof.ProfilerActivity.CPU,prof.ProfilerActivity.NPU],
                              record_shapes=True, on_trace_ready=prof.tensorboard_trace_handler(str(trace))) as session:
                for _ in range(5):
                    forward(sample,main)
                    sync()
                    session.step()
            report["profile"]=dict(batch=args.profile_batch, steps=5, variant="mm", scope="FP32, inspect exported files")
        report["status"]="FP32 sample checks passed, FP16 evaluated separately" if not args.skip_half else "FP32 sample checks passed, FP16 skipped"
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backend",choices=["cpu","npu"])
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--profile")
    parser.add_argument("--profile-batch",choices=[1,3,9],type=int,default=9)
    parser.add_argument("--skip-half",action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.profile and args.backend!="npu":
        parser.error("profiling requires npu")
    if args.out.exists():
        parser.error("use a new output filename")
    result = collect(args)
    write(args.out, result)
    print(result["status"])
    if "float16" in result:
        print("FP16 changed choices",result["float16"]["comparison"]["changed"])
    else:
        print("FP16 skipped")
    if not result["bench"]:
        raise SystemExit(1)
