"""Pure Python, CPU, 8 x 8. The training program alone needs torch."""
from functools import lru_cache
from pathlib import Path
from random import Random
from math import cos, sin, sqrt, exp
import json

ROOT = Path(__file__).resolve().parent
WEIGHTS = ROOT/"weights.json"
N = 32
PROMPTS = {"圆月": [1, 0], "弯道": [0, 1], "": [0, 0]}


@lru_cache(maxsize=2)
def network(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def alpha(t):
    return cos(1.52*t/N)**2


def mix(clean, noise, t):
    a = alpha(t)
    return [sqrt(a)*c + sqrt(1-a)*e for c, e in zip(clean, noise, strict=True)]


def predict(z, t, label, path=WEIGHTS):
    v = z + [cos(1.52*t/N), sin(1.52*t/N)] + PROMPTS[label]
    for index, (rows, bias) in enumerate(network(path)["layers"]):
        v = [sum(map(float.__mul__, row, v)) + b for row, b in zip(rows, bias)]
        if index < 2:
            v = [x/(1+exp(-x)) for x in v]
    return [x+d for x, d in zip(z, v)]


def schedule(steps):
    if type(steps) != int or not 1 <= steps <= N:
        raise ValueError("steps must be an integer in [1,32]")
    return [round(N*i/steps) for i in range(steps, -1, -1)]


def trajectory(seed=44, label="圆月", steps=8, guide=1.5, eta=0, path=WEIGHTS):
    times = schedule(steps)
    if label not in PROMPTS or not 0 <= guide <= 5 or not 0 <= eta <= 1:
        raise ValueError("unsupported label, guide or eta")
    rng = Random(seed)
    z = [rng.gauss(0, 1) for _ in range(64)]
    yield times[0], z
    for t, next_t in zip(times, times[1:]):
        a, p = alpha(t), alpha(next_t)
        u = predict(z, t, "", path)
        c = predict(z, t, label, path)
        eps = [i+guide*(j-i) for i, j in zip(u, c)]
        clean = [max(-1., min(1., (x-sqrt(1-a)*e)/sqrt(a))) for x, e in zip(z, eps)]
        sigma = eta*sqrt((1-p)/(1-a)*(1-a/p))
        direction = sqrt(max(0, 1-p-sigma*sigma))
        z = [sqrt(p)*x + direction*e + (sigma*rng.gauss(0, 1) if sigma else 0)
             for x, e in zip(clean, eps)]
        yield next_t, z


def sample(**kwargs):
    return list(trajectory(**kwargs))[-1][1]


def grid(z):
    return ["".join("#" if v > 0 else "." for v in z[i:i+8]) for i in range(0, 64, 8)]


def moon():
    return [1. if (i%8-3.5)**2 + (i//8-3.5)**2 < 2.5**2 else -1. for i in range(64)]


def overlap(z, target):
    pairs = list(zip(z, target, strict=True))
    return round(sum(min(a,b)>0 for a,b in pairs)/max(1, sum(max(a,b)>0 for a,b in pairs)), 4)
