"""Standalone forward pass. Requires Python standard library only."""
from hashlib import sha256
from pathlib import Path
from math import exp, erf, sqrt, sin, cos, isfinite
import argparse
import json
import struct

from data41 import Codec, PAD, BOS, EOS, read

FILES = ["config.json", "tokenizer.json", "weights.f32"]
BUNDLE = FILES+["checksums.json", "inference.py", "data41.py"]


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def load(folder):
    folder = Path(folder)
    checks = read(folder/"checksums.json")
    for name in FILES:
        if digest(folder/name) != checks[name]:
            raise ValueError("digest mismatch: "+name)
    spec = read(folder/"tokenizer.json")
    tok = Codec(spec["merges"])
    cfg = read(folder/"config.json")
    if (spec["pad"], spec["bos"], spec["eos"]) != (PAD, BOS, EOS):
        raise ValueError("special ids")
    if cfg["vocab"] != len(tok.units)+3:
        raise ValueError("vocabulary mismatch")
    raw, weights, offset = (folder/"weights.f32").read_bytes(), {}, 0
    for name, shape in cfg["tensors"].items():
        cols = shape[-1]
        n = cols if len(shape)==1 else shape[0]*cols
        vals = struct.unpack_from(f"<{n}f", raw, offset)
        if not all(map(isfinite, vals)):
            raise ValueError("invalid weight")
        offset += 4*n
        weights[name] = (vals if len(shape)==1 else
                         [vals[i:i+cols] for i in range(0, n, cols)])
    if offset != len(raw):
        raise ValueError("unused bytes")
    return tok, cfg, weights


def dot(x,y):
    return sum(a*b for a,b in zip(x,y, strict=True))


def norm(x,s):
    m = sum(x)/len(x)
    inv = 1/sqrt(sum((v-m)**2 for v in x)/len(x) + 1e-5)
    return [(v-m)*inv*g for v,g in zip(x,s, strict=True)]


def linear(x,w):
    return [dot(x,row) for row in w]


def turn(x,pos):
    out = []
    for i in range(0,len(x),2):
        theta = pos*10000**(-i/len(x))
        a,b,c,s = x[i],x[i+1],cos(theta),sin(theta)
        out.extend([a*c-b*s, a*s+b*c])
    return out


def forward(ids,cfg,w):
    if not 1 <= len(ids) <= cfg["context"]:
        raise ValueError("context overflow")
    rows = [w["embed.weight"][i] for i in ids]
    width, heads = cfg["width"], cfg["heads"]
    dim = width//heads
    for layer in range(cfg["layers"]):
        def get(name):
            return w[f"blocks.{layer}.{name}.weight"]
        qkv = [linear(norm(row,get("norm1")),get("qkv")) for row in rows]
        for i,row in enumerate(rows):
            attn = []
            for j in range(0,width,dim):
                q = turn(qkv[i][j:j+dim],i)
                keys = [turn(k[j+width:j+width+dim],p) for p,k in enumerate(qkv[:i+1])]
                scores = [dot(q,k)/sqrt(dim) for k in keys]
                high = max(scores)
                probs = [exp(s-high) for s in scores]
                total = sum(probs)
                for d in range(dim):
                    attn.append(sum(p*v[j+2*width+d] for p,v in zip(probs,qkv))/total)
            h = [a+b for a,b in zip(row,linear(attn,get("proj")))]
            u = linear(norm(h,get("norm2")),get("up"))
            g = [x*0.5*(1+erf(x/sqrt(2))) for x in u]
            rows[i] = [a+b for a,b in zip(h,linear(g,get("down")))]
    return linear(norm(rows[-1],w["norm.weight"]),w["head.weight"])


def generate(tok, cfg, w, prompt):
    prefix = [BOS]+tok.encode(prompt)
    if len(prefix) > cfg["context"]:
        raise ValueError("prompt exceeds context")
    generated = []
    stop = "limit"
    for _ in range(cfg["max_new"]):
        if len(prefix)+len(generated)>cfg["context"]:
            stop = "context"
            break
        scores = forward(prefix+generated,cfg,w)
        i = max((k for k in range(len(scores)) if k not in (PAD,BOS)),key=scores.__getitem__)
        if i == EOS:
            stop = "eos"
            break
        generated.append(i)
    return dict(input=prefix, output=generated, stop=stop,
                text=tok.decode(prefix[1:]+generated, errors="replace"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prompt")
    p.add_argument("--probe", action="store_true")
    a = p.parse_args()
    tok, cfg, w = load(Path(__file__).resolve().parent)
    prompt = cfg["prompt"] if a.prompt is None else a.prompt
    result = generate(tok,cfg,w,prompt)
    if a.probe:
        result["logits"] = forward(result["input"],cfg,w)
    print(json.dumps(result, ensure_ascii=False))
