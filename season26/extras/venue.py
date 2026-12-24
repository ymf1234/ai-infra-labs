"""球馆验收台，按入口票核账、还原并行请求、核对资源单。仅用 Python 标准库。"""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import re
from statistics import median


CASE = Path(__file__).with_name("case.json")
EDGES_MS = (250, 500, 1000)
BP = 10_000


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def integer(value, name, low=0, high=10**12):
    require(type(value) is int and low <= value <= high, f"{name} 必须是 {low} 到 {high} 的整数")
    return value


def string(value, name):
    require(
        isinstance(value, str) and value.strip() and len(value) <= 256, f"{name} 需要非空短文本"
    )
    return value


def exact(row, names):
    require(isinstance(row, dict) and set(row) == set(names.split()), f"应包含且仅包含 {names}")


def items(rows, name, empty=False):
    require(isinstance(rows, list) and (empty or rows), f"{name} 列表缺失或为空")
    return rows


def load(path=CASE):
    def object_pairs(pairs):
        row = dict(pairs)
        require(len(row) == len(pairs), "JSON 出现重复键")
        return row

    def reject(value):
        raise ValueError("样本用整数记账，不接受浮点数或特殊数值")

    data = json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=object_pairs,
        parse_float=reject,
        parse_constant=reject,
    )
    exact(data, "tickets acceptance baseline expanded monitoring")
    return data


def judgments(tickets):
    expected = {}
    for row in items(tickets, "入口"):
        exact(row, "q expected")
        q = integer(row["q"], "票号", 1)
        require(q not in expected, f"入口票号 {q} 重复")
        expected[q] = string(row["expected"], "标准路线")
    return expected


