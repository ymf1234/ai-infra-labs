"""Target-only FSDP2 experiment for a single NVIDIA host with PyTorch 2.9."""
import argparse
import json
import os
from statistics import median
from time import perf_counter

import torch
import torch.distributed as dist

from experiment import RATE, SHA, data, loss, model


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument('--group', choices=['root', 'blocks', 'split'], default='blocks')
    parser.add_argument('--reshard', choices=['default', 'yes', 'no'], default='default')
    parser.add_argument('--prefetch', choices=['auto', 'one'], default='auto')
    parser.add_argument('--bf16', action='store_true')
    parser.add_argument('--checkpoint', action='store_true')
    parser.add_argument('--trace', action='store_true', help='profile one extra step after timing')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    if args.prefetch == 'one' and (args.group == 'root' or args.reshard == 'no'):
        parser.error("explicit prefetch requires sharded blocks that reshard")
    return args


def run(args, rank, n, device):
    from torch.distributed.device_mesh import init_device_mesh
    from torch.distributed.fsdp import fully_shard, MixedPrecisionPolicy
    from torch.utils.checkpoint import checkpoint
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.set_float32_matmul_precision('highest')
    if args.bf16 and not torch.cuda.is_bf16_supported():
        raise RuntimeError('BF16 support required')
    x, y = (a.to(device) for a in data())
    # Each rank first checks against the same global, full-precision SGD reference.
    ref = model().to(device)
    optim = torch.optim.SGD(ref.parameters(), lr=RATE, foreach=False)
    (loss(ref(x), y) / 60).backward()
    optim.step()
    goal = {k: (p.grad.cpu(), p.detach().cpu()) for k,p in ref.named_parameters()}
    del optim, ref
    torch.cuda.empty_cache()
    net = model().to(device)
    if args.checkpoint:
        class Recompute(torch.nn.Module):
            def __init__(self, layer):
                super().__init__()
                self.inner = layer

            def forward(self, h):
                return checkpoint(self.inner, h, use_reentrant=False)
        net.blocks = torch.nn.ModuleList(Recompute(layer) for layer in net.blocks)
    mesh = init_device_mesh("cuda", (n,), mesh_dim_names=("dp",))
    policy = MixedPrecisionPolicy(param_dtype=torch.bfloat16 if args.bf16 else None,
                                  reduce_dtype=torch.float32)
    def shard(m):
        fully_shard(m, mesh=mesh, mp_policy=policy,
                    reshard_after_forward={'yes':True,'no':False,'default':None}[args.reshard])
    if args.group != 'root':
        for b in net.blocks:
            shard(b)
    if args.group == 'split':
        shard(net.embed)
        shard(net.head)
    shard(net)
    if args.prefetch == 'one':
        net.blocks[1].set_modules_to_backward_prefetch([net.blocks[0]])
    opt = torch.optim.SGD(net.parameters(), lr=RATE, foreach=False)
    xx, yy = x.chunk(n)[rank], y.chunk(n)[rank]
    valid = yy.ne(256).sum()
    dist.all_reduce(valid)
    if valid.item() != 60:
        raise RuntimeError('bad split')
    factor = n / valid.item()

    def train(record=None):
        def mark(stage):
            if record is not None:
                torch.cuda.synchronize()
                record[stage] = [torch.cuda.memory_allocated(), torch.cuda.max_memory_allocated()]
                torch.cuda.reset_peak_memory_stats()
        opt.zero_grad(set_to_none=True)
        mark('clear')
        value = loss(net(xx), yy) * factor
        mark('forward')
        value.backward()
        mark('backward')
        opt.step()
        mark('step')
        return value.detach()

    def compare():
        errors = []
        for name, p in net.named_parameters():
            g, w = goal[name.replace('.inner.', '.')]
            errors.append([(p.grad.full_tensor().cpu()-g).abs().max().item(),
                           (p.full_tensor().detach().cpu()-w).abs().max().item()])
        delta = torch.tensor(errors, device=device).amax(dim=0)
        dist.all_reduce(delta, op=dist.ReduceOp.MAX)
        if not torch.isfinite(delta).all() or (not args.bf16 and delta.max().item() > 2e-4):
            raise ValueError(f'reference difference {delta}')
        return delta.tolist()

    train()
    delta = compare()
    for _ in range(3):
        train()
    torch.cuda.synchronize()
    dist.barrier(device_ids=[device.index])
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    times = []
    for _ in range(20):
        t = perf_counter()
        last = train()
        torch.cuda.synchronize()
        times.append(perf_counter()-t)
    peaks = [torch.cuda.max_memory_allocated(), torch.cuda.max_memory_reserved()]
    if not torch.isfinite(last):
        raise ValueError('nonfinite loss')
    slow = torch.tensor(times, dtype=torch.float64, device=device)
    dist.all_reduce(slow, op=dist.ReduceOp.MAX)
    stage = {}
    torch.cuda.reset_peak_memory_stats()
    train(stage)
    if args.trace:
        with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU,
            torch.profiler.ProfilerActivity.CUDA], record_shapes=True, profile_memory=True) as prof:
            train()
            torch.cuda.synchronize()
        prof.export_chrome_trace(f'{args.out}.rank{rank}.json')
    local = dict(rank=rank, gpu=torch.cuda.get_device_name(), local_valid=int(yy.ne(256).sum()),
                 allocated_reserved=peaks, stages_end_peak=stage, seconds=times)
    all_rows = [None] * n
    dist.all_gather_object(all_rows, local)
    if rank == 0:
        result = dict(torch=str(torch.__version__), cuda=torch.version.cuda,
                      nccl=torch.cuda.nccl.version(), world=n, config=vars(args),
                      checkpoint_sha256=SHA, gradient_update_error=delta,
                      fp32_checked=not args.bf16, global_batch=8, valid_labels=60,
                      median_max_seconds=median(slow.tolist()),
                      effective_labels_per_second=60/median(slow.tolist()), ranks=all_rows)
        with open(args.out, 'x') as out:
            json.dump(result, out, allow_nan=False, indent=2)


if __name__ == '__main__':
    args = options()
    if not torch.cuda.is_available() or not dist.is_nccl_available():
        raise SystemExit('CUDA and NCCL required. For local CPU use experiment.py.')
    rank = int(os.environ['LOCAL_RANK'])
    n = int(os.environ['WORLD_SIZE'])
    if int(os.environ['LOCAL_WORLD_SIZE']) != n or n not in (2,4,8) or torch.cuda.device_count() < n:
        raise SystemExit('one node with 2, 4 or 8 visible GPUs required')
    torch.cuda.set_device(rank)
    dist.init_process_group('nccl')
    try:
        run(args, rank, n, torch.device('cuda', rank))
    finally:
        dist.destroy_process_group()
