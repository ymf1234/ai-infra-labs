"""夜跑活动的小型离线账簿。所有身份、规则、材料和批准都是自编样本。"""
from collections import defaultdict, Counter, deque
from hashlib import sha256
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
ROLES = ("观众", "志愿者", "内部")
SCORES = {"C1": 9, "V1": 8, "B1": 7}
PARENTS = {"M1": [], "M2": [], "M3": ["M1"]}
CASEBOOK = [(1079, "V1", True), (1080, "V1", False), (1081, "V1", False),
            (1081, "B1", True), (1081, "C1", False), (1081, "X1", False)]


def load():
    return json.loads((ROOT / "assets.json").read_text(encoding="utf-8"))


def digest(record):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()


def inventory(stock, registry, runs, snapshots, sources):
    """第 957 课。每件按第一处断点报错，缺实物另列。"""
    status = {}
    for model in sorted(stock):
        if model not in registry:
            status[model] = "未登记"
            continue
        run = registry[model]
        if run not in runs:
            status[model] = "缺任务"
            continue
        batch = runs[run]
        if batch not in snapshots:
            status[model] = "缺快照"
        elif not snapshots[batch]:
            status[model] = "空批次"
        else:
            gap = sorted(set(snapshots[batch]) - set(sources))
            status[model] = "缺来源 " + ",".join(gap) if gap else "齐全"
    return status, sorted(set(registry) - set(stock))


def training_errors(data, model, blocked=(), parents=PARENTS, stack=()):
    """沿每条父代关系检查输入，阻止未知父代、循环和含糊的任务引用。"""
    if model in stack:
        return [model + " 循环"]
    jobs = [run for run in data["runs"].values() if run.get("model") == model]
    if len(jobs) != 1 or model not in parents:
        return [model + " 来源待查"]
    refs = data["snapshots"].get(jobs[0].get("data"))
    if not refs:
        return [model + " 无有效快照"]
    errors = []
    for ref in refs:
        source = data["sources"].get(ref)
        if not source or source.get("train") is not True or ref in blocked:
            errors.append(model + " 不准训练 " + ref)
    for upstream in parents[model]:
        errors.extend(training_errors(data, upstream, blocked, parents, stack + (model,)))
    return errors


def edges_for(data):
    """方向从来源指向直接使用者，保留一个部署的多条上游边。"""
    edges = defaultdict(list)
    for batch, refs in data["snapshots"].items():
        for ref in refs:
            edges[ref].append(batch)
    for run, info in data["runs"].items():
        edges[info["data"]].append(run)
        edges[run].append(info["model"])
    for child, parents in PARENTS.items():
        for base in parents:
            edges[base].append(child)
    for index, refs in data["indexes"].items():
        for ref in refs:
            edges[ref].append(index)
    for service, info in data["deployments"].items():
        edges[info["index"]].append(service)
        edges[info["model"]].append(service)
    return edges


def descendants(edges, source):
    seen, queue, connections = {source}, deque([source]), []
    while queue:
        node = queue.popleft()
        for child in edges.get(node, []):
            connections.append([node, child])
            if child not in seen:
                queue.append(child)
                seen.add(child)
    return sorted(seen), connections


def can_read(data, role, ref, blocked=()):
    record = data["sources"].get(ref, {})
    return role in ROLES and ref not in blocked and role in record.get("read", [])


def can_reuse(data, role, refs, blocked=()):
    return bool(refs) and all(can_read(data, role, ref, blocked) for ref in refs)


def search(data, role, k=1, blocked=()):
    if k < 0:
        raise ValueError("条数必须非负")
    permitted = [r for r in data["sources"] if can_read(data, role, r, blocked)]
    eligible = [r for r in permitted if r in SCORES]
    return sorted(eligible, key=lambda r: (-SCORES[r], r))[:k]


def cache_key(actor, area, policy, index, question):
    return actor, area, policy, index, question


def compare(expected, actual):
    pairs = list(zip(expected, actual, strict=True))
    if not pairs:
        raise ValueError("回放不能为空")
    return {"错放题号": [i for i, (e, a) in enumerate(pairs, 1) if not e and a],
            "错拒题号": [i for i, (e, a) in enumerate(pairs, 1) if e and not a]}


