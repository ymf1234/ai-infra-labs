"""同一批不同长度的序列，比较单机、按微批平均和按有效位置平均。"""
import argparse
from contextlib import nullcontext
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
import torch.nn.functional as F

# 输入为每个位置的两个教学特征，目标为三分类标签。-100 仅代表补齐位置。
FEATURES = [[1,0], [0,1], [1,1], [-1,1]]
LABELS = [[0, 0, 1, -100], [2, -100, -100, -100],
          [1, 2, -100, -100], [2, 2, 2, 2]]
WORLD = 2


def classifier():
    layer = torch.nn.Linear(2, 3, bias=False, dtype=torch.float64)
    with torch.no_grad():
        layer.weight.copy_(torch.tensor([[.25, .5], [-.5, .5], [.25, 0.]], dtype=torch.float64))
    return layer


def run(rank, folder):
    torch.set_num_threads(1)
    dist.init_process_group("gloo", rank=rank, world_size=WORLD,
                            init_method=(folder/"init").as_uri(),
                            timeout=timedelta(seconds=60))
    try:
        x = torch.tensor(FEATURES, dtype=torch.float64)
        y = torch.tensor(LABELS, dtype=torch.long)
        local = y[rank::WORLD]
        total = (local != -100).sum()
        dist.all_reduce(total, op=dist.ReduceOp.SUM)
        n = int(total.item())
        if n == 0:
            raise ValueError("本窗口没有有效标签")
        # 单机对照只保留有效位置，一次算完。
        base = classifier()
        mask = y != -100
        F.cross_entropy(base(x.repeat(len(y), 1)[mask.flatten()]), y[mask]).backward()
        expected = base.weight.grad
        layer = classifier()
        ddp = torch.nn.parallel.DistributedDataParallel(layer)
        result = {}
        for mode in ["micro_mean", "token_mean", "token_mean_delayed"]:
            ddp.zero_grad(set_to_none=True)
            for i, labels in enumerate(local):
                delay = mode == "token_mean_delayed" and i+1 < len(local)
                with (ddp.no_sync() if delay else nullcontext()):
                    # no_sync 包住前向和反向。每个进程的最后一批仍会同步。
                    logits = ddp(x)
                    loss_sum = F.cross_entropy(logits, labels, ignore_index=-100, reduction="sum")
                    if mode == "micro_mean":
                        # 错误对照，每个非空微批的均值获得相同权重。
                        count = int((labels != -100).sum())
                        if count == 0:
                            raise ValueError("均值反例需要非空微批")
                        loss = loss_sum / (count*len(local))
                    else:
                        loss = loss_sum * WORLD / n
                    loss.backward()

            grad = layer.weight.grad.clone()
            all_grads = [torch.empty_like(grad) for _ in range(WORLD)]
            dist.all_gather(all_grads, grad)
            if not all(torch.equal(grad, g) for g in all_grads):
                raise ValueError("不同进程的梯度不一致")
            err = float((expected-grad).abs().max())
            if mode == "micro_mean":
                if err <= 1e-5:
                    raise ValueError("未能区分错误均值")
            else:
                torch.testing.assert_close(grad, expected, rtol=0., atol=1e-12)
            result[mode] = {"gradient": grad.tolist(), "max_abs_error": err}
        if rank == 0:
            data = {
                "torch": str(torch.__version__), "backend": "gloo", "world_size": WORLD,
                "valid_tokens": n, "padded_positions": y.numel()-n,
                "counts_by_rank": [(y[r::WORLD] != -100).sum(dim=1).tolist() for r in range(WORLD)],
                "reference_gradient": expected.tolist(), "runs": result,
            }
            (folder/"output.json").write_text(
                json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf8")
    finally:
        dist.destroy_process_group()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("replay.json"))
    args = parser.parse_args()
    if not dist.is_available() or not dist.is_gloo_available():
        raise RuntimeError("请使用支持 Gloo 的 PyTorch")
    if sys.platform not in ("darwin", "linux"):
        raise RuntimeError("本例仅配置 macOS 和 Linux 回环接口")
    os.environ["GLOO_SOCKET_IFNAME"] = "lo0" if sys.platform == "darwin" else "lo"
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        mp.spawn(run, args=(folder,), nprocs=WORLD, join=True)
        report = (folder/"output.json").read_text(encoding="utf8")
    args.out.write_text(report, encoding="utf8")
    for mode, row in json.loads(report)["runs"].items():
        print(mode, "梯度最大绝对误差", row["max_abs_error"])


if __name__ == "__main__":
    main()
