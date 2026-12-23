# %% [markdown]
# # 订一席，为什么余票都没了？
#
# **Rattle 入门 · Python 对照实验**　只用 Python 3，按顺序运行五格。没有调用 Rattle 或 AnTT。
#
# 球馆还有 8 席，橘子成功订了 1 席。程序只承诺“余票比原来少”。如果返回 0，这句话成立吗？
#
# ## 1　先换一个输入
#
# 下面两种实现都有相同的输入和输出类型。先运行，再把 `left` 改成 1 和 2。哪一次看不出区别？
# `None` 表示调用方拒绝请求。返回整数 0 则表示成功订走最后一席。

# %%
def is_u8(x):
    return type(x) is int and 0 <= x <= 255


def clear_all(left):
    return 0


def take(left):
    return left - 1


def book_one(left, implementation):
    if not is_u8(left) or left == 0:
        return None
    result = implementation(left)
    assert is_u8(result), "返回值超出 u8 范围"
    return result


left = 8
print("原有余票", left)
print("固定清零", book_one(left, clear_all))
print("只扣一席", book_one(left, take))

# %% [markdown]
# ## 2　把两份契约放在一起
#
# 在 Rattle 的普通方言里，`requires { 0 < left }` 是调用方要证明的条件。
# 外部输入可以是 0，所以入口必须先处理售罄分支。下面由 Python 的 `book_one` 代为分流。
#
# - 弱契约 `ensures { result < left }` 只要求余票减少。
# - 精确契约 `ensures { result + 1 ≡ left }` 要求订后余票加回一席，恰好还原订前余票。
#
# 契约内的数是自然数。这里用 Python 整数运算和 `==` 对照，不做八位回绕。
# Python 在拿到具体结果后才判断这两条关系，Rattle 的契约本身不会在运行时执行。

# %%
def weak(left, result):
    return result < left


def exact(left, result):
    return result + 1 == left


for n in (0, 1, 2, 8, 255):
    for label, fn in (("清零", clear_all), ("减一", take)):
        r = book_one(n, fn)
        if r is None:
            print(f"{n:3} | {label} | 售罄，未调用")
            continue
        weak_mark = "通过" if weak(n, r) else "失败"
        exact_mark = "通过" if exact(n, r) else "失败"
        print(f"{n:3} | {label} | 返回 {r:3} | 弱 {weak_mark} | 精确 {exact_mark}")

# %% [markdown]
# ## 3　能找出最小反例吗？
#
# `u8` 有 256 个值。0 不满足前置条件，只对剩余 255 个输入统计成功订票的行为。
# 我们还要单独检查调用方有没有拦住 0。若只测“剩最后一席”，清零的错误实现也会通过。

# %%
def audit(fn):
    weak_count, exact_count = 0, 0
    counterexamples = []
    for n in range(1, 256):
        r = book_one(n, fn)
        weak_count += weak(n, r)
        exact_count += exact(n, r)
        if weak(n, r) and not exact(n, r):
            counterexamples.append(n)
    first = min(counterexamples, default=None)
    print(f"{fn.__name__}  弱 {weak_count}/255  精确 {exact_count}/255")
    if counterexamples:
        print(f"满足弱契约却多扣的情况有 {len(counterexamples)} 个，最小输入为 {first}。")
    else:
        print("所有合法输入都恰好扣一席。")
    return weak_count, exact_count, first


def unexpected_call(n):
    raise AssertionError("这个输入不该进入扣票函数")


for invalid in (0, -1, 256, True, 2.0):
    assert book_one(invalid, unexpected_call) is None
bad_counts = audit(clear_all)
good_counts = audit(take)
assert bad_counts == (255, 1, 2)
assert good_counts == (255, 255, None)

# %% [markdown]
# ## 4　动手题 · 一次订 n 席
#
# 入口接收两个 `u8` 数。只有 `1 ≤ n ≤ left` 才能订。失败返回 `None`，成功返回剩余席数。
# 请先运行这份故意写错的答案。根据第一组反例修改 `my_booking`，直到找不到反例。
#
# 先检查输入，再检查成功时的等式。检查器只用“结果加回 n 席应还原原数”，没有复制扣票代码。

# %%
def my_booking(left, n):
    if not (is_u8(left) and is_u8(n) and 1 <= n <= left):
        return None
    return left - 1  # 试着改这一行


def first_failure(fn):
    for seats in range(256):
        for count in range(256):
            r = fn(seats, count)
            if 1 <= count <= seats:
                ok = is_u8(r) and r + count == seats
            else:
                ok = r is None
            if not ok:
                return f"原有 {seats} 席，订 {count} 席，实际返回 {r}"
    return None


mistake = first_failure(my_booking)
print(f"练习反例　{mistake}" if mistake else "全部 65,536 组输入都符合要求。")

# %% [markdown]
# ## 5　参考答案与验收
#
# 订满和拒绝要区分开。订完最后两席返回 0，想订三席却只剩两席返回 `None`。
# 当原有余票为 `k` 时，有 `k` 种合法订法，因此合法输入共 `1 + 2 + … + 255 = 32,640` 组。

# %%
def book_many(left, n):
    if not (is_u8(left) and is_u8(n) and 1 <= n <= left):
        return None
    return left - n


cases = [
    (0, 1, None), (8, 0, None), (2, 3, None), (2, 2, 0),
    (8, 3, 5), (255, 1, 254), (255, 255, 0),
    (256, 1, None), (8, -1, None), (8, True, None),
]
for seats, count, expected in cases:
    result = book_many(seats, count)
    assert result == expected and type(result) is type(expected)
    print(f"输入 ({seats}, {count!r}) → {result if result is not None else '拒绝'}")

failure = first_failure(book_many)
assert failure is None, failure
allowed = sum(range(256))
print(f"共检查 {256 ** 2:,} 组 u8 输入，应成功 {allowed:,} 组，应拒绝 {256 ** 2 - allowed:,} 组，全部符合。")

# %% [markdown]
# **回到原题。** 最小反例是剩 2 席订 1 席，清零后 `0 < 2` 成立，但 `0 + 1 ≠ 2`。
# 若验收条件只写“变少”，即使完整检查每一个输入，也发现不了这一业务错误。
# 这里穷举了两个确定性 Python 模型的有限输入，不能据此断言任何 Rattle 工程已通过证明，也没有模拟并发售票。
