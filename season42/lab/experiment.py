"""CPU training on synthetic tokens with the Season 41 checkpoint."""
import argparse
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import torch
from torch import distributed as dist
from torch.nn import functional as F
from torch.utils.checkpoint import checkpoint
from model41 import TinyLM, CONFIG

RATE = 0.125
BATCH = 8
STEPS = 10
LIMIT = 2e-6
SHA = '429a6ca0a8b9e2ae6f38b49d3be3d63e1a7b2655a3c3787b8617b0954e978d4b'


def model():
    raw = Path(__file__).with_name("weights.f32").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA or sys.byteorder != 'little':
        raise ValueError('checkpoint digest or byte order')
    flat = torch.frombuffer(bytearray(raw), dtype=torch.float32)
    net = TinyLM(**CONFIG)
    offset = 0
    with torch.no_grad():
        for param in net.parameters():
            param.copy_(flat[offset:offset+param.numel()].view_as(param))
            offset += param.numel()
    assert offset == flat.numel() == 37024
    return net


def data():
    tokens = (torch.arange(BATCH * 9).reshape(BATCH, 9) * 13 + 31) % 256
    labels = tokens[:, 1:].clone()
    labels[0, -3:] = 256
    labels[-1, -1:] = 256
    return tokens[:, :-1].contiguous(), labels


def loss(output, labels):
    return F.cross_entropy(output.float().flatten(0, 1), labels.flatten(),
                           reduction="sum", ignore_index=256)


def reference(recompute=False, bf=False):
    net = model()
    x, y = data()
    optim = torch.optim.SGD(net.parameters(), lr=RATE)
    optim.zero_grad(set_to_none=True)
    calls = []
    handles = [b.register_forward_pre_hook(lambda m, xs: calls.append(1)) for b in net.blocks]
    with torch.autocast("cpu", dtype=torch.bfloat16, enabled=bf):
        h = net.embed(x)
        for block in net.blocks:
            h = checkpoint(block, h, use_reentrant=False) if recompute else block(h)
        logits = net.head(net.norm(h))
        value = loss(logits, y) / int(y.ne(256).sum())
    value.backward()
    before = len(optim.state)
    optim.step()
    tensors = sum(isinstance(v, torch.Tensor) for s in optim.state.values() for v in s.values())
    for handle in handles:
        handle.remove()
    return net, dict(block_calls=len(calls), loss=value.item(), logits=str(logits.dtype),
                     valid=int(y.ne(256).sum()), weights=sum(n.numel()*n.element_size()
                     for n in net.parameters()), gradients=sum(n.grad.numel()*n.grad.element_size()
                     for n in net.parameters()), optimizer_entries_before_step=before,
                     optimizer_entries_after_step=len(optim.state), state_tensors_after_step=tensors)


def baseline():
    ref, info = reference()
    ref_grad = torch.cat([p.grad.reshape(-1) for p in ref.parameters()])
    cases = {}
    for flag, name in [(False, 'fp32'), (True, 'bf16_autocast')]:
        for ckpt in (False, True):
            try:
                net, metrics = reference(ckpt, flag)
            except RuntimeError as exc:
                if not flag:
                    raise
                cases[name + '_' + str(int(ckpt))] = {"unsupported": str(exc).splitlines()[0][:120]}
                continue
            grad = torch.cat([p.grad.reshape(-1) for p in net.parameters()])
            metrics["grad_delta"] = (grad - ref_grad).abs().max().item()
            if not torch.isfinite(grad).all() or (not flag and metrics["grad_delta"] > LIMIT):
                raise AssertionError(metrics)
            cases[name + '_' + str(int(ckpt))] = metrics
    net = model()
    x, y = data()
    optim = torch.optim.SGD(net.parameters(), lr=RATE)
    times = []
    for i in range(3+STEPS):
        t = perf_counter_ns()
        optim.zero_grad(set_to_none=True)
        (loss(net(x), y)/60).backward()
        optim.step()
        if i >= 3:
            times.append(perf_counter_ns()-t)
    return dict(step=info, variants=cases, serial_ns=times,
                median_serial_ns=median(times), version=str(torch.__version__))


class Copy(torch.autograd.Function):
    """Replicate hidden states into TP. Sum partial input gradients on return."""
    @staticmethod
    def forward(ctx, x, group):
        ctx.group = group
        return x

    @staticmethod
    def backward(ctx, grad):
        total = grad.contiguous().clone()
        dist.all_reduce(total, group=ctx.group)
        return total, None


