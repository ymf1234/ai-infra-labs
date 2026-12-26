"""第 35 季实验入口。show 只读作者结果。run 复测时默认只打印统计。"""
import argparse
import json
import platform
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import prod
from pathlib import Path
from statistics import median
from threading import Event
from time import perf_counter_ns as tick, sleep

from pipeline import run, recover, boundary, TIMEOUT
from policy import (TRAIN, HOLDOUT, SIZE, task, grade, fare, prob, matches, quality,
                    initial, draw, scored, update)

ROOT = Path(__file__).resolve().parent
MODES = {"sync": (1,2), "strict": (3,1), "async": (3,2)}


def slow_sample(job):
    """单独的组屏障实验。最后一条有意放慢，前三条全部完成后才放行。"""
    gate = Event()
    def answer(i):
        if i == 3:
            if not gate.wait(TIMEOUT):
                raise TimeoutError("未放行")
            sleep(.01)
        row = draw(job,i)
        return grade(job["case"], row["quote"])
    with ThreadPoolExecutor(max_workers=4) as ex:
        t = tick()
        first = [ex.submit(answer,i) for i in range(3)]
        last = ex.submit(answer,3)
        early = [f.result(TIMEOUT) for f in first]
        t3 = tick()
        gate.set()
        all_points = [*early, last.result(TIMEOUT)]
        t4 = tick()
    return dict(first_three=early, complete=all_points, early_ns=t3-t, full_ns=t4-t,
                imposed_last_ms=10, gate="前三条完成后才放行第四条")


def reconstruct(record):
    """按已记录的组顺序和窗口，用当前代码逐步核验任务、奖励和每次更新。"""
    stats, stored = record["stats"], record["state"]
    s = initial()
    pending = []
    for i in range(stats["groups"]):
        while len(pending) < min(stats["window"], stats["groups"]-i):
            pending.append(task(s, i+len(pending)))
        job, rows = stored["seen"][str(i)]
        if not matches(pending.pop(0), job):
            raise ValueError("派发时快照与记录不符")
        update(s,job,rows,stats["limit"])
    if not matches(s,stored) or not matches(quality(s),stats["quality"]):
        raise ValueError("更新日志或留出题结果不一致")
    if (len(stats["waits_ns"]) != stats["groups"] or min(stats["waits_ns"]) < 0 or
            sum(stats["waits_ns"]) != stats["wait_ns"] or stats["wait_ns"] > stats["span_ns"]):
        raise ValueError("计时记录不一致")
    if (stats["raw"] != stats["groups"]*SIZE or stats["used"] != SIZE*s["version"]
            or stats["used"]+stats["dropped"] != stats["raw"]
            or not matches(stats["used_per_s"], stats["used"]*1e9/stats["span_ns"])):
        raise ValueError("样本去向不一致")
    return True


def measure(delay=.002):
    runs, timing = {}, {name: [] for name in MODES}
    names = list(MODES)
    for i in range(3):
        for name in names[i:]+names[:i]:
            record = run(*MODES[name], delay=delay)
            reconstruct(record)
            if name not in runs:
                runs[name] = record
            elif runs[name]["state"] != record["state"]:
                raise ValueError("同一模式复测发生内容漂移")
            s = record["stats"]
            timing[name].append({k:s[k] for k in ("span_ns","wait_ns","used_per_s")})
    return dict(env=dict(python=platform.python_version(), os=platform.system(),
                         arch=platform.machine(), launch="spawn", rates="受控延时下的单机教学测量"),
                train=TRAIN, holdout=HOLDOUT, runs=runs, timing=timing,
                recovery=recover(runs["async"]), slow=slow_sample(task(initial(),0)),
                queue=boundary())


