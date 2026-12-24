"""SGLang v0.5.6 museum experiment. Offline unless --local-port is given."""
from __future__ import annotations

import argparse
from collections import Counter
import http.client
import json
import math
from pathlib import Path
import sys
import time
import uuid

RULE = ("请给自然博物馆的维修组分派一位师傅。照明和电源故障归电工，"
        "柜门铰链和木框松动归木工，展柜玻璃出现破损归玻璃工。"
        "只输出电工、木工、玻璃工中的一个完整工种，不加标点和解释。")
TICKETS = {
    "lamp": ("灯泡烧坏，照明灯不亮。", "电工"),
    "door": ("木柜门上的铰链松了。", "木工"),
    "pane": ("展柜玻璃裂了一道缝。", "玻璃工"),
}
ORDER = {"AB": ("A", "B"), "BA": ("B", "A")}
BUDGET_MS = 100
MIN_GAIN_MS = 10
CAP = 1 << 20


def batches():
    """Each item is probed twice per order, one time per template."""
    for order, versions in ORDER.items():
        for ticket in TICKETS:
            for version in versions:
                yield order, ticket, version


def payload(run_id, key):
    """Qwen2.5 Instruct ChatML. Same generation settings on both branches."""
    order, ticket, version = key
    text = "报修单据：" + TICKETS[ticket][0]
    rows = (text, RULE) if version == "A" else (RULE, text)
    message = ("<|im_start|>user\n" + "\n".join(rows)
               + "<|im_end|>\n<|im_start|>assistant\n")
    return {"rid": "-".join((run_id, order, ticket, version)), "text": message,
            "sampling_params": {"temperature": 0.0, "max_new_tokens": 16},
            "stream": False}


def demo(run_id="offline", fault="none"):
    records = []
    for key in batches():
        order, ticket, version = key
        body = payload(run_id, key)
        # Fixture token counts and latencies are intentionally synthetic.
        reply = {"text": TICKETS[ticket][1],
                 "meta_info": {"id": body["rid"], "finish_reason": {"type": "stop"},
                               "prompt_tokens": 80, "completion_tokens": 3,
                               "cached_tokens": 10 if version == "A" else 50}}
        records.append({"key": list(key), "body": body, "response": reply,
                        "elapsed_ns": (90 if version == "A" else 80) * 1_000_000})
    bad = next(r for r in records if r["key"] == ["AB", "pane", "B"])
    if fault == "label":
        bad["response"]["text"] = "电工"
    elif fault == "timeout":
        # A faster individual B label elsewhere compensates the late sample.
        # The average gain still equals 10 ms. The deadline must catch the issue.
        bad["elapsed_ns"] = 101_000_000
        records[1]["elapsed_ns"] = 59_000_000
    elif fault == "length":
        bad["response"]["meta_info"]["finish_reason"] = {"type": "length"}
    elif fault == "lost":
        records.pop()
    elif fault == "duplicate":
        records[-1] = records[0]
    elif fault != "none":
        raise ValueError("未知故障")
    return dict(run_id=run_id, mode="教学回放", records=records)


