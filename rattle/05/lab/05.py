# %% [markdown]
# # 第 5 课 · 越界的订单
#
# [回到第 5 课](https://ymf1234.github.io/ai-infra-labs/rattle/05/) · [Rattle Eats Rust §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached) · [The Rattle Guide §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　第三杯的下标是多少？
#
# 列表有三项，最后一个合法下标是 2。先观察 Python 的负下标会取到什么，再决定如何模拟非负下标。
# 界面如果从第 1 杯开始编号，先验范围再减一。用首尾饮品不同的小票避免拿错位置却误打误撞得到正确答案。

# %%
orders = ("tea", "coffee", "tea")
print("下标与订单", list(enumerate(orders)))
print("Python 允许 -1，取到", orders[-1])
assert orders[2] == "tea"

def by_number(xs, k):
    return xs[k - 1] if type(k) is int and 1 <= k <= len(xs) else None

distinct = ("tea", "coffee", "milk")
print("界面序号 0、1、3、4", [by_number(distinct, k) for k in (0, 1, 3, 4)])
assert by_number(distinct, 3) == "milk" and by_number(distinct, 0) is None

# %% [markdown]
# ## 2　把条件交给调用方
#
# 原书中 Lean 的索引函数把 `i < 长度` 作为证明参数。普通 Rattle 的直接索引也需要证明界内，可从调用前提或分支得到。
# 本格用运行时异常代替“缺少证据”的提醒。Python 的异常不等于 Lean 类型检查失败，也不同于 Rattle 的 Rust 方言发生越界 panic。

# %%
def in_bounds(xs, i):
    return type(i) is int and 0 <= i < len(xs)

def at(xs, i):
    if not in_bounds(xs, i):
        raise ValueError("调用条件不满足")
    return xs[i]

for i in (-1, 0, 2, 3):
    try:
        print(i, at(orders, i))
    except ValueError as problem:
        print(i, problem)

# %% [markdown]
# ## 3　让“查不到”成为返回值
#
# 这里的字符串和非负整数都不会与缺失值冲突。用 `None` 表示不存在，字符串本身代表成功，空字符串也算成功。
# 原书里的 Lean 可选索引以及 Rattle 的 `Option` 接口都能把缺失交给调用方处理。

# %%
def lookup(xs, i):
    return at(xs, i) if in_bounds(xs, i) else None

for xs, i in [(orders, 2), (orders, 3), ((), 0), (("",), 0)]:
    item = lookup(xs, i)
    print(xs, i, "缺失" if item is None else f"命中 {item!r}")
assert lookup(("",), 0) == "" and lookup((), 0) is None
codes = (1, 0, 1)  # 原生课堂把茶记为 1，咖啡记为 0
print("课堂编码", codes, "取下标 1、2、3", [lookup(codes, i) for i in (1, 2, 3)])
assert lookup(codes, 1) == 0 and lookup(codes, 2) == 1 and lookup(codes, 3) is None
assert lookup((0,), 0) == 0 and lookup((), 0) is None

# %% [markdown]
# ## 4　昨天的证据能用在今天吗？
#
# 把昨天的尾单删掉，再把第一杯换掉。一个旧下标可能越界，也可能仍然有效却指向另一笔订单。
# 如果按 UTF-8 字节切字符串，位置还要落在字符边界。对比两个都没越界的区间。

# %%
yesterday = orders
today = ("milk", "coffee")
for i in (0, 2):
    print("下标", i, "昨天", at(yesterday, i), "今天", lookup(today, i))
assert in_bounds(yesterday, 2) and not in_bounds(today, 2)
assert in_bounds(today, 0) and today[0] != yesterday[0]

raw = "A茶B".encode("utf-8")
for stop in (3, 4):
    try:
        print(f"字节 1..{stop}", raw[1:stop].decode("utf-8"))
    except UnicodeDecodeError:
        print(f"字节 1..{stop} 切开了字符")
assert len(raw) == 5 and raw[1:4].decode() == "茶"

# %% [markdown]
# ## 5　动手题 · 找出被放行的下标
#
# 把 `mine` 改为在当前序列上判断合法性。测试包含长度 0 至 4 的序列，每个都查 -1 至 5。参考答案用枚举实际位置的方法独立生成。

# %%
def mine(xs, i):
    return 0 <= i <= len(xs)

def failures(guard):
    bad = []
    for size in range(5):
        xs = tuple(range(size))
        positions = {j for j, _ in enumerate(xs)}
        for i in range(-1, 6):
            if guard(xs, i) != (i in positions):
                bad.append((size, i))
    return bad

print("误判的 (长度, 下标)", failures(mine))
print("参考 in_bounds 的误判", failures(in_bounds))
assert not failures(in_bounds)

# %% [markdown]
# **参考**　上界应使用 `i < len(xs)`。如果业务需要找回同一订单，应额外核对订单标识，单凭位置有效无法确定身份。
