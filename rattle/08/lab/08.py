# %% [markdown]
# # 第 8 课 · 整份菜单的稳定报表
#
# [回到第 8 课](https://ymf1234.github.io/ai-infra-labs/rattle/08/) · [Rattle Eats Rust §2.3](https://firstpair.org/read/rattle-eats-rust/#count-the-references-then-count-the-work) · [Rattle Eats Rust §§5.1–5.4](https://firstpair.org/read/rattle-eats-rust/#choose-what-to-keep) · [Rattle Eats Rust §6.3](https://firstpair.org/read/rattle-eats-rust/#wire-a-rust-caller-to-the-native-library) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　菜单上的三个名字
#
# 本次约定按空白切分，保留大小写和标点。用 Python 的 `split()` 检查课堂样本。
# 原书 Rust 示例用 `split_whitespace`。这里的测试只比较列出的输入，不主张两套库对所有 Unicode 字符都一致。

# %%
for text in ("tea coffee tea", "tea Tea tea!", "tea\t\ntea", ""):
    print(repr(text), "→", text.split())
assert "tea\t\ntea".split() == ["tea", "tea"]

# %% [markdown]
# ## 2　一趟统计，再按名称排序
#
# 先在表中累计，再按名字输出。Python 字典保留插入次序，Rust 的 `HashMap` 遍历顺序不应当拿来当报表顺序。
# 两者都显式排序，才能让购买顺序不同、杯数相同的订单得到同一张表。

# %%
def report(text):
    counts = {}
    for name in text.split():
        old = counts.get(name, 0)
        if old == 255:
            return "Err", name
        counts[name] = old + 1
    return "Ok", sorted(counts.items())

a = "tea coffee tea"
b = "coffee tea tea"
print(report(a), report(b))
assert report(a) == report(b) == ("Ok", [("coffee", 1), ("tea", 2)])
assert report("") == ("Ok", [])

# %% [markdown]
# ## 3　哪一个名字先超限？
#
# 每个名字单独占一个字节。Rust 的 `checked_add` 把溢出表示成无值，调用方再带上出错的饮品名返回错误。
# 下面让两种饮品各卖 255 杯，再交换最后两杯的顺序。失败时不能把半张报表当作成功结果。

# %%
base = ["tea", "coffee"] * 255
for extra in ([], ["tea", "coffee"], ["coffee", "tea"]):
    result = report(" ".join(base + extra))
    print("追加", extra, "得到", result)
    if extra:
        assert result == ("Err", extra[0])
    else:
        assert result == ("Ok", [("coffee", 255), ("tea", 255)])

# %% [markdown]
# ## 4　报表借用的名字从哪里来？
#
# Rust 对照程序可把键借自输入文本，调用方要让这段文本活得足够久。这里用位置指向原字符串，
# 演示为什么换了底稿就不能照搬旧位置。Python 不会替你做 Rust 生命周期检查。

# %%
import re

raw = "tea   coffee tea"
spans = [m.span() for m in re.finditer(r"\S+", raw)]
def names(text, positions):
    return [text[start:end] for start, end in positions]

print("原文位置", spans)
print("原文", names(raw, spans))
print("改过空白的文本", names("tea coffee tea", spans))
assert names(raw, spans) == raw.split()
assert names("tea coffee tea", spans) != raw.split()

# %% [markdown]
# ## 5　动手题 · 一次改动引发的溢出
#
# 店员想在导出前统一小写。先猜 255 个 `tea` 后加一个 `Tea` 会怎样。
# 只改 `mine`，让大小写和标点继续区分。用六种排列核对排序和两组边界。

# %%
from itertools import permutations

def mine(text):
    return report(text.lower())

busy = "tea " * 255 + "Tea"
cases = [" ".join(p) for p in permutations(("tea", "Tea", "tea!"))]
cases += [busy, "tea " * 256]
print("统一小写", mine(busy), "保留原样", report(busy))
print("与参考实现不一致的样本数", sum(mine(s) != report(s) for s in cases))
assert all(report(s) == ("Ok", [("Tea", 1), ("tea", 1), ("tea!", 1)]) for s in cases[:6])
assert report(busy) == ("Ok", [("Tea", 1), ("tea", 255)])
assert report(cases[-1]) == ("Err", "tea")

# %% [markdown]
# **参考**　直接调用 `report(text)`。每个名称分开计数时，256 个词仍可成功导出。
# 第 3 课的单次加一契约只覆盖一次计数决策，不能替代对分词、哈希表更新、排序和输出的检查。
