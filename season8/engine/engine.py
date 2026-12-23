"""第 160 课。用两个本机子进程计算球馆播报，再与未切分的模型核对。"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import subprocess
import sys
import time


BATCH, VERSION = "batch-8", "v1"
SCENES = ["早场", "晚场", "雨天"]
CLASSES = ["照常开放", "延时开放", "转入室内"]
X = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
W1 = [[2, 1, -1, 1], [-1, 2, 3, -2], [1, -2, 1, 4]]
W2 = [[2, 0, 0], [0, 1, 0], [0, 2, 0], [0, 0, 2]]
BIAS = [0, 1, 0]
FAULTS = ("missing", "duplicate", "version", "batch", "shape", "nan", "value")


class Rejected(Exception):
    """整批拒收。code 供测试和命令行区分故障。"""

    def __init__(self, code, reason):
        self.code = code
        super().__init__(reason)


def matmul(a, b):
    if not a or not b or not b[0] or any(len(row) != len(b) for row in a):
        raise ValueError("矩阵维度不匹配")
    cols = list(zip(*b, strict=True))
    return [[sum(x * y for x, y in zip(row, col, strict=True)) for col in cols]
            for row in a]


def reference():
    """不切分矩阵，单独计算全部分数。"""
    hidden = [[max(0, x) for x in row] for row in matmul(X, W1)]
    return [[v + b for v, b in zip(row, BIAS, strict=True)]
            for row in matmul(hidden, W2)]


def task(rank):
    """第一张表按列切，第二张表取对应行。输入相同，偏置留在主进程。"""
    if type(rank) is not int or rank not in (0, 1):
        raise ValueError("组内编号必须为 0 或 1")
    lo, hi = 2 * rank, 2 * rank + 2
    return dict(batch=BATCH, version=VERSION, rank=rank, x=X,
                up=[row[lo:hi] for row in W1], down=W2[lo:hi])


def worker(job):
    """子进程只读收到的数据，局部做激活，返回三个场景的部分和。"""
    hidden = [[max(0, x) for x in row] for row in matmul(job["x"], job["up"])]
    return dict(batch=job["batch"], version=job["version"], rank=job["rank"],
                values=matmul(hidden, job["down"]))


def launch():
    # 直接使用当前解释器和脚本文件。路径中有空格或中文也无需手工转义。
    cmd = [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "--worker"]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8")


def collect(timeout=10.0):
    """两条独立管道共用一个截止时刻。两名子进程都结束后才返回。"""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("超时秒数必须是正的有限数")
    deadline = time.monotonic() + timeout
    procs = []

    def exchange(rank):
        p = procs[rank]
        left = deadline - time.monotonic()
        if left <= 0:
            raise Rejected("timeout", "通信时间已用完")
        data = json.dumps(task(rank), allow_nan=False)
        try:
            out, _ = p.communicate(data, timeout=left)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise Rejected("timeout", f"进程 {rank} 未按时返回") from None
        if p.returncode:
            raise Rejected("worker", f"进程 {rank} 异常退出，退出码 {p.returncode}")
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            raise Rejected("format", f"进程 {rank} 未返回一份合法的 JSON 消息") from None

    try:
        # 先启动两个解释器，再用两个线程分别读写管道。矩阵计算在子进程内。
        for _ in range(2):
            procs.append(launch())
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(exchange, (0, 1)))
    finally:
        # 也覆盖第二次启动失败、提交前已到期等路径。
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.communicate()


def validate(messages):
    """先核验每份消息，再按组内编号排列。不能用到达顺序代替身份。"""
    seen = {}
    for m in messages:
        if not isinstance(m, dict):
            raise Rejected("format", "回执必须是对象")
        if m.get("batch") != BATCH:
            raise Rejected("batch", "收到其他批次的消息")
        if m.get("version") != VERSION:
            raise Rejected("version", "模型版本不一致")
        rank = m.get("rank")
        if type(rank) is not int or rank not in (0, 1):
            raise Rejected("rank", "成员编号无效")
        if rank in seen:
            raise Rejected("duplicate", f"进程 {rank} 的回执重复")
        rows = m.get("values")
        if (not isinstance(rows, list) or len(rows) != len(X) or
                any(not isinstance(row, list) or len(row) != len(BIAS) for row in rows)):
            raise Rejected("shape", f"进程 {rank} 的部分和应为三行三列")
        for row in rows:
            for value in row:
                # 排除布尔值。Python 的 bool 也是 int 的子类。
                if type(value) is float and not math.isfinite(value):
                    raise Rejected("nan", "分数包含非有限数")
                if type(value) is not int:
                    raise Rejected("type", "本实验只接收整数分数")
        seen[rank] = rows
    if set(seen) != {0, 1}:
        raise Rejected("missing", "未收齐两个进程的回执")
    return [seen[0], seen[1]]


def merge(messages):
    parts = validate(messages)
    # 教学验收额外检查分片，避免两个方向相反的错误刚好抵消。
    for rank, actual in enumerate(parts):
        if actual != worker(task(rank))["values"]:
            raise Rejected("value", f"进程 {rank} 的部分和与本地复算不符")
    summed = [[x + y for x, y in zip(a, b, strict=True)]
              for a, b in zip(*parts, strict=True)]
    logits = [[s + b for s, b in zip(row, BIAS, strict=True)] for row in summed]
    full = reference()
    if logits != full:
        raise Rejected("mismatch", "合并后的分数与完整计算不一致")
    return dict(batch=BATCH, version=VERSION, scenes=SCENES, classes=CLASSES,
                partial_by_rank=parts, summed=summed, bias=BIAS, logits=logits,
                reference=full, predictions=[CLASSES[r.index(max(r))] for r in logits])


def inject(messages, fault):
    """只改主进程收到的消息，用于可重复的故障演练。"""
    if fault == "missing":
        messages.pop()
    elif fault == "duplicate":
        messages.append(messages[0].copy())
    elif fault == "version":
        messages[1]["version"] = "v2"
    elif fault == "batch":
        messages[1]["batch"] = "batch-9"
    elif fault == "shape":
        messages[1]["values"][0].pop()
    elif fault == "nan":
        messages[1]["values"][0][2] = math.nan
    elif fault == "value":
        messages[1]["values"][0][2] += 1
    elif fault != "normal":
        raise ValueError("未知故障")


def run(fault="normal", timeout=10.0):
    messages = collect(timeout)
    inject(messages, fault)
    return merge(messages)


def drill(timeout):
    baseline = run(timeout=timeout)
    rejected = []
    for fault in FAULTS:
        try:
            run(fault, timeout)
        except Rejected as err:
            if err.code != fault:
                raise
            rejected.append(fault)
        else:
            raise Rejected("drill", f"{fault} 应被拒收却通过了")
    restored = merge(collect(timeout)[::-1])
    if baseline != restored:
        raise Rejected("recovery", "恢复后的结果发生变化")
    return dict(rejected=rejected, restored=restored)


def show(report):
    if "restored" in report:
        print("已按预期拦截", ", ".join(report["rejected"]))
        print("新一轮正常回执与初始结果一致")
        report = report["restored"]
    print(report["batch"], report["version"], "  偏置", report["bias"])
    a, b = report["partial_by_rank"]
    for i, scene in enumerate(report["scenes"]):
        print(scene, a[i], "+", b[i], "=", report["summed"][i],
              " 加偏置后", report["logits"][i], report["predictions"][i])
    print("两个进程的部分和通过复核，全部 9 项分数与完整计算一致。")


def main():
    if sys.argv[1:] == ["--worker"]:
        print(json.dumps(worker(json.load(sys.stdin)), allow_nan=False))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--fault", choices=("normal", *FAULTS), default="normal",
                       help="在主进程收取消息后注入一种故障")
    modes.add_argument("--drill", action="store_true", help="正常、七种故障、恢复")
    parser.add_argument("--timeout", type=float, default=10.0, help="每批等待秒数，默认 10")
    parser.add_argument("--json", action="store_true", help="输出 JSON，便于后续核对")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("超时秒数必须是正的有限数")
    try:
        result = drill(args.timeout) if args.drill else run(args.fault, args.timeout)
    except (Rejected, OSError) as err:
        code = getattr(err, "code", "start")
        if args.json:
            print(json.dumps(dict(error=code, reason=str(err))))
        else:
            print(f"整批拒收 [{code}] {err}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, allow_nan=False))
    else:
        show(result)
    return 0


if __name__ == "__main__":
    # Windows 重定向到文件或管道时保持中文输出为 UTF-8。
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
