"""Season 41. A small causal decoder without dropout or shared parameters."""
import torch
from torch import nn
from torch.nn import functional as F

CONFIG = dict(vocab=320, width=32, heads=4, layers=2, context=32)


def rotate(x):
    """[batch, heads, time, head_dim]. Pair adjacent coordinates."""
    n, d = x.shape[-2:]
    omega = 10000.0 ** (-torch.arange(0, d, 2, device=x.device).float() / d)
    angle = torch.arange(n, device=x.device)[:, None] * omega
    c, s = angle.cos().to(x.dtype), angle.sin().to(x.dtype)
    a, b = x[..., ::2], x[..., 1::2]
    return torch.stack((a*c - b*s, a*s + b*c), dim=-1).flatten(-2)


class Block(nn.Module):
    def __init__(self, width, heads):
        super().__init__()
        self.heads = heads
        self.norm1 = nn.LayerNorm(width, bias=False)
        self.qkv = nn.Linear(width, 3*width, bias=False)
        self.proj = nn.Linear(width, width, bias=False)
        self.norm2 = nn.LayerNorm(width, bias=False)
        self.up = nn.Linear(width, 2*width, bias=False)
        self.down = nn.Linear(2*width, width, bias=False)

    def forward(self, x):
        b, t, d = x.shape
        q, k, v = self.qkv(self.norm1(x)).chunk(3, dim=-1)
        # Infer the local head count if column sharding is used.
        q, k, v = (z.reshape(b, t, -1, d // self.heads).transpose(1, 2)
                   for z in (q, k, v))
        h = F.scaled_dot_product_attention(rotate(q), rotate(k), v, is_causal=True)
        x = x + self.proj(h.transpose(1, 2).reshape(b, t, -1))
        return x + self.down(F.gelu(self.up(self.norm2(x))))


class TinyLM(nn.Module):
    def __init__(self, vocab=320, width=32, heads=4, layers=2, context=32):
        super().__init__()
        if min(vocab, width, heads, layers, context) < 1 or width % (2*heads):
            raise ValueError("require positive sizes and even head dimension")
        self.context = context
        self.embed = nn.Embedding(vocab, width)
        self.blocks = nn.ModuleList(Block(width, heads) for _ in range(layers))
        self.norm = nn.LayerNorm(width, bias=False)
        self.head = nn.Linear(width, vocab, bias=False)
        for p in self.parameters():
            if p.ndim == 2:
                nn.init.normal_(p, std=0.02)

    def forward(self, ids):
        if ids.ndim != 2 or not (1 <= ids.shape[1] <= self.context):
            raise ValueError("expected [batch, time] within context")
        h = self.embed(ids)
        for block in self.blocks:
            h = block(h)
        return self.head(self.norm(h))
