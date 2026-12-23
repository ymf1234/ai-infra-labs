# Rattle 06 · 接班前已经卖了七杯

[第 6 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/06/) · [B 站 P6](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=6) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/06/lab/06.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](06.srt)

从一笔交接账读懂归纳。把同一句数学承诺分别写给 Lean 和 AnTT，再看它能覆盖程序的哪一层。


## 1　换班之后怎么数　00:00

[原书 §3.2](https://firstpair.org/read/rattle-eats-rust/#separate-the-string-problem-from-the-arithmetic)

早班已经卖了七杯茶，晚班又收到三笔订单，分别是茶、咖啡和茶。先约定茶写成一，咖啡写成零，只研究加法。

把这三个数接在七后面累加，交班时应该报九杯。今天要弄清楚，证明里为什么非得把早班的七也留着。

`茶、咖啡、茶` → `茶 → 1　咖啡 → 0` → `7 + [1, 0, 1]` → `从中途开始`

把小票 `tea coffee tea` 逐项映射到 `[1,0,1]`，只问“是不是茶”。如果状态不同，映射也不同。譬如统计所有成交笔数，第二项就也应该是 1。


**随堂练习 1**　给定数字列表就能证明茶字识别正确吗？

- A　不能，编码规则需要另查
- B　能，只要总数正确
- C　能，列表没有负数

<details><summary>查看答案</summary>

A　数字模型只接触转换后的值，无法独立知道原来卖的是什么。

</details>

## 2　先算尾巴还是先改总数　00:23

[原书 §3.2](https://firstpair.org/read/rattle-eats-rust/#separate-the-string-problem-from-the-arithmetic)

第一种算法先定义这一批有多少。空单当然是零。碰到首项，就把它和后面那些数的总和相加。

第二种算法模拟柜台。手里已有的杯数记作小写字母 a，空单就返回它。有新单就先更新手里的数，再带着更新后的数字去处理剩余部分。

`total [] = 0` → `x + total xs` → `scan a [] = a` → `scan (a + x) xs`

先算本批增量是 `1 + (0 + (1 + 0)) = 2`。每次立刻记账则依次得到 7、8、8、9。比较之前要把起点加回第一种算法，空表也必须保留起点。


**随堂练习 2**　已有 7 杯时，空单的 total 和 scan 各是多少？

- A　7 和 7
- B　0 和 0
- C　0 和 7

<details><summary>查看答案</summary>

C　total 只算本批新增，scan 会保留传入的起始值。

</details>

## 3　为什么只证从零开始会卡住　00:47

[原书 §3.3](https://firstpair.org/read/rattle-eats-rust/#give-the-induction-hypothesis-a-parameter)

试着只证明从零开始累计，结果等于这一批的总和。假如第一杯是茶，处理完以后，下一步就得从一开始。

可是刚才给自己留的归纳假设，只会处理从零开始的情况。把命题加强到任意起点，反倒能直接接住下一步。

`scan 0 (1 :: xs)` → `scan 1 xs` → `只能从 0 开始？` → `∀ a, scan a xs = a + total xs`

**为什么要推广命题**　试证 `drive 0 xs = batch xs`。遇到 `a :: rest`，递归调用已经改为 `drive (0 + a) rest`。只有起点为 0 的结论，套不到这个式子上。


**随堂练习 3**　为什么证明更强的命题反而有帮助？

- A　递归调用的起点会变
- B　更强的命题可以少处理空单
- C　可以不检查列表长度

<details><summary>查看答案</summary>

A　递归面对的是更短的列表和新的起点，归纳假设必须允许替换起点。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/06/#experiment)　把起点从 7 改成 254，找到数学等式仍成立、字节却装不下的一张单。

## 4　在 Lean 里走完归纳步　01:08

[原书 §3.3](https://firstpair.org/read/rattle-eats-rust/#give-the-induction-hypothesis-a-parameter)

对列表做归纳时，让起始数保持可变。空单时，两边都等于起始数。非空时，把更新后的起始数代入更短列表的归纳假设。

左边就变成起始数加第一项，再加剩余总和。右边是先把这一批加完。用一次加法结合律，两个式子就对上了。

`induction xs generalizing a` → `ih (a + x)` → `(a + x) + total xs` → `a + (x + total xs)`

视频板书的起点 a 在源码里写作 `start`。`generalizing start` 让归纳假设可以接收任意新起点。先把 `start + a` 交给它，再用结合律改变括号。空表分支直接化简。

[math/Count.lean](../examples/04-15/math/Count.lean)

```lean
-- 第 6 课。batch 只加本批。drive 先把首项记入账，再处理剩余订单。
def batch : List Nat → Nat
  | [] => 0
  | a :: rest => a + batch rest

def drive (start : Nat) : List Nat → Nat
  | [] => start
  | a :: rest => drive (start + a) rest

-- 允许从任意已记杯数出发，这样归纳假设也适用于更新后的起点。
theorem ledger (xs : List Nat) (start : Nat) :
    drive start xs = start + batch xs := by
  induction xs generalizing start with
  | nil => rfl
  | cons a rest ih =>
    calc
      drive start (a :: rest) = drive (start + a) rest := rfl
      _ = (start + a) + batch rest := ih (start + a)
      _ = start + (a + batch rest) := Nat.add_assoc start a (batch rest)
      _ = start + batch (a :: rest) := rfl

#eval drive 7 [1, 0, 1]
#print axioms ledger

-- 业务边界例。自然数可以得到 256，至于如何导出成字节，要另定规则。
example : drive 7 [] = 7 := rfl
example : drive 254 [1, 0, 1] = 256 := rfl
```

**随堂练习 4**　从 (a + x) + s 到 a + (x + s) 用了什么？

- A　交换律
- B　结合律
- C　乘法分配律

<details><summary>查看答案</summary>

B　三个加数的位置没变，只移动了括号。

</details>

## 5　在 AnTT 中写出同一个理由　01:33

[原书 §3.4](https://firstpair.org/read/rattle-eats-rust/#carry-the-statement-into-antt)　[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)

换到 AnTT，按列表的两种形状分别写出证明。处理非空列表时，先递归取得剩余部分的结论，起点依旧要更新。

把这条结论交给算术策略，它才有依据处理加法关系。固定到七和一零一这个例子，计算就能得到九。这个例子只覆盖一张单。

`scan-eq [] start` → `scan-eq tail (start + cup)` → `omega` → `refl → 9`

在 AnTT 里逐个对齐名字。`batch` 对应 `total`，`drive` 对应 `scan`。调用 `scan-eq tail (start + cup)` 是递归提供事实，`omega` 只负责利用这些算术事实。故意传旧起点的诊断见[证明复核](../examples/04-15/native/%E8%AF%81%E6%98%8E%E5%A4%8D%E6%A0%B8.txt)。

[native/scan/specs/Lib.antt](../examples/04-15/native/scan/specs/Lib.antt)

```antt
from Prim.Native.Nat use ℕ, ◌+◌
from std.List use List, [], ◌∷◌
from std.Path use ◌≡◌, refl

abbrev pub total : List ℕ → ℕ
total [] = 0
total (cup ∷ tail) = cup + total tail

abbrev pub scan : ℕ → List ℕ → ℕ
scan start [] = start
scan start (cup ∷ tail) = scan (start + cup) tail

pub scan-eq : (orders : List ℕ) (start : ℕ) → scan start orders ≡ start + total orders
scan-eq [] start = omega
scan-eq (cup ∷ tail) start = omega (scan-eq tail (start + cup))

pub example-nine : scan 7 [ 1, 0, 1 ] ≡ 9
example-nine = refl
```

**随堂练习 5**　在这个证明里，谁提供关于尾列表的结论？

- A　一次固定输入求值
- B　对尾列表的递归证明
- C　打印函数

<details><summary>查看答案</summary>

B　omega 使用传入的递归结论处理算术。单个数值求值不提供任意列表的归纳假设。

</details>

## 6　哪一步还没连上　01:58

[原书 §3.4](https://firstpair.org/read/rattle-eats-rust/#carry-the-statement-into-antt)　[原书 §7.4](https://firstpair.org/read/rattle-eats-rust/#two-facts-that-the-equality-leaves-out)

把起点写成七，亲手走一遍。第一杯加一，咖啡保持，最后再加一。现在只换起点，改成二百五十四。自然数的答案变成二百五十六。

数学定理依旧成立，可一个字节装不下最后的答案。因此还要交代文字怎样编码，计数会不会溢出，以及遇到上限时怎么交接。

`7 → 8 → 8 → 9` → `254 + 2 = 256` → `256 > 255` → `输入编码 → 累加 → 导出`

原生 `opening` 只把这个固定算式连到规格。对任意自然数列表成立的是`scan-eq`，它不涉及有限字节如何存放 256。第 10 课再把一个真实循环和通用规格连起来。

[native/scan/src/main.rt](../examples/04-15/native/scan/src/main.rt)

```rattle
#[total]
fn opening() -> u8
    ensures { result ≡ specs.scan 7 [ 1, 0, 1 ] }
{
    7 + 1 + 0 + 1
}

#[unconfined]
fn main() {
    println!("{}", opening());
}
```

**随堂练习 6**　起点 254 再加两杯茶，哪条结论仍然成立？

- A　一定能导出 u8
- B　自然数和等于 256
- C　最后一次加法不需要检查

<details><summary>查看答案</summary>

B　自然数上的定理没有把结果限制在一个字节以内。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/06.ipynb) 或 [Python 脚本](lab/06.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。数学部分另用 Lean 4，参见[实测记录](../examples/04-15/math/%E6%9C%AC%E6%AC%A1%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。

原生工程　[scan](../examples/04-15/native/scan/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/06.py
lean math/Count.lean
python3 native/check.py --verbose scan
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/05/) · [第 07 课](https://ymf1234.github.io/ai-infra-labs/rattle/07/)
