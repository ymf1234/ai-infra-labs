"""Finite vocabulary, hand-set linear weights, explicit refusal."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVENT = json.loads((ROOT / "event.json").read_text(encoding="utf-8"))
KEYS = ["date", "time", "place", "distance"]
WORDS = ["几号", "日期", "哪天", "几点开跑", "开跑时间", "几时",
         "哪里集合", "集合地点", "在哪集合", "跑多远", "几公里", "赛程距离"]
WEIGHTS = [[(0.52 if j == 5 else 1.05) if j//3 == i else 0.
            for j in range(12)] for i in range(4)]
CASES = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))

def encode(text):
    return [float(text == term) for term in WORDS]

def choose(scores):
    if len(scores) != 4:
        raise ValueError("need four scores")
    winners = [i for i, v in enumerate(scores) if v >= .5]
    return KEYS[winners[0]] if len(winners) == 1 else None

def quantize(bits):
    if bits not in (4, 8):
        raise ValueError("use 4 or 8")
    scale = max(map(max, WEIGHTS)) / (2**(bits-1)-1)
    return [[round(x/scale)*scale for x in row] for row in WEIGHTS]

def score(features, weights):
    if len(features) != 12 or len(weights) != 4 or any(len(w)!=12 for w in weights):
        raise ValueError("shape mismatch")
    return [sum(a*b for a,b in zip(w, features)) for w in weights]

def ask(text, weights=WEIGHTS):
    field = choose(score(encode(text), weights))
    return EVENT[field] if field else None

def assess(weights=WEIGHTS):
    got = [ask(q, weights) for q, _ in CASES]
    lost = [q for (q,v),pred in zip(CASES,got) if v!=pred]
    return {"ok":len(CASES)-len(lost), "wrong":lost,
            "answers":sum(pred == v and v is not None for (_,v),pred in zip(CASES,got)),
            "refusals":sum(pred is None and v is None for (_,v),pred in zip(CASES,got))}
