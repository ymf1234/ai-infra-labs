"""Season 40. Deterministic, standard-library oracle and evidence reader."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIMIT = 8
DATA = ["借书", "还书", "借还", "", "借？", "还\n借", "书"*7+"还", "书"*8+"还", "续"]
VOCAB = {"借": 2, "还": 3, "续": 4}
E = [[0., 0.], [0., 0.], [1., 0.], [0., 1.], [.5, .5]]
W = [[2., 0., -1.], [0., 2., -1.]]
B = [0., .0001, .25]
WORDS = ["借阅", "归还", "咨询"]
STAGES = ("ids", "embedding", "sum", "mm", "logits", "prob", "choice")
TOL = {"float32": (1e-6, 1e-5), "float16": (.001, .001)}


def encode(text):
    ids = [VOCAB.get(c, 1) for c in text[:LIMIT]]
    return ids + [0] * (LIMIT - len(ids))


def oracle(text):
    ids = encode(text)
    em = [E[i] for i in ids]
    sums = list(map(sum, zip(*em)))
    raw = [sum(a*b for a, b in zip(sums, col)) for col in zip(*W)]
    scores = [a+b for a, b in zip(raw, B)]
    exp = [math.exp(x-max(scores)) for x in scores]
    prob = [e/sum(exp) for e in exp]
    return dict(zip(STAGES, [ids, em, sums, raw, scores, prob, prob.index(max(prob))]))


def golden():
    return {f"T{i}": dict(text=x, **oracle(x)) for i, x in enumerate(DATA, 1)}


def digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def values(x, y, path=()):
    if isinstance(x, list):
        if not isinstance(y, list) or len(x) != len(y):
            raise ValueError(f"shape mismatch {path}")
        for i, (a, b) in enumerate(zip(x, y)):
            yield from values(a, b, path+(i,))
    else:
        if type(y) not in (int, float) or not math.isfinite(y):
            raise ValueError(f"invalid number {path}")
        if type(x) == int and type(y) != int:
            raise ValueError(f"expected integer {path}")
        yield path, x, y


def compare(candidate, dtype="float32", stages=STAGES):
    ref = read("reference.json")
    atol, rtol = TOL[dtype]
    if candidate.keys() != ref.keys():
        raise ValueError("case id mismatch")
    errors, worst, counts = [], {}, {}
    for stage in stages:
        maximum = -1
        counts[stage] = 0
        for key, row in ref.items():
            test = candidate[key]
            if row["text"] != test["text"]:
                raise ValueError(f"input mismatch {key}")
            try:
                pairs = list(values(row[stage], test[stage]))
            except (ValueError, KeyError) as exc:
                raise ValueError(f"{key} {stage}: {exc}") from exc
            for path, x, y in pairs:
                counts[stage] += 1
                diff = abs(x-y)
                tolerance = 0 if stage in ("ids", "choice") else atol + rtol*abs(x)
                item = dict(case=key, stage=stage, index=list(path), reference=x, observed=y,
                            absolute=diff, allowed=tolerance)
                if diff > maximum:
                    maximum = diff
                    worst[stage] = item
                if diff > tolerance:
                    errors.append(item)
    return dict(passed=not errors, first=errors[0] if errors else None, failures=len(errors),
                worst=worst, counts=counts, changed=[e["case"] for e in errors if e["stage"]=="choice"])


def occupied(spans, start, stop):
    """Fraction of time covered by the union of specified activity spans."""
    if stop <= start or not spans:
        raise ValueError("missing activity or invalid window")
    cursor, total = start, 0
    for a, b in sorted(spans):
        if not all(math.isfinite(x) for x in (start, stop, a, b)) or b <= a:
            raise ValueError("invalid span")
        total += max(0, min(stop, b) - max(cursor, a))
        cursor = max(cursor, b)
    return total/(stop-start)


def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def verify():
    ref = read("reference.json")
    for key, row in golden().items():
        if row["text"] != ref[key]["text"]:
            raise ValueError("reference input changed")
        for stage in STAGES:
            for pos, x, y in values(row[stage],ref[key][stage]):
                if not math.isclose(x,y,abs_tol=1e-14,rel_tol=1e-14):
                    raise ValueError(f"reference mismatch {key}/{stage}/{pos}")
    report = read("cpu.json")
    if report["backend"] != "cpu" or report["reference"] != digest(ref):
        raise ValueError("wrong baseline")
    for run, expected in [("float32", True), ("float16", False), ("swapped", False), ("addmm", True)]:
        item = report[run]
        result = compare(item["rows"], item["dtype"], item["stages"])
        if result != item["comparison"] or result["passed"] != expected:
            raise ValueError(run)
    if read("results.json") != records(report):
        raise ValueError("lesson records stale")
    print("CPU evidence verified. Ascend NPU untested.")


def records(r):
    fp, half, swapped = [r[k]["comparison"] for k in ("float32","float16","swapped")]
    rows = r["float32"]["rows"]
    compact = [{k:v for k,v in row.items() if k!="raw_us"} for row in r["bench"]]
    table = {
        781: dict(vocab=VOCAB, words=WORDS, tensor_sizes=["9x8","9x8x2","9x2","9x3"], stages=STAGES,
                  parameters=sum(len(i) for i in E+W)+len(B)),
        782: dict(cpu=r["versions"], official_example={"CANN":"8.5.0","torch":"2.6.0","torch_npu":"2.6.0.post5",
                "extension":"7.3.0","Python":"3.11"}, target_status="未安装，需单独核对设备、驱动与固件"),
        783: dict(cpu=r["versions"], isolated=r["isolated"], target_checks=["venv or container","pip check","import torch_npu"]),
        784: dict(cpu_probe=r["probe"], required_on_target=["is_available","device_count","set_device","mm","synchronize","readback"]),
        785: dict(sha256=r["reference"], sample=rows["T1"], source="reference.json 为标准库计算，cpu.json 为 PyTorch 实测"),
        786: dict(backend=r["backend"], placement=r["placement"], policy="目标设备不可用即退出"),
        787: dict(float32=r["float32"]["actual_types"], float16=r["float16"]["actual_types"],
                  dtype_mismatch_demo=r["negative"]),
        788: dict(layout=r["layout"], token_type=r["float32"]["actual_types"]["ids"]),
        789: dict(first_exception=r["negative"], after_repair=fp["passed"]),
        790: dict(words={k:WORDS[v["choice"]] for k,v in rows.items()}, validated="仅 CPU", target="python run.py npu --out npu.json"),
        791: dict(counts=fp["counts"], max_absolute={k:v["absolute"] for k,v in fp["worst"].items()}, first=fp["first"]),
        792: dict(atol_rtol=TOL, fp16_worst=half["worst"]["prob"], first=half["first"], changes=half["changed"]),
        793: dict(T3={k:r[k]["rows"]["T3"] for k in ("float32","float16")}, changed=half["changed"]),
        794: dict(edges={k:dict(text=v["text"], ids=v["ids"], word=WORDS[v["choice"]]) for k,v in rows.items() if int(k[1:])>=4}),
        795: dict(injected="交换查表结果的两列", first=swapped["first"], changed=swapped["changed"],
                  fixed=fp["passed"]),
        796: dict(cpu_window=r["timing_protocol"], target="python run.py npu --out trace.json --profile trace_dir", npu_trace=None),
        797: dict(input_bytes=9*8*8, probability_bytes=9*3*4, scope="理论载荷，未测传输量或回退", fallback=None),
        798: dict(cpu=compact, overlap_example=occupied([(0,6),(4,8)],0,10), scope="重叠为教学算例，无设备利用率样本"),
        799: dict(cpu=compact, addmm_check=r["addmm"]["comparison"], scope="仅比较两种 CPU 写法，计时不含数据准备和取回"),
        800: dict(reference=r["reference"], fp32=fp["passed"], fp16=half["passed"], fault_detected=not swapped["passed"],
                  npu_correctness=None, npu_latency=None, decision="CPU 对照完成，昇腾迁移待验收")
    }
    return json.loads(json.dumps({n:{"边界":"本机 CPU 或明确列出的课堂条件，未在昇腾设备实测", **data}
                                  for n,data in table.items()},ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["show","verify","compare"])
    parser.add_argument("item", nargs="?")
    args = parser.parse_args()
    if args.action == "show":
        print(json.dumps(read("results.json")[args.item], ensure_ascii=False, indent=2))
    elif args.action == "compare":
        report = json.loads(Path(args.item).read_text(encoding="utf-8"))
        if report["reference"] != digest(read("reference.json")):
            raise SystemExit("wrong reference")
        results = {}
        for name in ("float32","float16","swapped","addmm"):
            if name=="float16" and name not in report:
                continue
            stages = STAGES if name!="addmm" else tuple(x for x in STAGES if x!="mm")
            results[name] = compare(report[name]["rows"],"float16" if name=="float16" else "float32",stages)
        print(json.dumps({"backend":report["backend"],"results":results}, ensure_ascii=False,indent=2))
        if not results["float32"]["passed"] or not results["addmm"]["passed"] or results["swapped"]["passed"]:
            raise SystemExit(1)
    else:
        verify()
