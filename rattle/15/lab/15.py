# %% [markdown]
# # 第 15 课 · 交接验收与复现
#
# [回到第 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/15/) · [Rattle Eats Rust §§9.1–9.5](https://firstpair.org/read/rattle-eats-rust/#the-people-behind-these-pages) · [The Rattle Guide §§1.6–1.7](https://firstpair.org/read/rattle-guide/#what-is-missing) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　交班时，三种结果要写完整
#
# 已有杯数 `current` 和本批数量 `n` 都是 0 至 255。零杯拒绝，超过 255 拒绝，其他批次全部接收。
# 拒绝时保留原杯数。把接受标记和新杯数一起返回，才能区分“拒绝”与“成功但没变化”。

# %%
def add_batch(current, n):
    room = 255 - current
    if 1 <= n <= room:
        return True, current + n
    return False, current

samples = [(7, 0), (7, 2), (253, 2), (254, 2), (255, 1)]
for sample in samples:
    print(sample, "→", add_batch(*sample))
assert add_batch(253, 2) == (True, 255) and add_batch(254, 2) == (False, 254)

# %% [markdown]
# ## 2　独立写一份判分规则
#
# 用 Python 的数学整数先求和，分类判断哪个条款适用。它不依赖被测函数先算剩余空间的写法。
# 请特别注意，零杯既没有溢出，也不应该成功。

# %%
def specification(current, n):
    total = current + n
    if n == 0:
        return "empty", (False, current)
    if total > 255:
        return "full", (False, current)
    return "accept", (True, total)

for sample in samples:
    clause, required = specification(*sample)
    print(sample, clause, "要求", required)
    assert add_batch(*sample) == required

# %% [markdown]
# ## 3　穷举两个字节的所有组合
#
# 把 256 个当前杯数和 256 个批量交叉。给每条规则统计覆盖量，另外保留第一组失败样本。
# 这里用显式类型检查，防止 Python 把整数 1 和布尔值 True 视为同一个验收结果。

# %%
from itertools import product

def audit(fn):
    counts = {"empty": 0, "full": 0, "accept": 0}
    wrong, first = 0, None
    for current, n in product(range(256), repeat=2):
        clause, required = specification(current, n)
        counts[clause] += 1
        got = fn(current, n)
        shape_ok = (type(got) is tuple and len(got) == 2
                    and type(got[0]) is bool and type(got[1]) is int)
        if not shape_ok or got != required:
            wrong += 1
            if first is None:
                first = (current, n, clause, required, got)
    return counts, wrong, first

counts, wrong, first = audit(add_batch)
print("检查总数", sum(counts.values()), "覆盖", counts)
print("错误数", wrong, "首个反例", first)
assert counts == {"empty": 256, "full": 32640, "accept": 32640} and wrong == 0

# %% [markdown]
# ## 4　验收表要能抓到故意写错的实现
#
# 分别让零杯成功、拒绝时清零、成功时漏掉一杯。每次只改一个条件，看报告能否说清楚哪条规则失守。

# %%
def accept_zero(c, n):
    return (True, c) if n == 0 else add_batch(c, n)

def clear_full(c, n):
    return (False, 0) if c + n > 255 else add_batch(c, n)

def short_one(c, n):
    ok, value = add_batch(c, n)
    return ok, value - int(ok)

for fn, expected_wrong in [(accept_zero, 256), (clear_full, 32640), (short_one, 32640)]:
    _, mistakes, example = audit(fn)
    print(fn.__name__, "错误数", mistakes, "首个反例", example)
    assert mistakes == expected_wrong

# %% [markdown]
# ## 5　毕业题 · 拒绝一批以后能继续接单吗？
#
# 交班从 250 杯开始，连续收到 4、2、0、1 杯。修改 `mine`，让拒绝不改变记录。
# 每次调用的返回值都可能成为下一次的输入。检查完单次行为，再看这段记录。下面的报告可作为交班材料中的 Python 一栏。

# %%
def mine(c, n):
    if c + n > 255:
        return False, 0
    return add_batch(c, n)

def replay(fn, current, batches):
    log = []
    for n in batches:
        ok, after = fn(current, n)
        log.append((current, n, ok, after))
        current = after
    return log

batches = [4, 2, 0, 1]
for fn in (mine, add_batch):
    log = replay(fn, 250, batches)
    print(fn.__name__, "原数、批量、是否接收、新数", log)
    print("全域错误数", audit(fn)[1])

reference = replay(add_batch, 250, batches)
assert [row[3] for row in reference] == [254, 254, 254, 255]
assert [row[2] for row in reference] == [True, False, False, True]

# %% [markdown]
# **参考**　把拒绝分支改成 `return False, c`。只看最终数值还不够，要比对每次决定与状态。
# 交班时附上输入、预期、Python 版本、命令与实际输出。原生部分另记源码与工具链版本、构建目标、证明状态、额外公理、运行环境和实际输出。未经核验的栏目保留“未核验”。
