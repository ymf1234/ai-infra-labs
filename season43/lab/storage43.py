"""Local files and failure injection. Only use the workspace created by lab.py."""
import errno
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import random
from statistics import median
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
BATCH, SEED, END = 6, 43, 4
SPEC = {"optimizer": "AdamW", "betas": [0.9, 0.95], "eps": 1e-8,
        "weight_decay": 0.01, "peak": 0.001, "decay": 0.8, "batch": BATCH,
        "seed": SEED, "pad": 256, "model": "TinyLM", "format": 1}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    payload = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.write_text(payload, encoding="utf-8")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inputs():
    checks = read(ROOT/"inputs.json")
    for name, expected in checks.items():
        require(digest((ROOT/name).read_bytes()) == expected, "changed input: " + name)
    return digest((ROOT/"inputs.json").read_bytes())


def order():
    ids = sorted(read(ROOT/"index.json"))
    random.Random(SEED).shuffle(ids)
    return ids


def fetch(key, index, cache):
    row = index[key]
    name = row["file"]
    if name not in cache:
        cache[name] = (ROOT/name).read_bytes()
    ids = struct.unpack_from("<%dH" % row["length"], cache[name], row["offset"])
    require(ids[0] == 257 and ids[-1] == 258, "bad boundary")
    return list(ids)


def rate(done):
    return SPEC["peak"] * SPEC["decay"] ** done


def progress(step):
    return dict(step=step, cursor=step*BATCH, next_lr=rate(step), spec=SPEC,
                inputs=inputs(), permutation=digest(json.dumps(order()).encode()))


def part(n, rank, world):
    require(0 <= rank < world <= n, "partition bounds")
    return n*rank//world, n*(rank+1)//world


def snapshot(base, step):
    return base / ("step-%04d" % step)


def inventory(folder):
    names = [".metadata", "__0_0.distcp", "__1_0.distcp", "state.json"]
    result = {}
    for name in names:
        p = folder/name
        require(p.is_file() and not p.is_symlink(), "missing component: " + name)
        raw = p.read_bytes()
        require(len(raw) > 0, "empty component")
        result[name] = {"bytes": len(raw), "sha256": digest(raw)}
    return result


def commit(folder, step, hashes, shapes):
    require(not (folder/"COMMITTED").exists(), "generation already committed")
    write(folder/"state.json", dict(progress=progress(step), hashes=hashes,
                                  shapes=shapes, saved_world=2))
    details = inventory(folder)
    write(folder/"pending", details)
    os.replace(folder/"pending", folder/"COMMITTED")
    return details


def inspect(folder, step):
    require(not folder.is_symlink() and (folder/"COMMITTED").is_file(), "uncommitted")
    expected = read(folder/"COMMITTED")
    require(expected == inventory(folder), "checksum or size mismatch")
    data = read(folder/"state.json")
    require(isinstance(data, dict) and data.get("saved_world") == 2, "topology")
    require(data.get("progress") == progress(step), "incompatible progress")
    require(isinstance(data.get("hashes"), dict) and isinstance(data.get("shapes"), dict),
            "missing state")
    expected_shapes = {kind+"/"+name:shape for name,shape in read(ROOT/"config.json")["tensors"].items()
                       for kind in ("weight","exp_avg","exp_avg_sq")}
    require(data["shapes"] == expected_shapes and data["hashes"].keys() == expected_shapes.keys(),
            "state schema")
    require(all(isinstance(h,str) and len(h)==64 and all(c in "0123456789abcdef" for c in h)
                for h in data["hashes"].values()), "hash format")
    return data


def candidates(base):
    valid, rejected = [], {}
    for folder in sorted(base.glob("step-[0-9][0-9][0-9][0-9]"), reverse=True):
        step = int(folder.name[-4:])
        try:
            inspect(folder, step)
            valid.append(step)
        except (ValueError, OSError) as exc:
            rejected[str(step)] = type(exc).__name__ + " " + str(exc).split(":")[0]
    require(valid, "no valid snapshot")
    return valid, rejected


def retention(valid, newest, protected):
    require(newest >= 1 and len(valid) >= newest, "insufficient history")
    keep = set(sorted(valid, reverse=True)[:newest]).union(protected)
    require(keep.issubset(valid), "invalid protected generation")
    return dict(keep=sorted(keep), remove=sorted(set(valid)-keep))


def crash(folder):
    (folder/"__0_0.distcp").write_bytes(b"incomplete")
    os._exit(17)


