# %% [markdown]
# # 第 12 课 · 两把锁与一个会暂停的任务
#
# [回到第 12 课](https://ymf1234.github.io/ai-infra-labs/rattle/12/) · [The Rattle Guide §§1.5.6–1.5.7](https://firstpair.org/read/rattle-guide/#threads) · [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#pinning-and-async) · [官方参考 · Threads](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#threads)
#
# **Python 对照实验**　只需标准库，按顺序运行。所有数字来自本页模型。这里没有调用 Rattle、Lean 或 AnTT，不能据此认定原生工程通过验证。
#
# ## 1　谁拿着库存锁，谁在等销量锁？
#
# 甲乙两个窗口都要改库存和销量。每个窗口依次拿两把锁，完成后一次释放。用两个整数记录各自进度。
# 0 表示未开始，1 或 2 表示拿到几把锁，3 表示已完成并释放。模拟器只列出可以前进的动作，无需启动会卡住的真实线程。

# %%
S, D = "库存", "销量"
opposite = ((S, D), (D, S))
same = ((S, D), (S, D))

def moves(state, rules):
    busy = {key for step, order in zip(state, rules) if step < 3 for key in order[:step]}
    for i, step in enumerate(state):
        if step == 3:
            continue
        if step < 2 and rules[i][step] in busy:
            continue
        nxt = list(state)
        nxt[i] += 1
        yield "甲乙"[i], tuple(nxt)

print("起点可走", list(moves((0, 0), opposite)))
print("各持一把、反向申请", list(moves((1, 1), opposite)))
assert not list(moves((1, 1), opposite))

# %% [markdown]
# ## 2　遍历能到达的状态
#
# 只要任务没有结束且无人能前进，就记录一条到达这个状态的路径。再让两个窗口都先锁库存后锁销量。
# Rattle 的分级锁从高到低获取，并要释放守卫。普通 `Mutex` 不自动排除死锁。

# %%
def explore(rules):
    paths = {(0, 0): ""}
    queue = [(0, 0)]
    blocked = []
    while queue:
        state = queue.pop(0)
        choices = list(moves(state, rules))
        if not choices and state != (3, 3):
            blocked.append((state, paths[state]))
        for who, nxt in choices:
            if nxt not in paths:
                paths[nxt] = paths[state] + who
                queue.append(nxt)
    return len(paths), (3, 3) in paths, blocked

print("状态数、是否能完成、卡住的位置与路径")
print("相反顺序", explore(opposite))
print("相同顺序", explore(same))
assert explore(opposite)[1:] == (True, [((1, 1), "甲乙")])
assert explore(same)[1:] == (True, [])

# %% [markdown]
# ## 3　两个窗口都来过，等于卖了两杯吗？
#
# 把两把锁保护的关键区简化成串行结账。每次尝试都增加到访数，只有有货才增加销量。
# 等两个窗口都结束后才读结果。Rattle 的 `join` 用于等待，丢掉 `JoinHandle` 会分离线程。
# 在该版本中 `Relaxed` 原子操作按获取或释放语义处理，单个原子计数不让多个字段自动成为一个事务。

# %%
def close_day(stock):
    sold = visits = 0
    for window in ("甲", "乙"):
        visits += 1
        if stock > 0 and sold < 255:
            sold += 1
            stock -= 1
    return stock, sold, visits

for stock in (0, 1, 2):
    print("初始库存", stock, "剩余、售出、到访", close_day(stock))
assert close_day(2) == (0, 2, 2) and close_day(1) == (0, 1, 2)

# %% [markdown]
# ## 4　一次轮询能结束，整件事就能结束吗？
#
# 原生示例分别新建两个任务，第一次只得到等待，第二个直接给出 7。再用两组额外数据模拟连续轮询。
# 一个在第三次等到出杯，另一个每次都很快返回“等待”。Rattle 的 Future 可通过
# `&pin mut` 轮询，固定位置是关于移动的限制。`async fn` 的 `#[total]` 约束单次轮询，不能代替外部事件到达的保证。

# %%
def poll(events):
    replies = []
    for ready in events:
        replies.append("就绪 7" if ready else "等待")
        if ready:
            break
    return replies

print("只轮询一次", poll([False]), poll([True]))
print(poll([False, False, True]))
print(poll([False] * 3))
assert poll([True]) == ["就绪 7"] and poll([False] * 3) == ["等待"] * 3

# %% [markdown]
# ## 5　动手题 · 从四种组合里找出安全顺序
#
# 先让 `mine` 表示甲乙各自的锁顺序，再用穷举结果检查。每个窗口必须恰好申请两把不同的锁。

# %%
from itertools import product

mine = ((S, D), (D, S))
orders = ((S, D), (D, S))
answers = [pair for pair in product(orders, repeat=2) if not explore(pair)[2]]
print("我的组合可行", mine in answers)
print("本模型没有死锁的组合", answers)
assert len(answers) == 2 and same in answers

# %% [markdown]
# **参考**　统一顺序时两种方向都可以。若已约定库存锁级别更高，就选两个窗口都先库存后销量。
# 模拟器没有覆盖真实硬件、调度饥饿或其他锁。Rattle 对整个程序的无死锁保证要求 `main` 为 `#[total]`，带打印的入口不满足这个条件。
