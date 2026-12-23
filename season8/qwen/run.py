"""分片计算 Qwen 第 0 层的 MLP，插回原模型核对下一词分数。"""
import argparse
import json
import os
import sys
import hashlib
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import torch
import torch.nn.functional as F
import torch.distributed as dist
import torch.multiprocessing as mp
from safetensors.torch import load_file, save_file

REPO = "Qwen/Qwen2.5-0.5B-Instruct"
REV = "7ae557604adf67be50417f59c2c2f167def9a775"
DIGESTS = {
    "config.json": "18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "model.safetensors": "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
}
MESSAGES = [
    {"role": "system", "content": "你是球馆播报员，只输出播报词。"},
    {"role": "user", "content": "请用一句话通知大家，球馆今天下午三点开放，请带好球拍和水杯。"},
]

def worker(rank, folder):
    torch.set_num_threads(1)
    dist.init_process_group(
        "gloo", init_method=(folder / "group").as_uri(), rank=rank, world_size=2,
        timeout=timedelta(seconds=60),
    )
    try:
        data = load_file(str(folder / f"shard-{rank}.safetensors"))
        x = data["x"]
        z = F.silu(F.linear(x, data["gate"])) * F.linear(x, data["up"])
        part = F.linear(z, data["down"])
        dist.all_reduce(part, op=dist.ReduceOp.SUM)
        save_file({"total": part}, str(folder / f"out-{rank}.safetensors"))
    finally:
        dist.destroy_process_group()


@torch.no_grad()
def experiment(local, folder):
    from transformers import __version__, AutoModelForCausalLM, AutoTokenizer
    if local:
        for name, expected in DIGESTS.items():
            with (local / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                    raise ValueError(f"{name} 与本次复测修订不一致")
    opts = {"local_files_only": True} if local else {"revision": REV}
    tok = AutoTokenizer.from_pretrained(local or REPO, trust_remote_code=False, **opts)
    model = AutoModelForCausalLM.from_pretrained(
        local or REPO, torch_dtype=torch.float32, trust_remote_code=False,
        use_safetensors=True, attn_implementation="eager", **opts,
    ).eval()
    ids = tok.apply_chat_template(MESSAGES, add_generation_prompt=True, return_tensors="pt")
    layer = model.model.layers[0].mlp
    record = {}

    def capture(module, args, output):
        record["x"] = args[0].clone()
        record["ref"] = output.clone()

    def next_logits():
        return model(input_ids=ids, use_cache=False).logits[0, -1].clone()

    handle = layer.register_forward_hook(capture)
    try:
        baseline = next_logits()
    finally:
        handle.remove()
    x, ref = record["x"], record["ref"]
    projections = (layer.gate_proj, layer.up_proj, layer.down_proj)
    if model.config.hidden_act != "silu" or any(p.bias is not None for p in projections):
        raise ValueError("示例要求 SiLU 和无偏置的三组线性投影")
    gate, up, down = [p.weight for p in projections]
    width = gate.size(0)
    if width % 2 or gate.shape != up.shape or gate.T.shape != down.shape:
        raise ValueError("投影尺寸不能按本实验切分")
    # Linear 的权重形状为 [输出维, 输入维]，方向和课程的行向量右乘矩阵相反。
    for r in range(2):
        sl = slice(r * (width // 2), (r + 1) * (width // 2))
        values = {"x": x.contiguous(), "gate": gate[sl].contiguous(),
                  "up": up[sl].contiguous(), "down": down[:, sl].contiguous()}
        save_file(values, str(folder / f"shard-{r}.safetensors"))
    mp.spawn(worker, args=(folder,), nprocs=2, join=True)
    a, b = [load_file(str(folder / f"out-{r}.safetensors"))["total"] for r in range(2)]
    torch.testing.assert_close(a, b, rtol=0, atol=0)
    torch.testing.assert_close(a, ref, rtol=1e-4, atol=1e-5)
    # 故意把第二个投影方向的两半对调，确认相同形状也可能导致错误。
    hidden = F.silu(F.linear(x, gate)) * F.linear(x, up)
    wrong = F.linear(hidden, down.roll(width // 2, dims=1))
    if torch.allclose(wrong, ref, rtol=1e-4, atol=1e-5):
        raise ValueError("本条输入没有区分错配分片")

    def replace(module, args, original):
        torch.testing.assert_close(args[0], x, rtol=0, atol=0)
        return a

    handle = layer.register_forward_hook(replace)
    try:
        test = next_logits()
    finally:
        handle.remove()
    torch.testing.assert_close(test, baseline, rtol=1e-4, atol=1e-4)
    before, after = int(baseline.argmax()), int(test.argmax())
    if before != after:
        raise ValueError("下一词元编号不一致")
    return {
        "model": REPO, "revision": REV, "torch": str(torch.__version__),
        "transformers": __version__, "device": "cpu", "dtype": "float32",
        "backend": "gloo", "world_size": 2, "layer": 0,
        "input_shape": list(x.shape), "intermediate_size": width,
        "each_rank_width": width // 2, "mlp_values": a.numel(),
        "mlp_max_abs_error": (ref - a).abs().max().item(),
        "mispaired_max_abs_error": (ref - wrong).abs().max().item(),
        "last_position_logits_count": test.numel(),
        "logits_max_abs_error": (baseline - test).abs().max().item(),
        "top1_ids": [before, after], "top1_text": tok.decode([before]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="指定相同修订的本地完整模型目录")
    parser.add_argument("--out", type=Path, default=Path("replay.json"))
    args = parser.parse_args()
    if not dist.is_available() or not dist.is_gloo_available():
        raise RuntimeError("请使用支持 Gloo 的 PyTorch")
    if sys.platform not in ("darwin", "linux"):
        raise RuntimeError("此示例只配置了 macOS 和 Linux 回环接口")
    os.environ["GLOO_SOCKET_IFNAME"] = "lo0" if sys.platform == "darwin" else "lo"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    torch.set_num_threads(1)
    with TemporaryDirectory() as tmp:
        data = experiment(args.model, Path(tmp).resolve())
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
