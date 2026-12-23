"""球馆 GPU 演练。仅处理随附的教学格式，既不读 kubeconfig，也不访问网络。"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

GPU = "nvidia.com/gpu"
CARDS = "requests." + GPU
ZONE = "topology.kubernetes.io/zone"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, label, lower=0):
    if type(value) is str and value.isascii() and value.isdigit():
        value = int(value)
    require(type(value) is int and value >= lower, f"{label} 需要不小于 {lower} 的整数")
    return value


def exactly_one(seq, label):
    require(isinstance(seq, list) and len(seq) == 1, f"只支持一个{label}")
    return seq[0]


def read_spec(case):
    deploy, quota = case["deployment"], case["quota"]
    require((deploy["kind"], deploy["apiVersion"]) == ("Deployment", "apps/v1"), "部署对象不符")
    require((quota["kind"], quota["apiVersion"]) == ("ResourceQuota", "v1"), "配额对象不符")
    require(deploy["metadata"]["namespace"] == quota["metadata"]["namespace"] == "arena", "命名空间不符")
    spec = deploy["spec"]
    count = number(spec["replicas"], "replicas", 1)
    template = spec["template"]
    labels = template["metadata"]["labels"]
    pod = template["spec"]
    require(set(pod) <= {"nodeSelector", "tolerations", "containers", "topologySpreadConstraints"},
            "模板含未建模的字段，请先核对 README")
    rule = exactly_one(pod["topologySpreadConstraints"], "拓扑规则")
    require(rule["topologyKey"] == ZONE and rule["whenUnsatisfiable"] == "DoNotSchedule",
            "仅支持按可用区分布的硬约束")
    require(set(rule) <= {"topologyKey", "whenUnsatisfiable", "maxSkew", "minDomains", "labelSelector"},
            "拓扑规则含未建模字段")
    for selector in (spec["selector"], rule["labelSelector"]):
        require(set(selector) == {"matchLabels"} and selector["matchLabels"]
                and selector["matchLabels"].items() <= labels.items(), "副本标签和选择器不匹配")
    require(set(pod["nodeSelector"]) == {"pool"}, "只支持按 pool 选择节点")
    for permit in pod.get("tolerations", []):
        require(permit["operator"] == "Equal" and permit["effect"] == "NoSchedule",
                "只支持明确写出 Equal 与 NoSchedule 的容忍")
    res = exactly_one(pod["containers"], "容器")["resources"]
    require(set(res) <= {"requests", "limits"} and set(res["limits"]) == {GPU} and
            set(res.get("requests", {})) <= {GPU}, "本例只核对整卡资源")
    cards = number(res["limits"][GPU], "单份卡数", 1)
    require(number(res.get("requests", {}).get(GPU, cards), "请求值") == cards, "整卡请求与限制不同")
    return count, cards, pod, rule


def replay(case):
    count, cards, pod, rule = read_spec(case)
    hard = case["quota"]["spec"]["hard"]
    snap = case["snapshot"]
    used = snap["usedByOtherPodsInArena"]
    require(set(hard) == set(used) == {"pods", CARDS}, "只模拟两种配额")
    balance = {k: number(hard[k], k) - number(used[k], k) for k in hard}
    admit = min(count, max(0, min(balance["pods"], balance[CARDS] // cards)))
    pool = pod["nodeSelector"]["pool"]
    permits = pod.get("tolerations", [])
    minimum = number(rule.get("minDomains", 1), "最少区域数", 1)
    limit = number(rule["maxSkew"], "允许偏差", 1)
    zone, slots, audit = {}, {}, {}
    for row in snap["nodes"]:
        key, area = row["name"], row["zone"]
        require(key and area and key not in audit, "节点重名、空名或缺少可用区")
        if row["pool"] != pool:
            audit[key] = "标签不符"
            continue
        # 本例按 nodeAffinityPolicy=Honor 和 nodeTaintsPolicy=Ignore 的默认值计数。
        zone[key] = area
        gate = row["dedicated"]
        if gate is not None and not any(p["key"] == "dedicated" and p["value"] == gate for p in permits):
            audit[key] = "缺少容忍"
            continue
        diff = number(row["allocatable"], "可分配卡数") - number(row["booked"], "旧请求卡数")
        slots[key] = max(0, diff) // cards
        audit[key] = {"初始可放份数": slots[key], "卡数差额": diff}

    distribution = dict.fromkeys(sorted(set(zone.values())), 0)
    placed = Counter()
    for _ in range(admit):
        low = min(distribution.values()) if len(distribution) >= minimum else 0
        options = [k for k, left in slots.items()
                   if left and distribution[zone[k]] + 1 - low <= limit]
        if not options:
            break
        # 教学策略只在通过两项检查的候选中选择，按域计数、节点名排序。
        winner = min(options, key=lambda k: (distribution[zone[k]], k))
        slots[winner] -= 1
        placed[winner] += 1
        distribution[zone[winner]] += 1
    bound = sum(placed.values())
    result = {"期望副本": count, "获准创建": admit, "因配额未创建": count-admit,
              "已模拟落位": bound, "待调度": admit-bound, "节点检查": audit,
              "逐节点放置": dict(placed), "逐区分布": distribution}
    if bound != count:
        result["判定"] = "基线未凑齐，暂停故障验收"
        return result
    speed = number(snap["workPerReadyReplicaPerSecond"], "每份每秒处理量", 1)
    arrival = number(snap["arrivalsPerSecond"], "每秒到达量")
    delay = number(snap["recoverySeconds"], "恢复耗时")
    worst = (bound - max(distribution.values())) * speed
    net = bound * speed - arrival
    backlog = max(0, arrival - worst) * delay
    drain = 0 if not backlog else ((backlog + net - 1) // net if net > 0 else None)
    result.update({"最坏单区故障吞吐": worst, "每秒新单": arrival, "恢复时积压": backlog,
                   "恢复后净余量": net, "恢复后另需秒数": drain,
                   "判定": "单区失效后可接住新单" if worst >= arrival else "故障期间处理能力不足"})
    return result


def examples(base):
    def change(path, value):
        item = deepcopy(base)
        target = item
        for part in path[:-1]:
            target = target[part]
        target[path[-1]] = value
        return replay(item)

    check = replay(base)
    assert check["逐区分布"] == {"A": 2, "B": 2, "C": 2}
    assert (check["最坏单区故障吞吐"], check["恢复时积压"], check["恢复后另需秒数"]) == (24, 180, 23)
    bigger = change(("deployment", "spec", "replicas"), 8)
    assert bigger["最坏单区故障吞吐"] == 30 and bigger["恢复时积压"] == 0
    assert change(("deployment", "spec", "replicas"), 9)["因配额未创建"] == 1
    assert change(("quota", "spec", "hard", "pods"), "4")["获准创建"] == 4
    assert change(("snapshot", "usedByOtherPodsInArena", CARDS), 4)["获准创建"] == 4
    blocked = change(("snapshot", "nodes", 2, "booked"), 4)
    assert blocked["待调度"] == 4 and blocked["逐区分布"] == {"A": 1, "B": 1, "C": 0}
    assert change(("snapshot", "arrivalsPerSecond"), 36)["恢复后另需秒数"] is None
    assert change(("snapshot", "recoverySeconds"), 0)["恢复时积压"] == 0
    template = ("deployment", "spec", "template", "spec")
    assert change(template + ("tolerations",), [])["待调度"] == 6
    for path, bad in [(("quota", "metadata", "namespace"), "elsewhere"),
                      (template + ("containers", 0, "resources", "limits", GPU), .5),
                      (template + ("containers", 0, "resources", "requests"), {GPU: 2}),
                      (template + ("topologySpreadConstraints", 0, "maxSkew"), 0)]:
        try:
            change(path, bad)
        except ValueError:
            continue
        raise AssertionError((path, bad))
    print("通过原始样例与十二组变更检查")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?", default=Path(__file__).with_name("arena.json"))
    parser.add_argument("--self-test", action="store_true", help="使用未修改的 arena.json 执行回归")
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_text(encoding="utf-8"))
        if args.self_test:
            examples(data)
        else:
            print(json.dumps(replay(data), ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, OSError) as e:
        parser.error(f"请检查演练输入。{e}")
