"""第 180 课 · 两个工作进程训练球馆客流预测器。运行 python3 engine.py --drill。"""

import argparse
from dataclasses import asdict, dataclass, replace
import json
import math
import multiprocessing as mp
from pathlib import Path
from tempfile import TemporaryDirectory


DATA = {"A": (1, 2), "B": (2, 4), "C": (1, 1), "D": (2, 3)}
BATCHES = ("ABC", "BD", "CDA", "AB")
VERSION = "courts-v1"  # 数据、批次顺序、学习率和动量系数共同使用这个版本号。
CUT = 2
TOL = 1e-10


@dataclass(frozen=True)
class State:
    w: float = 0.5
    v: float = 0.0
    done: int = 0
    cursor: int = 0  # 下一批从零开始的下标
    version: str = VERSION


@dataclass(frozen=True)
class Step:
    batch: str
    g: float
    state: State
    parts: tuple = ()  # 按进程编号排列的 (梯度和, 样本数)


def partial(keys, w):
    total = 0.0
    for key in keys:
        x, y = DATA[key]
        total += (w * x - y) * x
    return total, len(keys)


def merge(parts, mean=False):
    (s0, n0), (s1, n1) = parts
    if mean:  # 故意算错的对照组，每个进程占一半
        return (s0 / n0 + s1 / n1) / 2
    return (s0 + s1) / (n0 + n1)


def update(state, g):
    v = 0.5 * state.v + g
    w = state.w - 0.25 * v
    return State(w, v, state.done + 1, state.cursor + 1, state.version)


def reference():
    """单进程从头到尾直接计算每个完整批次。"""
    state = State()
    rows = []
    for batch in BATCHES:
        total, count = partial(batch, state.w)
        g = total / count
        state = update(state, g)
        rows.append(Step(batch, g, state))
    return rows


def worker(rank, peer, report, state, stop, mean):
    """两个进程各自保有一份模型，经管道交换统计量，各自更新。"""
    with peer, report:
        rows = []
        while state.done < stop:
            batch = BATCHES[state.cursor]
            local = partial(batch[rank::2], state.w)
            # 一边先发，另一边先收。两边都按零号、一号的顺序合并。
            if rank == 0:
                peer.send(local)
                parts = (local, peer.recv())
            else:
                parts = (peer.recv(), local)
                peer.send(local)
            g = merge(parts, mean)
            state = update(state, g)
            rows.append(Step(batch, g, state, parts))
        report.send(rows)


def parallel(start=State(), stop=len(BATCHES), *, mean=False):
    """每次启动全新的一对进程。父进程验收两份记录，退出时回收进程。"""
    ctx = mp.get_context("spawn")
    peers = ctx.Pipe()
    readers, children = [], []
    try:
        for rank, peer in enumerate(peers):
            reader, writer = ctx.Pipe(duplex=False)
            readers.append(reader)
            with writer:
                child = ctx.Process(target=worker, args=(rank, peer, writer, start, stop, mean))
                child.start()
                children.append(child)
            peer.close()

        reports = []
        for reader in readers:
            if not reader.poll(15):
                raise TimeoutError("等待工作进程超时")
            reports.append(reader.recv())
        for child in children:
            child.join(5)
            if child.exitcode != 0:
                raise RuntimeError("工作进程未正常退出")
        if reports[0] != reports[1]:
            raise RuntimeError("两个工作进程的训练记录不一致")
        return reports[0]
    finally:
        for pipe in (*peers, *readers):
            pipe.close()
        for child in children:
            if child.is_alive():
                child.terminate()
            child.join()


def save(path, state):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(asdict(state), allow_nan=False), encoding="utf-8")
    staged.replace(path)


def load(path):
    """本实验只接受第二步完整结束时的检查点。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.keys() != asdict(State()).keys():
        raise ValueError("检查点字段不完整或多余")
    state = State(**data)
    if state.version != VERSION:
        raise ValueError(f"版本应为 {VERSION}，读到 {state.version}")
    if type(state.done) is not int or state.done != CUT:
        raise ValueError(f"已完成步数应为 {CUT}，读到 {state.done}")
    if type(state.cursor) is not int or state.cursor != state.done:
        raise ValueError(f"下一批游标应为 {state.done}，读到 {state.cursor}")
    for value in (state.w, state.v):
        if type(value) is not float or not math.isfinite(value):
            raise ValueError("权重和动量必须是有限浮点数")
    return state


def first_difference(expected, actual):
    """定位首次偏离。索引从 1 开始，完全一致时返回 None。"""
    for i, (a, b) in enumerate(zip(expected, actual), 1):
        x, y = a.state, b.state
        if (a.batch, x.done, x.cursor, x.version) != (b.batch, y.done, y.cursor, y.version):
            return i
        for left, right in ((a.g, b.g), (x.v, y.v), (x.w, y.w)):
            if not math.isfinite(left) or not math.isclose(left, right, rel_tol=0, abs_tol=TOL):
                return i
    if len(expected) != len(actual):
        return min(len(expected), len(actual)) + 1
    return None


def drill(path, prefix, expected):
    saved = load(path)
    reset = prefix + parallel(replace(saved, v=0.0))
    mean = parallel(mean=True)
    if first_difference(expected, reset) != 3 or first_difference(expected, mean) != 1:
        raise RuntimeError("故障首次出现的位置与预期不符")
    print(f"丢动量 · 第 3 步 g={reset[2].g:.6f}，v={reset[2].state.v:.6f}，"
          f"w={reset[2].state.w:.6f}")
    print(f"进程等权 · 第 1 步 g={mean[0].g:.6f}，正确值为 {expected[0].g:.6f}")

    bad = path.with_name("invalid.json")
    for change in (dict(cursor=1), dict(version="courts-v0")):
        save(bad, replace(saved, **change))
        try:
            load(bad)
        except ValueError as error:
            print(f"拒绝恢复 · {error}")
        else:
            raise RuntimeError(f"错误检查点通过了校验 {change}")
    print("故障演练通过")


def run(drills=False):
    expected = reference()
    continuous = parallel()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "checkpoint.json"
        prefix = parallel(stop=CUT)
        save(path, prefix[-1].state)
        # 第一对子进程已退出。新的一对只接收从文件读出的状态。
        resumed = prefix + parallel(load(path))
        for name, rows in (("双进程连续", continuous), ("双进程续训", resumed)):
            diff = first_difference(expected, rows)
            if diff is not None:
                raise RuntimeError(f"{name}在第 {diff} 步偏离单机")

        print("首步局部 (梯度和, 样本数)", resumed[0].parts)
        print("步  批次    单机 g      单机 v      单机 w    连续双进程 w    续训路径 w")
        for ref, full, row in zip(expected, continuous, resumed):
            s = ref.state
            print(f"{s.done:2}  {ref.batch:3}  {ref.g:10.6f}  {s.v:10.6f}  "
                  f"{s.w:10.6f}  {full.state.w:13.6f}  {row.state.w:12.6f}")
            if s.done == CUT:
                print("断点", path.read_text(encoding="utf-8"))
        print(f"验收通过 · 四步的批次、进度、版本和 g、v、w 均对齐，绝对容差 {TOL:g}")
        if drills:
            drill(path, prefix, expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="球馆客流预测器 · 双进程训练与断点验收")
    parser.add_argument("--drill", action="store_true", help="再演练丢动量、进程等权及两种坏断点")
    run(parser.parse_args().drill)