def summarize(raw):
    if raw["train"] != TRAIN or raw["holdout"] != HOLDOUT:
        raise ValueError("训练或评测名单被修改")
    records = raw["runs"]
    for mode,(window,limit) in MODES.items():
        x = records[mode]["stats"]
        measurements = raw["timing"][mode]
        if (x["window"], x["limit"], x["groups"]) != (window,limit,24):
            raise ValueError("调度配置不一致")
        if len(measurements) != 3 or any(x[k] != v for k,v in measurements[0].items()):
            raise ValueError("计时摘要不匹配")
        for m in measurements:
            if (not 0 <= m["wait_ns"] <= m["span_ns"] or
                    not matches(m["used_per_s"],x["used"]*1e9/m["span_ns"])):
                raise ValueError("复测速率不匹配")
    stats = {k:v["stats"] for k,v in records.items()}
    a, strict = (records[k]["state"] for k in ("async", "strict"))
    s = stats["async"]
    j, group = a["seen"]["0"]
    row = group[0]
    logs = a["log"]
    fault = raw["recovery"]
    split = ["G",9,270,0,270]
    v = fare(TRAIN["B"])
    forged = [v,split,v[:3]+[False,270],v[:-1]]
    lag = Counter(t["lag"] for t in logs)
    names = list(stats)
    compared = {}
    for name in names:
        t = stats[name]
        timings = raw["timing"][name]
        compared[name] = dict(raw=t["raw"], used=t["used"], expected=t["quality"]["expected"],
                              per_case=t["quality"]["per_case"], measurements=timings,
                              median_used_per_s=median(x["used_per_s"] for x in timings))
    return {
        "681": dict(train=TRAIN, task=j, row=row),
        "682": dict(task=j, row=row, replay=matches(scored(j),group),
                    identifiers=[r["id"] for r in group]),
        "683": dict(expected=v, negative_tests=[dict(quote=q,reward=grade(TRAIN["B"],q)) for q in forged],
                    rewards=[r["reward"] for r in group]),
        "684": [dict(seed=r["seed"],bits=r["bits"],selected=r["behavior"],
                     joint=prod(r["behavior"])) for r in group],
        "685": dict(first_update=logs[0], next_p=prob(logs[0]["end"]), step=0.4, momentum_decay=0.5),
        "686": dict(processes=s["processes"], env=raw["env"],roles=["训练","采样","评分"],
                    check_first=group==scored(j), window=s["window"]),
        "687": [dict(group=i, q=job["q"], ids=[r["id"] for r in rows],
                    rewards=[r["reward"] for r in rows]) for i,(job,rows) in list(a["seen"].items())[:5]],
        "688": raw["slow"],
        "689": raw["queue"],
        "690": dict(first_async=s, wait_percent=100*s["wait_ns"]/s["span_ns"],
                    source="计入主进程每次领取评分结果的调用时间，含通信与反序列化"),
        "691": dict(first=logs[:5], job4=a["seen"]["4"][0]),
        "692": dict(job5=a["seen"]["5"][0], step5=logs[5],
                    fixed_example="假设打开概率从 0.5 变为 0.8，先开后开混用为 0.4，固定旧版为 0.25"),
        "693": dict(lag_counts={str(k):n for k,n in lag.items()}, examples=[logs[2],logs[5]]),
        "694": dict(strict_log=strict["log"][:7], keep_log=logs[:7],
                    strict_used=stats["strict"]["used"], keep_used=s["used"]),
        "695": {k:{f:t[f] for f in ("window","limit","groups","raw","used","dropped")} for k,t in stats.items()},
        "696": dict(retry=fault["retry"], task=a["seen"]["6"][0], rewards=[
            r["reward"] for r in a["seen"]["6"][1]]),
        "697": dict(duplicate=fault["duplicate"], applied=logs[6]),
        "698": fault,
        "699": dict(env=raw["env"], delay_each_ms=s["injected_ms"], holdout=HOLDOUT,
                    initial=quality(initial()), comparison=compared),
        "700": dict(audit={k:reconstruct(v) for k,v in records.items()}, summary=compared["async"],
                    seventh=a["seen"]["6"], event=logs[6], resume_match=fault["complete_match"],
                    retry=fault["retry"], duplicate=fault["duplicate"])
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("show").add_argument("number",choices=[str(n) for n in range(681,701)])
    bench = commands.add_parser("run")
    bench.add_argument("--out", type=Path, help="保存至新的目录")
    bench.add_argument("--delay-ms",type=float,default=2.)
    commands.add_parser("verify")
    args = parser.parse_args()
    if args.action == "show":
        data = json.loads((ROOT/"results.json").read_text(encoding="utf8"))[args.number]
    elif args.action == "verify":
        raw = json.loads((ROOT/"trace.json").read_text(encoding="utf8"))
        saved = json.loads((ROOT/"results.json").read_text(encoding="utf8"))
        if not matches(summarize(raw), saved):
            raise ValueError("原始记录与摘要不符")
        print("20 课摘要与 3 条完整训练记录核对通过")
        return
    else:
        if not 0 <= args.delay_ms < 1000:
            parser.error("每段延时请取 0 到 1000 毫秒之间的数值，不含 1000")
        raw = measure(args.delay_ms/1000)
        summary = summarize(raw)
        if args.out:
            args.out.mkdir(parents=True,exist_ok=False)
            for filename, content in (("trace.json",raw), ("results.json",summary)):
                (args.out/filename).write_text(json.dumps(content, ensure_ascii=False,
                    allow_nan=False, indent=2)+"\n",encoding="utf8")
        data = summary["699"]
    print(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
