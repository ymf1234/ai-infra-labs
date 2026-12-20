"""AI Infra 第一课 · 只需 Python 3.9 或更高版本。

python3 lab.py
python3 lab.py --tokens 8192 --batch 4
python3 lab.py --check
"""

import argparse
from math import exp, sqrt


# 手工分词和查表。编号只用来找到对应的向量，大小没有语义。
VOCAB = {"我": 2, "爱": 5, "猫": 1, "。": 3}
TABLE = {2: [1, 0], 5: [0, 1], 1: [1, 1], 3: [0, 1]}


def softmax(scores):
    # 同减最大值，保持比例，同时避免 exp 遇到很大的正数时溢出。
    peak = max(scores)
    weights = [exp(x - peak) for x in scores]
    total = sum(weights)
    return [w / total for w in weights]


def attention(q, keys, values):
    """只算最后一个位置，它可以看见之前的所有位置和自己。"""
    dots = [sum(x * y for x, y in zip(q, k)) for k in keys]
    scaled = [score / sqrt(len(q)) for score in dots]
    weights = softmax(scaled)
    # 对每个坐标分别加权求和，得到这一行的注意力输出。
    output = [sum(w * v for w, v in zip(weights, column)) for column in zip(*values)]
    return dots, scaled, weights, output


def rounded(numbers):
    return [round(n, 4) for n in numbers]


def demo():
    tokens = ["我", "爱", "猫"]
    ids = [VOCAB[t] for t in tokens]
    vectors = [TABLE[i] for i in ids]
    print("① 分词与查表")
    print("一个 token 是模型处理的一小段文字。这里按字切开，再用编号查出一组数，叫作向量。")
    print(" / ".join(tokens), "→", ids, "→", vectors)
    print("形状", (len(vectors), len(vectors[0])), "即 3 个位置，每个位置 2 个数")

    print("\n② 单头自注意力，先看「猫」这一行")
    print("把「猫」和三个位置逐个比较。得分越高，那个位置在这次计算中占的比重就越大。")
    # 为了能手算，Q、K、V 的投影矩阵都取单位阵，省略位置编码等步骤。
    keys, values = vectors.copy(), vectors.copy()
    dots, scaled, weights, output = attention(vectors[-1], keys, values)
    print("点积", dots, "→ 除以 √2", rounded(scaled))
    print("softmax 权重", rounded(weights), "→ 加权后的向量", rounded(output))
    print("显示时四舍五入，计算时保留原值。")

    print("\n③ 假设接下来输入句号「。」")
    print("每个位置都留下两份数据，K 用来匹配，V 提供内容。把它们存起来就得到 KV 缓存。")
    new = TABLE[VOCAB["。"]]
    keys.append(new)
    values.append(new)
    cached = attention(new, keys, values)[-1]
    full = [TABLE[VOCAB[t]] for t in tokens + ["。"]]
    recomputed = attention(full[-1], full, full)[-1]
    print("追加缓存", rounded(cached), "整段重新查表", rounded(recomputed))
    print("最后一行一致吗？", "一致" if cached == recomputed else "不一致")
    print("旧 K、V 可以复用，新查询仍需读取它们。")
    return dots, weights, output, cached, recomputed


def kv_bytes(tokens, batch):
    # 换成假设的全注意力模型，每条序列一样长，彼此不共享缓存。
    layers, kv_heads, head_dim, element_bytes = 32, 8, 128, 2
    per_token = 2 * layers * kv_heads * head_dim * element_bytes  # K 和 V 两份
    return per_token * tokens * batch


def latency_ms(sent, received):
    """按每个输出 token 的到达时间计算，平均间隔不含首个 token 的等待。"""
    if not received:
        return None, None
    ttft = received[0] - sent
    gaps = len(received) - 1
    tpot = (received[-1] - received[0]) / gaps if gaps else None
    return ttft, tpot


def positive_int(text):
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("请输入正整数")
    return number


def main():
    parser = argparse.ArgumentParser(description="从三个 token 到显存估算")
    parser.add_argument("--tokens", type=positive_int, default=4096, help="每条已缓存 token 数")
    parser.add_argument("--batch", type=positive_int, default=1, help="同时缓存的序列数")
    parser.add_argument("--check", action="store_true", help="运行后核对课堂答案")
    args = parser.parse_args()
    if args.check and not __debug__:
        parser.error("自检需要启用断言，请用 python3 lab.py --check 运行")
    dots, weights, output, cached, recomputed = demo()

    print("\n④ 换个模型估算显存，只计 KV 有效载荷，不含模型权重、分配开销等")
    print("显存是显卡的工作空间。这里每多记住一个 token，都要再留一份空间。")
    print(f"每个 token 占 2 × 32 层 × 8 个 KV 头 × 128 维 × 2 字节 = {kv_bytes(1, 1) // 1024} KiB")
    size = kv_bytes(args.tokens, args.batch)
    print(f"每条 {args.tokens} 个 token × {args.batch} 条 → {size / 2**20:g} MiB = {size / 2**30:g} GiB")

    print("\n⑤ 模拟流式输出，0 ms 发出请求，分别在 300、350、400、450 ms 收到 4 个 token")
    print("先看等多久才开始回答，再看回答开始后，平均隔多久收到下一段。")
    ttft, tpot = latency_ms(0, [300, 350, 400, 450])
    print(f"首个 token 等待 TTFT = {ttft} ms，后续 3 个间隔平均 TPOT = {tpot:g} ms")

    if args.check:
        assert dots == [1, 1, 2] and rounded(weights) == [0.2483, 0.2483, 0.5035]
        assert rounded(output) == [0.7517, 0.7517] and softmax([1000, 1000]) == [0.5, 0.5]
        assert cached == recomputed and rounded(cached) == [0.4274, 0.8588]
        assert kv_bytes(4096, 1) == 512 * 2**20 and kv_bytes(8192, 4) == 4 * 2**30
        assert (ttft, tpot) == (300, 50) and latency_ms(10, [50]) == (40, None)
        print("\n自检通过。")


if __name__ == "__main__":
    main()
