"""两次伯努利抽样。按付费人数查表，每个表项有两个可调参数。"""
from copy import deepcopy
from math import exp, isclose, prod
from random import Random

TRAIN = {"A": [10, 0, 0], "B": [9, 0, 1], "C": [6, 5, 2], "D": [8, 1, 0]}
HOLDOUT = {"E": [5, 5, 1], "F": [7, 2, 2], "G": [11, 0, 0], "H": [0, 9, 1]}
SIZE, RATE, MOM = 4, 0.4, 0.5


def fare(case):
    a, s, free = case
    if any(type(x) != int or x < 0 for x in case):
        raise ValueError("人数必须是非负整数")
    count = a + s
    face = 30*a + 15*s
    reduction = 3*count if count >= 10 else 0
    return ["G" if count >= 10 else "S", count, face, reduction, face-reduction]


def propose(case, bits):
    a, s, _ = case
    count, face = a+s, 30*a + 15*s
    # 两个开关独立，允许生成互相矛盾的动作，交给外部计价器识别。
    off = bits[1] * count * 3
    return ["G" if bits[0] else "S", count, face, off, face-off]


def grade(case, quote):
    goal = fare(case)
    if (type(quote) != list or len(quote) != 5 or
            any(type(u) != type(v) for u, v in zip(quote, goal))):
        return 0
    return int(quote == goal)


def initial():
    table = {str(n): [0., 0.] for n in (9, 10, 11)}
    return dict(version=0, w=table, m=deepcopy(table), seen={}, log=[])


def task(state, group):
    q = list(TRAIN)[group % len(TRAIN)]
    case = TRAIN[q]
    key = str(sum(case[:2]))
    return dict(group=group, q=q, case=case.copy(), key=key, v=state["version"],
                w=state["w"][key].copy())


def prob(w):
    return [1/(1+exp(-t)) for t in w]


def likelihood(p, bits):
    return [u if a else 1-u for u, a in zip(p, bits)]


def draw(job, slot):
    seed = SIZE*(job["group"]+1)+slot
    rng = Random(seed)
    rolls = [rng.random(), rng.random()]
    p = prob(job["w"])
    bits = [int(u < t) for u, t in zip(rolls, p)]
    return dict(id=f"{job['group']}.{slot}", seed=seed, rolls=rolls, bits=bits,
                behavior=likelihood(p, bits), quote=propose(job["case"], bits))


def sample(job):
    return [draw(job, i) for i in range(SIZE)]


def mark(job, rows):
    return [dict(row, reward=grade(job["case"], row["quote"])) for row in rows]


def scored(job):
    return mark(job, sample(job))


def matches(value, ref):
    """校对导出的记录。跨平台 libm 末位可略有不同，严格区分整数、浮点和布尔。"""
    if type(value) is not type(ref):
        return False
    if isinstance(ref, list):
        return len(value) == len(ref) and all(matches(x,y) for x,y in zip(value,ref))
    if isinstance(ref, dict):
        return value.keys() == ref.keys() and all(matches(value[k],ref[k]) for k in ref)
    if isinstance(ref, float):
        return isclose(value, ref, rel_tol=1e-12, abs_tol=1e-14)
    return value == ref


def check(job, rows):
    expected = scored(job)
    if len(rows) != SIZE:
        raise ValueError("组不完整")
    for row, ref in zip(rows, expected):
        if row.keys() != ref.keys():
            raise ValueError("轨迹字段不完整")
        for key in ref:
            if not matches(row[key],ref[key]):
                raise ValueError(f"轨迹字段异常 {key}")


def update(state, job, rows, limit=2):
    """单写者按组提交。权重在组内固定，首次有效处理才记录，超龄组也记账。"""
    group, key = str(job["group"]), job["key"]
    if group in state["seen"]:
        if not matches(state["seen"][group], [job, rows]) or state["seen"][group] != [job, rows]:
            raise ValueError("同一组出现冲突结果")
        return "duplicate"
    v = state["version"]
    lag = v-job["v"]
    if lag < 0:
        raise ValueError("未来版本")
    check(job, rows)
    state["seen"][group] = deepcopy([job, rows])
    w, m = state["w"][key], state["m"][key]
    p = prob(w)
    ratios = [prod(likelihood(p, r["bits"]))/prod(r["behavior"]) for r in rows]
    accepted = lag <= limit
    entry = dict(group=job["group"], key=key, sample_v=job["v"], before=v, lag=lag,
                 status="apply" if accepted else "drop", ratio=ratios, start=w.copy())
    if accepted:
        grad = [sum(r["reward"]*weight*(r["bits"][j]-p[j])
                    for r, weight in zip(rows, ratios))/SIZE for j in (0, 1)]
        for j in (0, 1):
            m[j] = MOM*m[j] + grad[j]
            w[j] += RATE*m[j]
        state["version"] += 1
        entry.update(gradient=grad, momentum=m.copy())
    entry.update(after=state["version"], end=w.copy())
    state["log"].append(entry)
    return entry["status"]


def quality(state):
    """逐题枚举四种动作的精确期望，省去对抽样准确率的估计。"""
    scores = {}
    for q, case in HOLDOUT.items():
        p = prob(state["w"][str(sum(case[:2]))])
        scores[q] = sum(prod(likelihood(p, [a,b]))*grade(case, propose(case, [a,b]))
                        for a in (0,1) for b in (0,1))
    return dict(per_case=scores, expected=sum(scores.values())/len(scores))