def reconcile(expected, events, deadline):
    """输入为封账后的全量窗口。缺失终态时拒绝签字，不能自行缩小分母。"""
    integer(deadline, "末字期限", 1)
    unique, runs = {}, defaultdict(dict)
    for event in items(events, "投递"):
        exact(event, "event q run final status elapsed_ms answer")
        eid = string(event["event"], "事件键")
        q = integer(event["q"], "票号", 1)
        r = integer(event["run"], "尝试号", 1)
        require(q in expected, f"入口不存在票号 {q}")
        integer(event["elapsed_ms"], "从入口起算的耗时")
        status = integer(event["status"], "状态码", 100, 599)
        require(type(event["final"]) is bool, "final 必须为布尔值")
        if status == 200:
            string(event["answer"], "返回路线")
            require(event["final"], "成功回包应结束串行重试")
        else:
            require(event["answer"] is None, "失败回包不应携带路线")
        if eid in unique:
            require(event == unique[eid], f"投递冲突 {eid}")
            continue
        require(r not in runs[q], f"同次执行有多个不同事件，票号 {q} 尝试 {r}")
        unique[eid] = event
        runs[q][r] = event

    outcomes = []
    for q in sorted(expected):
        seq = [row for _, row in sorted(runs[q].items())]
        require(
            seq and [r["run"] for r in seq] == list(range(1, len(seq) + 1)),
            f"票 {q} 的执行序号不连续",
        )
        require(
            [r["final"] for r in seq] == [False] * (len(seq) - 1) + [True],
            f"票 {q} 的终态不唯一或缺失",
        )
        times = [r["elapsed_ms"] for r in seq]
        require(times == sorted(times), f"票 {q} 的执行时间倒退")
        last = seq[-1]
        ok = last["status"] == 200
        fast = ok and times[-1] <= deadline
        wrong = ok and last["answer"] != expected[q]
        issues = []
        if not ok:
            issues.append("failed")
        else:
            if not fast:
                issues.append("late")
            if wrong:
                issues.append("wrong")
        outcomes.append(
            dict(
                q=q,
                attempts=len(seq),
                attempt_end_ms=times,
                ok=ok,
                fast=fast,
                elapsed_ms=times[-1],
                good=not issues,
                issues=issues,
            )
        )
    durations = sorted(o["elapsed_ms"] for o in outcomes if o["ok"])
    n, ok = len(expected), len(durations)
    good = sum(o["good"] for o in outcomes)
    # 最近秩，向上取整。只给 HTTP 200 业务终态计延迟桶。
    return dict(
        ingress=n,
        deliveries=len(events),
        attempts=len(unique),
        retries=len(unique) - n,
        duplicates=len(events) - len(unique),
        success=ok,
        fast=sum(o["fast"] for o in outcomes),
        good=good,
        bad=n - good,
        good_rate=good / n,
        median_ms=median(durations) if ok else None,
        p95_ms=durations[(95 * ok + 99) // 100 - 1] if ok else None,
        buckets=[sum(t <= b for t in durations) for b in EDGES_MS] + [ok],
        sum_ms=sum(durations),
        tickets=outcomes,
    )


def hex_id(s, width):
    require(
        isinstance(s, str) and re.fullmatch("[0-9a-f]{" + str(width) + "}", s) and int(s, 16) != 0,
        "非法追踪号或跨度号",
    )
    return s


def investigate(trace, outcomes):
    """parent 表示嵌套，after 表示必须完成的前驱。只在完整计时的教学 DAG 上求路长。"""
    exact(trace, "q trace_id spans token_ms logs")
    tid = hex_id(trace["trace_id"], 32)
    q = integer(trace["q"], "被追踪票号", 1)
    ticket = next((o for o in outcomes if o["q"] == q), None)
    require(ticket and ticket["ok"], "指定的流式样本必须有成功终态")
    spans, names = {}, {}
    for s in items(trace["spans"], "跨度"):
        exact(s, "id parent stage start_ms end_ms after")
        k = hex_id(s["id"], 16)
        name = string(s["stage"], "阶段名")
        require(k not in spans and name not in names, "跨度号或阶段名重复")
        start = integer(s["start_ms"], "起点")
        integer(s["end_ms"], "终点", start)
        deps = items(s["after"], "前驱", empty=True)
        for dep in deps:
            hex_id(dep, 16)
        require(len(deps) == len(set(deps)), "前驱重复")
        spans[k], names[name] = s, k
    require(
        set(names) == {"gateway", "queue", "search_timeout", "search_retry", "guard", "generate"},
        "当前实验要求网关及五个完整阶段",
    )
    gateway = names["gateway"]
    root = spans[gateway]
    require(
        root["parent"] is None
        and root["after"] == []
        and root["start_ms"] == 0
        and root["end_ms"] == ticket["elapsed_ms"],
        "网关与业务终态时钟不符",
    )
    children = {k: s for k, s in spans.items() if k != gateway}
    timing, visiting = {}, set()

    def walk(k):
        if k in timing:
            return timing[k]
        require(k in children and k not in visiting, "缺失前驱或依赖成环")
        s = children[k]
        require(s["parent"] == gateway and s["end_ms"] <= root["end_ms"], "父号错误或超出网关时间")
        visiting.add(k)
        candidates = [walk(dep) for dep in s["after"]]
        start, path = max(candidates, default=(0, []))
        require(s["start_ms"] == start, f"{s['stage']} 与前驱重叠或存在未记录等待")
        timing[k] = (start + s["end_ms"] - s["start_ms"], path + [s["stage"]])
        visiting.remove(k)
        return timing[k]

    for k in children:
        walk(k)
    prerequisites = {
        "queue": set(),
        "search_timeout": {"queue"},
        "search_retry": {"search_timeout"},
        "guard": {"queue"},
        "generate": {"search_retry", "guard"},
    }
    for name, needs in prerequisites.items():
        require(
            {spans[k]["stage"] for k in spans[names[name]]["after"]} == needs, f"{name} 依赖不符"
        )
    require(
        ticket["attempt_end_ms"] == [spans[names["search_timeout"]]["end_ms"], root["end_ms"]],
        "被追踪的两次尝试与终态日志不符",
    )
    elapsed, critical = timing[names["generate"]]
    require(elapsed == root["end_ms"], "生成结束时间未覆盖网关末字")
    durations = {s["stage"]: s["end_ms"] - s["start_ms"] for s in children.values()}
    tokens = items(trace["token_ms"], "词元时间")
    for t in tokens:
        integer(t, "词元时间", spans[names["generate"]]["start_ms"], elapsed)
    require(tokens == sorted(tokens) and tokens[-1] == elapsed, "词元时序或末字时间不符")
    gaps = [b - a for a, b in zip(tokens, tokens[1:])]
    logs = []
    for e in items(trace["logs"], "日志", empty=True):
        exact(e, "trace_id span_id detail")
        pair = hex_id(e["trace_id"], 32), hex_id(e["span_id"], 16)
        string(e["detail"], "日志内容")
        if pair == (tid, names["search_timeout"]):
            logs.append(e["detail"])
    return dict(
        q=q,
        trace_id=tid,
        critical=critical,
        elapsed_ms=elapsed,
        sum_child_ms=sum(durations.values()),
        durations_ms=durations,
        ttft_ms=tokens[0],
        gaps_ms=gaps,
        max_gap_ms=max(gaps, default=None),
        mean_gap_ms=sum(gaps) / len(gaps) if gaps else None,
        timeout_evidence=logs,
    )


def allocate(total, direct):
    """公摊按两队直接费加权。向下取整后余分给余数较大的一方，平局东队先。"""
    require(type(direct) is list and len(direct) == 2, "需要东、西两队的直接费")
    for n in direct:
        integer(n, "直接费")
    active = sum(direct)
    require(active <= total, "直接费超过账单")
    common = total - active
    shares = [0, 0]
    if active:
        parts = [divmod(common * n, active) for n in direct]
        shares = [p[0] for p in parts]
        if sum(shares) < common:
            shares[0 if parts[0][1] >= parts[1][1] else 1] += 1
    return {
        "east": direct[0] + shares[0],
        "west": direct[1] + shares[1],
        "unassigned": common - sum(shares),
    }


def account(bill, good):
    """先用分数累计所有预留资源，再与同窗账单核对。"""
    exact(bill, "window_s fixed_fen statement_fen reservations direct_fen")
    integer(good, "合格交付数")
    limit = integer(bill["window_s"], "成本窗口秒", 1)
    fixed = integer(bill["fixed_fen"], "固定支出")
    statement = integer(bill["statement_fen"], "账单")
    by_worker = defaultdict(list)
    active = idle = Fraction(0)
    for s in items(bill["reservations"], "资源区间"):
        exact(s, "worker start_s end_s busy_s fen_per_minute")
        k = string(s["worker"], "设备编号")
        start = integer(s["start_s"], "预留开始", 0, limit - 1)
        end = integer(s["end_s"], "预留结束", start + 1, limit)
        busy = integer(s["busy_s"], "忙时", 0, end - start)
        rate = Fraction(integer(s["fen_per_minute"], "每分钟费用"), 60)
        by_worker[k].append((start, end))
        active += rate * busy
        idle += rate * (end - start - busy)
    for intervals in by_worker.values():
        intervals.sort()
        require(all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:])), "同卡预留区间重叠")
    require(fixed + active + idle == statement, "资源分项和账单不符，拒绝签字")
    split = allocate(statement, bill["direct_fen"])
    require(
        active == sum(bill["direct_fen"]) and sum(split.values()) == statement, "直接费或分摊不平"
    )
    return dict(
        active_fen=float(active),
        idle_fen=float(idle),
        fixed_fen=fixed,
        total_fen=statement,
        allocation_fen=split,
        unit_fen=statement / good if good else None,
    )


