"""Traceable small CPU experiment. Run via lab.py train NEW_DIRECTORY."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import platform
import shutil
import struct
import subprocess
import sys
import time

import torch
from torch.nn import functional as F

from data41 import (PAD, BOS, EOS, BASE, MERGES, SPLITS, SOURCES, Codec, corpus,
                    write_shards, fetch, read, save, schedule)
from model41 import TinyLM, CONFIG
from inference import digest, FILES, BUNDLE, load

ROOT = Path(__file__).resolve().parent
SEEDS = [41,42,43]
RATES = {"A": 0.001, "B": 0.004}
EPOCHS = 10
CLIP = 1.0


def batch(samples):
    t = max(map(len,samples))-1
    if t > CONFIG["context"] or any(len(s)<2 for s in samples):
        raise ValueError("context or empty example")
    x = torch.tensor([s[:-1]+[PAD]*(t+1-len(s)) for s in samples])
    y = torch.tensor([s[1:]+[PAD]*(t+1-len(s)) for s in samples])
    return x,y


def objective(model, xy, reduction="mean"):
    x,y = xy
    return F.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=PAD,reduction=reduction)


@torch.no_grad()
def evaluate(model, xy):
    model.eval()
    total = float(objective(model,xy,"sum"))
    count = int((xy[1] != PAD).sum())
    model.train()
    return dict(tokens=count, total=total, mean=total/count)


def build(seed):
    torch.manual_seed(seed)
    m = TinyLM(**CONFIG)
    groups = [dict(params=[p for p in m.parameters() if (p.ndim==2)==decay],
                   weight_decay=0.01 if decay else 0.0) for decay in (True,False)]
    return m, torch.optim.AdamW(groups, lr=0.001, betas=(0.9,0.95), foreach=False)


def rate(peak, done, budget):
    f = done/budget
    if not 0 < f <= 1:
        raise ValueError("invalid cumulative token count")
    if f <= 0.1:
        return peak*f/0.1
    return peak*(0.55+0.45*math.cos(math.pi*(f-0.1)/0.9))


def update(m, opt, xy, lr, *, fault=None):
    for g in opt.param_groups:
        g["lr"] = lr
    opt.zero_grad(set_to_none=True)
    loss = objective(m,xy)
    if not torch.isfinite(loss):
        raise FloatingPointError("nonfinite loss")
    (loss*(1000 if fault=="spike" else 1)).backward()
    if fault=="nan":
        next(m.parameters()).grad[0,0] = float("nan")
    norm = torch.nn.utils.clip_grad_norm_(m.parameters(),CLIP,error_if_nonfinite=True)
    opt.step()
    return dict(loss=loss.item(), pre_clip=float(norm), lr=lr)


def diagnostics(first):
    # Isolated copies. No gradients or optimizer state enter the A/B runs.
    m,opt = build(SEEDS[0])
    xy = batch([first])
    a = evaluate(m,xy)["mean"]
    for _ in range(80):
        update(m,opt,xy,0.005)
    b = evaluate(m,xy)["mean"]
    if b >= a/4:
        raise RuntimeError("single-document smoke test failed")
    m,opt = build(SEEDS[0])
    stats = update(m,opt,xy,0.001,fault="spike")
    post = torch.linalg.vector_norm(torch.cat([p.grad.reshape(-1) for p in m.parameters()]))
    before = [p.detach().clone() for p in m.parameters()]
    try:
        update(m,opt,xy,0.001,fault="nan")
    except RuntimeError as exc:
        if "non-finite" not in str(exc):
            raise
    else:
        raise RuntimeError("missing gradient guard")
    changed = sum(int(not torch.equal(p,q)) for p,q in zip(before,m.parameters()))
    if changed or post>1.0001 or stats["pre_clip"]<=CLIP:
        raise RuntimeError("invalid diagnostics")
    return (dict(steps=80,labels=len(first)-1,initial=a,final=b,lr=0.005),
            dict(injected_scale=1000,pre_clip=stats["pre_clip"],post_clip=float(post),
                 nan_blocked=True,changed_tensors=changed))


def train_one(seed, peak, batches, valid, budget):
    m,opt = build(seed)
    start = time.perf_counter()
    log, done = [],0
    initial = evaluate(m,valid)
    for j, xy in enumerate(batches,1):
        n = int((xy[1]!=PAD).sum())
        done += n
        rec = update(m,opt,xy,rate(peak,done,budget))
        rec.update(step=j,n=n,seen=done)
        if j%16 == 0:
            rec["validation"] = evaluate(m,valid)
        log.append(rec)
    if done!=budget:
        raise RuntimeError("training coverage mismatch")
    return m, dict(seed=seed,peak=peak,initial=initial,steps=log,
                   seconds=round(time.perf_counter()-start,4))


def export(folder,tok,m):
    shapes = {}
    with (folder/"weights.f32").open("wb") as f:
        for name,w in m.state_dict().items():
            shapes[name] = list(w.shape)
            vals = w.flatten().tolist()
            f.write(struct.pack(f"<{len(vals)}f",*vals))
    save(folder/"tokenizer.json",tok.spec())
    save(folder/"config.json",dict(**CONFIG, tensors=shapes, dtype="float32-le",
                                   prompt="青港", max_new=16, strategy="greedy"))
    save(folder/"checksums.json",{name:digest(folder/name) for name in FILES})


def restore(folder=ROOT):
    _, cfg, w = load(folder)
    m = TinyLM(**{key:cfg[key] for key in CONFIG})
    m.load_state_dict({k:torch.tensor(v) for k,v in w.items()},strict=True)
    return m


def independent(folder,m,tok):
    with TemporaryDirectory() as tmp:
        for name in BUNDLE:
            shutil.copyfile(folder/name if name in FILES+["checksums.json"] else ROOT/name,
                            Path(tmp)/name)
        out = subprocess.check_output([sys.executable,"-BESs","inference.py","--probe"],
                                     cwd=tmp,timeout=30)
        rec = json.loads(out)
    ids = [BOS]+tok.encode(read(folder/"config.json")["prompt"])
    if rec["input"] != ids:
        raise RuntimeError("tokenization mismatch")
    with torch.no_grad():
        m.eval()
        x = torch.tensor([ids])
        ref = m(x)[0,-1]
        err = float((ref.double()-torch.tensor(rec.pop("logits"),dtype=torch.double)).abs().max())
        reloaded = restore(folder)
        reload_err = float((ref-reloaded(x)[0,-1]).abs().max())
        gen = []
        stop = "limit"
        for _ in range(read(folder/"config.json")["max_new"]):
            if len(ids)+len(gen)>CONFIG["context"]:
                stop = "context"
                break
            scores = m(torch.tensor([ids+gen]))[0,-1]
            scores[[PAD,BOS]] = -torch.inf
            nxt = int(scores.argmax())
            if nxt == EOS:
                stop = "eos"
                break
            gen.append(nxt)
        if err > 1e-4 or reload_err > 1e-6 or rec["output"] != gen or rec["stop"] != stop:
            raise RuntimeError("independent inference mismatch")
    return dict(max_abs=err, reload_max_abs=reload_err, compared=ref.numel(), **rec)


def run(folder):
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    rows = corpus()
    save(folder/"corpus.json",rows)
    splits = {s:[r for r in rows if r["split"]==s] for s in SPLITS}
    training = splits["train"]
    tok, counts = Codec.fit(training)
    if len(counts)+BASE != CONFIG["vocab"]:
        raise ValueError("unexpected vocabulary")
    index = write_shards(folder,rows,tok)
    samples = {key:fetch(folder,entry) for key,entry in index.items()}
    for row in rows:
        if tok.decode(samples[row["id"]][1:-1]) != row["text"]:
            raise ValueError("round trip failed")
    plan = schedule(rows,EPOCHS)
    save(folder/"batches.json",plan)
    xys = [batch([samples[k] for k in ids]) for ids in plan]
    def subset(s):
        return batch([samples[r["id"]] for r in splits[s]])
    valid = subset("valid")
    labels = {src:sum(len(samples[r["id"]])-1 for r in training if r["src"]==src)
              for src in SOURCES}
    epoch = sum(labels.values())
    budget = EPOCHS*epoch
    smoke,fault = diagnostics(samples[training[0]["id"]])
    logs,summary,candidates = {},{},{}
    for name,peak in RATES.items():
        losses = []
        for seed in SEEDS:
            m, trace = train_one(seed,peak,xys,valid,budget)
            logs[name+str(seed)] = trace
            losses.append(trace["steps"][-1]["validation"]["mean"])
            if seed==SEEDS[0]:
                candidates[name] = m
        summary[name] = dict(peak=peak,valid=losses,mean=sum(losses)/len(losses))
    save(folder/"traces.json",logs)
    best = min(summary, key=lambda key:summary[key]["mean"])
    chosen = candidates[best]
    holdout = evaluate(chosen,subset("test"))
    export(folder,tok,chosen)
    proof = independent(folder,chosen,tok)
    p = list(chosen.parameters())
    stats = {}
    for src in SOURCES:
        part = [r for r in splits["valid"] if r["src"]==src]
        stats[src] = dict(chars=sum(len(r["text"]) for r in part),
                         bytes=sum(len(r["text"].encode()) for r in part),
                         tokens=sum(len(samples[r["id"]])-2 for r in part),
                         first=part[0]["text"],ids=samples[part[0]["id"]][1:-1])
    first = training[0]["id"]
    values = {
        "801":dict(documents=len(training),raw_bytes=sum(len(r["text"].encode()) for r in training),
                   targets_per_epoch=epoch,epochs=EPOCHS,targets_per_run=budget),
        "802":{s:dict(groups=len({r["group"] for r in group}),docs=len(group),
                      first_ids=[r["id"] for r in group[:2]]) for s,group in splits.items()},
        "803":dict(rules=len(counts),max_merge_bytes=4,first=list(tok.pairs[0]),first_count=counts[0],
                   last_count=counts[-1],first_five=list(zip(tok.pairs[:5],counts[:5]))),
        "804":dict(pad=PAD,bos=BOS,eos=EOS,first_merge=BASE,vocab=BASE+len(counts)),
        "805":stats,
        "806":dict(shards={p.name:p.stat().st_size for p in sorted(folder.glob("*.u16"))},
                   first=index[first],ids=samples[first]),
        "807":dict(doc=first,targets=len(samples[first])-1,EOS_targets=len(training),
                   sample=samples[first],policy="one document per row, right pad, causal mask"),
        "808":dict(index={k:index[k] for k in list(index)[:4]},roundtrips=len(rows)),
        "809":dict(docs_per_source=64,targets=labels,first_batch=plan[0],seed=41),
        "810":dict(active=epoch,padded_slots=sum(y.numel() for _,y in xys[:16]),
                   first_step=int((xys[0][1]!=PAD).sum()),steps_per_epoch=16,
                   unique_docs=len(set(sum(plan[:16],[]))),steps=len(plan)),
        "811":dict(parameters=sum(t.numel() for t in p),trainable_tensors=len(p),**CONFIG),
        "812":dict(head_dim=CONFIG["width"]//CONFIG["heads"],rope_base=10000,
                   freqs=[10000**(-i/8) for i in range(0,8,2)],mask="causal",dropout=0),
        "813":dict(std=0.02,decay=0.01,decayed=sum(t.numel() for t in p if t.ndim==2),
                   excluded=sum(t.numel() for t in p if t.ndim==1),optimizer="AdamW",betas=[0.9,0.95]),
        "814":dict(warmup_targets=budget//10,total_targets=budget,
                   samples=[{k:v for k,v in logs["B41"]["steps"][i].items() if k in ("seen","step","lr")}
                            for i in (0,15,87,-1)]),
        "815":dict(doc=first,**smoke),
        "816":dict(initial=logs["B41"]["initial"],checkpoints=[
            row for row in logs["B41"]["steps"] if "validation" in row]),
        "817":dict(limit=CLIP,**fault),
        "818":dict(winner=best,targets_per_run=budget,seeds=SEEDS,recipes=summary,
                   export_seed=SEEDS[0],test=holdout,seconds={k:v["seconds"] for k,v in logs.items()},
                   python=platform.python_version(),torch=str(torch.__version__),
                   cpu=platform.machine(),system=platform.system(),threads=torch.get_num_threads()),
        "819":dict(tensors=len(p),weights_bytes=(folder/"weights.f32").stat().st_size,
                   max_new=16,prompt="青港",hashes=read(folder/"checksums.json")),
        "820":dict(recipe=best,seed=SEEDS[0],test=holdout,**proof)
    }
    save(folder/"results.json",values)
    return values
