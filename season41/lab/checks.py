"""Read-only acceptance checks for original and rerun directories."""
from collections import Counter, defaultdict
from math import isclose, isfinite
from pathlib import Path
from data41 import (BOS, EOS, SOURCES, SPLITS, Codec, corpus, fetch, read, schedule)
from inference import generate, load


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(folder):
    folder = Path(folder)
    r = read(folder/"results.json")
    rows = read(folder/"corpus.json")
    index = read(folder/"index.json")
    plan = read(folder/"batches.json")
    logs = read(folder/"traces.json")
    require(set(r)=={str(i) for i in range(801,821)}, "lesson records")
    require(rows==corpus(), "corpus changed")
    require(len(index)==len(rows)==len({r["text"] for r in rows})==160, "duplicates")
    tok,cfg,w = load(folder)
    train = [d for d in rows if d["split"]=="train"]
    learned,counts = Codec.fit(train)
    require(learned.pairs==tok.pairs and len(counts)==61, "merge rules")
    groups = {s:{d["group"] for d in rows if d["split"]==s} for s in SPLITS}
    require(list(map(len,groups.values()))==[64,8,8], "split size")
    require(len(set.union(*groups.values()))==80,"trip leakage")
    by_file = defaultdict(list)
    for d in rows:
        entry = index[d["id"]]
        by_file[entry["file"]].append(entry)
        require(entry["file"]==f'{d["split"]}-{d["src"]}.u16', "split or source mismatch")
        ids = fetch(folder,entry)
        require(ids==[BOS]+tok.encode(d["text"])+[EOS], "incorrect record")
        require(tok.decode(ids[1:-1])==d["text"], "text mismatch")
    for name, entries in by_file.items():
        end = 0
        for e in sorted(entries,key=lambda d:d["offset"]):
            require(e["offset"]==end, "gap or overlap")
            end += e["length"]*2
        require(end==(folder/name).stat().st_size, "shard size")
    require(plan==schedule(rows), "batch order")
    target = Counter(d["id"] for d in train)
    counts = []
    for j in range(0,len(plan),16):
        epoch = plan[j:j+16]
        require(Counter(k for b in epoch for k in b)==target, "coverage")
        slots = active = 0
        for b in epoch:
            require(Counter(k[:2] for k in b)=={s:4 for s in SOURCES},"unbalanced batch")
            lens = [index[k]["length"]-1 for k in b]
            slots += 8*max(lens)
            active += sum(lens)
            counts.append(sum(lens))
        require(active==1403,"label count")
        if j==0:
            require(slots==r["810"]["padded_slots"]==1904,"padded slots")
    scores = {}
    for recipe in ("A","B"):
        summary = r["818"]["recipes"][recipe]
        losses = []
        for seed in (41,42,43):
            run = logs[recipe+str(seed)]
            require(run["seed"]==seed and run["peak"]==summary["peak"],"run settings")
            done = 0
            for i,(row,n) in enumerate(zip(run["steps"],counts,strict=True),1):
                done += n
                require(row["step"]==i and row["n"]==n and row["seen"]==done,"run progress")
                require(all(isfinite(row[k]) for k in ("loss","pre_clip","lr")),"nonfinite")
                require((i%16==0)==("validation" in row),"checkpoint frequency")
                if i%16==0:
                    v = row["validation"]
                    require(v["tokens"]==177 and isclose(v["mean"],v["total"]/177),"validation")
            require(done==14030 and len(counts)==160,"run budget")
            losses.append(run["steps"][-1]["validation"]["mean"])
            require(logs["A"+str(seed)]["initial"]==logs["B"+str(seed)]["initial"], "paired seed")
        scores[recipe] = sum(losses)/len(losses)
        require(losses==summary["valid"] and isclose(scores[recipe],summary["mean"]), "mean")
    require(r["818"]["winner"]==r["820"]["recipe"]==min(scores,key=scores.get),"selection")
    require(r["818"]["test"]["tokens"]==178, "held-out count")
    require(r["817"]["nan_blocked"] and r["817"]["changed_tensors"]==0,"fault isolation")
    require(read(folder/"checksums.json")==r["819"]["hashes"],"export inventory")
    require(r["819"]["weights_bytes"]==(folder/"weights.f32").stat().st_size==148096,"payload")
    require(r["820"]["compared"]==320 and r["820"]["max_abs"]<1e-4,"logit parity")
    out = generate(tok,cfg,w,cfg["prompt"])
    require(all(r["820"][k]==v for k,v in out.items()), "generation")
    return dict(documents=len(rows),groups=80,shards=len(by_file),runs=len(logs),
                targets_each=sum(counts),validation_means=scores,generated=out)


if __name__ == "__main__":
    import sys
    print(verify(Path(sys.argv[1])))
