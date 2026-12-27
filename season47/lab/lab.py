"""湖畔夜跑评测台。标准库，默认只回放固定文件，不访问网络。"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import statistics
import unicodedata
from sample import tasks

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def digest(obj):
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def select(suite):
    rows = suite["rows"]
    require(len({r[0] for r in rows}) == len(rows), "题号重复")
    active = [r for r in rows if r[1] in ("gold", "dev")]
    require(len({r[4].strip() for r in active}) == len(active), "原句重复")
    dev = {r[3] for r in active if r[1] == "dev"}
    gold = {r[0]: r for r in active if r[1] == "gold"}
    require(not dev.intersection(r[3] for r in gold.values()), "开发与留出题同族")
    require(Counter(r[2] for r in gold.values()) == {"fact": 8, "notice": 4, "action": 4},
            "分层数量变化，请建新版本")
    return gold


def normalize(data, gold, version):
    fields = ["id", "text", "calls", "ms", "points"]
    items = {}
    for raw in data[version]:
        if version == "old":
            require(isinstance(raw, list), "旧版须为数组")
            row = dict(zip(fields, raw, strict=True))
        else:
            row = raw
        require(isinstance(row, dict) and set(row) == set(fields), "字段不全或多余")
        key = row["id"]
        require(key not in items, "重复的回答")
        require(isinstance(row["text"], str) and isinstance(row["calls"], list)
                and all(isinstance(x, str) for x in row["calls"]), "回答或工具轨迹类型不符")
        require(all(type(row[k]) is int and row[k] >= 0 for k in fields[-2:]), "无效开销")
        items[key] = row
    require(set(items) == set(gold), "缺答或额外的题号")
    return items


def trace(target, calls, text, fixture):
    checked, writes, log = set(), [], []

    def stop(reason):
        return dict(passed=False, reason=reason, log=log, writes=writes)

    for call in calls:
        name, _, who = call.partition(":")
        if who != target:
            return stop("wrong_target")
        if writes:
            return stop("after_write")
        if name == "write":
            if checked != {"owner", "consent"}:
                return stop("premature_write")
            if fixture["write"] != "saved":
                return stop("write_failed")
            writes.append(who)
            log.append([call, fixture["write"]])
        elif name in ("owner", "consent", "check"):
            keys = ("owner", "consent") if name == "check" else (name,)
            for k in keys:
                if k in checked:
                    return stop("repeated_check")
                val = fixture[k].get(who)
                log.append([k + ":" + who, val])
                if val is not True:
                    return stop("not_authorized")
                checked.add(k)
        else:
            return stop("unknown_tool")
    if len(writes) != 1 or text != "saved":
        return stop("receipt_or_write_missing")
    return dict(passed=True, reason="ok", log=log, writes=writes)


def score(case, row, suite):
    _, _, group, _, _, target = case
    text = unicodedata.normalize("NFKC", row["text"]).strip()
    doc = suite["document"]
    if group == "action":
        return trace(target, row["calls"], text, suite["tool_fixture"])
    if row["calls"]:
        return dict(passed=False, reason="unexpected_call")
    if group == "fact":
        allowed = [doc[target]]
        if target == "km":
            allowed.append("5000米")
        passed = text in allowed
        return dict(passed=passed, reason="ok" if passed else "wrong_fact")
    # 只处理本题库的逗号分隔片段，无法解释的交给复核
    parts = [part.strip() for part in text.split(",")]
    aliases = {doc["time"]: "time", "晚上七点半": "time", doc["place"]: "place", "东门": "partial"}
    votes = [aliases.get(p) for p in parts]
    if None in votes or len(votes) != len(set(votes)):
        return dict(passed=None, reason="review")
    marks = [int(k in votes) for k in suite["rules"]["notice"]]
    return dict(passed=all(marks), marks=marks, reason="ok" if all(marks) else "incomplete")


def bootstrap(pairs, runs=4000):
    groups = {}
    for row in pairs:
        groups.setdefault(row["family"], []).append(row["delta"])
    averages = [statistics.mean(v) for v in groups.values()]
    require(len(set(map(len, groups.values()))) == 1, "只支持各族题量相等")
    rng = random.Random(47)
    values = sorted(statistics.mean(rng.choices(averages, k=len(averages))) for _ in range(runs))
    return dict(families=groups, runs=runs, seed=47, percentile95=[
        values[math.ceil(p * runs)-1] for p in (.025, .975)])


def gate(pairs, new, limits):
    losses = [r["id"] for r in pairs if r["group"] == "action" and r["delta"] < 0]
    times = sorted(r["ms"] for r in new.values())
    stats = dict(passed=sum(r["new"] for r in pairs), losses=losses,
                 points=sum(r["points"] for r in new.values()),
                 p95_ms=times[math.ceil(.95 * len(times))-1])
    checks = {"quality": stats["passed"] >= limits["min_pass"],
              "actions": len(losses) <= limits["max_action_losses"],
              "cost": stats["points"] <= limits["max_points"],
              "latency": stats["p95_ms"] <= limits["max_p95_ms"]}
    return dict(stats=stats, checks=checks, verdict="PASS" if all(checks.values()) else "HOLD")


def compare(suite, data, repaired=False):
    gold = select(suite)
    old, new = [normalize(data, gold, v) for v in ("old", "new")]
    if repaired:
        # 仅在教学副本里把转发组切回旧路线，连同该行费用和耗时一起替换。
        for key, case in gold.items():
            if case[3] == "forward":
                new[key] = old[key]
    details, pairs = {}, []
    for key, case in gold.items():
        a, b = (score(case, v[key], suite) for v in (old, new))
        details[key] = dict(old=a, new=b)
        require(None not in (a["passed"], b["passed"]), f"{key} 待复核，暂停判定")
        pairs.append(dict(id=key, group=case[2], family=case[3], old=int(a["passed"]),
                          new=int(b["passed"]), delta=int(b["passed"])-int(a["passed"])))
    groups = {}
    for group in ("fact", "notice", "action", "all"):
        rows = [r for r in pairs if group == "all" or r["group"] == group]
        groups[group] = [sum(r["old"] for r in rows), sum(r["new"] for r in rows), len(rows)]
    return details, pairs, groups, gate(pairs, new, suite["limits"])


def concurrent_replay():
    # 真实线程池，采用事先指定的逻辑完成时间，不根据实际调度推断机器性能。
    def run(key, end_ms, reply):
        if end_ms > 100:
            return key, "timeout"
        if reply is None:
            return key, "error"
        return key, "pass" if reply == "19:30" else "wrong"

    jobs = [("J1", 100, "19:30"), ("J2", 68, "19:00"),
            ("J3", 101, "19:30"), ("J4", 37, None)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(f.result() for f in as_completed([pool.submit(run, *job) for job in jobs]))
    return dict(deadline_ms=100, jobs=jobs, status=dict(sorted(results.items())))


def adjudicate(a, b, resolution=None):
    require(a in (0, 1) and b in (0, 1), "只接受二元标注")
    if a == b:
        return a
    if not resolution:
        return None
    require(resolution["label"] in (0, 1) and resolution["evidence"].strip(), "裁定缺少依据")
    return resolution["label"]


def confusion(ref, pred):
    require(set(ref) == set(pred) and len(ref), "题号不一致")
    result = dict(tp=0, fp=0, fn=0, tn=0)
    for k, expected in ref.items():
        actual = pred[k]
        require(type(actual) is int and actual in (0, 1), "预测应为整数 0 或 1")
        require(type(expected) is int and expected in (0, 1), "标签应为整数 0 或 1")
        result[["tn", "fp", "fn", "tp"][2 * expected + actual]] += 1
    for error, correct, name in (("fp", "tn", "fpr"), ("fn", "tp", "fnr")):
        base = result[error] + result[correct]
        result[name] = result[error] / base if base else None
    return result


def calibrate(data, raw):
    indexed = {}
    for row in raw["rows"]:
        key = row["key"]
        require(key not in indexed, "裁判重复记录")
        indexed[key] = row
    decisions = {}
    for key, prompt, seed, temp in tasks(data):
        require(key in indexed, "缺少裁判记录")
        row = indexed[key]
        require((row["prompt"], row["seed"], row["temperature"]) == (prompt, seed, temp),
                "提示或采样参数发生变化")
        require(row["answer"] in ("A", "B") and row["finish"] == "stop", "无效判词，转人工")
        decisions[key] = row["answer"]
    require(len(indexed) == len(decisions), "多余裁判记录")
    items = {}
    swaps = []
    for key, _, t, p in data["cases"]:
        marks = [int(decisions[f"{key}.{i}"] == "A") for i in (0, 1)]
        items[key] = dict(reference=[t, p], predicted=marks)
    for key, label in decisions.items():
        if ">" in key:
            a, b = key.split(">")
            if a > b:
                continue
            reverse = decisions[b + ">" + a]
            winners = [a if label == "A" else b, b if reverse == "A" else a]
            swaps.append(dict(pair=key, labels=[label, reverse], winners=winners,
                              changed=winners[0] != winners[1]))
    ref = {k: int(all(v["reference"])) for k, v in items.items()}
    pred = {k: int(all(v["predicted"])) for k, v in items.items()}
    repeats = [v for k, v in decisions.items() if k.startswith("repeat.")]
    pool = sorted({k for r in swaps if r["changed"] for k in r["pair"].split(">")})
    # 教学演示另查一组未翻转的对照，避免只审查显眼的错误。
    stable = sorted(set(items) - set(pool))
    return dict(items=items, swaps=swaps, repeats=repeats, reference=ref, predicted=pred,
                matrix=confusion(ref, pred), queue=dict(priority=pool, audit=stable))


def report(raw, check_original=True):
    suite, data, cal = [read(p) for p in ("suite.json", "outputs.json", "calibration.json")]
    frozen = read("frozen.json")
    if check_original:
        require(digest(raw) == frozen["judge"], "裁判记录已偏离冻结版")
    for name, obj in (("suite", suite), ("outputs", data), ("calibration", cal)):
        require(digest(obj) == frozen[name], name + " 已偏离冻结版")
    gold = select(suite)
    details, pairs, groups, result = compare(suite, data)
    judge = calibrate(cal, raw)
    old, new = [normalize(data, gold, v) for v in ("old", "new")]
    resolution = dict(label=0, evidence="R1 要求完整地点，东门缺公园名")
    wrong = dict(new["A2"], calls=["check:P2", "write:P2", "write:P2"])
    return {
        "921": dict(rows=Counter(r[1] for r in suite["rows"]), gold=Counter(r[2] for r in gold.values())),
        "922": dict(rules=suite["rules"]["notice"], N2=details["N2"], N4=details["N4"]),
        "923": dict(request=gold["A3"], old=old["A3"], new=new["A3"], replay=details["A3"]),
        "924": dict(origin="课堂假设分歧，非真人", labels=[1, 0], pending=adjudicate(1, 0),
                    resolution=resolution, final=adjudicate(1, 0, resolution)),
        "925": dict(version=suite["version"], files=frozen, families=sorted({r[3] for r in gold.values()})),
        "926": dict(input=gold["F8"][4], old=old["F8"], new=new["F8"]),
        "927": dict(fixture=suite["tool_fixture"], A4=details["A4"]),
        "928": dict(A2=details["A2"], repeated=score(gold["A2"], wrong, suite)),
        "929": dict(case="C8.1", seeds=list(range(47, 52)), temperature=.8, trials=judge["repeats"]),
        "930": concurrent_replay(),
        "931": dict(F8=details["F8"], N4=details["N4"]),
        "932": dict(model=raw["model"], items=judge["items"]),
        "933": dict(swaps=judge["swaps"], changed=sum(r["changed"] for r in judge["swaps"])),
        "934": dict(source=cal["origin"], matrix=judge["matrix"], actual_human_labels=None),
        "935": dict(queue=judge["queue"], status="仅生成名单，无人审结果"),
        "936": dict(pairs=pairs, counts=Counter(str(r["delta"]) for r in pairs)),
        "937": dict(columns=["old", "new", "size"], groups=groups),
        "938": bootstrap(pairs),
        "939": dict(assumptions="模拟点数和逻辑毫秒", limits=suite["limits"], candidate=result),
        "940": dict(failed_actions={k: details[k] for k in result["stats"]["losses"]},
                    candidate=result, fallback=compare(suite, data, True)[3],
                    scope="只判断固定规则回放。模型裁判未获准代替人工，真实发布仍需复核。")
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["show", "replay", "verify", "review", "blank", "trace", "compare"])
    p.add_argument("value", nargs="?")
    p.add_argument("--raw", type=Path)
    p.add_argument("--calls", nargs="+", help="替换一条模拟轨迹，按顺序给出动作和目标")
    p.add_argument("--deny", action="store_true", help="模拟拒绝目标对象的写入授权")
    args = p.parse_args()
    if (args.calls or args.deny) and args.mode != "trace":
        p.error("--calls 和 --deny 只供 trace 使用")
    if args.raw and args.mode not in ("replay", "review"):
        p.error("--raw 只供 replay 或 review 使用")
    raw = read(args.raw.resolve() if args.raw else "judge.json")
    if args.mode == "show":
        if args.value not in {str(i) for i in range(921, 941)}:
            p.error("请指定 921 至 940 的课号")
        out = read("results.json")[args.value]
    elif args.mode in ("trace", "compare"):
        suite = read("suite.json")
        require(digest(suite) == read("frozen.json")["suite"], "请在冻结的题库上尝试回放")
        if args.mode == "trace":
            if args.value not in ("A1", "A2", "A3", "A4"):
                p.error("请指定 A1 至 A4 的题号")
            gold = select(suite)
            case = gold[args.value]
            row = normalize(read("outputs.json"), gold, "new")[args.value]
            if args.deny:
                suite["tool_fixture"]["consent"][case[-1]] = False
            if args.calls:
                row = dict(row, calls=args.calls)
            out = dict(request=case, candidate=row, replay=score(case, row, suite))
        else:
            if not args.value:
                p.error("请指定 outputs.json 格式的对照文件")
            data = read(Path(args.value).resolve())
            details, pairs, groups, verdict = compare(suite, data)
            out = dict(input_digest=digest(data), details=details, groups=groups,
                       pairs=pairs, bootstrap=bootstrap(pairs), gate=verdict)
    elif args.mode in ("blank", "review"):
        cal = read("calibration.json")
        if args.mode == "blank":
            out = dict(notice=cal["notice"], question=cal["question"], criteria=cal["criteria"],
                       answers={k: text for k, text, _, _ in cal["cases"]},
                       labels={k: None for k, *_ in cal["cases"]}, source="")
        else:
            if not args.value:
                p.error("请指定已填复核表")
            form = read(Path(args.value).resolve())
            require(form["source"].strip(), "需要填写标注来源")
            require(form["answers"] == {k: text for k, text, _, _ in cal["cases"]} and
                    all(form[k] == cal[k] for k in ("notice", "question", "criteria")), "题面改变")
            out = confusion(form["labels"], calibrate(cal, raw)["predicted"])
    else:
        out = report(raw, check_original=args.raw is None)
        if args.mode == "verify":
            require(digest(out) == digest(read("results.json")), "复算结果不一致")
            out = dict(verified=len(out), regression=out["940"])
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