def inject(base):
    # Neuter only one byte of the latest disposable DCP copy, preserving its length.
    file = snapshot(base, END)/"__1_0.distcp"
    raw = file.read_bytes()
    file.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
    folder = snapshot(base, END+1)
    folder.mkdir()
    proc = mp.get_context("spawn").Process(target=crash, args=(folder,))
    proc.start()
    proc.join(60)
    if proc.is_alive():
        proc.terminate()
        proc.join()
        raise TimeoutError("fault worker")
    require(proc.exitcode == 17, "fault worker status")
    short = snapshot(base, END+2)
    short.mkdir()
    try:
        with (short/"__0_0.distcp").open("wb") as fp:
            fp.write(raw[:17])
            raise OSError(errno.ENOSPC, "injected storage failure")
    except OSError as exc:
        require(exc.errno == errno.ENOSPC, "unexpected storage failure")
    return {"exit": proc.exitcode, "bytes_before_injected_ENOSPC": 17,
            "corrupt_step": END, "crash_fixture": END+1, "short_fixture": END+2}


def cache_reader(rank, base):
    index, cache, seen = read(ROOT/"index.json"), {}, []
    ids = order()[rank::2]
    misses = []
    for _ in range(2):
        before = len(cache)
        for key in ids:
            fetch(key, index, cache)
            seen.append(key)
        misses.append(len(cache)-before)
    write(base/f"reader-{rank}.json", dict(misses=misses, ids=seen[:len(ids)]))


def io_bench(base):
    inputs()
    index = read(ROOT/"index.json")
    keys = sorted(index, key=lambda k:(index[k]["file"], index[k]["offset"]))
    cache, small = {}, []
    for key in keys:
        vals = fetch(key, index, cache)
        file = base/(key+".bin")
        file.write_bytes(struct.pack("<%dH" % len(vals), *vals))
        small.append(file)
    packed = [ROOT/k for k in sorted(cache)]
    def scan(files):
        start = time.perf_counter_ns()
        data = b"".join(f.read_bytes() for f in files)
        return time.perf_counter_ns()-start, data
    _, raw = scan(packed)
    require(scan(small)[1] == raw, "logical payload")
    trials = {"small": [], "packed": []}
    for i in range(10):
        for kind in (("packed", "small") if i%2 else ("small", "packed")):
            ns, data = scan(small if kind == "small" else packed)
            require(raw == data, "changed scan")
            trials[kind].append(ns)
    children = [mp.get_context("spawn").Process(target=cache_reader, args=(r,base))
                for r in range(2)]
    for p in children:
        p.start()
    for p in children:
        p.join(60)
        if p.is_alive():
            p.terminate()
            p.join()
            raise TimeoutError("reader")
        require(p.exitcode == 0, "reader failed")
    rows = [read(base/f"reader-{r}.json") for r in range(2)]
    require(sorted(rows[0]["ids"]+rows[1]["ids"]) == sorted(keys), "reader coverage")
    # Expose a controlled upstream stall. Future.result measures the consumer wait.
    waits = []
    def serve(delay):
        time.sleep(delay/1000)
        t = time.perf_counter_ns()
        fetch(keys[0], index, {})
        return time.perf_counter_ns()-t
    with ThreadPoolExecutor(1) as pool:
        pool.submit(serve, 0).result()
        for delay in (0, 12)*4:
            job = pool.submit(serve, delay)
            start = time.perf_counter_ns()
            ns = job.result(timeout=20)
            waits.append(dict(injected_ms=delay, read_decode_ns=ns,
                              consumer_wait_ns=time.perf_counter_ns()-start))
    # Deterministic writer schedule distinguishes an alias from an immutable copy.
    values, ready = [3, 18], threading.Event()
    def writer(state, name):
        require(ready.wait(10), "writer wait")
        write(base/name, state)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(writer, values, "alias"), pool.submit(writer, values.copy(), "copy")]
        values[:] = [4, 24]
        ready.set()
        for job in jobs:
            job.result(timeout=10)
    return {
        "841": dict(documents=len(keys), encoded_bytes=len(raw), tokens=len(raw)//2,
                    weights_bytes=(ROOT/"weights.f32").stat().st_size,
                    fp32_weights_and_two_moments=3*(ROOT/"weights.f32").stat().st_size),
        "842": dict(scope="local single-writer, same-filesystem marker replacement",
                    cloud_requests=0, components=list(sorted(cache))),
        "843": dict(opens=[len(small),len(packed)], byte_equal=True, sha256=digest(raw),
                    samples_ns=trials,median_ns={k:median(v) for k,v in trials.items()}),
        "844": dict(processes=len(rows),docs=[len(r["ids"]) for r in rows],
                    fills_per_pass=[r["misses"] for r in rows],coverage=len(keys)),
        "845": dict(scope="controlled upstream wait; no accelerator",trials=waits),
        "849": dict(stage=[3,18], alias=read(base/"alias"), copy=read(base/"copy"),
                    scope="threaded JSON writer, two scalars; DCP itself is synchronous")
    }
