# Rattle 05 · 第 3 项的下标为什么是 2？

[第 5 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/05/) · [B 站 P5](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=5) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/05/lab/05.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](05.srt)

同一张小票，界面从 1 开始编号，程序从 0 开始。把越界处理放到调用者或函数里，看看两种接口各要求什么。


## 1　昨天的号码还有效吗　00:00

[原书 §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)　[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

昨天的小票有三项，最后一项是茶。从零开始数，最后一项的下标是二。

今天顾客退掉最后一杯，小票的长度变成二。如果页面还记着昨天的下标二，现在拿它查单，应该怎么办？

`tea · coffee · tea` → `0　1　2` → `长度 3 → 2` → `2 < 2 ？`

把三杯饮料贴上 `0  1  2`。删掉最后一杯之后，旧下标 2 与新长度相等。把索引写成和它所属集合无关的自然数，无法单独说明它仍可用。


**随堂练习 1**　长度刚从 3 变成 2，哪个旧下标失效？

- A　0
- B　1
- C　2

<details><summary>查看答案</summary>

C　下标必须严格小于当前长度。下标 2 在长度 2 时已越过结尾。

</details>

## 2　访问时附上证据　00:19

[原书 §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)　[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

原书的 Lean 例子先接收一个自然数，表示想查的位置。同时还接收一份具体的列表，里面放着饮料名。

最后要有一份证据，说明这个位置小于这份列表的长度。把二换成三，仍然是个合法的自然数，却没法对三项小票证明这个不等式。

`i : Nat` → `xs : List String` → `h : i < xs.length` → `xs[i]`

Lean 的 `ok` 证明只适用于当前的 `xs` 与 `i`。合法位置取出字符串，带问号的版本则把找不到的情况放进返回类型。把第二次求值的 3 搬到第一次求值里，`by decide` 无法证明 `3 < 3`。

[math/Count.lean](../examples/04-15/math/Count.lean)

```lean
/- 第 5、6 课。只需 Lean 4 的默认环境。
   课程中的 total 对应 batch，scan 对应 drive，scan-eq 对应 ledger。 -/

-- 第 5 课。ok 把下标与这一次传入的列表联系起来。
def atOrder (xs : List String) (i : Nat) (ok : i < xs.length) : String :=
  xs[i]

#eval atOrder ["tea", "coffee", "tea"] 2 (by decide)
#eval ["tea", "coffee", "tea"][3]?

-- 首尾不同，防止错误地取第一项也得到 tea。
example : atOrder ["tea", "coffee", "milk"] 2 (by decide) = "milk" := rfl
example : (["tea", "coffee", "milk"][3]?) = none := rfl
```

**随堂练习 2**　证据 h 把哪两样东西联系起来？

- A　下标与当前列表的长度
- B　订单号与日期
- C　顾客与饮料名

<details><summary>查看答案</summary>

A　索引有效性依赖具体集合。换一份更短的列表，需要重新证明。

</details>

## 3　把责任交给调用者　00:43

[原书 §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)　[指南 §1.3](https://firstpair.org/read/rattle-guide/#contracts)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)

回到 Rattle，把饮料临时编码成小整数，先单独处理访问问题。用前置条件要求调用方证明，下标在当前切片的范围内。

给出长度三和下标二，访问就有了根据。输入来自顾客时，光写前提还不够，入口得先把不合法的情况分开。

`index : usize` → `index < length` → `index = 2, len = 3` → `index = 3, len = 3`

在 Rattle 工程中，`inside` 保护读取动作，`HasAt` 把返回结果钉到当前位置。把前提改成 `i ≤ length orders.now`，就允许长度为零时读第零项。对照 `badindex` 的 `in_bounds-orders`。

[native/at/src/main.rt](../examples/04-15/native/at/src/main.rt)

```rattle
ghost { from Rattle.core.specs.Sequences.Slice use HasAt };

#[total]
fn at(orders: &[u8], i: usize) -> u8
    requires inside { i < length orders.now }
    ensures { HasAt orders.now i result }
{
    orders[i]
}

#[unconfined]
fn main() {
    let orders = [1, 0, 1];
    println!("{}", at(&orders, 2));
}
```

**随堂练习 3**　只给访问函数写 requires，能自动弹出越界提示吗？

- A　不能，需要入口决定怎样处理
- B　能，所有前提都会在运行时检查
- C　只有数组会自动提示

<details><summary>查看答案</summary>

A　前置条件交给经验证的调用方证明。它不会替用户界面实现错误处理。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/05/#experiment)　先试下标 1，再试 2。让函数对所有合法位置都返回零，找出第一张能戳穿它的小票。

## 4　空小票也能问　01:06

[原书 §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)　[指南 §1.3](https://firstpair.org/read/rattle-guide/#contracts)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)

再做一个允许任何下标来查询的入口。在范围内，就把查到的值装进选项。

超过范围，或者刚好等于长度，就返回空选项。即使零是咖啡的编码，这样也不会把查到咖啡误报成没找到。

`lookup(xs, i)` → `i < len → Some` → `i ≥ len → None` → `Some(0) ≠ None`

合法位置只承诺返回某个 `Some` 还不够。看里面的 `cup`，它既要出现在返回值中，又得满足同一个位置的 `HasAt`。用 `[1,0,1]` 测下标 1 看不出恒返回零的错误，下标 2 就能看出来。

[native/lookup/src/main.rt](../examples/04-15/native/lookup/src/main.rt)

```rattle
ghost { from Rattle.core.specs.Sequences.Slice use HasAt };

#[total]
fn lookup(orders: &[u8], i: usize) -> Option<u8>
    ensures outside { length orders.now ≤ i → result ≡ None }
    ensures inside { i < length orders.now → (cup : ℕ) × (result ≡ Some cup) × HasAt orders.now i cup }
{
    if i < orders.len() {
        Some(orders[i])
    } else {
        None
    }
}

#[unconfined]
fn show(orders: &[u8], i: usize) {
    match lookup(orders, i) {
        Some(cup) => println!("found {}", cup),
        None => println!("missing"),
    }
}

#[unconfined]
fn main() {
    let orders = [1, 0, 1];
    show(&orders, 1);
    show(&orders, 2);
    show(&orders, 3);
    show(&[], 0);
}
```

**随堂练习 4**　空切片查询下标 0，允许任意下标的接口应该给什么？

- A　None
- B　Some(0)
- C　最后一项

<details><summary>查看答案</summary>

A　长度为零时没有合法位置。Some(0) 表示找到一项且内容为 0。

</details>

## 5　一个字符占几个字节　01:25

[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

换个输入，字母 A 和 B 中间放一个汉字茶。按 UTF 八编码，两个英文字母各占一个字节，茶占三个。

从偏移一开始，到四之前停下，正好取出完整的茶字。如果提前一个字节停下，虽然还在总长度以内，却切开了一个字符。

`A茶B` → `1 + 3 + 1 = 5` → `1..4 → 茶` → `1..3 → 字符被切开`

把字节写成十六进制，`41 E8 8C B6 42`，合法分界在 0、1、4、5。区间端点在总长度以内只是第一步。若要切出合法 UTF-8，还得分别检查两端都是字符边界。


**随堂练习 5**　对 A茶B 取 UTF-8 字节区间，哪项单独得到茶？

- A　1..3
- B　2..4
- C　1..4

<details><summary>查看答案</summary>

C　茶占偏移 1、2、3 的三个字节，结束位置 4 不包含在范围中。

</details>

## 6　给界面号码写入口　01:48

[原书 §3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)　[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

最后来处理界面上的第几杯，先要求号码至少为一，且不超过当前总数。确认范围以后再减一，既不会减到负数，也能得到合法下标。

对三杯饮料，试试零、一、三、四这四个输入。如果第一项和最后一项恰好都是茶，再换成不同的饮料，免得选错位置也看不出来。

`1 ≤ k ≤ n` → `i = k − 1` → `0　1　3　4` → `None · 首 · 尾 · None`

纸上跑一遍界面号 0、1、3、4，在 `[tea, coffee, milk]` 上应该依次得到缺失、茶、牛奶、缺失。再换成空表，四次都必须缺失。注意原生工程接收从 0 开始的下标，界面号换算是调用层的练习。


**随堂练习 6**　下列哪个测试最容易发现第一项与末项被交换？

- A　单项小票
- B　首尾饮料不同，分别查询两端
- C　首尾都为茶，只看返回饮料

<details><summary>查看答案</summary>

B　长度和合法性都没问题时，仍要设计能区分位置的值来检查返回结果。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/05.ipynb) 或 [Python 脚本](lab/05.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。数学部分另用 Lean 4，参见[实测记录](../examples/04-15/math/%E6%9C%AC%E6%AC%A1%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。

原生工程　[at](../examples/04-15/native/at/src/main.rt) · [badindex](../examples/04-15/native/badindex/src/main.rt) · [lookup](../examples/04-15/native/lookup/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/05.py
lean math/Count.lean
python3 native/check.py --verbose at badindex lookup
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/04/) · [第 06 课](https://ymf1234.github.io/ai-infra-labs/rattle/06/)
