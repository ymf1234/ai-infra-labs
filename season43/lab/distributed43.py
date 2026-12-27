"""CPU data parallel updates, PyTorch 2.2.2 DCP save/load and controlled failures."""
from datetime import timedelta
import os
import platform
import sys
from time import perf_counter_ns as clock
import torch
from torch import distributed as dist
from torch.distributed import checkpoint as dcp
from torch.distributed._shard.sharded_tensor import Shard, init_from_local_shards
from torch.nn import functional as F
from model41 import TinyLM, CONFIG
from storage43 import (ROOT, BATCH, END, SPEC, digest, inputs, read, write, require,
                       rate, progress, order, fetch, part, snapshot, commit, inspect,
                       candidates, inject, retention, io_bench)

KINDS = ("weight", "exp_avg", "exp_avg_sq")
LIMIT = 2e-6


def raw(t):
    return t.detach().contiguous().numpy().tobytes()


def build(initial):
    net = TinyLM(**CONFIG)
    shapes = {k:list(p.shape) for k,p in net.named_parameters()}
    require(shapes == read(ROOT/"config.json")["tensors"], "architecture")
    if initial:
        a = torch.frombuffer(bytearray((ROOT/"weights.f32").read_bytes()), dtype=torch.float32)
        with torch.no_grad():
            at = 0
            for p in net.parameters():
                p.copy_(a[at:at+p.numel()].view_as(p))
                at += p.numel()
        require(at == a.numel() == 37024, "weight length")
    opt = torch.optim.AdamW(net.parameters(), lr=rate(0), betas=tuple(SPEC["betas"]),
                            weight_decay=SPEC["weight_decay"], eps=SPEC["eps"], foreach=False)
    return net,opt


def state(net, opt, step):
    result = {}
    for name, p in net.named_parameters():
        result["weight/"+name] = p.detach()
        slot = opt.state[p]
        require(slot["step"].item() == step, "nonuniform Adam step")
        for key in KINDS[1:]:
            result[key+"/"+name] = slot[key]
    return result


def flat(values, kind):
    return torch.cat([t.flatten() for name,t in sorted(values.items()) if name.startswith(kind+"/")])


def hashes(values):
    return {name:digest(raw(x)) for name,x in values.items()}


def sharded(values, blank):
    rank,world = dist.get_rank(),dist.get_world_size()
    result = {}
    for key,t in values.items():
        a,b = part(len(t),rank,world)
        piece = torch.full_like(t[a:b], float("nan")) if blank else t[a:b].clone()
        local = Shard.from_tensor_and_offsets(piece,[a]+[0]*(t.ndim-1),rank)
        result[key] = init_from_local_shards([local],*t.shape)
    return result


def save(base, step, net, opt):
    s = state(net,opt,step)
    pieces = sharded(s,False)
    folder = snapshot(base,step)
    if dist.get_rank() == 0:
        folder.mkdir()
    dist.barrier()
    meta = dcp.save(pieces, dcp.FileSystemWriter(folder))
    dist.barrier()
    details = None
    if dist.get_rank() == 0:
        chunks = [len(x.chunks) for x in meta.state_dict_metadata.values()]
        require(chunks == [2]*45, "unexpected DCP metadata")
        sizes = commit(folder,step,hashes(s),{k:list(p.shape) for k,p in s.items()})
        details = dict(tensors=len(s),chunks=sum(chunks),files=sizes,
                       directory_bytes=sum(p.stat().st_size for p in folder.iterdir()))
    dist.barrier()
    return details


def recover(base, step, net, opt):
    folder = snapshot(base,step)
    data = inspect(folder,step)
    pgr = data["progress"]
    rank, world = dist.get_rank(),dist.get_world_size()
    layout = {kind+"/"+name:p.detach() for name,p in net.named_parameters() for kind in KINDS}
    require({k:list(p.shape) for k,p in layout.items()} == data["shapes"], "shape drift")
    pieces = sharded(layout,True)
    dcp.load(pieces, dcp.FileSystemReader(folder))
    local_count = sum(p.local_tensor().numel() for p in pieces.values())
    # The training implementation is replicated DP. DCP has already re-sharded;
    # gather each restored row block into the training replicas, stripping only communication padding.
    with torch.no_grad():
        for name,p in net.named_parameters():
            slot = opt.state[p]
            slot["step"] = torch.tensor(float(pgr["step"]))
            for kind in KINDS:
                rows = (len(p)+world-1)//world
                padded = p.new_zeros((rows,*p.shape[1:]))
                shard = pieces[kind+"/"+name].local_tensor()
                padded[:len(shard)].copy_(shard)
                recv = [torch.empty_like(padded) for _ in range(world)]
                dist.all_gather(recv,padded)
                dest = p if kind == "weight" else torch.empty_like(p)
                for r,src in enumerate(recv):
                    a,b = part(len(p),r,world)
                    dest[a:b].copy_(src[:b-a])
                if kind != "weight":
                    slot[kind] = dest
    require(hashes(state(net,opt,step)) == data["hashes"], "restored state mismatch")
    return pgr,local_count


