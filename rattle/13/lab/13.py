# %% [markdown]
# # 第 13 课 · 四条车道的加法
#
# [回到第 13 课](https://ymf1234.github.io/ai-infra-labs/rattle/13/) · [The Rattle Guide §§1.5.8–1.6](https://firstpair.org/read/rattle-guide/#simd) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#simd) · [官方说明 · 外部代码](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md#with-foreign-code)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　同样是加一，为什么第一格变成 0？
#
# 店里四个柜台计数分别为 255、254、1、0。让四个八位无符号整数车道各加一。
# Rattle 的整数 SIMD 普通加法按位宽回绕。本格使用取模逐项模拟，不执行向量指令，也不比较硬件速度。

# %%
cups = (255, 254, 1, 0)
def lanes_add_one(xs):
    return tuple((x + 1) % 256 for x in xs)

print("原始杯数", cups)
print("数学加一", tuple(x + 1 for x in cups))
print("八位车道", lanes_add_one(cups))
assert lanes_add_one(cups) == (0, 255, 2, 1)

# %% [markdown]
# ## 2　把溢出交给调用方
#
# 普通 Rattle 的标量加法需要证明结果可表示。本实验另定一条业务规则，额满的柜台拒绝，其他柜台独立接单。
# 用 `None` 表示拒绝，区别于接单后杯数真的变成 0。

# %%
def accept(x):
    return None if x == 255 else x + 1

def decisions(xs):
    return tuple(accept(x) for x in xs)

def settle(xs):
    answers = decisions(xs)
    ledger = tuple(old if new is None else new for old, new in zip(xs, answers))
    rejected = tuple(new is None for new in answers)
    return ledger, rejected

updated, flags = settle(cups)
print("逐柜台决策", decisions(cups))
print("更新后的销量", updated, "是否拒绝", flags)
assert decisions(cups) == (None, 255, 2, 1)
assert updated == (255, 255, 2, 1) and flags == (True, False, False, False)

# %% [markdown]
# ## 3　只验证第一条车道，够吗？
#
# 前两柜结账后都是 255，只有第一柜拒单。接下来回到加法本身。配套 Rattle 项目保证四个结果。
# 如果把契约削弱到只写第一个结果是 0，把其余车道全部清零也能满足。

# %%
def cleared(xs):
    return (0,) * len(xs)

for fn in (lanes_add_one, cleared):
    out = fn(cups)
    print(fn.__name__, "首项符合", out[0] == 0, "四项符合", out == (0, 255, 2, 1))
assert cleared(cups)[0] == 0 and cleared(cups) != lanes_add_one(cups)

# %% [markdown]
# ## 4　所有四项组合有多少种出错方式？
#
# 每条车道只从 0、1、254、255 中取一个值，因此共有 256 组。直接拿回绕结果当作接单结果，
# 只要任意一柜满了就会出错。先用组合数算预期，再用程序核对。

# %%
from itertools import product
from collections import Counter

tests = list(product((0, 1, 254, 255), repeat=4))
def errors_by_lane(fn):
    errors = Counter()
    for row in tests:
        got = fn(row)
        assert len(got) == 4, "必须逐项返回四个决策"
        errors[sum(a != b for a, b in zip(got, decisions(row)))] += 1
    return errors

counts = errors_by_lane(lanes_add_one)
print("错误车道数 → 样本组数", sorted(counts.items()))
print("至少一项出错", len(tests) - counts[0])
assert counts[0] == 3 ** 4 and len(tests) - counts[0] == 175

# %% [markdown]
# ## 5　动手题 · 只屏蔽额满的柜台
#
# `mine` 把四柜当作一个整体。请改为独立处理各个柜台。对照第 2 格的 `decisions`，最后核对所有测试组。

# %%
def mine(row):
    return (None,) * 4 if 255 in row else lanes_add_one(row)

def masked(row):
    return tuple(None if n == 255 else out for n, out in zip(row, lanes_add_one(row)))

print("整组拒绝", mine(cups), "按车道拒绝", masked(cups))
print("全部车道符合的组数", errors_by_lane(mine)[0], "参考", errors_by_lane(masked)[0])
assert all(masked(row) == decisions(row) for row in tests)

# %% [markdown]
# **参考**　先根据原值生成逐项拒绝条件，再挑选每个位置的结果。这里只测了四个代表值，未穷举所有四字节组合。
# 如果换成“任一柜满就整批拒绝”的规则，原来的 `mine` 就是正确答案。此时四个柜台都要保留原数。
# Rattle 的 `unsafe` 和 `asm fn` 仍有证明义务。外部函数的契约则作为假设，含外部代码的程序不在该版本可执行文件定理的范围。
