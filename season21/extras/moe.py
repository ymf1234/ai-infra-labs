"""Lesson 420. Three-expert sparse forward pass and independent acceptance oracle.

Use Python 3.10+ with only the standard library. All identifiers are batch-local.
Each logical rank beyond serial mode has its own persistent single-process pool.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, replace
import json
from math import exp, fsum, isclose, isfinite, log
from multiprocessing import get_context
import os
import sys

FAULTS = ("none", "drop", "duplicate", "wrong-expert", "wrong-weight",
          "bad-value", "nonfinite", "overwrite", "swap")
DEFAULT_INPUT = (-2., -1., 0., 1., 2.)


class Rejected(ValueError):
    """A named check failed. Fail closed, without exposing a partial answer."""

    def __init__(self, stage, detail):
        self.stage = stage
        self.detail = detail
        super().__init__(stage, detail)

    def __str__(self):
        return f"{self.stage}: {self.detail}"


@dataclass(frozen=True)
class Ticket:
    pos: int
    slot: int
    expert: int
    weight: float
    x: float

    @property
    def key(self):
        return self.pos, self.slot, self.expert


@dataclass(frozen=True)
class Reply:
    key: tuple[int, int, int]
    rank: int
    weight: float
    value: float


def close(a, b):
    return (isfinite(a) and isfinite(b) and
            isclose(a, b, rel_tol=1e-12, abs_tol=1e-12))


def prepare(inputs, cap, workers, fault):
    if type(cap) is not int or cap < 1:
        raise Rejected("input", "每轮每专家容量必须是正整数")
    if type(workers) is not int or not 1 <= workers <= 3:
        raise Rejected("input", "进程数只支持 1、2、3")
    if fault not in FAULTS:
        raise Rejected("input", "未知故障名称")
    xs = list(inputs)
    if not 1 <= len(xs) <= 4096:
        raise Rejected("input", "词元数量必须在 1 到 4096 之间")
    for t, x in enumerate(xs):
        if type(x) not in (int, float) or not -500 <= x <= 500:
            raise Rejected("input", f"位置 {t} 需要 [-500, 500] 的有限标量")
    return list(map(float, xs))


def route(xs):
    """Apply the gate and renormalize the two selected exponentials."""
    tickets = []
    for t, x in enumerate(xs):
        scores = [x*log(3), 0., -x*log(3)]
        ids = sorted(range(3), key=lambda e: (-scores[e], e))[:2]
        masses = [exp(scores[e] - scores[ids[0]]) for e in ids]
        denominator = fsum(masses)
        for j, e in enumerate(ids):
            tickets.append(Ticket(t, j, e, masses[j]/denominator, x))
    return tickets


def reference(xs):
    """Closed form for these fixed weights. No sorting, dispatch or expert calls."""
    return [x + (2 if x >= 0 else -2)/(1 + 3.0**(-abs(x))) for x in xs]


def verify_route(xs, tickets):
    if len(tickets) != 2*len(xs):
        raise Rejected("route", "每个词元必须有两条路")
    for t, x in enumerate(xs):
        a, b = tickets[2*t:2*t+2]
        leader = 2 if x < 0 else 0
        share = 1/(1 + 3.0**(-abs(x)))
        if (a.key != (t, 0, leader) or b.key != (t, 1, 1) or
                a.x != x or b.x != x or not close(a.weight, share) or
                not close(b.weight, 1-share) or not close(a.weight+b.weight, 1)):
            raise Rejected("route", f"位置 {t} 的名单或权重与独立规则不符")


def split_waves(tickets, cap):
    qs = [deque() for _ in range(3)]
    for ticket in tickets:
        qs[ticket.expert].append(ticket)
    while any(qs):
        yield [[q.popleft() for _ in range(min(cap, len(q)))] for q in qs]


def run_rank(rank, workers, payload):
    replies = []
    for ticket in payload:
        e, x = ticket.expert, ticket.x
        if e % workers != rank or e not in (0, 1, 2):
            raise Rejected("dispatch", f"路由 {ticket.key} 发往错误的工作进程")
        if e == 0:
            v = max(x, 0.) + 2
        elif e == 1:
            v = x
        else:
            v = min(x, 0.) - 2
        replies.append(Reply(ticket.key, rank, ticket.weight, v))
    return os.getpid(), replies


def execute(tickets, cap, workers):
    """Simulate synchronous waves. Each rank owns experts e where e % workers == rank."""
    results, log_rows, pids = [], [], set()
    with ExitStack() as stack:
        if workers > 1:
            ctx = get_context("spawn")
            pools = [stack.enter_context(ProcessPoolExecutor(1, mp_context=ctx))
                     for _ in range(workers)]
        for groups in split_waves(tickets, cap):
            by_rank = [[] for _ in range(workers)]
            for e, items in enumerate(groups):
                by_rank[e % workers].extend(items)
            log_rows.append([len(group) for group in groups])
            if workers == 1:
                completed = [run_rank(0, workers, by_rank[0])]
            else:
                jobs = [pools[r].submit(run_rank, r, workers, items)
                        for r, items in enumerate(by_rank) if items]
                completed = [job.result(timeout=30) for job in jobs]
            for pid, replies in completed:
                pids.add(pid)
                results.extend(replies)
    return results, log_rows, len(pids)


def inject(replies, fault):
    rows = list(replies)
    r = rows[0]
    t, j, e = r.key
    if fault == "drop":
        rows.pop(0)
    elif fault == "duplicate":
        rows[1] = r
    elif fault == "wrong-expert":
        rows[0] = replace(r, key=(t, j, (e+1)%3))
    elif fault == "wrong-weight":
        rows[0] = replace(r, weight=r.weight+0.125)
    elif fault == "bad-value":
        rows[0] = replace(r, value=r.value+1)
    elif fault == "nonfinite":
        rows[0] = replace(r, value=float("nan"))
    return rows


def merge(xs, tickets, replies, workers, fault):
    expected = Counter(t.key for t in tickets)
    actual = Counter(r.key for r in replies)
    if expected != actual:
        missing = sorted((expected-actual).elements())
        extra = sorted((actual-expected).elements())
        raise Rejected("identity", f"缺少 {missing[:3]}，多出 {extra[:3]}")
    book = {t.key: t for t in tickets}
    out = [0.]*len(xs)
    for r in replies:
        t, j, e = r.key
        if r.rank != e % workers:
            raise Rejected("dispatch", f"回包 {r.key} 来源进程不符")
        if not close(r.weight, book[r.key].weight):
            raise Rejected("weight", f"回包 {r.key} 的份额不符")
        # The first branch has the sign of the input (zero uses the positive arm).
        want = xs[t] if j else xs[t] + (-2 if xs[t] < 0 else 2)
        if not close(r.value, want):
            raise Rejected("expert", f"回包 {r.key} 的专家原值异常")
        part = r.weight*r.value
        if fault == "overwrite":
            out[t] = part
        else:
            out[t] += part
    if fault == "swap":
        if len(out) < 2:
            raise Rejected("injection", "交换故障至少需要两个位置")
        out[0], out[1] = out[1], out[0]
    ref = reference(xs)
    for i, (y, z) in enumerate(zip(out, ref)):
        if not close(y, z):
            raise Rejected("output", f"位置 {i} 得到 {y:.9g}，参考 {z:.9g}")
    if fault != "none":
        raise Rejected("injection", "当前样本未暴露所选故障，请更换输入")
    return out, ref


def forward(inputs=DEFAULT_INPUT, cap=2, workers=1, reverse=True, fault="none", trace=False):
    xs = prepare(inputs, cap, workers, fault)
    tickets = route(xs)
    verify_route(xs, tickets)
    replies, waves, active = execute(tickets, cap, workers)
    if reverse:
        replies.reverse()
    replies = inject(replies, fault)
    out, ref = merge(xs, tickets, replies, workers, fault)
    report = dict(ok=True, inputs=xs, workers=workers, active_compute_pids=active,
                  cap=cap, tickets=len(tickets), waves=waves,
                  loads=[sum(ns) for ns in zip(*waves)], output=out, reference=ref,
                  max_abs_error=max(abs(a-b) for a,b in zip(out,ref)))
    if trace:
        report["routes"] = [dict(key=t.key, weight=t.weight) for t in tickets]
        report["returns"] = [dict(key=r.key, rank=r.rank, raw=r.value,
                                  contribution=r.weight*r.value) for r in replies]
    return report


def main():
    parser = argparse.ArgumentParser(description="第 420 课 · 检查三选二混合专家层")
    parser.add_argument("--inputs", type=float, nargs="+", default=DEFAULT_INPUT)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cap", type=int, default=2)
    parser.add_argument("--fault", choices=FAULTS, default="none")
    parser.add_argument("--ordered", action="store_true", help="保留按轮次和进程收集的次序")
    parser.add_argument("--trace", action="store_true", help="打印分派及回包明细")
    args = parser.parse_args()
    try:
        result = forward(args.inputs, args.cap, args.workers,
                         not args.ordered, args.fault, args.trace)
    except Rejected as exc:
        print(json.dumps(dict(ok=False, stage=exc.stage, detail=exc.detail),
                         ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
