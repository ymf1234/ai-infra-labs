# %% [markdown]
# # 第 11 课 · 一份泛型代码怎样处理多种类型
#
# [回到第 11 课](https://ymf1234.github.io/ai-infra-labs/rattle/11/) · [The Rattle Guide §§1.5.4–1.5.5、§1.5.9](https://firstpair.org/read/rattle-guide/#monomorphization-is-optional) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#other-features)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　返回左边，谁负责右边？
#
# 取一对数据的第一项。把小计与票号、总单量与布尔标记传给同一段代码。
# Rattle 可以共享泛型实现，也可以按类型特化。下面只比较行为，不测量代码生成方式。

# %%
def first(pair):
    keep, unused = pair
    return keep

samples = [(7, 12), (300, False), ("tea", 3)]
print("保留第一项", [first(pair) for pair in samples])
print("两个数字分别需要的最少位数", [first(pair).bit_length() for pair in samples[:2]])
assert first((7, 12)) == 7 and first((300, False)) == 300

# %% [markdown]
# ## 2　给未使用的类型补上条件
#
# `first<T, U: Drop>` 按值交回 T，右边 U 离开作用域，所以要允许丢弃。给错位置加限制会放过不该丢的右值。
# 下表用类型名称模拟限制，Python 本身没有检查这条线性规则。普通 Rattle 中泛型参数默认按线性值处理。

# %%
from itertools import product

kinds = ("线性券", "可丢备注", "可复制票号")
def can_drop(kind):
    return kind != "线性券"

def first_allowed(t, u):
    return can_drop(u)

pairs = list(product(kinds, repeat=2))
ok = [p for p in pairs if first_allowed(*p)]
print("九种组合里允许", len(ok), "种")
print("必须另行处理", [p for p in pairs if p not in ok])
assert len(ok) == 6 and first_allowed("线性券", "可丢备注")

# %% [markdown]
# ## 3　相同的接口，可以有不同的顺序
#
# 每行包含饮品名称与价格。按名称或按价格排序，同价时用名字打破平局。这是命名实现可以表达的两种选择。
# Rattle 中类型都有大小，像 `&[T]` 这样的切片引用占两个机器字。不要从这个 Python 列表推断目标内存布局。

# %%
menu = [("tea", 8), ("coffee", 12), ("milk", 12)]
def by_name(row):
    return row

def by_price(row):
    name, price = row
    return price, name

print("按名称", sorted(menu, key=by_name))
print("按价格", sorted(menu, key=by_price))
assert sorted(menu, key=by_price)[0] == ("tea", 8)

# %% [markdown]
# ## 4　比较函数也可能不守规矩
#
# 若甲排在乙前，乙排在丙前，甲也应排在丙前。把三个名字按环相连，就能制造反例。
# 手写有序比较要满足相应定律。下方只查传递性，无法代替对所有定律的证明。

# %%
def counterexample(items, before):
    for a, b, c in product(items, repeat=3):
        if before(a, b) and before(b, c) and not before(a, c):
            return a, b, c
    return None

def cycle(a, b):
    return (a, b) in {("茶", "咖啡"), ("咖啡", "牛奶"), ("牛奶", "茶")}

bad = counterexample(["茶", "咖啡", "牛奶"], cycle)
good = counterexample(menu, lambda a, b: by_price(a) < by_price(b))
print("环形优先级的反例", bad, "按价格的反例", good)
assert bad == ("茶", "咖啡", "牛奶") and good is None

# %% [markdown]
# ## 5　动手题 · 给闭包挑合法的参数
#
# 一个闭包只能在 `n < 255` 时加一。改动 `mine` 的筛选条件，让所有被选中的输入都合法，同时不遗漏合法输入。
# 在 Rattle 中，接受 `Fn` 不代表可以无条件调用。需要满足闭包的前提，或用 `Unconditional` 限制接收的闭包。

# %%
def choose(predicate):
    return [n for n in range(256) if predicate(n)]

def mine(n):
    return n <= 255

selected = choose(mine)
answer = choose(lambda n: n < 255)
print("误放行", sorted(set(selected) - set(answer)))
print("遗漏", sorted(set(answer) - set(selected)))
print("参考输出范围", min(answer) + 1, max(answer) + 1)
assert len(answer) == 255 and max(answer) == 254

# %% [markdown]
# **参考**　换成 `n < 255`。传递闭包时要说明它接受哪些值。若只需要观察一对数据，也可考虑借用，避免让调用方交出两个值的所有权。