def update(net,opt,cursor,lr):
    rank, world = dist.get_rank(),dist.get_world_size()
    ids = order()[cursor:cursor+BATCH]
    require(len(ids) == BATCH and BATCH%world == 0, "batch boundary")
    a,b = part(BATCH,rank,world)
    index,cache = read(ROOT/"index.json"),{}
    samples = [fetch(k,index,cache) for k in ids[a:b]]
    pad = SPEC["pad"]
    t = CONFIG["context"]
    x = torch.tensor([v[:-1]+[pad]*(t+1-len(v)) for v in samples])
    y = torch.tensor([v[1:]+[pad]*(t+1-len(v)) for v in samples])
    count = y.ne(pad).sum()
    local_count = count.item()
    dist.all_reduce(count)
    opt.param_groups[0]["lr"] = lr
    opt.zero_grad(set_to_none=True)
    logits = net(x)
    loss = F.cross_entropy(logits.flatten(0,1),y.flatten(),ignore_index=pad,reduction="sum")
    (loss/count).backward()
    total = loss.detach().double()
    dist.all_reduce(total)
    for p in net.parameters():
        dist.all_reduce(p.grad)
    grad = torch.cat([p.grad.flatten() for p in net.parameters()])
    before = torch.cat([p.detach().flatten() for p in net.parameters()])
    opt.step()
    after = torch.cat([p.detach().flatten() for p in net.parameters()])
    return dict(ids=ids[a:b], local_valid=local_count, valid=int(count),
                loss=float(total/count),lr=lr), {"grad":grad, "delta":after-before}


def measurements(net,opt,step,trace):
    s = state(net,opt,step)
    return {**trace,**{key:flat(s,key) for key in KINDS}}


def source(base):
    rank = dist.get_rank()
    net,opt = build(True)
    log = []
    for step in range(1, END+1):
        row, trace = update(net,opt,(step-1)*BATCH,rate(step-1))
        log.append(row)
        details = save(base, step, net, opt)
        if rank == 0 and step == END-1:
            write(base/"saved.json",details)
    if rank == 0:
        for key,arr in measurements(net,opt,END,trace).items():
            (base/(key+".ref")).write_bytes(raw(arr))
    write(base/f"source-{rank}.json",log)


def target(base):
    rank = dist.get_rank()
    start = clock()
    valid, rejected = candidates(base)
    step = valid[0]
    require(step == END-1,"fallback failed")
    net,opt = build(False)
    pgr, count = recover(base,step,net,opt)
    dist.barrier()
    loaded = clock()
    row,trace = update(net,opt,pgr["cursor"],pgr["next_lr"])
    dist.barrier()
    done = clock()
    errors = {}
    for key,t in measurements(net,opt,step+1,trace).items():
        ref = torch.frombuffer(bytearray((base/(key+".ref")).read_bytes()), dtype=torch.float32)
        errors[key] = float((t-ref).abs().max())
        require(errors[key] <= LIMIT, "tolerance: "+key+" "+str(errors[key]))
    write(base/f"target-{rank}.json",dict(**row,errors=errors,local_items=count,
          embed_rows=part(320,rank,dist.get_world_size()),load_ns=loaded-start,
          through_step_ns=done-start,step=step, rejected=rejected))
    for case in ("reset_moments", "reset_lr", "shift_cursor", "swap_moments"):
        net,opt = build(False)
        pgr,_ = recover(base,step,net,opt)
        if case == "reset_moments":
            for slot in opt.state.values():
                for kind in KINDS[1:]:
                    slot[kind].zero_()
        elif case == "swap_moments":
            a,b = opt.state[net.embed.weight],opt.state[net.head.weight]
            for k in KINDS[1:]:
                a[k],b[k] = b[k],a[k]
        elif case == "reset_lr":
            pgr["next_lr"] = rate(0)
        else:
            pgr["cursor"] += 1
        obs,trace = update(net,opt,pgr["cursor"],pgr["next_lr"])
        ref = torch.frombuffer(bytearray((base/"delta.ref").read_bytes()), dtype=torch.float32)
        err = float((trace["delta"]-ref).abs().max())
        require(err > LIMIT,"missed negative control: "+case)
        if rank == 0:
            write(base/f"{case}.json",dict(delta_error=err,loss=obs["loss"],lr=obs["lr"]))


