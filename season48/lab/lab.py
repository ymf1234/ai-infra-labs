"""第 48 季离线实验。show 回读记录，run 重算，check 对照，incident 演练。"""
import argparse
from collections import Counter
from copy import deepcopy
import json
import governance as g


def records():
    d = g.load()
    src, snap, runs = d["sources"], d["snapshots"], d["runs"]
    packet = g.approved_packet()
    out = {}
    rows = [[ref, i, text] for ref in snap["D1"]
            for i, text in enumerate(src[ref]["rows"], 1)]
    out["941"] = {"计划文件数": len(snap["D1"]), "计划行数": len(rows), "行来源": rows,
                  "意外增加": sorted(set(snap["D2"]) - set(snap["D1"])),
                  "缺少": sorted(set(snap["D1"]) - set(snap["D2"]))}

    def permit(batch, day):
        return bool(batch) and 16 <= day < 19 and all(
            src.get(key, {}).get("train") is True for key in batch)
    out["942"] = {"检查日": 18, "空批次允许训练": permit([], 18),
                  "按批次检查训练": {k: permit(v, 18) for k, v in snap.items()},
                  "第一批按日期检查": {str(day): permit(snap["D1"], day) for day in (15, 16, 18, 19)},
                  "缺训练许可": [r for r in snap["D2"] if not permit([r], 18)]}

    vocab = {"T1": ["东门", "北门", "终点"], "T2": ["北门", "东门", "终点"]}
    checks = [(0, "东门"), (2, "终点")]
    out["943"] = {"模型": "M1", "获准词表": "T1", "环境": "E1",
                  "装载题": [[i, name] for i, name in checks], "词表": vocab,
                  "逐题通过": {k: [t[i] == w for i, w in checks] for k, t in vocab.items()}}
    affected, links = g.descendants(g.edges_for(d), "C1")
    out["944"] = {"计划快照": "D1", "实际快照": runs["R2"]["data"],
                  "受影响模型": [x for x in affected if x.startswith("M")],
                  "运行": runs, "关系": links}
    answers = {"Q7": "S2", "Q8": "S3"}
    history = {}
    for request, slot in answers.items():
        model = d["deployments"][slot]["model"]
        run, = [k for k, v in runs.items() if v["model"] == model]
        history[request] = [slot, model, run, runs[run]["data"]]
    out["945"] = {"当前别名": "M3", "七号实际装载": history["Q7"][1],
                  "部署模型运行快照": history, "七号引用": ["B1"],
                  "七号训练输入": snap[history["Q7"][-1]]}

    refs = ["B1", "V1", "C1"]
    matrix = {role: [g.can_read(d, role, ref) for ref in refs] for role in g.ROLES}
    yes = sum(sum(row) for row in matrix.values())
    out["946"] = {"允许": yes, "拒绝": len(refs) * len(matrix) - yes,
                  "列": refs, "矩阵": matrix, "空岗位": g.can_read(d, "", "B1")}
    def shared(ids):
        return [role for role in g.ROLES if g.can_reuse(d, role, ids)]
    out["947"] = {"未知区域允许": g.can_read(d, "志愿者", "X1"),
                  "路线加交接": shared(["B1", "C1"]), "物资加交接": shared(["V1", "C1"]),
                  "观众可见": [src[r]["kind"] for r in refs if g.can_read(d, "观众", r)]}
    rank = sorted(g.SCORES, key=g.SCORES.get, reverse=True)
    after = [[x for x in rank[:k] if g.can_read(d, "观众", x)] for k in (1, 2, 3)]
    out["948"] = {"观众首选": g.search(d, "观众")[0], "分数": g.SCORES,
                  "全体排序": rank, "先取一二三名再过滤": after,
                  "先限定范围": {role: g.search(d, role) for role in (*g.ROLES, "未知")}}

    old = g.cache_key("模拟甲", "东区", 4, "I2", "Q")
    cache = {old: ["V1"]}
    contexts = [("模拟甲", "东区", 4, "I2"), ("模拟乙", "东区", 4, "I2"),
                ("模拟甲", "西区", 4, "I2"), ("模拟甲", "东区", 5, "I2"),
                ("模拟甲", "东区", 4, "I3")]
    out["949"] = {"只按题号时误得": "C1", "交付前允许": g.can_reuse(d, "观众", ["C1"]),
                  "按人区域许可索引查找": [[*row, g.cache_key(*row, "Q") in cache] for row in contexts],
                  "观众复用单源混合空白": [g.can_reuse(d, "观众", x)
                                  for x in (["B1"], ["B1","C1"], [])]}
    out["950"] = {"切换分钟": 1080, "会话版次": 4, "现行版次": 5,
                  "旧卡对照": [4 == rev for rev in (4, 5, None)],
                  "前三次物资判断": g.replay(d, "逐次复核")["决定"][:3],
                  "换岗后历史": [r for r in ("B1","V1") if g.can_read(d, "观众", r)]}

    form = {"模型":"M3", "词表":"T1", "环境":"E1", "任务":"R3", "报告":"E3"}
    out["951"] = {"候选材料齐全": not g.intake(form, d), "候选": form,
                  "空任务": g.intake(dict(form, 任务=" "), d),
                  "错误引用": g.intake(dict(form, 任务="R1"), d),
                  "用途冲突": g.intake(dict(form, 模型="M2", 任务="R2"), d)}
    ref = packet["报告"]["清单"]
    changed = (g.BUNDLE[0], ("vocab", b"north,east"), ("note", b"note"))
    out["952"] = {"正确包通过": not g.verify_bundle(g.BUNDLE, ref),
                  "错误包": g.verify_bundle(changed, ref),
                  "重复行": g.verify_bundle(g.BUNDLE + (g.BUNDLE[1],), ref),
                  "复核清单": ref}
    altered = deepcopy(packet)
    altered["报告"]["题目"][8][1] = True
    altered["报告"]["题目"][-1][1] = False
    repeated = deepcopy(packet["报告"])
    repeated["题目"][-1] = repeated["题目"][-2]
    out["953"] = {"普通题总数": 9, "应拒总数": 2, "八加二通过": g.score(packet["报告"]),
                  "九加一通过": g.score(altered["报告"]), "重复拒绝题通过": g.score(repeated),
                  "换报告后": g.gate(d, altered, {"C1"}, d["deployments"]["S3"]),
                  "原批准摘要": packet["批准摘要"]}

    idx = {"p1":"B0", "p2":"B0", "p3":"B1"}
    saved = {"甲":["B0"], "乙":["B1"], "丙":["B0","B1"]}
    out["954"] = {"停用": "B0", "撤回片段": [k for k, v in idx.items() if v == "B0"],
                  "保留片段": [k for k,v in idx.items() if v == "B1"],
                  "保留答复": [k for k, v in saved.items() if "B0" not in v],
                  "从归档重建": [k for k in ("B0","B1") if k in src]}
    words = ["东门","东门","蓝箱"]
    prior = Counter(words)
    words.pop()
    out["955"] = {"旧计数": prior["蓝箱"], "重算计数": Counter(words)["蓝箱"],
                  "新索引仍含交接": "C1" in d["indexes"]["I3"],
                  "旧训练记录仍含交接": "C1" in snap["D2"],
                  "假设新增衍生版": g.descendants({"M2":["M4"],"M1":["M3"]}, "M2")[0]}
    event = {"请求":"Q7","分钟":1081,"规则":5,"目标":"V1","决定":"拒绝",
             "原因":"岗位变更","正文":"蓝箱","备注":"模拟留言"}
    kept = g.audit_event(event)
    out["956"] = {"保存字段数": len(kept), "正文保留": "正文" in kept, "事件": kept,
                  "课堂复查名单": [q for q,age in {"Q7":6,"Q8":7,"Q9":8}.items() if age>=7]}
    status, missing = g.inventory({"M1","M2","M3","M4"}, {"M1":"R1","M2":"R2","M3":"R3","M5":"R5"},
                                  {"R1":"D1","R3":"D3"}, {"D1":["A1","B1"],"D4":[]}, src)
    out["957"] = {"实物件数":len(status), "待查件数":sum(v!="齐全" for v in status.values()),
                  "实物核对":status, "有记录缺实物":missing}
    out["958"] = {"回放次数":len(g.CASEBOOK), "旧卡错放次数":len(g.replay(d, "旧卡")["错放题号"]),
                  "输入及独立预期":[list(row) for row in g.CASEBOOK],
                  **{mode:g.replay(d, mode) for mode in ("旧卡","逐次复核","全部拒绝")}}
    order = ["S3","S2","S1"]
    allowed = {"S3","S1"}
    routes = {"首页":"S3", "旧链接":"S2", "备用":"S2"}
    out["959"] = {"含合格替代品":g.fallback(order, {"S2","S1"}, allowed),
                  "仅旧版在线":g.fallback(order, {"S2"}, allowed),
                  "切换前仍指旧版":[k for k,v in routes.items() if v=="S2"],
                  "切换后待发复核":g.incident(d)["可交付队列"]}
    out["960"] = g.incident(d)
    return out


def display(row):
    print(json.dumps(row, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for name in ("show", "run"):
        commands.add_parser(name).add_argument("lesson", type=int, choices=range(941, 961))
    commands.add_parser("check")
    commands.add_parser("incident").add_argument("--fault", choices=g.FAULTS, default="normal")
    args = parser.parse_args()
    if args.cmd == "incident":
        result = g.incident(g.load(), args.fault)
        display(result)
        return 0 if result["验收通过"] else 1
    if args.cmd == "run":
        display(records()[str(args.lesson)])
        return 0
    expected = json.loads((g.ROOT / "results.json").read_text(encoding="utf-8"))
    if args.cmd == "show":
        display(expected[str(args.lesson)])
        return 0
    actual = records()
    mismatches = [n for n in sorted(set(actual).union(expected))
                  if g.digest(actual.get(n)) != g.digest(expected.get(n))]
    faults = {f: g.incident(g.load(), f)["验收通过"] for f in g.FAULTS}
    failed = (mismatches or len(actual) != 20 or
              any(v != (f == "normal") for f, v in faults.items()))
    display({"重算课数": len(actual), "与留档不符": mismatches,
             "各场景验收通过": faults, "整体校验通过": not failed})
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
