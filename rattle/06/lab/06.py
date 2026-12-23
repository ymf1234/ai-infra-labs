# %% [markdown]
# # 第 6 课 · 接班前已有七杯
#
# [回到第 6 课](https://ymf1234.github.io/ai-infra-labs/rattle/06/) · [Rattle Eats Rust §§3.2–3.4](https://firstpair.org/read/rattle-eats-rust/#separate-the-string-problem-from-the-arithmetic) · [AnTT 入门](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/primer.md) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　把饮品转成数字
#
# 本班小票上有两杯茶。交班时已记入 7 杯。先固定字符串到数字的翻译规则，再研究自然数相加。

# %%
drinks = ["tea", "coffee", "tea"]
bits = [int(item == "tea") for item in drinks]
print("本班记录", bits, "接班前 7 杯，结束时", 7 + sum(bits))
assert bits == [1, 0, 1]

# %% [markdown]
# ## 2　从每个交接点再算一遍
#
# 记录累计器 `a` 每次变化。任意位置停下来，当前累计数加上未读部分的总和，应当等于最终杯数。

# %%
def history(a, xs):
    values = [a]
    for x in xs:
        values.append(values[-1] + x)
    return values

def scan(a, xs):
    return history(a, xs)[-1]

for i, current in enumerate(history(7, bits)):
    print("已读", i, "当前", current, "剩余", bits[i:], "续算", scan(current, bits[i:]))
assert history(7, bits) == [7, 8, 8, 9]

# %% [markdown]
# ## 3　为什么归纳时要允许起点变化？
#
# 假如只知道从 0 开始时结论成立。读到第一杯茶后，递归调用已经要从 1 开始。
# 把起点也作为参数，就能对更短的尾部使用同一条规律。Lean 可在归纳时推广起点，AnTT 可在递归证明中传入更新后的起点。

# %%
a = 7
x, *tail = bits
left = scan(a + x, tail)
middle = (a + x) + sum(tail)
right = a + (x + sum(tail))
print("尾部起点", a + x, "尾部续算、展开、重组", left, middle, right)
print("若把尾部起点重置成 0，只剩", scan(0, tail))
assert left == middle == right == 9 and scan(7, []) == 7

# %% [markdown]
# ## 4　同一条规律，换成每行多杯
#
# 检验 `scan(a, xs) == a + sum(xs)`。每个位置可能是 0、1 或 2，长度从 0 到 5，起点从 0 到 9。
# 这会覆盖包含空列表的有限样本，原书中的数学命题允许任意自然数列表。

# %%
from itertools import product

def audit(fn, starts):
    total = wrong = 0
    for size in range(6):
        for xs in product(range(3), repeat=size):
            for a in starts:
                total += 1
                wrong += fn(a, xs) != a + sum(xs)
    return total, wrong

print("检查数与错误数", audit(scan, range(10)))
assert audit(scan, range(10)) == (3640, 0)

# %% [markdown]
# ## 5　动手题 · 专门骗过从零起步的测试
#
# 先不修改 `mine`，比较两行结果。再改一行，让非零起点也通过检查。参考实现使用第 2 格的 `scan`。

# %%
def mine(a, xs):
    running = 0
    for x in xs:
        running += x
    return running

print("仅从零开始", audit(mine, [0]))
print("十种起点", audit(mine, range(10)))
print("参考结果", scan(7, bits))
assert scan(7, bits) == 9
wide = scan(254, bits)
print("改从 254 开始", wide, "能直接导出到字节", wide <= 255)
assert wide == 256

# %% [markdown]
# **参考**　把 `running` 初始化为 `a`。这一改动保留了前班销售。即使自然数定理成立，字符串翻译错、机器整数溢出、打印漏一行仍须分别检查。
