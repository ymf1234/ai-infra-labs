"""第 160 课拓展。在同一台机器上用两个 Gloo 进程验证张量并行的前馈层。"""
import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
import torch.distributed as dist
import torch.multiprocessing as mp

WORLD = 2
SCENES = ["早场", "晚场", "雨天"]
LABELS = ["照常开放", "延时开放", "转入室内"]
EXPECTED = [[4, 2, 2], [0, 9, 0], [2, 3, 8]]


def gather(tensor):
    # 诊断用。每个进程都按全局 rank 顺序拿到两份副本。
    copies = [torch.empty_like(tensor) for _ in range(WORLD)]
    dist.all_gather(copies, tensor)
    return copies


@torch.no_grad()
def compute(rank):
    x = torch.empty(3, 3)
    bias = torch.empty(3)
    reference = torch.empty(3, 3)
    columns = rows = None
    if rank == 0:
        x.copy_(torch.eye(3))
        w1 = torch.tensor([[2., 1., -1., 1.],
                           [-1., 2., 3., -2.],
                           [1., -2., 1., 4.]])
        w2 = torch.tensor([[2., 0., 0.], [0., 1., 0.],
                           [0., 2., 0.], [0., 0., 2.]])
        bias.copy_(torch.tensor([0., 1., 0.]))
        reference = torch.relu(x @ w1) @ w2 + bias
        columns = [m.contiguous() for m in w1.chunk(WORLD, dim=1)]
        rows = [m.contiguous() for m in w2.chunk(WORLD, dim=0)]

    # 第一层按输出列分工，输入 X 在两个进程中相同。
    dist.broadcast(x, src=0)
    dist.broadcast(bias, src=0)
    up, down = torch.empty(3, 2), torch.empty(2, 3)
    dist.scatter(up, scatter_list=columns, src=0)
    dist.scatter(down, scatter_list=rows, src=0)

    # 第二层的输入按隐藏维分片。每边只读自己负责的两列激活值。
    hidden = torch.relu(x @ up)
    partial = hidden @ down
    summed = partial.clone()  # all_reduce 会原地修改，留一份归约前的结果。
    dist.all_reduce(summed, op=dist.ReduceOp.SUM)
    logits = summed + bias

    # 以下通信只用于核对结果，不参与生成分数。
    dist.broadcast(reference, src=0)
    parts = gather(partial)
    outputs = gather(logits)
    if reference.tolist() != EXPECTED:
        raise RuntimeError("完整矩阵计算与课程答案不符")
    if not torch.equal(parts[0] + parts[1], summed):
        raise RuntimeError("局部乘积相加与全归约结果不符")
    if not all(torch.equal(y, reference) for y in outputs):
        raise RuntimeError("两个进程未同时通过完整矩阵对照")
    indices = logits.argmax(dim=1).tolist()
    return {
        "torch": str(torch.__version__), "backend": dist.get_backend(),
        "device": "cpu", "dtype": "float32", "world_size": dist.get_world_size(),
        "scenes": SCENES, "classes": LABELS,
        "hidden_columns_by_rank": [[0, 1], [2, 3]],
        "partial_by_rank": [p.tolist() for p in parts],
        "summed": summed.tolist(), "bias": bias.tolist(),
        "logits": logits.tolist(), "reference": reference.tolist(),
        "matched_by_rank": [torch.equal(y, reference) for y in outputs],
        "predictions": [LABELS[i] for i in indices],
    }


def worker(rank, rendezvous, report):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    dist.init_process_group(
        "gloo", init_method=rendezvous, rank=rank, world_size=WORLD,
        timeout=timedelta(seconds=45),
    )
    try:
        data = compute(rank)
        if rank == 0:
            report.write_text(json.dumps(data, ensure_ascii=False, indent=2,
                                         allow_nan=False) + "\n", encoding="utf-8")
    finally:
        dist.destroy_process_group()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("results.json"),
                        help="通过验收后写入的结果文件，默认放在脚本旁边")
    args = parser.parse_args()
    if not dist.is_available() or not dist.is_gloo_available():
        raise RuntimeError("需要支持 torch.distributed 和 Gloo 的 PyTorch 安装")
    if sys.platform != "darwin" and not sys.platform.startswith("linux"):
        raise RuntimeError("本实验的回环接口配置仅适用于 macOS 和 Linux")
    os.environ["GLOO_SOCKET_IFNAME"] = "lo0" if sys.platform == "darwin" else "lo"
    with TemporaryDirectory() as directory:
        # 每次提供一个全新的、尚不存在的文件名，让进程组创建它。
        rendezvous = (Path(directory).resolve() / "store").as_uri()
        report = Path(directory) / "checked.json"
        mp.spawn(worker, args=(rendezvous, report), nprocs=WORLD, join=True)
        text = report.read_text(encoding="utf-8")
    data = json.loads(text)
    args.out.write_text(text, encoding="utf-8")
    for scene, row, label in zip(data["scenes"], data["logits"], data["predictions"]):
        print(scene, row, label)
    print("每个进程与完整结果一致", data["matched_by_rank"])


if __name__ == "__main__":
    main()