class Sum(torch.autograd.Function):
    """Sum TP contributions. A replicated upstream derivative enters each branch once."""
    @staticmethod
    def forward(ctx, x, group):
        total = x.clone()
        dist.all_reduce(total, group=group)
        return total

    @staticmethod
    def backward(ctx, grad):
        return grad, None


def attach_tp(block, group):
    def copy(m, x):
        return (Copy.apply(x[0], group),)

    def add(m, x, y):
        return Sum.apply(y, group)

    for layer in (block.up, block.qkv):
        layer.register_forward_pre_hook(copy)
    for layer in (block.down, block.proj):
        layer.register_forward_hook(add)


def part(name, x, t, tp, wrong=False):
    if tp == 1:
        return x
    if name.endswith('qkv.weight') and not wrong:
        return torch.cat([w.chunk(tp, 0)[t] for w in x.chunk(3, 0)], dim=0)
    if name.endswith(('up.weight', 'qkv.weight')):
        return x.chunk(tp, 0)[t]
    if name.endswith(('down.weight', 'proj.weight')):
        return x.chunk(tp, 1)[t]
    return x


def active(name, p, pp):
    return pp == 1 or int(not name.startswith(('embed.', 'blocks.0.'))) == p


def group_setup(rank, dp, tp, pp):
    p, rem = divmod(rank, dp*tp)
    d, t = divmod(rem, tp)
    groups = {}
    for i in range(pp):
        for j in range(tp):
            ranks = [(i*dp+k)*tp+j for k in range(dp)]
            if dp > 1:
                group = dist.new_group(ranks)
                if rank in ranks:
                    groups['dp'] = (ranks, group)
        for j in range(dp):
            ranks = [(i*dp+j)*tp+k for k in range(tp)]
            if tp > 1:
                group = dist.new_group(ranks)
                if rank in ranks:
                    groups['tp'] = group
    return p, d, t, groups


def gather(shard, group, dp):
    if dp == 1:
        return shard.clone()
    parts = [torch.empty_like(shard) for _ in range(dp)]
    dist.all_gather(parts, shard, group=group)
    return torch.cat(parts, dim=0)


def reduce_piece(grad, d, dp, groups):
    if dp == 1:
        return grad.clone()
    ranks, group = groups["dp"]
    # Separate reductions implement the reduce-scatter result, not its optimized algorithm.
    pieces = [piece.contiguous().clone() for piece in grad.chunk(dp, dim=0)]
    for owner, piece in zip(ranks, pieces):
        dist.reduce(piece, dst=owner, group=group)
    return pieces[d] / dp