def worker(rank,world,base):
    torch.set_num_threads(1)
    torch.manual_seed(43)
    torch.use_deterministic_algorithms(True)
    dist.init_process_group("gloo",rank=rank,world_size=world,timeout=timedelta(seconds=90),
                            init_method=(base/f"init-{world}").resolve().as_uri())
    try:
        (source if world == 2 else target)(base)
    finally:
        dist.destroy_process_group()


def run(base):
    require(sys.byteorder == "little" and str(torch.__version__).split("+")[0] == "2.2.2",
            "use little-endian PyTorch 2.2.2 and the pinned dependencies")
    inputs()
    os.environ["GLOO_SOCKET_IFNAME"] = "lo0" if platform.system()=="Darwin" else "lo"
    for name in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"):
        os.environ[name] = "1"
    records = io_bench(base)
    torch.multiprocessing.spawn(worker,args=(2,base),nprocs=2)
    records["856"] = inject(base)
    valid,rejected = candidates(base)
    torch.multiprocessing.spawn(worker,args=(3,base),nprocs=3)
    src = [read(base/f"source-{r}.json") for r in range(2)]
    dst = [read(base/f"target-{r}.json") for r in range(3)]
    selected = valid[0]
    ids = [k for rank in dst for k in rank["ids"]]
    prior = [k for i in range(selected) for rank in src for k in rank[i]["ids"]]
    require(ids == src[0][-1]["ids"]+src[1][-1]["ids"] and prior+ids == order()[:END*BATCH],
            "sample position mismatch")
    errors = {k:max(row["errors"][k] for row in dst) for k in dst[0]["errors"]}
    loss_error = max(abs(row["loss"]-src[0][-1]["loss"]) for row in dst)
    require(loss_error<=LIMIT and all(r["valid"]==src[0][-1]["valid"] and
            r["lr"]==src[0][-1]["lr"] for r in dst), "loss, labels or learning rate")
    controls = {k:read(base/(k+".json")) for k in
                ("swap_moments","reset_moments","reset_lr","shift_cursor")}
    layout = [r["embed_rows"] for r in dst]
    require(sum(r["local_items"] for r in dst)==37024*3,"new layout")
    records.update({
        "846":progress(selected),
        "847":read(base/"saved.json"),
        "848":dict(named_parameters=15,moment_tensors=30,same_shape_pair=["embed.weight","head.weight"],
                   swap_moments=controls["swap_moments"]),
        "850":dict(rejected=rejected, equal_length_corruption=END),
        "851":dict(writers=2,readers=3,local_elements=[r["local_items"] for r in dst],
                   checked_hashes_per_reader=45,selected=selected),
        "852":dict(embed_before=[part(320,r,2) for r in range(2)],embed_after=layout,
                   width=32, old_boundary=160),
        "853":dict(adam_step=selected,next_lr=dst[0]["lr"],reset_lr=controls["reset_lr"],
                   reset_moments=controls["reset_moments"]),
        "854":dict(cursor=len(prior),prefix=prior,source=[s[-1]["ids"] for s in src],
                   target=[s["ids"] for s in dst],ordered_equal=True,shift=controls["shift_cursor"]),
        "855":dict(batch=BATCH,local_valid_before=[r[-1]["local_valid"] for r in src],
                   local_valid_after=[r["local_valid"] for r in dst],valid=dst[0]["valid"],
                   reference_loss=src[0][-1]["loss"],resumed_loss=dst[0]["loss"],
                   loss_abs=loss_error,max_abs=errors,tolerance=LIMIT),
        "857":dict(valid=valid,rejected=rejected,selected=selected),
        "858":dict(last_completed=END,replayed_steps=END-selected,
                   selection_to_loaded_ns=[r["load_ns"] for r in dst],
                   selection_through_update_ns=[r["through_step_ns"] for r in dst],
                   scope="one trial per rank after process group init; overlapping intervals"),
        "859":dict(dry_run=retention(valid,1,[1]),protected=[1],newest=1),
        "860":dict(torch=str(torch.__version__),python=platform.python_version(),
                   system=platform.system(),arch=platform.machine(),backend="gloo",threads_per_rank=1,
                   input_sha256=inputs(),weights_sha256=read(ROOT/"inputs.json")["weights.f32"],
                   controls=controls, recovered_step=selected, compared_step=END,
                   max_update_error=errors["delta"],passed=True)
    })
    return dict(sorted(records.items()))
