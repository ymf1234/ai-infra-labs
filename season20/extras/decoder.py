"""Optional CPU PyTorch extension. No models, datasets, network access or external files."""
from __future__ import annotations
import json
import math
from random import Random
import struct

import torch
from torch import nn
import torch.nn.functional as F
from qlab import nibbles, signed_values


def data():
    """Two gate/sign pairs plus the gate queried. Held-out pairs never occur in training prompts."""
    rng = Random(400)
    pairs = [(a,b,c,d) for a in range(8) for b in range(a+1,8)
             for c in range(8) for d in range(8) if c != d]
    rng.shuffle(pairs)
    def tensors(rows):
        x,y = [],[]
        for a,b,c,d in rows:
            # Gate tokens 0..7, sign tokens 8..15. Each order and query are included.
            for prompt in ([a,c+8,b,d+8],[b,d+8,a,c+8]):
                for query,answer in ((a,c),(b,d)):
                    x.append(prompt+[query])
                    y.append(answer)
        return torch.tensor(x), torch.tensor(y)
    seen, held = tensors(pairs[:-96]), tensors(pairs[-96:])
    if set(map(tuple,seen[0].tolist())) & set(map(tuple,held[0].tolist())):
        raise ValueError("训练与留出提示重复")
    return seen,held


class Layer(nn.Module):
    """One pre-normalized causal attention layer with a two-layer feed-forward network."""
    def __init__(self,d):
        super().__init__()
        self.before = nn.LayerNorm(d)
        self.project = nn.Linear(d,3*d)
        self.mix = nn.Linear(d,d)
        self.after = nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.Linear(d,2*d),nn.GELU(),nn.Linear(2*d,d))

    def forward(self,x):
        size,length,width = x.shape
        q,k,v = [m.reshape(size,length,2,width//2).transpose(1,2)
                 for m in self.project(self.before(x)).chunk(3,dim=-1)]
        attention = F.scaled_dot_product_attention(q,k,v,is_causal=True)
        x = x + self.mix(attention.transpose(1,2).reshape(size,length,width))
        return x+self.ff(self.after(x))


class Decoder(nn.Module):
    def __init__(self):
        super().__init__()
        d = 32
        self.token = nn.Embedding(16,d)
        self.position = nn.Embedding(5,d)
        self.layers = nn.Sequential(Layer(d),Layer(d),nn.LayerNorm(d))
        self.sign = nn.Linear(d,8)

    def forward(self,tokens):
        x = self.token(tokens)+self.position(torch.arange(tokens.shape[1]))
        return self.sign(self.layers(x)[:,-1])


@torch.no_grad()
def compress(weights, per_row):
    """Serialize every matrix separately. Reconstruct in float32 for reference CPU evaluation."""
    model = Decoder()
    total = 0
    stats = {}
    for key,w in model.named_parameters():
        src = weights[key]
        if src.ndim==1:
            w.copy_(src)
            total += src.numel()*src.element_size()
            continue
        scale = src.abs().amax(dim=1,keepdim=True) if per_row else src.abs().amax().reshape(1,1)
        scale = torch.where(scale>0, scale/7, 1.0)
        ids = torch.round(src/scale).clamp(-7,7).int()
        payload = nibbles(ids.flatten().tolist())
        metadata = struct.pack(f"<{scale.numel()}e",*scale.flatten().tolist())
        raw = metadata+payload
        total += len(raw)
        # Known shape, matrix order, and scale layout are supplied by the architecture.
        count = src.shape[0] if per_row else 1
        stored = torch.tensor(struct.unpack(f"<{count}e",raw[:2*count])).reshape(count,1)
        back = torch.tensor(signed_values(raw[2*count:],src.numel())).reshape(src.shape)
        if not torch.equal(ids,back) or not bool(torch.all(stored>0)):
            raise ValueError("四位往返或尺度验证失败")
        w.copy_(back*stored)
        stats[key] = {"bytes":len(raw), "mse":float((w-src).square().mean())}
    return model.eval(),total,stats


@torch.no_grad()
def grade(model,test):
    x,labels = test
    logits = model(x)
    if not bool(torch.isfinite(logits).all()):
        raise ValueError("非有限预测")
    loss = float(F.cross_entropy(logits,labels))
    # A sign must be a strict winner.
    first,second = torch.topk(logits,2,dim=1).values.unbind(dim=-1)
    hit = (logits.argmax(-1)==labels) & (first>second)
    return {"correct":int(hit.sum()),"total":len(hit),"ppl":math.exp(loss),"nll":loss},hit


def fp8_oracle():
    """Independently compare both 256-entry decoders with PyTorch CPU conversion."""
    results = {}
    for name,low,bias in (("float8_e4m3fn",3,7),("float8_e5m2",2,15)):
        dtype = getattr(torch,name)
        decoded = torch.arange(256,dtype=torch.uint8).view(dtype).float().tolist()
        for byte,value in enumerate(decoded):
            e,m = divmod(byte & 127,1<<low)
            sign = -1 if byte & 128 else 1
            if (low==3 and e==15 and m==7) or (low==2 and e==31 and m):
                check = math.isnan(value)
            elif low==2 and e==31:
                check = value==sign*float("inf")
            else:
                expected = ((1+m/(1<<low))*2**(e-bias) if e else m*2**(1-bias-low))
                check = (value==sign*expected and math.copysign(1,value)==sign)
            if not check:
                raise ValueError(f"{name} 编码 {byte} 解码与公式不符")
        results[name]=dict(checks=256,finite=sum(map(math.isfinite,decoded)),
                           maximum=max(filter(math.isfinite,decoded)))
    return results


def compare(model,test):
    model.eval()
    measured, base = grade(model,test)
    measured["bytes"] = sum(v.numel()*v.element_size() for v in model.parameters())
    out = {"fp32":measured}
    for name,per_row in (("int4_per_tensor",False),("int4_per_row",True)):
        compressed,size,mat = compress(model.state_dict(),per_row)
        scores,correct = grade(compressed,test)
        regressions = (base & ~correct).nonzero().flatten().tolist()
        gains = (~base & correct).nonzero().flatten().tolist()
        if scores["correct"] != measured["correct"]-len(regressions)+len(gains):
            raise ValueError("翻转计数与正确数不符")
        scores.update(bytes=size,regressed=regressions,improved=gains,matrices=mat)
        out[name] = scores
    return out


def main():
    torch.set_num_threads(1)
    torch.manual_seed(400)
    torch.use_deterministic_algorithms(True)
    train,test = data()
    x,labels = train
    model = Decoder()
    opt = torch.optim.AdamW(model.parameters(),lr=0.005)
    # Fixed schedule. No model selection using held-out labels.
    updates = 0
    for epoch in range(1,13):
        for ix in torch.randperm(len(x)).split(128):
            loss = F.cross_entropy(model(x[ix]),labels[ix])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            updates += 1
            if updates == 24:
                initial = {name:w.detach().clone() for name,w in model.state_dict().items()}
        if epoch == 2:
            early = {name:w.detach().clone() for name,w in model.state_dict().items()}
    snapshots = {"epoch12":compare(model,test)}
    model.load_state_dict(early)
    snapshots["epoch2"] = compare(model,test)
    model.load_state_dict(initial)
    snapshots["update24"] = compare(model,test)
    out = {"version":str(torch.__version__),"device":"cpu","train":len(x),"seed":400,
           "fp8":fp8_oracle(),"snapshots":snapshots}
    print(json.dumps(out,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