def run_case(rank, dp, tp, pp, directory, bad):
    p, d, t, groups = group_setup(rank, dp, tp, pp)
    ref, meta = reference()
    goal = dict(ref.named_parameters())
    net = model()
    params, shards = {}, {}
    with torch.no_grad():
        for name, param in net.named_parameters():
            if active(name, p, pp):
                params[name] = param
                chunk = part(name, param, t, tp, bad == 'qkv')
                assert chunk.size(0) % dp == 0
                shards[name] = chunk.chunk(dp, 0)[d].contiguous().clone()
                param.data = torch.empty(0)
    if tp > 1:
        for i, block in enumerate(net.blocks):
            if pp == 1 or i == p:
                attach_tp(block, groups["tp"])
    x, y = data()
    x, y = x.chunk(dp)[d], y.chunk(dp)[d]
    valid = torch.tensor(int(y.ne(256).sum()))
    local = valid.item()
    dp_group = groups.get('dp', (None, None))[1]
    if dp > 1:
        dist.all_reduce(valid, group=dp_group)
    assert valid.item() == meta["valid"]
    micro = 2 if pp > 1 else 1
    stage_bytes = 0
    times = []
    metrics = {}
    cycles = STEPS+3 if dp == 2 and tp == pp == 1 and bad == 'none' else 1
    for cycle in range(cycles):
        start = perf_counter_ns()
        for name, param in params.items():
            param.grad = None
            param.data = gather(shards[name], dp_group, dp)
        stash = []
        for xm, ym in zip(x.chunk(micro), y.chunk(micro)):
            factor = 1/local if bad == 'mean' else dp / valid.item()
            if pp == 1:
                (loss(net(xm), ym) * factor).backward()
            elif p == 0:
                h = net.blocks[0](net.embed(xm))
                dist.send(h.detach().contiguous(), rank + dp*tp)
                stage_bytes += h.numel() * h.element_size()
                stash.append(h)
            else:
                h = torch.empty(xm.size(0), xm.size(1), CONFIG["width"])
                dist.recv(h, rank - dp*tp)
                h.requires_grad_()
                out = net.head(net.norm(net.blocks[1](h)))
                stash.append((h, loss(out, ym) * factor))
        for entry in reversed(stash):
            if p == 1:
                h, cost = entry
                cost.backward()
                dist.send(h.grad.contiguous(), rank - dp*tp)
                stage_bytes += h.numel() * h.element_size()
            else:
                incoming = torch.empty_like(entry)
                dist.recv(incoming, rank + dp*tp)
                entry.backward(incoming)
        gradients = {}
        for name, param in params.items():
            grad = reduce_piece(param.grad, d, dp, groups)
            gradients[name] = grad
            shards[name].add_(grad, alpha=-RATE)
            param.grad = None
            param.data = torch.empty(0)
        elapsed = perf_counter_ns()-start
        if cycle == 0:
            def delta(name, tensor, original):
                expected = part(name, original, t, tp).chunk(dp, 0)[d]
                if not torch.isfinite(tensor).all():
                    raise ValueError("nonfinite")
                return (tensor - expected).abs().max().item()
            metrics = dict(grad_error=max(delta(n, gradients[n], goal[n].grad) for n in params),
                           update_error=max(delta(n, shards[n], goal[n].detach()) for n in params))
        if cycle >= 3:
            times.append(elapsed)
    metrics.update(rank=rank, coords=[p,d,t], shard_elements=sum(a.numel() for a in shards.values()),
                   local_valid=local, stage_send_bytes=stage_bytes, times_ns=times,
                   shard_count=len(shards))
    Path(directory, f'{rank}.json').write_text(json.dumps(metrics))


def worker(rank, dims, directory, bad):
    torch.set_num_threads(1)
    dp, tp, pp = dims
    dist.init_process_group('gloo', rank=rank, world_size=dp*tp*pp,
                            init_method=Path(directory, 'rendezvous').resolve().as_uri(),
                            timeout=timedelta(seconds=90))
    try:
        run_case(rank, dp, tp, pp, directory, bad)
    finally:
        dist.destroy_process_group()


def test_layout(dp, tp, pp, bad='none'):
    world = dp*tp*pp
    with TemporaryDirectory() as directory:
        torch.multiprocessing.spawn(worker, args=((dp,tp,pp), directory,bad), nprocs=world)
        rows = [json.loads(Path(directory,f'{i}.json').read_text()) for i in range(world)]
    metrics = dict(dp=dp, tp=tp, pp=pp, fault=bad, ranks=rows,
                   grad_error=max(r["grad_error"] for r in rows),
                   update_error=max(r["update_error"] for r in rows))
    passed = max(metrics["grad_error"], metrics["update_error"]) <= LIMIT
    if passed != (bad == 'none'):
        raise AssertionError(metrics)
    if rows[0]["times_ns"]:
        slow = [max(a) for a in zip(*(r["times_ns"] for r in rows))]
        metrics["median_slowest_ns"] = median(slow)
    return metrics


def reproduce(full):
    os.environ['GLOO_SOCKET_IFNAME'] = 'lo0' if os.uname().sysname == 'Darwin' else 'lo'
    for name in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS']:
        os.environ[name] = '1'
    torch.set_num_threads(1)
    report = baseline()
    for name, dims in [('dp', (2,1,1)), ('tp',(1,2,1)), ('pp',(1,1,2)),
                       ('mean_fault',(2,1,1,'mean')), ('qkv_fault',(1,2,1,'qkv')),
                       ('both',(2,2,1)), ('triple',(2,2,2))]:
        if not full and name in ['both', 'triple']:
            continue
        result = test_layout(*dims)
        print(name, result['grad_error'], result['update_error'], flush=True)
        report[name] = result
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true', help='include 4 and 8 local processes')
    parser.add_argument('--out', default='local.json')
    args = parser.parse_args()
    report = reproduce(args.full)
    with open(args.out, 'x') as output:
        json.dump(report, output, indent=2, allow_nan=False)
