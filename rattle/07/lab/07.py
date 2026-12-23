# %% [markdown]
# # 第 7 课 · 怎样读一个证明工程
#
# [回到第 7 课](https://ymf1234.github.io/ai-infra-labs/rattle/07/) · [Rattle Eats Rust §§4.1–4.4](https://firstpair.org/read/rattle-eats-rust/#arrange-the-workbench) · [The Rattle Guide §1.1、§§1.3–1.4.1](https://firstpair.org/read/rattle-guide/#proofs) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　从一句要求倒着找文件
#
# 给两个字节，返回较大值。进工程先看 `BUILD.bazel` 选中了哪个目标，再看 `src/` 里的函数与契约。
# 原生示例在 `specs/Lib.antt` 里定义数学上的较大值，`proofs/Lib.antt` 负责证明。这里换一种验收写法，不照抄实现的分支。

# %%
def pick(x, y):
    return y if x < y else x

def contract(x, y, answer):
    return answer in (x, y) and answer >= x and answer >= y

for x, y in [(2, 5), (5, 2), (5, 5)]:
    z = pick(x, y)
    print((x, y), "返回", z, "符合要求", contract(x, y, z))
    assert contract(x, y, z)

# %% [markdown]
# ## 2　两条分支各需要一句理由
#
# 在 `x < y` 分支，已知 y 大于 x。在另一分支，已知 x 至少等于 y。原生手写证明先按分支拆分，再让算术策略处理各自的目标。
# 分别试试把两支返回值交换、两边都选 x。哪一支暴露了错误？相等输入能不能抓住它？

# %%
from itertools import product

def broken(x, y):
    return x

def branch_failures(fn):
    bad = {"x < y": 0, "x >= y": 0}
    for x, y in product(range(256), repeat=2):
        if not contract(x, y, fn(x, y)):
            bad["x < y" if x < y else "x >= y"] += 1
    return bad

def swapped(x, y):
    return x if x < y else y

print("正确实现", branch_failures(pick))
print("两边相反", branch_failures(swapped))
assert sum(branch_failures(swapped).values()) == 65280
print("总取左边", branch_failures(broken))
assert branch_failures(broken) == {"x < y": 32640, "x >= y": 0}
assert not any(branch_failures(pick).values())

# %% [markdown]
# ## 3　局部事实能不能替代函数承诺？
#
# 两箱饮料各取一半，每箱分别向下取整，剩下的单瓶留在原箱。这样得到的总瓶数与把两箱合起来取一半可能不同。
# 在 Rattle 中，`prove!` 可以向后面的证明提供“结果小于 256”的局部事实，不会运行，也不等于对调用方承诺业务结果。

# %%
def boxes(a, b):
    return a // 2 + b // 2

largest = max(boxes(a, b) for a, b in product(range(256), repeat=2))
print("两箱最多取出", largest)
print("每箱一瓶，分别取半", boxes(1, 1), "合在一起取半", (1 + 1) // 2)
assert largest == 254 < 256 and boxes(1, 1) == 0

# %% [markdown]
# ## 4　区分“证明没写完”和“要求本身被反例推翻”
#
# 在 AnTT 证明中用 `?` 暂留位置，可以查看待证目标。默认策略尝试补全未手写的目标。
# 下面是教学用的两项证据清单，不读取编译日志。错误结果与证明缺失可能同时存在，先查具体反例。

# %%
def diagnose(fn, done):
    bad = branch_failures(fn)
    return {case: "已有反例" if n else ("已登记" if case in done else "待补理由")
            for case, n in bad.items()}

print("只登记了一支", diagnose(pick, {"x >= y"}))
print("同一张清单换错实现", diagnose(broken, {"x >= y"}))
assert diagnose(pick, set())["x < y"] == "待补理由"

# %% [markdown]
# ## 5　动手题 · 挡住总是返回 255 的实现
#
# 只要求“不小于两个输入”会留下什么漏洞？给 `mine` 补一个条件。先试 `(2, 5, 255)`，再核对三个小样本。

# %%
def mine(x, y, z):
    return z >= x and z >= y

examples = [(2, 5, 255), (2, 5, 5), (5, 5, 5)]
for case in examples:
    print(case, "我的条件", mine(*case), "参考", contract(*case))
assert [contract(*case) for case in examples] == [False, True, True]

# %% [markdown]
# **参考**　要求结果来自两个输入之一。回到原生工程时还要检查构建是否跳过了证明、是否声明了额外公理。
# 公理是被接受的前提，默认策略是寻找证明的办法。开发检查只用于定位，最终还要核对完整构建结果。
