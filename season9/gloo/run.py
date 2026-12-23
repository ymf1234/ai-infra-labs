"""第 180 课拓展。用 DDP 训练，再从第二步的检查点重启，逐步核对单机答案。"""
import argparse
import json
import math
import os
import sys
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
from torch.nn.parallel import DistributedDataParallel

DATA = {"A": (1, 2), "B": (2, 4), "C": (1, 1), "D": (2, 3)}
BATCHES = ["ABC", "BD", "CDA", "AB"]
VERSION = "courts-v1"
WORLD = 2
TOL = 1e-10


def reference():
    w, v = 0.5, 0.
    result = []
    for keys in BATCHES:
        pairs = [DATA[k] for k in keys]
        g = sum((w*x-y)*x for x, y in pairs) / len(pairs)
        v = 0.5*v + g
        w -= 0.25*v
        result.append([g, v, w])
    return result


def compare(found, expected):
    if not (len(found) == len(expected) == 3 and
            all(math.isclose(x, y, rel_tol=0., abs_tol=TOL) for x, y in zip(found, expected))):
        raise ValueError(f"单步结果不一致 {found} 与 {expected}")


def train(rank, directory, phase):
    torch.set_num_threads(1)
    dist.init_process_group("gloo", rank=rank, world_size=WORLD,
                            init_method=(directory / ("group-" + phase)).as_uri(),
                            timeout=timedelta(seconds=60))
    try:
        base = torch.nn.Linear(1, 1, bias=False).double()
        with torch.no_grad():
            base.weight.fill_(0.5)
        model = DistributedDataParallel(base)
        opt = torch.optim.SGD(model.parameters(), lr=0.25, momentum=0.5)
        path = directory / "step-2.pt"
        start, stop = 0, 2 if phase == "before" else 4
        if phase == "after":
            state = torch.load(path, map_location="cpu", weights_only=True)
            if state["version"] != VERSION or state["done"] != 2 or state["cursor"] != 2:
                raise ValueError("恢复点或数据版本不符")
            base.load_state_dict(state["model"])
            opt.load_state_dict(state["optimizer"])
            start = state["cursor"]
        rows = []
        for i in range(start, stop):
            keys = BATCHES[i][rank::WORLD]
            xy = torch.tensor([DATA[k] for k in keys], dtype=torch.float64)
            count = torch.tensor(len(keys), dtype=torch.int64)
            dist.all_reduce(count, op=dist.ReduceOp.SUM)
            if count.item() != len(BATCHES[i]):
                raise ValueError("样本计数不一致")
            opt.zero_grad(set_to_none=True)
            errors = model(xy[:, :1]) - xy[:, 1:]
            # DDP 默认把两份梯度平均，先把局部损失和乘以进程数再除以全局样本量。
            loss = 0.5 * errors.square().sum() * WORLD / count.item()
            loss.backward()
            grad = base.weight.grad.item()
            opt.step()
            momentum = opt.state[base.weight]["momentum_buffer"].item()
            result = [grad, momentum, base.weight.item()]
            compare(result, reference()[i])
            rows.append(result)
        if phase == "before" and rank == 0:
            tmp = directory / "step-2.tmp"
            torch.save({"model": base.state_dict(), "optimizer": opt.state_dict(),
                        "done": stop, "cursor": stop, "version": VERSION}, tmp)
            os.replace(tmp, path)
        dist.barrier()
        (directory / f"{phase}-{rank}.json").write_text(
            json.dumps(rows, allow_nan=False), encoding="utf-8")
    finally:
        dist.destroy_process_group()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("replay.json"))
    args = parser.parse_args()
    if not dist.is_available() or not dist.is_gloo_available():
        raise RuntimeError("本实验要求支持 Gloo 的 PyTorch")
    if sys.platform not in ("darwin", "linux"):
        raise RuntimeError("仅为 macOS 和 Linux 设置了回环网络接口")
    os.environ["GLOO_SOCKET_IFNAME"] = "lo0" if sys.platform == "darwin" else "lo"
    ref = reference()
    compare(ref[-1], [5/8, 7/24, 209/96])
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        for phase in ("continuous", "before", "after"):
            mp.spawn(train, args=(folder, phase), nprocs=WORLD, join=True)

        def read(phase, rank):
            return json.loads((folder / f"{phase}-{rank}.json").read_text(encoding="utf8"))

        continuous = [read("continuous", r) for r in range(WORLD)]
        restored = [read("before", r)+read("after", r) for r in range(WORLD)]
        for trace in continuous+restored:
            if len(trace) != len(BATCHES):
                raise ValueError("步数不完整")
            for row, expected in zip(trace, ref):
                compare(row, expected)
        delta = max(abs(x-y) for trace in continuous+restored
                    for row, expected in zip(trace, ref) for x, y in zip(row, expected))
        summary = {
            "torch": str(torch.__version__), "backend": "gloo", "world_size": WORLD,
            "device": "cpu", "dtype": "float64", "version": VERSION,
            "columns": ["gradient", "momentum", "weight"], "batches": BATCHES,
            "shards": [[b[::2], b[1::2]] for b in BATCHES],
            "reference": ref, "continuous_by_rank": continuous, "restarted_by_rank": restored,
            "restart_after_step": 2, "max_abs_error": delta, "tolerance": TOL,
        }
    args.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False,
                                   allow_nan=False)+"\n", encoding="utf-8")
    print("单机、双进程、第二步重启后的轨迹通过核对，最大绝对误差", delta)
    print("最后一步的梯度、动量和权重", ref[-1])


if __name__ == "__main__":
    main()
