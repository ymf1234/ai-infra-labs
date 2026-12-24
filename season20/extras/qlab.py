"""A four-gate count language model with actual four-bit byte streams. CPU only."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import json
from math import exp, fsum, isfinite, log
from pathlib import Path
from struct import pack, unpack

GATES = "北南东西"
TOKENS = "甲乙丙丁"
TRAIN = {"北": "甲"*13+"乙丙", "南": "甲甲乙乙乙", "东": "乙丙丙丙丙", "西": "甲丙丁丁丁丁丁"}
HOLDOUT = tuple(zip(GATES, TOKENS))
SENSITIVE = frozenset({"南"})


def train(data):
    """Add-one smoothed bigram counts, one row for each gate token."""
    if set(data) != set(GATES):
        raise ValueError("训练数据需恰好包含北南东西四个上下文")
    result = []
    for gate in GATES:
        values = Counter(data[gate])
        if set(values) - set(TOKENS):
            raise ValueError("发现未知服务词")
        result.append([values[t] + 1 for t in TOKENS])
    return result


def nibbles(ids):
    """Signed INT4 pairs, first in the low nibble, zero pad for odd length."""
    ids = list(ids)
    if any(type(i) is not int or not -8 <= i <= 7 for i in ids):
        raise ValueError("只允许整数负八至正七")
    ids += [0] * (len(ids) % 2)
    return bytes((a & 15) | ((b & 15) << 4) for a, b in zip(ids[::2], ids[1::2]))


def signed_values(buf, count):
    if type(count) is not int or count < 0 or len(buf) != (count + 1)//2:
        raise ValueError("载荷长度与声明的形状不符")
    if count % 2 and buf[-1] & 0xF0:
        raise ValueError("本练习规定空闲半字节填零")
    values = [(n + 8) % 16 - 8 for b in buf for n in (b & 15, b >> 4)]
    return values[:count]


def _validate(weights):
    if len(weights) != 4 or any(len(r) != 4 for r in weights):
        raise ValueError("参数矩阵形状必须是四乘四")
    for row in weights:
        if any(type(v) not in (float, int) or not isfinite(v) or v < 0 for v in row):
            raise ValueError("计数应为有限非负值")
        if not 0 < sum(row) < float("inf"):
            raise ValueError("没有可归一化的概率质量")


def encode(weights, k):
    """Format matches lesson 400. Rows are quantized before scale serialization."""
    _validate(weights)
    if type(k) is not int or k not in (1, 4):
        raise ValueError("仅支持一份或四份尺度")
    peaks = [max(map(max, weights))] if k == 1 else [max(r) for r in weights]
    scales = [p/7 for p in peaks]
    if not all(0 < s <= 65504 for s in scales):
        raise ValueError("尺度超出 FP16 可用范围")
    ids = [round(v / scales[i % k]) for i, row in enumerate(weights) for v in row]
    raw = bytes([k]) + pack(f"<{k}e", *scales) + nibbles(ids)
    decode(raw)  # catch all-zero rows and scales rounded down to zero
    return raw


def decode(raw):
    if not raw or raw[0] not in (1, 4) or len(raw) != 9 + 2*raw[0]:
        raise ValueError("错误的布局或长度")
    k = raw[0]
    scales = unpack(f"<{k}e", raw[1:-8])
    if not all(isfinite(v) and v > 0 for v in scales):
        raise ValueError("尺度必须是有限正数")
    ids = signed_values(raw[-8:], 16)
    if min(ids) < 0:
        raise ValueError("计数模型不允许负数")
    rows = [[v * scales[i % k] for v in ids[4*i:4*i+4]] for i in range(4)]
    _validate(rows)
    return rows


@dataclass(frozen=True)
class Grade:
    correct: int
    total: int
    ppl: float | None  # None represents unbounded NLL in strict JSON
    missed_sensitive: tuple
    samples: tuple


def evaluate(weights, samples=HOLDOUT):
    _validate(weights)
    details, losses, critical = [], [], []
    for gate, label in samples:
        if gate not in tuple(GATES) or label not in tuple(TOKENS):
            raise ValueError("未知门名或目标词")
        r = weights[GATES.index(gate)]
        p = r[TOKENS.index(label)] / fsum(r)
        winners = [t for t, v in zip(TOKENS, r) if v == max(r)]
        ok = winners == [label]
        details.append({"gate": gate, "label": label, "top": winners, "p": p, "ok": ok})
        losses.append(-log(p) if p > 0 else float("inf"))
        if not ok and gate in SENSITIVE:
            critical.append(gate)
    if not details:
        raise ValueError("评估集为空")
    loss = fsum(losses) / len(details)
    try:
        ppl = exp(loss) if isfinite(loss) else None
    except OverflowError:
        ppl = None
    return Grade(sum(d["ok"] for d in details), len(details), ppl, tuple(critical), tuple(details))


def gatecheck(raw, budget=17, ceiling=1.8):
    """Gate tests are pinned to the four held-out tasks; no substituting easier samples."""
    if type(budget) is not int or budget < 0 or not isfinite(ceiling) or ceiling < 1:
        raise ValueError("无效的验收门限")
    grade = evaluate(decode(raw))
    tests = {"fits": len(raw) <= budget, "top": grade.correct == grade.total,
             "critical": not grade.missed_sensitive,
             "ppl": grade.ppl is not None and grade.ppl <= ceiling}
    return dict(bytes=len(raw), grade=asdict(grade), checks=tests, accepted=all(tests.values()))


def report(budget=17, ceiling=1.8):
    weights = train(TRAIN)
    source = pack("<16e", *sum(weights, []))
    base = unpack("<16e", source)
    grades = {}
    for name, count in (("table", 1), ("row", 4)):
        raw = encode(weights, count)
        grades[name] = dict(hex=raw.hex(), **gatecheck(raw, budget, ceiling))
    return {"baseline": dict(bytes=len(source), grade=asdict(evaluate([base[i:i+4] for i in range(0,16,4)]))),
            "candidates": grades, "accepted": [k for k,v in grades.items() if v["accepted"]]}


def main():
    parser = argparse.ArgumentParser(description="第 400 课 · 四位计数语言模型")
    parser.add_argument("--budget", type=int, default=17)
    parser.add_argument("--ppl-max", type=float, default=1.8)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", type=Path, help="生成一个全新的目录，保存两份参数文件")
    mode.add_argument("--inspect", type=Path, help="只读检查一份 11 或 17 字节的参数文件")
    args = parser.parse_args()
    if args.inspect is not None:
        with args.inspect.open("rb") as f:
            result = gatecheck(f.read(18), args.budget, args.ppl_max)
    else:
        result = report(args.budget, args.ppl_max)
        if args.export is not None:
            args.export.mkdir(parents=True, exist_ok=False)
            for key, data in result["candidates"].items():
                payload = bytes.fromhex(data["hex"])
                path = args.export / (key + ".bin")
                with path.open("xb") as f:
                    f.write(payload)
                if gatecheck(path.read_bytes(),args.budget,args.ppl_max)["grade"] != data["grade"]:
                    raise RuntimeError("重新加载后结果不符")
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
