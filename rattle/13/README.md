# Rattle 13 · 四个计数器一起加一

[第 13 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/13/) · [B 站 P13](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=13) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/13/lab/13.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](13.srt)

把同一笔加法放进标量和四条车道，比较回绕、拒绝、异常与证明义务。最后检查汇编和外部函数各自能保证什么。


## 1　又见第二百五十六杯　00:00

[指南 §1.5.8](https://firstpair.org/read/rattle-guide/#simd)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#simd)

横着摆四个一字节计数器，最左边的已经满了。现在给每一个都加一。这就是向量运算的直觉。一条指令的意思可以用多条车道各自做的事来理解。

右边三项都像预期那样多了一。最左边却从满杯变成了零。先别急着找编译器的毛病。第一个问题是，我们这次选的加法到底承诺了什么？

`255，254，1，0` → `1，1，1，1` → `0，255，2，1` → `255 ＋ 1 → 0`

本课选 `u8x4`。单条车道只装一个 0 至 255 的数字。先写出数学和 `[256,255,2,1]`，再逐项取模，第一项才会变成零。不能借此推断实际机器必定只用了一个指令。


**随堂练习 1**　为什么第二条车道不会被第一条的进位影响？

- A　整个向量是一个大整数
- B　每条车道独立计算
- C　第一条溢出后其余不计算

<details><summary>查看答案</summary>

B　逐项相加，车道之间没有连着传递的进位。

</details>

## 2　三种加一的要求　00:30

[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[指南 §1.5.8](https://firstpair.org/read/rattle-guide/#simd)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

在有证明的代码里，对单个字节做普通加一，得说明原数小于二百五十五。向量里的普通整数加法允许回绕。对这里的一字节车道，就是取除以二百五十六的余数。

换成严格加法，只要有一项越界就会触发恐慌。还有一种运算要求你预先证明没有任何车道溢出。别让方法名骗你省掉这个条件。

`u8  标量` → `u8x4  向量` → `strict_add` → `unchecked_add`

同样的输入，在普通标量加法中需要上界，在向量加法中得到回绕值。`strict_add` 可能引发 panic，`unchecked_add` 要求无溢出的依据。选择接口前先写下允许的边界效果。


**随堂练习 2**　只要一项越界就触发恐慌，应该读哪个操作的契约？

- A　向量普通加法
- B　strict_add
- C　splat

<details><summary>查看答案</summary>

B　严格加法、回绕加法和带证明前提的加法有不同语义。

</details>

## 3　用列表读懂四条车道　00:59

[指南 §1.5.8](https://firstpair.org/read/rattle-guide/#simd)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#simd)

打开配套工程，第一行把四个字节按顺序装进向量。第二步把一复制到所有位置，造出同样宽的另一个向量。

证明中把这两列上下对齐，每对数字各算一次，保留原来的顺序。我们写下的保证列出了四个结果。就算第一项正确，对调最后两项也通不过。

`u8x4::from_array` → `splat(1)` → `zip_with` → `result ≡ [0, 255, 2, 1]`

看 `next_four` 怎样声明四项的顺序，再看手写证明。`replicate` 把加数重复，`zip_with` 逐项组合。把契约第一项故意写错的记录在[证明复核](../examples/04-15/native/%E8%AF%81%E6%98%8E%E5%A4%8D%E6%A0%B8.txt)。

[native/lanes/src/main.rt](../examples/04-15/native/lanes/src/main.rt)

```rattle
use core::simd::prelude::*;

#[total]
fn next_four() -> u8x4
    ensures { result ≡ [ 0, 255, 2, 1 ] }
{
    let cups = u8x4::from_array([255, 254, 1, 0]);
    cups + u8x4::splat(1)
}

#[unconfined]
fn main() {
    let next = next_four();
    println!("{} {} {} {}", next[0], next[1], next[2], next[3]);
}
```
[native/lanes/proofs/Lib.antt](../examples/04-15/native/lanes/proofs/Lib.antt)

```antt
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

from Rattle.lanes.crate.needs use next_four-returns-goal
from Prim.Native.Nat use ◌+◌, ◌%◌
from std.List use zip_with
from native.List use replicate
from std.Path use ◌∙◌
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic

pub next_four-returns {𝓁} : next_four-returns-goal {𝓁}
unfolding zip_with replicate
next_four-returns known =
  known.add.ensures.value ∙ λ j.
  zip_with (λ x y. (x + y) % 256)
    (known.from_array-cups.ensures.value j) (known.splat.ensures.value j)
```

**随堂练习 3**　只证明第一项为零，能排除最后两项被交换吗？

- A　不能
- B　能，因为输入固定
- C　能，因为都是字节

<details><summary>查看答案</summary>

A　契约只约束写出来的内容，所以这里明确列出了全部结果。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/13/#experiment)　试把四个输入都调到 255，区分回绕值、保持旧值和报错。再改成四个 254。

## 4　如果收银台不许回绕　01:24

[指南 §1.5.8](https://firstpair.org/read/rattle-guide/#simd)　[原书 §6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#simd)

回到生意上。已满的柜台应该拒绝新订单，同时保持原来的销量。可以先做一次比较，得到一排标记，指出哪些位置已满。

这些位置保留旧值，还得留一份拒绝记录，方便调用者解释原因。其余位置才更新。这是改进需求，配套向量程序仍然演示普通回绕。

`x == 255` → `Mask` → `满位保留原数` → `其余位置加一`

如果某位置原来为 254，成功后是 255。若已经是 255，拒绝后也应保留 255。只看输出数字区分不了这两种情况，应同时交付每个位置的接受标记。这里是接口设计练习。


**随堂练习 4**　只看更新后的 255，为什么无法判断成交？

- A　255 总是表示成功
- B　255 一定表示拒绝
- C　原来 254 成功和原来 255 拒绝都可能得到 255

<details><summary>查看答案</summary>

C　状态和本次操作的结果要分开记录。

</details>

## 5　换一种运算再问一次　01:50

[指南 §1.5.8](https://firstpair.org/read/rattle-guide/#simd)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#simd)

车道数也有限制。它得是二的幂，而且最多六十四条。把加法换成整数除法，只要有一个除数为零，就可能使整个程序中止。

浮点车道又允许出现非数值结果。拿浮点结果做比较时要把这种情况算进去。读向量代码的办法是先查单条车道的规则，再确认每一个位置都满足业务要求。

`1，2，4，8，…，64` → `除数为 0` → `浮点 NaN` → `逐项核对`

再对照[官方向量参考](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#vectors)。例如移位量会按位宽取模，整数除法和余数操作都要小心零除数，向量比较得到掩码。不要把一条运算符的规则推到另一条上。


**随堂练习 5**　能把普通向量整数加法的回绕规则直接套到除以零上吗？

- A　不能，整数除零会恐慌
- B　能，结果是零
- C　能，忽略这一项即可

<details><summary>查看答案</summary>

A　操作不同，边界行为也不同。

</details>

## 6　跨出语言边界　02:18

[指南 §1.5.9](https://firstpair.org/read/rattle-guide/#other-features)　[指南 §1.6](https://firstpair.org/read/rattle-guide/#what-is-missing)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#other-features)

如果借用检查器给不出足够依据，标记不安全的地方还要在逻辑里说明安全性。指南里的汇编函数也有契约，里面的机器代码要对照契约验证。

调用外部函数时，情况变了。它的契约会被当成公理接纳。这时必须仔细核对外部承诺。原本覆盖可执行文件的定理，已经不适用于这个组合。

`unsafe` → `asm fn` → `外部函数` → `核对验证范围`

汇编函数见[官方汇编说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/logic/assembly/README.md)。调用外部实现时另读[外部函数的验证范围](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/abi/ffi/README.md#with-a-verdict)，检查 `NAME.verdict.axioms`。错误的公理足以让后续推理失去依据。


**随堂练习 6**　加入外部函数后，哪句话符合官方说明？

- A　外部实现也被自动证明
- B　要审查外部公理和缩小后的保证范围
- C　外部代码与汇编函数完全等价

<details><summary>查看答案</summary>

B　外部函数的契约作为公理进入推理，带外部代码的可执行文件不在同一定理覆盖内。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/13.ipynb) 或 [Python 脚本](lab/13.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[lanes](../examples/04-15/native/lanes/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/13.py
python3 native/check.py --verbose lanes
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/12/) · [第 14 课](https://ymf1234.github.io/ai-infra-labs/rattle/14/)
