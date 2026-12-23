# %% [markdown]
# # 第 3 课 · 第 256 杯能接单吗？
#
# [回到第 3 课](https://ymf1234.github.io/ai-infra-labs/rattle/03/) · [Alexy Khrabrov《Rattle Eats Rust》§§6.1–6.4](https://firstpair.org/read/rattle-eats-rust/#6-the-256th-cup)
# · [Anthropic 官方指南 · 契约](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md#contracts)
#
# **独立 Python 对照实验**　依次运行五格。我们手工建模一个八位计数器，在运行时逐一检查返回值。
# Python 整数可以表示 256。本实验没有调用 Rattle 编译器，也没有让 AnTT 检查证明。
#
# ## 1　把加一放在有条件的地方
#
# 小店用一个 `u8` 保存已接单杯数，只能记 0 到 255。若想把“加一后的杯数”也写回这个位置，
# 调用 `next(n)` 的一方必须先拿到 `n < 255` 这个事实。
#
# Python 里函数名用 `next_cup`，避免覆盖内置的 `next`。为了展示越界调用，这里特意抛出异常。
# Rattle 的 `requires` 会给已验证的调用方留下证明义务，运行时不会自动抛出这个异常。

# %%
LIMIT = 255


def is_u8(n):
    return type(n) is int and 0 <= n <= LIMIT


def next_cup(n):
    if not is_u8(n) or n == LIMIT:
        raise ValueError("next 的调用条件不成立")
    return n + 1


for n in (0, 254, 255):
    try:
        print(f"next({n}) → {next_cup(n)}")
    except ValueError as error:
        print(f"next({n}) → {error}")

# %% [markdown]
# ## 2　从 254 开始连续点两次
#
# 顾客可以在任意杯数提出请求。收银台调用 `admit(n)`，成功收到 `Some(新杯数)`，额满收到 `None`。
# 只有成功才覆盖原记录。每次用刚保存的值继续下一次，观察第二次点击后还剩什么。
#
# 这里用一个只装一个整数的 Python 对象表示 `Some`，把 `Some(0)` 与 `None` 清楚地区分开。

# %%
from dataclasses import dataclass


@dataclass(frozen=True)
class Some:
    value: int

    def __repr__(self):
        return f"Some({self.value})"


def admit(n):
    if not is_u8(n):
        raise ValueError("计数超出 u8 范围")
    return Some(next_cup(n)) if n < LIMIT else None


def double_click(fn, initial=254):
    saved = initial
    for click in (1, 2):
        before = saved
        answer = fn(before)
        if answer is not None:
            saved = answer.value
        print(f"第 {click} 次  原有 {before}  返回 {answer}  保存 {saved}")
    return saved


last = double_click(admit)
assert last == 255

# %% [markdown]
# ## 3　额满却返回零，哪句话能拦住它？
#
# - `room` 约束有空间时的结果。输入小于 255 就应返回装着 n 加一的 `Some`。
# - `full` 约束已经满时的结果。输入等于 255 就应返回 `None`。
#
# 两条都是“如果……那么……”。在 255 上，`room` 的条件没有触发，所以它对这个输入的结果没有要求。
# 顺次运行两条规则，比较同一个错误实现保留与删掉 `full` 后的差别。

# %%
def reset(n):
    return Some(0) if n == LIMIT else admit(n)


def room(n, answer):
    return n >= LIMIT or answer == Some(n + 1)


def full(n, answer):
    return n != LIMIT or answer is None


last = double_click(reset)
assert last == 0
answer = reset(255)
print("只要求 room", room(255, answer))
print("同时要求 room 和 full", room(255, answer) and full(255, answer))
assert room(255, answer) and not full(255, answer)

# %% [markdown]
# ## 4　检查全部 256 个输入
#
# 再试一个错误版本。每次有空间都说“成功”，但返回原来的杯数。
# 表中分别统计两条规则都保留、只保留一条时有多少个输入满足所选规则。未触发的条件也算满足蕴含式。
# 再独立用一张顺序表核对业务结果，列出第一个错误。

# %%
def stuck(n):
    return Some(n) if n < LIMIT else None


expected = [Some(i) for i in range(1, 256)] + [None]


def audit(fn):
    room_count = full_count = both_count = 0
    failures = []
    for n, required in enumerate(expected):
        answer = fn(n)
        assert answer is None or (isinstance(answer, Some) and is_u8(answer.value))
        r, f = room(n, answer), full(n, answer)
        room_count += r
        full_count += f
        both_count += r and f
        if answer != required:
            failures.append((n, required, answer))
    assert both_count == len(expected) - len(failures)
    print(f"{fn.__name__:10}  两条 {both_count}/256  只看 room {room_count}/256  只看 full {full_count}/256")
    if failures:
        n, required, answer = failures[0]
        print(f"首个业务反例  n = {n}  应为 {required}  实得 {answer}")
    return both_count, room_count, full_count


scores = [audit(fn) for fn in (admit, reset, stuck)]
assert scores == [(256, 256, 256), (255, 256, 255), (1, 1, 256)]

# %% [markdown]
# ## 5　动手题 · 哪一杯开始拒绝？
#
# 下面的店员提前一步挂出了“额满”。只改 `my_admit` 的判断条件。
# 先让从 254 开始的两次点击依次得到 `Some(255)` 和 `None`，再让完整检查达到 256/256。
# 对照第 2 格的参考答案，看看两种分支写法为什么等价。

# %%
def my_admit(n):
    if n >= 254:  # 试着改这一行
        return None
    return Some(next_cup(n))


double_click(my_admit)
exercise = audit(my_admit)
print("全部符合" if exercise[0] == 256 else "请检查第 255 杯是否仍有空间。")

# %% [markdown]
# **参考答案**　把条件改成 `n == 255`。因为输入是 `u8`，排除 255 后就有了调用 `next` 所需的上界。
# 若将输入扩展为更宽的整数，这一步还需要额外的范围检查。
#
# **复盘**　有限穷举能检查这里列出的 Python 函数在所有八位输入上的返回值。
# 它无法验证 Rattle 代码的证明义务，也没有检查打印、存储或并发接单。两条返回值契约都成立时，
# 收银台仍要在收到 `None` 后保留原计数。