def compare(data):
    exact(data, "tickets acceptance baseline expanded monitoring")
    policy = data["acceptance"]
    exact(policy, "deadline_ms min_good_bp max_p95_ms max_bill_fen min_saving_bp")
    for k, val in policy.items():
        integer(val, k, 0 if k.endswith("_bp") else 1, BP if k.endswith("_bp") else 10**12)
    expected = judgments(data["tickets"])
    result = {}
    for mode in ("baseline", "expanded"):
        scenario = data[mode]
        exact(scenario, "events trace bill")
        stats = reconcile(expected, scenario["events"], policy["deadline_ms"])
        trace = investigate(scenario["trace"], stats["tickets"])
        bill = account(scenario["bill"], stats["good"])
        result[mode] = dict(stats=stats, trace=trace, bill=bill)
    require(
        data["baseline"]["bill"]["window_s"] == data["expanded"]["bill"]["window_s"],
        "两个版本的计费窗口不等长",
    )
    a, b = result["baseline"], result["expanded"]
    require(a["trace"]["q"] == b["trace"]["q"], "性能对照必须是同一张票")
    before, after = a["stats"], b["stats"]
    ca, cb = a["bill"]["total_fen"], b["bill"]["total_fen"]
    saving = (
        1 - Fraction(cb * before["good"], ca * after["good"])
        if ca and after["good"] and before["good"]
        else None
    )
    gain, loss = [], []
    for left, right in zip(before["tickets"], after["tickets"], strict=True):
        require(left["q"] == right["q"], "票号不配对")
        if left["good"] != right["good"]:
            (loss if left["good"] else gain).append(left["q"])
    checks = dict(
        quality=after["good"] * BP >= policy["min_good_bp"] * len(expected),
        tail=after["p95_ms"] is not None and after["p95_ms"] <= policy["max_p95_ms"],
        budget=cb <= policy["max_bill_fen"],
        savings=saving is not None and saving * BP >= policy["min_saving_bp"],
        no_regression=not loss,
        allocated=not any(x["bill"]["allocation_fen"]["unassigned"] for x in [a, b]),
    )
    ta, tb = a["trace"], b["trace"]
    result["decision"] = dict(
        accept=all(checks.values()),
        checks=checks,
        gained=gain,
        lost=loss,
        remaining=[o["q"] for o in after["tickets"] if not o["good"]],
        bill_change_fen=cb - ca,
        saving_ratio=float(saving) if saving is not None else None,
        saved_ms=ta["elapsed_ms"] - tb["elapsed_ms"],
        stage_saved_ms={k: v - tb["durations_ms"][k] for k, v in ta["durations_ms"].items()},
    )
    return result