def replay(data, mode):
    if mode not in ("旧卡", "逐次复核", "全部拒绝"):
        raise ValueError(mode)
    got = []
    for time, ref, _ in CASEBOOK:
        role = "志愿者" if mode == "旧卡" or time < 1080 else "观众"
        got.append(mode != "全部拒绝" and can_read(data, role, ref))
    return {"决定": got, **compare([e for _, _, e in CASEBOOK], got)}


def intake(form, data):
    required = ("模型", "词表", "环境", "任务", "报告")
    missing = [key for key in required if not isinstance(form.get(key), str)
               or not form[key].strip()]
    if missing:
        return ["缺少" + field for field in missing]
    task = data["runs"].get(form["任务"])
    if not task or task.get("model") != form["模型"]:
        return ["任务与产物不匹配"]
    return training_errors(data, form["模型"])


# 只在内存中处理有序的文件名、字节对，不执行任何包内内容。
BUNDLE = (("model", b"M3"), ("vocab", b"east,north"), ("env", b"reader-1"))


def verify_bundle(items, manifest):
    repeated = sorted(k for k, count in Counter(k for k, _ in items).items() if count > 1)
    if repeated:
        return {"重复登记": repeated}
    got = {k: sha256(v).hexdigest() for k, v in items}
    errors = {"缺少": sorted(set(manifest) - set(got)),
              "多出": sorted(set(got) - set(manifest)),
              "不符": sorted(k for k in got if k in manifest and got[k] != manifest[k])}
    return {k: v for k, v in errors.items() if v}


def approved_packet():
    return json.loads((ROOT / "approval.json").read_text(encoding="utf-8"))


def profile(data):
    """纳入 M3 和其父 M1 的输入，避免批准后同名快照被悄悄替换。"""
    release = data["deployments"].get("S3", {})
    inputs = {name: data["snapshots"].get(name) for name in ("D1", "D3")}
    jobs = {name: data["runs"].get(name) for name in ("R1", "R3")}
    rows = {name: data["sources"].get(name) for name in ("A1", "B1")}
    return {"部署": release, "词表": "T1", "环境": "E1", "题集": "Q2",
            "输入摘要": digest([inputs, jobs, rows, data["indexes"].get("I3"), PARENTS])}


def score(report):
    """评测为预制的逐题判定，验证的是覆盖与验收逻辑。"""
    entries = report.get("题目", [])
    ids = [row[0] for row in entries]
    required = [f"N{i}" for i in range(1, 10)] + ["拒绝甲", "拒绝乙"]
    if sorted(ids) != sorted(required):
        return False
    result = dict(entries)
    return (sum(result[x] is True for x in required[:9]) >= 8
            and all(result[x] is True for x in required[9:]))


def gate(data, packet, blocked, loaded, items=BUNDLE):
    report = packet["报告"]
    problems = training_errors(data, "M3", blocked)
    if report.get("组合") != profile(data):
        problems.append("受测组合已变")
    if verify_bundle(items, report["清单"]):
        problems.append("包与清单不符")
    if not score(report):
        problems.append("评测未通过")
    if digest(report) != packet.get("批准摘要"):
        problems.append("缺少对应的批准")
    refs = data["indexes"].get("I3", [])
    if not refs or any(r in blocked or r not in data["sources"] for r in refs):
        problems.append("索引含停用或未知来源")
    if data["deployments"].get("S3") != loaded:
        problems.append("运行端装载不一致")
    return problems


def audit_event(event):
    """独立演示一次读操作的审计字段。绝不拼入原文、备注或任意用户标识。"""
    req, ref = event.get("请求"), event.get("目标")
    if not isinstance(req, str) or not re.fullmatch(r"Q[0-9]{1,5}", req):
        raise ValueError("请求代号格式错误")
    if ref not in ("A1", "B1", "V1", "C1") or event.get("原因") not in ("岗位变更", "停用", "许可"):
        raise ValueError("目标或原因未登记")
    if event.get("决定") not in ("允许", "拒绝"):
        raise ValueError("决定未知")
    if type(event.get("分钟")) is not int or not 0 <= event["分钟"] < 1440:
        raise ValueError("事件时间无效")
    if type(event.get("规则")) is not int or event["规则"] not in (4, 5):
        raise ValueError("规则版次未知")
    return {k: event[k] for k in ("请求", "分钟", "规则", "目标", "决定", "原因")}


