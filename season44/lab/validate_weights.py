"""Optional PyTorch check of the exported file against the held-out noise targets."""
import sys
from train import draw,torch,nn
from tiny import WEIGHTS, network, predict

w = network(WEIGHTS)
net = nn.Sequential(nn.Linear(68,96), nn.SiLU(), nn.Linear(96,96),
                    nn.SiLU(), nn.Linear(96,64))
with torch.no_grad():
    for layer,(matrix,bias) in zip(net[::2],w['layers'],strict=True):
        layer.weight.copy_(torch.tensor(matrix))
        layer.bias.copy_(torch.tensor(bias))
    z,noise = draw(512, torch.Generator().manual_seed(441))
    answer = z[:,:64]+net(z)
    mse=(answer-noise).square().mean().item()
    assert abs(mse-w['test_mse']['4000'])<1e-5
    probe=[]
    for row in z:
        t=round(torch.acos(row[64]).item()*32/1.52)
        label="圆月" if row[66] else "弯道" if row[67] else ""
        probe.append(predict(row[:64].tolist(),t,label))
    peak=(torch.tensor(probe)-answer).abs().max().item()
    print("n=512", "MSE",round(mse,6), "max abs export error",peak)
    assert peak<1e-4
