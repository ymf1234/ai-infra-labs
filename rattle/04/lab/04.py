# %% [markdown]
# # 第 4 课 · 咖啡取餐券与所有权
#
# [回到第 4 课](https://ymf1234.github.io/ai-infra-labs/rattle/04/) · [Rattle Eats Rust §§1.1–1.5](https://firstpair.org/read/rattle-eats-rust/#where-the-rust-goes) · [The Rattle Guide §1.2、§§1.5.2–1.5.3](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#panics-abort)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　票号能复制，取餐权能复制吗？
#
# 给同一张券两种信息。号码可以写在杯盖和屏幕上，取餐权只能交给一个人。
# 我们用一串操作表示同一个局部变量在正常返回前的经历。`看` 表示一次短暂的共享借用，操作结束后借用就结束。

# %%
number = 7
labels = [number, number]
print("杯盖与屏幕", labels)
print("号码出现次数", len(labels), "可领取杯数", 1)
assert labels == [7, 7]

# %% [markdown]
# ## 2　把一条操作记录交给三种规则
#
# 普通 Rattle 的线性值在正常路径上要交代去向。`Drop` 允许离开作用域时丢弃，`Copy` 还允许复制。
# 这里把领取、取消和转交视为按值传参，只跟踪原变量。Python 通过字符串回放模拟这些约束，没有实现编译期借用检查。

# %%
def review(kind, events):
    available = True
    for action in events:
        if not available:
            return "移动后再次使用"
        if action in ("领", "退", "交"):
            available = kind == "Copy"
        elif action != "看":
            raise ValueError("未知操作")
    if available and kind == "线性":
        return "遗漏去向"
    return "可通过"

print("每行依次检查线性、Drop、Copy 三种规则")
for sequence in ("看", "看看领", "领领", "交看"):
    print(sequence, [review(k, sequence) for k in ("线性", "Drop", "Copy")])
assert review("线性", "看看领") == "可通过"
assert review("Drop", "看") == "可通过"
assert review("Drop", "领领") == "移动后再次使用"

# %% [markdown]
# ## 3　只看成功分支，遗漏会藏在哪里？
#
# 取餐机的缺货分支只看了一眼券就返回了。把两条路径分别拿来检查。
# `.rs` 默认选择 Rattle 的 Rust 方言，声明的类型默认可以丢弃。`.rt` 默认使用普通 Rattle，也能显式切换方言。
# 是否启用证明还要看构建设置。不要把 panic 当作自动退款机制，Rattle 的 panic 会中止进程，不展开调用栈执行析构。

# %%
paths = {"有货": "看领", "缺货": "看"}
for branch, events in paths.items():
    print(branch, review("线性", events))
assert review("线性", paths["缺货"]) == "遗漏去向"

# %% [markdown]
# ## 4　领了一次，饮品却错了
#
# 分别核对凭证和实际饮品。前一项只检查使用方式，还要给后者一条关于订单和出杯内容的规则。

# %%
def served(events, ordered, delivered):
    return (review("线性", events) == "可通过",
            events.endswith("领") and ordered == delivered)

for drink in ("tea", "coffee"):
    print("点 tea，交付", drink, "凭证合规与订单相符", served("看领", "tea", drink))
assert served("看领", "tea", "coffee") == (True, False)
tickets = [(7, "领"), (7, "领")]
print("同号两张券分别通过", [review("线性", seq) for _, seq in tickets])
print("实际用券", len(tickets), "唯一订单", len({n for n, _ in tickets}))

# %% [markdown]
# ## 5　动手题 · 让缺货分支取消这张券
#
# 只改 `mine` 的第二条操作记录。两条路径既要合规，又要满足“有货发饮品、缺货取消”的业务规则。

# %%
def check(routes):
    return all(review("线性", routes[k]) == "可通过" and routes[k].endswith(end)
               for k, end in (("有货", "领"), ("缺货", "退")))

mine = {"有货": "看看领", "缺货": "看"}
answer = {"有货": "看看领", "缺货": "看退"}
print("我的方案", check(mine), "参考方案", check(answer))
assert check(answer) and not check({"有货": "看领", "缺货": "交"})

# %% [markdown]
# **参考**　转交也能说明原变量的去向，但不等于取消。这里的模型不跟踪接手人，更无法阻止系统给同一笔订单重发两张独立凭证。