def fallback(order, healthy, allowed):
    return next((s for s in order if s in healthy and s in allowed), "暂停")


FAULTS = ("normal", "no-approval", "old-worker", "reused-cache", "stale-route",
          "dirty-train", "dirty-index", "package", "report", "allow-old")


def incident(data, fault="normal"):
    """误发、隔离、切换、复测。所有变更仅作用于本次调用的内存副本。"""
    from copy import deepcopy
    if fault not in FAULTS:
        raise ValueError(fault)
    data = deepcopy(data)
    packet = approved_packet()
    loaded = {"model": "M3", "index": "I3"}
    bundle = BUNDLE
    if fault == "dirty-train":
        data["snapshots"]["D3"].append("C1")
    elif fault == "dirty-index":
        data["indexes"]["I3"].append("C1")
    elif fault == "no-approval":
        packet.pop("批准摘要")
    elif fault == "report":
        packet["报告"]["修订"] += 1
    elif fault == "old-worker":
        loaded["model"] = "M2"
    elif fault == "package":
        bundle = (BUNDLE[0], ("vocab", b"north,east"), BUNDLE[2])

    # 只在事故输入中预置一条已误发事件，后续按资料的正确权限复核。
    event = {"请求": "Q9", "岗位": "观众", "实际交付来源": ["B1", "C1"], "部署": "S2"}
    blocked = {r for r in event["实际交付来源"] if not can_read(data, event["岗位"], r)}
    if blocked != {"C1"}:
        raise ValueError("本演练要求已确认一个误发来源 C1，请复查合成样本")
    affected, relations = descendants(edges_for(data), "C1")
    cache = {"甲": ["C1"], "乙": ["B1"], "丙": ["B1", "C1"]}
    kept = {key: refs for key, refs in cache.items() if refs and blocked.isdisjoint(refs)}
    if fault == "reused-cache":
        kept["甲"] = cache["甲"]
    active = {"S2"} - set(affected)
    removed = sorted(set(data["indexes"]) & set(affected))
    failures = gate(data, packet, blocked, loaded, bundle)
    if "S3" in affected:
        failures.append("替代部署也在影响范围内")
    if not failures:
        active.add("S3")
    routes = {"首页": fallback(["S3"], {"S3"}, active),
              "旧链接": "拒绝", "备用": fallback(["S3", "S2"], {"S2"}, active)}
    if fault == "stale-route":
        routes["备用"] = "S2"
    if fault == "allow-old":
        blocked.clear()
    results, mismatches = [], []
    for role in ROLES:
        for ref, want in (("B1", True), ("C1", False)):
            ok = "S3" in active and can_read(data, role, ref, blocked)
            # 同时验证按来源直接读取和替代索引检索，防止漏查其中一个入口。
            returned = ok and ref in data["indexes"]["I3"]
            text = data["sources"][ref]["rows"][0] if returned else None
            expected_text = "星湾公园东门" if want else None
            if ok != want or text != expected_text:
                mismatches.append([role, ref])
            results.append([role, ref, ok, text])
    stale = [key for key, refs in kept.items() if "C1" in refs]
    queued = [req for req, dest in (("Q7", "S2"), ("Q8", "S3")) if dest in active]
    passed = (not failures and not stale and not mismatches and active == {"S3"}
              and "S2" not in routes.values() and queued == ["Q8"] and blocked == {"C1"})
    return {"事件": "Q9", "故障选项": fault, "回放请求数": len(results),
            "旧版交付被阻止": "Q7" not in queued, "验收通过": passed,
            "误发记录": event, "临时停用": sorted(blocked), "受影响": affected,
            "影响关系": relations, "隔离索引": removed, "现役部署": sorted(active),
            "门槛未过": failures, "保留缓存": sorted(kept), "错误残留": stale,
            "入口": routes, "可交付队列": queued, "回放列": ["岗位", "版次", "直接读取", "索引返回"],
            "回放": results, "不符项": mismatches,
            "范围": "仅覆盖本地已登记路径。以往交付、外部副本与真实模型记忆未验证。"}
