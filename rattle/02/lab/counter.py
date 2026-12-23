# %% [markdown]
# # 第 2 课 · 小票上到底有几杯茶？
#
# [回到第 2 课](https://ymf1234.github.io/ai-infra-labs/rattle/02/) · [Anthropic 官方指南 · Rust 方言](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md#starting-without-proofs)
#
# 参考 Alexy Khrabrov 的《Rattle Eats Rust》[§1.4](https://firstpair.org/read/rattle-eats-rust/#who-did-the-proving)、
# [第 2 章](https://firstpair.org/read/rattle-eats-rust/#2-the-rust-developer-takes-the-first-shift)、
# [第 4 章](https://firstpair.org/read/rattle-eats-rust/#4-one-file-two-compilers)、
# [§§7.1–7.2](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop)。
#
# **独立 Python 对照实验**　依次运行五格。这里用具体输入检验计数规则，不调用 Rattle 或 AnTT。
# 在 Rattle 的 Rust 方言中，即使一段程序通过了内存安全检查，它也有可能算错杯数。
#
# ## 1　先写清一项订单怎么算
#
# 收银台已经把订单拆成了一项项字符串。只要整项与目标完全相等，就算一杯。
# 不拆词，不删标点，不转换大小写。试着把目标从 `"tea"` 改成 `"milk"`。

# %%
def count(orders, target):
    return sum(1 for drink in orders if drink == target)


receipt = ["tea", "coffee", "tea"]
wanted = "tea"
print("小票", receipt)
print("逐项命中", [int(drink == wanted) for drink in receipt])
print(wanted, "共", count(receipt, wanted), "杯")

# %% [markdown]
# ## 2　空小票和空字符串一样吗？
#
# `[]` 没有任何订单。字符串 `""` 也能独立占一行，所以在 `["", "tea", ""]` 中查找它会命中两次。
# 先手写七个期望值。把“应当算几杯”和“程序如何统计”分开放，后面换实现时继续使用同一份答案。

# %%
examples = [
    ("tea", receipt, "tea", 2),
    ("milk", receipt, "milk", 0),
    ("empty", [], "tea", 0),
    ("case", ["Tea", "tea!", "tea"], "tea", 1),
    ("blank", ["", "tea", ""], "", 2),
    ("solo", ["tea"], "tea", 1),
    ("other", ["coffee"], "tea", 0),
]
for label, orders, target, expected in examples:
    result = count(orders, target)
    print(f"{label:5}  查 {target!r}  得到 {result}  应为 {expected}")
    assert result == expected

# %% [markdown]
# ## 3　只盯着两杯茶，会把程序改成什么样？
#
# 第一个错法在交给计数器前切掉了最后一项。第二个错法对每张非空小票直接补一杯。
# 这样原来那张小票上的茶就算对了。再查同一张小票上的牛奶，结果会变成多少？

# %%
def miss(orders, target):
    return count(orders[:-1], target)


def patch(orders, target):
    return miss(orders, target) + int(bool(orders))


for label, orders, target, expected in examples:
    a, b = miss(orders, target), patch(orders, target)
    print(f"{label:5}  应为 {expected}  漏末项 {a}  非空补一 {b}")
assert patch(receipt, "tea") == 2 and patch(receipt, "milk") == 1

# %% [markdown]
# ## 4　用二进制出题，别让计数器给自己判分
#
# 约定每个 0 生成一杯茶，每个 1 生成一杯咖啡。位数固定，连开头的 0 都保留。
# 例如三位的 `010` 生成第一格的小票。期望杯数等于位数减去 1 的个数，不必再比较饮品名称。
# 长度从 0 到 8 一共 `1 + 2 + 4 + … + 256 = 511` 张，长度为 0 时只有空小票。
#
# 按长度从短到长找第一张茶数算错的小票。再用正确版本检查另两种饮品。
# 最后把小票从每个可能的位置切成两段，两边分别计数后相加应该和整张小票一致。

# %%
def binary_receipts():
    for size in range(9):
        for mask in range(2 ** size):
            orders = ["coffee" if mask & (1 << i) else "tea" for i in range(size)]
            expected = size - bin(mask).count("1")
            yield orders, expected


def audit(fn):
    errors = []
    seen = 0
    for orders, expected in binary_receipts():
        seen += 1
        got = fn(orders, "tea")
        if got != expected:
            errors.append((orders, expected, got))
    assert seen == 511
    print(f"{fn.__name__}  {seen} 张中有 {len(errors)} 张算错")
    if errors:
        orders, expected, got = errors[0]
        print(f"最短反例 {orders}  应为 {expected}  实得 {got}")
    return len(errors)


assert len({tuple(row) for row, _ in binary_receipts()}) == 511
scores = [audit(fn) for fn in (count, miss, patch)]
assert scores == [0, 255, 255]
cuts = 0
for row, tea in binary_receipts():
    assert count(row, "coffee") == len(row) - tea
    assert count(row, "milk") == 0
    for i in range(len(row) + 1):
        assert count(row[:i], "tea") + count(row[i:], "tea") == tea
        cuts += 1
assert cuts == 4097
print(f"参考实现通过咖啡、牛奶检查以及 {cuts:,} 次切分检查。")

# %% [markdown]
# ## 5　动手题 · 只有目标饮品才能补
#
# 先只改 `my_count` 里计算 `extra` 的一行，让七个固定用例与全部二元小票都算对。
# 处理空小票时请避免读取不存在的最后一项。下方参考答案演示怎样把小票分为前缀与最后一项。

# %%
def my_count(orders, target):
    extra = int(bool(orders))  # 试着只改这里
    return miss(orders, target) + extra


def repaired(orders, target):
    if not orders:
        return 0
    return miss(orders, target) + int(orders[-1] == target)


for fn in (my_count, repaired):
    wrong = [label for label, row, key, answer in examples if fn(row, key) != answer]
    print(fn.__name__, "未通过的固定用例", wrong or "无")
    mistakes = audit(fn)
    if fn is repaired:
        assert not wrong and mistakes == 0

# %% [markdown]
# **复盘**　非空小票有 510 张，末项为茶和为咖啡的各占一半。漏末项会漏掉前一半的茶，
# 盲目补一又会给后一半多算一杯。空小票上两种实现都返回 0。最直接的修复是从头到尾完整遍历。
# 三种实现的错误统计只针对这些小票的茶数。换成任意字符串或更长小票，还需要进一步论证。
# 如要和第 4 章的两种编译器对照，请回到课堂，保持同一份 Rust 源码，只换编译器。比较输出和检查契约是两项任务。
