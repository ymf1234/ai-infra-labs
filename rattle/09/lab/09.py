# %% [markdown]
# # 第 9 课 · 让类型守住偶数
#
# [回到第 9 课](https://ymf1234.github.io/ai-infra-labs/rattle/09/) · [The Rattle Guide §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　给一对杯子建一个类型
#
# 每次增加一对杯子，所以有效状态是 0、2、4，一直到 254。先把“能放进字节”和“是偶数”分开看。
# 普通 Rattle 的 `ghost` 字段可以承载证明中才存在的条件。这里用 Python 布尔值在运行时检查同一条数学性质。

# %%
def byte(n):
    return type(n) is int and 0 <= n <= 255

def invariant(n):
    return byte(n) and n % 2 == 0

for value in (0, 1, 252, 253, 254, 255, 256):
    print(value, "可表示", byte(value), "可构造 Even", invariant(value))
assert sum(invariant(x) for x in range(256)) == 128

# %% [markdown]
# ## 2　模型向调用方展示什么？
#
# 原生例子的 `Model` 让契约直接看见自然数。用一个含标签的记录来演示抽象，改变标签不会改变杯数。
# 这里的构造函数通过运行时判断拒绝奇数，无法提供 Rattle 的静态保证。

# %%
def make(value, tag):
    if not invariant(value):
        return None
    return {"n": value, "tag": tag}

def model(record):
    return record["n"]

morning, evening = make(0, "早"), make(0, "晚")
print(morning, evening, "模型值", model(morning), model(evening))
assert morning != evening and model(morning) == model(evening) == 0
assert make(1, "早") is None

# %% [markdown]
# ## 3　有 128 种状态，为什么只有 127 种能加一对？
#
# 方法前提要求原值不超过 253。253 自己是奇数，所以最大的可调用状态是 252。
# 254 可以存进去，但再加一对会越过字节上限。

# %%
states = [n for n in range(256) if invariant(n)]
domain = [n for n in states if n <= 253]
print("状态数", len(states), "合法调用数", len(domain), "允许加一对的最大值", max(domain))
print("最大的有效状态", states[-1], "再加一对", states[-1] + 2)
assert len(domain) == 127 and domain[-1] == 252

# %% [markdown]
# ## 4　保持偶数就算完成任务了吗？
#
# 把三个候选值交给同一套检验。加一会破坏类型不变量。原样返回能保持偶数，仍然不符合方法的精确后置条件。

# %%
def score(fn):
    preserved = exact = 0
    for old in domain:
        new = fn(old)
        preserved += invariant(new)
        exact += invariant(new) and new == old + 2
    return preserved, exact

variants = {"加一": lambda n: n + 1, "不变": lambda n: n, "加二": lambda n: n + 2}
for label, fn in variants.items():
    print(label, "保持类型与精确更新的次数", score(fn))
assert [score(f) for f in variants.values()] == [(0, 0), (127, 0), (127, 127)]

# %% [markdown]
# ## 5　动手题 · 给全部状态提供入口
#
# 给合法的 Even 值设计不会越界的入口。没有空间时返回 `None`。当前错法会在 254 上回绕。
# 改写 `mine`，再对照全部 128 个状态。

# %%
def mine(old):
    return (old + 2) % 256

def reference(old):
    return old + 2 if old <= 253 else None

print("不一致的旧值", [x for x in states if mine(x) != reference(x)])
print("参考边界", [(x, reference(x)) for x in (252, 254)])
assert all(invariant(reference(x)) for x in domain)
assert reference(254) is None

# %% [markdown]
# **参考**　先分支再加二。把 254 变成 0 仍得到偶数，却会丢掉一整班的记录。
# 这里的可选返回值是练习中的扩展接口，原生 `add_pair` 由调用方保证其前提。
