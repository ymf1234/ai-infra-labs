"""Optional CPU retraining for the geometry experiment. Use a new output path."""
import argparse
import json
from pathlib import Path
import torch
from torch import nn

torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
torch.manual_seed(440)
N = 32
angle = torch.arange(N + 1) * 1.52 / N
a, b = angle.cos(), angle.sin()
y, x = (v.flatten()[None, :] for v in torch.meshgrid(
    torch.arange(8), torch.arange(8), indexing="ij"))


def draw(m, rng):
    def uniform():
        return torch.rand((m, 1), generator=rng)
    cls = uniform() < 0.5
    dx = uniform() * 1.6 - 0.8
    dy = uniform() * 1.6 - 0.8
    moon = (x - 3.5 - dx)**2 + (y - 3.5 - dy)**2 < (2.2 + 0.6*uniform())**2
    lane = (x - 2.2 - 0.09*(y - 1)**2 - dx).abs() < (0.8 + 0.5*uniform())
    clean = 2 * torch.where(cls, moon, lane).float() - 1
    t = torch.randint(1, N + 1, (m, 1), generator=rng)
    noise = torch.randn(clean.shape, generator=rng)
    noisy = a[t]*clean + b[t]*noise
    keep = (uniform() > 0.2).float()
    return torch.cat([noisy, a[t], b[t], keep*cls, keep*(~cls)], 1), noise


def train():
    net = nn.Sequential(nn.Linear(68, 96), nn.SiLU(), nn.Linear(96, 96),
                        nn.SiLU(), nn.Linear(96, 64))
    opt = torch.optim.AdamW(net.parameters(), lr=0.002)
    test = draw(512, torch.Generator().manual_seed(441))
    data = torch.Generator().manual_seed(442)
    def mse(z, eps):
        return (net(z) + z[:, :64] - eps).square().mean()
    losses = {}
    for i in range(4001):
        if i % 1000 == 0:
            with torch.no_grad():
                losses[str(i)] = round(mse(*test).item(), 6)
                print(i, losses[str(i)], flush=True)
        if i == 4000:
            break
        loss = mse(*draw(128, data))
        opt.zero_grad()
        loss.backward()
        opt.step()
    return dict(torch=torch.__version__, device="cpu", test_mse=losses,
                layers=[[layer.weight.tolist(), layer.bias.tolist()]
                        for layer in net if isinstance(layer, nn.Linear)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    with parser.parse_args().out.open("x", encoding="utf8") as stream:
        json.dump(train(), stream, separators=(",", ":"))