def request(port, body, timeout):
    """Loopback only, no environment proxy, no redirects and no automatic retries."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("端口范围不正确")
    if type(timeout) not in (float, int) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("超时参数须为有限正数")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        raw = json.dumps(body, ensure_ascii=False).encode()
        start = time.perf_counter_ns()
        conn.request("POST", "/generate", raw, {"Content-Type": "application/json"})
        result = conn.getresponse()
        data = result.read(CAP+1)
        elapsed = time.perf_counter_ns() - start
        if result.status != 200:
            raise ValueError(f"HTTP {result.status}")
        if len(data) > CAP:
            raise ValueError("回包超过一兆字节限制")
        decoded = json.loads(data)
        if not isinstance(decoded, dict):
            raise ValueError("回包需要单个对象")
        return {"response": decoded, "elapsed_ns": elapsed}
    finally:
        conn.close()


def probe(port, timeout=30):
    run_id = uuid.uuid4().hex
    records = []
    for key in batches():
        body = payload(run_id, key)
        record = {"key": list(key), "body": body}
        try:
            record.update(request(port, body, timeout))
        except (OSError, ValueError, http.client.HTTPException) as exc:
            record["error"] = f"{type(exc).__name__} {exc}"
        records.append(record)
    return dict(run_id=run_id, mode="本地接口", records=records)


def parse(record, body, gold):
    if "error" in record:
        raise ValueError("请求失败")
    if record.get("body") != body:
        raise ValueError("请求条件漂移")
    elapsed = record.get("elapsed_ns")
    if type(elapsed) is not int or elapsed <= 0:
        raise ValueError("用时无效")
    response = record.get("response")
    if not isinstance(response, dict):
        raise ValueError("缺少回包")
    meta = response.get("meta_info")
    if not isinstance(meta, dict) or meta.get("id") != body["rid"]:
        raise ValueError("回包编号不符")
    reason = meta.get("finish_reason")
    if not isinstance(reason, dict) or reason.get("type") != "stop":
        raise ValueError("未自然停止")
    label = response.get("text")
    if not isinstance(label, str) or label.strip() != gold:
        raise ValueError("工种不符")
    prompt, cached, new = (meta.get(k) for k in
                           ("prompt_tokens", "cached_tokens", "completion_tokens"))
    if not all(type(x) is int for x in (prompt, cached, new)):
        raise ValueError("缺少词元统计")
    if not (0 <= cached <= prompt and prompt > 0 and 0 < new <= 16):
        raise ValueError("词元统计不合约定")
    return elapsed, prompt, cached


def report(bundle):
    if not isinstance(bundle, dict) or not isinstance(bundle.get("records"), list):
        raise ValueError("回放文件应包含 records 列表")
    rid = bundle.get("run_id")
    if not isinstance(rid, str) or not rid:
        raise ValueError("缺少实验编号")
    records = bundle["records"]
    seen, passed, faults = Counter(), {}, []
    expected = set(batches())
    counts = {v: {"correct": 0, "in_time": 0, "inputs": 0, "cached": 0} for v in "AB"}
    for record in records:
        if not isinstance(record, dict):
            faults.append("记录格式错误")
            continue
        parts = record.get("key")
        if not isinstance(parts, list) or len(parts) != 3 or not all(isinstance(x,str) for x in parts):
            faults.append("清单键错误")
            continue
        key = tuple(parts)
        if key not in expected:
            faults.append("额外记录")
            continue
        seen[key] += 1
        name = "/".join(key)
        if seen[key] > 1:
            faults.append(name + " 重复")
            continue
        order, ticket, version = key
        try:
            elapsed, n, c = parse(record, payload(rid, key), TICKETS[ticket][1])
        except ValueError as exc:
            faults.append(name + " " + str(exc))
            continue
        stats = counts[version]
        stats["correct"] += 1
        stats["inputs"] += n
        stats["cached"] += c
        passed[key] = elapsed
        if elapsed > BUDGET_MS * 1_000_000:
            faults.append(name + " 超时")
        else:
            stats["in_time"] += 1
    faults += ["/".join(key) + " 漏单" for key in sorted(expected - set(seen))]
    for bucket in counts.values():
        total = bucket["inputs"]
        bucket["ratio"] = round(bucket["cached"]/total,6) if total else None
    avg = None
    if set(passed) == expected and len(records) == len(expected):
        gains = [passed[order,t,"A"]-passed[order,t,"B"]
                 for order in ORDER for t in TICKETS]
        avg = round(sum(gains)/(len(gains)*1_000_000),6)
        if sum(gains) < MIN_GAIN_MS * 1_000_000 * len(gains):
            faults.append("平均收益不足")
    return {"mode":bundle.get("mode","外部记录"),"received":len(records),
            "scores":counts, "mean_gain_ms":avg,"faults":faults,
            "decision":"保留旧版" if faults else "扩大验证"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--local-port", type=int, help="仅连接已准备好的本机测试端口")
    modes.add_argument("--read", type=Path, help="回读已保存的实验记录")
    modes.add_argument("--fault", choices=["label","timeout","length","lost","duplicate"])
    p.add_argument("--save",type=Path,help="把原始回执写入新文件，不覆盖已有数据")
    args = p.parse_args(argv)
    if args.save and args.save.exists():
        p.error("保存路径已存在，请另选文件名")
    try:
        if args.read:
            bundle = json.loads(args.read.read_text(encoding="utf-8"))
        elif args.local_port is not None:
            if not 1 <= args.local_port <= 65535:
                p.error("无效的本机端口")
            bundle = probe(args.local_port)
        else:
            bundle = demo(fault=args.fault or "none")
        summary = report(bundle)
        if args.save:
            with args.save.open("x",encoding="utf-8") as file:
                json.dump(bundle,file,ensure_ascii=False,indent=2)
                file.write("\n")
    except (ValueError, OSError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return int(bool(summary["faults"]))


if __name__ == "__main__":
    sys.exit(main())
