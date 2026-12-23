# %% [markdown]
# # 第 14 课 · 从源文件到机器码
#
# [回到第 14 课](https://ymf1234.github.io/ai-infra-labs/rattle/14/) · [Rattle Eats Rust §§8.1–8.5](https://firstpair.org/read/rattle-eats-rust/#follow-one-decision) · [后端定理](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md) · [信任边界](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) · [自举](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#bootstrapping)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　先问“谁负责写出 full”
#
# 回到第 3 课。已有 255 杯时，接单函数应拒绝。把调用方的两条消息交换后，函数返回值仍然正确，但屏幕可能显示成功。
# 课程中完整的拒绝消息是 `full 255`。下面只取首词讨论，暂时省去对数字的检查。
# 本课用小型模型讨论核对方向，不运行编译器，不执行 x86 指令，也不重现官方后端定理。

# %%
def admit(n):
    return n + 1 if n < 255 else None

def message(answer, swapped=False):
    labels = ("accepted", "full")
    return labels[int((answer is None) != swapped)]

answer = admit(255)
print("函数返回", answer, "正常消息", message(answer), "对调消息", message(answer, True))
assert answer is None and message(answer) == "full" and message(answer, True) == "accepted"

# %% [markdown]
# ## 2　只有一条正确记录，能排除另一条错记录吗？
#
# 把某个输入允许出现的消息序列放在集合里。这里用一个有限集合类比精化关系。
# 官方定理关注每条符合条件的机器执行能否对应到中间表示 MIR 允许的行为。它还有公平调度、进程被终止及资源耗尽等专门条件。
# 下面只保留正常结束且只打印一次的情形。

# %%
allowed = {("full",)}
observed = {("full",), ("accepted",)}
print("存在一致记录", bool(observed & allowed))
print("所有观察都合规", observed <= allowed)
print("额外观察", sorted(observed - allowed))
assert observed & allowed and not observed <= allowed

# %% [markdown]
# ## 3　两次产物相同，能保证语义正确吗？
#
# 自举从 Rust 构建的 AnTT 开始，再生成初始编译器，之后编译器重编自己。最后两次优化构建比较字节。
# 用一个 256 项的消息表做类比，0 编码“接受”，1 编码“额满”。两次都写错最后一项，产物仍然相同。
# 这些字节仅是练习数据。

# %%
def table(make_message):
    return bytes(int(make_message(n) == "full") for n in range(256))

def faulty(n):
    return "accepted"

def expected(n):
    return "full" if n == 255 else "accepted"

one, two = table(faulty), table(faulty)
mismatch = [n for n, (a, b) in enumerate(zip(one, table(expected))) if a != b]
print("两次字节相同", one == two, "语义不符的输入", mismatch)
assert one == two and mismatch == [255]

# %% [markdown]
# ## 4　写入请求与纸质小票
#
# 构造同一条写入请求。即使消息完全相同，打印机缺纸时顾客也拿不到纸质小票。
# Rattle 的可执行文件定理讨论模型中的系统调用，不保证外设最终产生的效果。

# %%
def printer(request, paper):
    return request if paper else None

request = message(admit(255))
for paper in (True, False):
    print("请求", request, "有纸", paper, "实际小票", printer(request, paper))
assert printer(request, True) == "full" and printer(request, False) is None

# %% [markdown]
# ## 5　动手题 · 让审核同时抓到多报和漏测
#
# 本题要求两个边界输入都至少观察一次，而且观察到的每条消息都要符合预期。
# 完备性是本次测试额外规定的覆盖要求。空集合本身不会违反集合包含关系。
# 修改 `mine`，让它拒绝同一输入同时出现两种消息的样本。

# %%
cases = [
    {254: {"accepted"}, 255: {"full"}},
    {254: {"accepted"}, 255: {"accepted", "full"}},
    {254: {"accepted"}},
]

def mine(runs):
    return all(expected(n) in runs.get(n, set()) for n in (254, 255))

def reference(runs):
    return all(runs.get(n, set()) == {expected(n)} for n in (254, 255))

print("当前判断", [mine(r) for r in cases])
print("参考判断", [reference(r) for r in cases])
assert [reference(r) for r in cases] == [True, False, False]

# %% [markdown]
# **参考**　每个观察集合都要非空，且只能有预期消息。即使测试日志满足这些要求，未观察到的执行仍可能存在。
# 从源码到 MIR 的翻译依赖可信前端。Lean 和 AnTT 的 x86 模型有各自的实现，不能仅凭名称推断两者相同或等同实机。
# 还需检查构建是否含外部代码、是否启用证明以及运行环境是否符合假设。
