"""Validate a run report independently of its embedded pass/fail labels."""
import argparse
import json
import math
from pathlib import Path
import statistics
from lab import STAGES, compare, digest, occupied, read


def require(flag, reason):
    if not flag:
        raise ValueError(reason)


def unique_pairs(pairs):
    obj = {}
    for key,value in pairs:
        require(key not in obj, f"duplicate key {key}")
        obj[key] = value
    return obj


def validate(report, backend, require_half=False):
    require(report["backend"]==backend, "wrong backend")
    require(report["reference"]==digest(read("reference.json")), "wrong reference")
    require(report["probe"]==11., "matrix probe failed")
    versions = report["versions"]
    for key in ["python","torch","system","machine"]:
        require(versions[key], f"missing {key}")
    place = report["placement"]
    require(set(place)==set(STAGES), "missing device entry")
    require(len(set(place.values()))==1, "mixed devices")
    where = place["ids"]
    require(backend in ("cpu","npu"),"unknown backend")
    if backend=="npu":
        require(where.startswith("npu:") and 0<=int(where[4:])<versions["count"],"invalid NPU")
        require(versions["torch_npu"] and versions["device"],"missing adapter or hardware")
    else:
        require(where=="cpu","not CPU evidence")
    summary = {}
    for variant in ["float32","swapped","addmm","float16"]:
        if variant=="float16" and variant not in report and not require_half:
            summary[variant] = "not measured"
            continue
        run = report[variant]
        dtype = "float16" if variant=="float16" else "float32"
        stages = [k for k in STAGES if variant!="addmm" or k!="mm"]
        require(run["dtype"]==dtype and list(run["stages"])==stages, f"wrong stages or dtype {variant}")
        for stage in stages:
            want = "int64" if stage in ("ids","choice") else dtype
            require(run["actual_types"][stage]=="torch."+want, f"wrong type {stage}")
        check = compare(run["rows"],dtype,stages)
        for key,row in run["rows"].items():
            p = row["prob"]
            require(all(0<=v<=1 for v in p) and abs(sum(p)-1)<=(.003 if variant=="float16" else 3e-6),
                    f"invalid probability distribution {variant}/{key}")
            require(row["choice"]==p.index(max(p)), f"inconsistent argmax {variant}/{key}")
        summary[variant] = {"passed":check["passed"],"changed":check["changed"],"first":check["first"]}
        if variant=="swapped":
            require(check["first"] and check["first"]["stage"]=="embedding" and
                    check["first"]["case"]=="T1" and check["first"]["index"]==[0,0] and
                    check["changed"]==["T1","T2","T5","T7"],"broken negative control")
        elif variant!="float16" or require_half:
            require(check["passed"], f"{variant} failed: {check['first']}")
    protocol = report["timing_protocol"]
    for key,val in [("unit","microseconds"),("warmup",10),("samples",50),("sync","each batch"),
                    ("order","alternate mm/addmm"),("window","forward + wait, no input encoding, H2D or readback")]:
        require(protocol[key]==val, f"wrong timing protocol {key}")
    expected = {(n,k) for n in (1,3,9) for k in ("mm","addmm")}
    for bench in report["bench"]:
        key = (bench["batch"],bench["variant"])
        require(key in expected,"unknown or duplicate batch/variant")
        expected.remove(key)
        times = bench["raw_us"]
        require(len(times)==50 and all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in times),
                "invalid timing samples")
        require(math.isclose(statistics.median(times),bench["median_us"]) and
                math.isclose(sorted(times)[47],bench["p95_us"]) and
                math.isclose(50e6*key[0]/sum(times),bench["samples_per_s"],abs_tol=.0051),
                "derived timing mismatch")
    require(not expected,"missing timings")
    return dict(backend=backend, device=where, checks=summary, required_precision="FP32 + FP16" if require_half else "FP32",
                scope="nine samples and timing arithmetic only; hardware compatibility, trace and deployment require separate review")


def trace_coverage(trace, pid, tids, start, stop):
    events = trace["traceEvents"] if isinstance(trace,dict) else trace
    spans = [(e["ts"],e["ts"]+e["dur"]) for e in events if e.get("ph")=="X" and
             str(e.get("pid"))==pid and str(e.get("tid")) in tids and e.get("dur",0)>0]
    require(any(a < stop and b > start for a,b in spans), "no complete activity in selected window")
    return dict(pid=pid,tids=tids,events=len(spans),window=[start,stop],fraction=occupied(spans,start,stop),
                scope="union of selected complete events, not hardware utilization")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    commands=cli.add_subparsers(dest="action",required=True)
    check=commands.add_parser("check")
    check.add_argument("file",type=Path)
    check.add_argument("--backend",choices=["cpu","npu"],required=True)
    check.add_argument("--require-half",action="store_true")
    trace=commands.add_parser("coverage")
    trace.add_argument("file",type=Path)
    trace.add_argument("--pid",required=True)
    trace.add_argument("--tids",required=True,nargs="+")
    trace.add_argument("--start",required=True,type=float)
    trace.add_argument("--stop",required=True,type=float)
    args=cli.parse_args()
    with args.file.open(encoding="utf-8") as source:
        data=json.load(source,object_pairs_hook=unique_pairs)
    if args.action=="check":
        result=validate(data,args.backend,args.require_half)
    else:
        result=trace_coverage(data,args.pid,args.tids,args.start,args.stop)
    print(json.dumps(result,ensure_ascii=False,indent=2))
