# %% [markdown]
# # 第 10 课 · 把切分测试变成循环证明
#
# [回到第 10 课](https://ymf1234.github.io/ai-infra-labs/rattle/10/) · [Rattle Eats Rust §§7.1–7.4](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop) · [官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　把“茶”翻译成“严格大于零”
#
# 茶记作 1，咖啡记作 0。用阈值 0 找茶，还可以把阈值改成 1，统计另一组读数中超过 1 的项。

# %%
def above(values, limit):
    return sum(v > limit for v in values)

orders = [1, 0, 1]
for data, boundary in [([], 0), (orders, 0), ([2, 1, 1, 3], 1)]:
    print(data, "严格大于", boundary, "的项数", above(data, boundary))
assert above([2, 1, 1, 3], 1) == 2

# %% [markdown]
# ## 2　把每个切分点当作循环现场
#
# `hits` 是已经计入的杯数，`left` 是还未读的序列。检查两件事。
#
# - 已计入的数量，加上未读部分应命中的数量，始终等于目标总数。
# - 已计入的数量，加上未读长度，至多为原序列长度。这样每次仍有元素可读时，计数就还有加一的空间。
#
# Python 为展示过程反复扫描后缀。实际计数循环只需遍历一次。

# %%
def trace(xs, limit, matches):
    hits = 0
    for pos in range(len(xs) + 1):
        left = xs[pos:]
        pending = above(left, limit)
        equality = hits + pending == above(xs, limit)
        bound = hits + len(left) <= len(xs)
        yield pos, hits, pending, len(left), equality, bound
        if left:
            hits += int(matches(left[0], limit))

def greater(x, limit):
    return x > limit

steps = list(trace(orders, 0, greater))
print("位置、命中、未读命中、未读长度、等式、上界")
for step in steps:
    print(step)
assert all(eq and bound for *_, eq, bound in steps)

# %% [markdown]
# ## 3　读到咖啡时没加一，为什么也算前进了一步？
#
# 证明循环会结束时，可以找一个非负且每轮严格减小的量。未读的茶杯数会停在 1，未读长度则每轮都减一。
# 官方参考的这个 `for` 循环无需另写度量。这里演示手工推理时的选择。

# %%
def decreases(xs):
    return all(x >= 0 for x in xs) and all(x > y for x, y in zip(xs, xs[1:]))

for label, index in [("剩下的茶", 2), ("剩余长度", 3)]:
    seq = [s[index] for s in steps]
    print(label, seq, "严格递减", decreases(seq))
assert not decreases([2, 1, 1, 0]) and decreases([3, 2, 1, 0])

# %% [markdown]
# ## 4　边界写错，到哪一步才被发现？
#
# 将 `>` 偷换为 `>=`，第一杯茶仍然算对。处理完咖啡后，等式先出错，上界却依然满足。
# 原生工程在 `proofs/Invariants.antt` 里给出循环事实。删掉上界后，自动证明可能缺少加一不越界的依据。

# %%
bad = list(trace(orders, 0, lambda x, limit: x >= limit))
violations = [row for row in bad if not row[4]]
print("第一处失效", violations[0])
print("是否仍然满足上界", all(row[5] for row in bad))
assert violations[0][0] == 2 and all(row[5] for row in bad)

# %% [markdown]
# ## 5　动手题 · 在所有切分点验收
#
# 只改 `mine` 里的运算符。二元小票长度从 0 到 8，每个切分位置都检查等式与上界。
# 观察“出错的小票数”和“出错的位置数”为什么不同。

# %%
from itertools import product

def mine(x, limit):
    return x >= limit

def inspect_all(matches):
    bad_rows = checks = bad_positions = 0
    for size in range(9):
        for row in product((0, 1), repeat=size):
            states = list(trace(row, 0, matches))
            failed = sum(not (eq and bound) for *_, eq, bound in states)
            checks += len(states)
            bad_positions += failed
            bad_rows += failed > 0
    return checks, bad_rows, bad_positions

print("检查位置、出错小票、出错位置")
print("我的版本", inspect_all(mine))
print("参考版本", inspect_all(greater))
assert inspect_all(greater) == (4097, 0, 0)

# %% [markdown]
# **参考**　只在严格大于时加一。一个错误可能影响后面每个位置。序列长度能装进 `usize` 时，上面第二条事实可用于论证计数不会超出 `usize`。若结果要装入 `u8`，长小票仍需单独检查。
