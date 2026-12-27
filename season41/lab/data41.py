"""Original bilingual timetable cards, byte pairs, and indexed uint16 shards."""
from collections import Counter
from pathlib import Path
import json
import random
import struct

PAD, BOS, EOS = 256, 257, 258
BASE, MERGES = 259, 61
SOURCES = ("cn", "en")
SPLITS = ("train", "valid", "test")


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False,
                                    allow_nan=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def corpus():
    """Both languages of the same trip stay together; synthetic schedules only."""
    rows = []
    for i, town in enumerate("青白红黄紫蓝银金"):
        code = chr(65+i)
        for j in range(10):
            hour, gate = 8+j, 1+(i+j) % 4
            split = SPLITS[1] if j == i else SPLITS[2] if j == i+1 else SPLITS[0]
            group = f"{code}{hour:02}"
            for src, text in (
                    ("cn", f"{town}港{hour:02}点开船，请走{gate}号门。"),
                    ("en", f"{code} pier {hour:02}:00 gate {gate}.")):
                rows.append(dict(id=src+group, group=group, src=src, split=split, text=text))
    return rows


def merge(ids, pair, new_id):
    out, i = [], 0
    while i < len(ids):
        if i+1 < len(ids) and (ids[i], ids[i+1]) == pair:
            out.append(new_id)
            i += 2
        else:
            out.append(ids[i])
            i += 1
    return out


class Codec:
    def __init__(self, pairs):
        self.pairs = [tuple(p) for p in pairs]
        self.units = {i: bytes([i]) for i in range(256)}
        for k, (a,b) in enumerate(self.pairs, BASE):
            self.units[k] = self.units[a]+self.units[b]

    @classmethod
    def fit(cls, rows, count=MERGES):
        if not rows or any(r["split"] != "train" for r in rows):
            raise ValueError("fit expects only training documents")
        docs = [list(r["text"].encode()) for r in rows]
        pairs, counts = [], []
        sizes = {k: 1 for k in range(256)}
        for idx in range(BASE, BASE+count):
            c = Counter(p for d in docs for p in zip(d, d[1:])
                        if sizes[p[0]]+sizes[p[1]] <= 4)
            if not c:
                break
            best = min(c, key=lambda p: (-c[p], p))
            if c[best] < 2:
                break
            pairs.append(best)
            sizes[idx] = sizes[best[0]] + sizes[best[1]]
            counts.append(c[best])
            docs = [merge(d, best, idx) for d in docs]
        return cls(pairs), counts

    def encode(self, text):
        ids = list(text.encode())
        for j, pair in enumerate(self.pairs, BASE):
            ids = merge(ids, pair, j)
        return ids

    def decode(self, ids, errors="strict"):
        return b"".join(self.units[i] for i in ids).decode(errors=errors)

    def spec(self):
        return dict(encoding="utf-8", pad=PAD, bos=BOS, eos=EOS, merges=self.pairs)


def write_shards(folder, rows, tok):
    index = {}
    for split in SPLITS:
        for src in SOURCES:
            name = f"{split}-{src}.u16"
            with (folder/name).open("wb") as f:
                for r in rows:
                    if (r["split"], r["src"]) != (split, src):
                        continue
                    ids = [BOS] + tok.encode(r["text"]) + [EOS]
                    key = r["id"]
                    if key in index:
                        raise ValueError("duplicate id")
                    index[key] = dict(file=name, offset=f.tell(), length=len(ids))
                    f.write(struct.pack(f"<{len(ids)}H", *ids))
    save(folder/"index.json", index)
    return index


def fetch(folder, entry):
    n = entry["length"]
    with (folder/entry["file"]).open("rb") as f:
        f.seek(entry["offset"])
        raw = f.read(2*n)
    if len(raw) != 2*n:
        raise ValueError("truncated shard")
    ids = list(struct.unpack(f"<{n}H", raw))
    if ids[0] != BOS or ids[-1] != EOS:
        raise ValueError("document boundary")
    return ids


def schedule(rows, epochs=10, seed=41):
    rng = random.Random(seed)
    bins = [[r["id"] for r in rows if r["split"]=="train" and r["src"]==src]
            for src in SOURCES]
    if not bins[0] or len(bins[0]) != len(bins[1]) or len(bins[0]) % 4:
        raise ValueError("need equally many documents in complete groups of four")
    batches = []
    for _ in range(epochs):
        for values in bins:
            rng.shuffle(values)
        for start in range(0, len(bins[0]), 4):
            batches.append([key for group in bins for key in group[start:start+4]])
    return batches
