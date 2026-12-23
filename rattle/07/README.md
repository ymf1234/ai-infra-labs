# Rattle 07 · 证明失败，先打开哪个文件？

[第 7 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/07/) · [B 站 P7](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=7) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/07/lab/07.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](07.srt)

跟着官方 max 例子读源码、规格和证明。故意交换返回值，顺着目标定位错误，再用 prove! 留下一条可复用的事实。


## 1　最小的工程地图　00:00

[指南 §1.1](https://firstpair.org/read/rattle-guide/#setting-up-a-crate)　[原书 §4.1](https://firstpair.org/read/rattle-eats-rust/#arrange-the-workbench)　[原书 §4.2](https://firstpair.org/read/rattle-eats-rust/#give-bazel-the-same-source)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#setting-up-a-crate)

两个班次要选出销量较大的那个数字。先看构建文件，确认我们正在检查哪一个包。再进源码目录，找到可执行的函数和写在上面的承诺。

契约里出现了一个叫做 larger 的名字，要到规格目录找它的数学含义。最后才轮到证明目录。这里解释实现为什么满足刚才读过的承诺。

`BUILD.bazel` → `src/main.rt` → `specs/Lib.antt` → `proofs/Lib.antt`

从官方源码树构建时，`BUILD.bazel` 决定目标名称和依赖。共享给其他包的证明还可放进 `lemmas/`。本课另用社区工具链复测，它直接读工程目录，不能替你检查 Bazel 规则。

[native/pick/BUILD.bazel](../examples/04-15/native/pick/BUILD.bazel)

```python
load("//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name = "pick",
    deps = ["//library/std"],
)
```

**随堂练习 1**　想查 larger 到底选了哪个数，先打开哪份文件？

- A　视频字幕
- B　specs/Lib.antt
- C　证明缓存

<details><summary>查看答案</summary>

B　规格文件定义了契约的词汇。读实现之前就可以审查这些词是否符合需求。

</details>

## 2　契约里的函数怎样读　00:27

[指南 §1.3](https://firstpair.org/read/rattle-guide/#contracts)　[原书 §4.3](https://firstpair.org/read/rattle-eats-rust/#run-the-experiment)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)

先别急着启动编译器。纸上写下二和五，答案应该是五。规格里的比较问，左边的自然数是否严格小于右边。

条件成立时取右边，否则取左边。两个数相等时，走的是后一支。契约把返回值和这个数学答案连起来。括号里这些规则不会在收银时再执行一遍。

`x = 2　y = 5` → `ltb x y` → `cond (ltb x y) y x` → `result ≡ specs.larger x y`

先看规格，再看代码。若把规格和实现同时写成取较小值，两边即使吻合也违反原先需求，所以留下 `max(2,5) = 5` 这条独立样例。

[native/pick/specs/Lib.antt](../examples/04-15/native/pick/specs/Lib.antt)

```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0
-- max and prove! adapted from GUIDE.md with a new driver and package.

from Prim.Native.Nat use ℕ
from native.Bool use ltb
from std.Bool use cond

abbrev pub larger : ℕ → ℕ → ℕ
larger x y = cond (ltb x y) y x
```
[native/pick/src/main.rt](../examples/04-15/native/pick/src/main.rt)

```rattle
// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// max and prove! adapted from GUIDE.md with a new driver and package.

#[total]
pub fn max(x: u8, y: u8) -> u8
    ensures { result ≡ specs.larger x y }
{
    if x < y { y } else { x }
}
```

**随堂练习 2**　为什么只用两个 5 测不了分支写反？

- A　相等时两支都执行
- B　交换之后还是同一个数
- C　相等会触发 panic

<details><summary>查看答案</summary>

B　两边数值相同，错误的取值也会碰巧对上。应再测一对不同的数。

</details>

## 3　把两个分支都交代清楚　00:54

[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)

编译器把待完成的任务整理成一份记录，里面有一个关于返回值的目标。证明收到的已知事实里，保留了这次比较走的是哪一个分支。

在小于的分支里，规格要右边，程序交出右边。在另一支里，左边至少一样大。两支分别交给策略，合起来才覆盖整个函数。

`needs.max-needs` → `known.if-x-y.branch` → `inl → x < y` → `inr → y ≤ x`

下面 `default_tactic` 给没有单独写出的任务提供默认策略，`returns` 单独分情况处理。`inl` 与 `inr` 记录两种可达分支。检查哪个条件让当前分支成立，再判断返回的变量对不对。

[native/pick/proofs/Lib.antt](../examples/04-15/native/pick/proofs/Lib.antt)

```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0
-- max and prove! adapted from GUIDE.md with a new driver and package.

from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.pick.crate.needs as needs
from std.Logic use inl, inr
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic

pub max {𝓁} : needs.max-needs {𝓁}
max = record {
  returns = λ known. elim known.if-x-y.branch [
    inl smaller ↦ grind_qf
  | inr other ↦ grind_qf
  ]
}
```

**随堂练习 3**　手写分支证明为什么要查看 branch？

- A　得到当前分支成立的事实
- B　改变运行时比较结果
- C　让函数执行两遍

<details><summary>查看答案</summary>

A　已知条件决定规格化简后应取哪一项。证明按路径推理，不会重新运行柜台程序。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/07/#experiment)　把最大值的两个分支返回值交换。先用相同的数试，再改成 2 和 5。

## 4　看出错位置再修　01:19

[原书 §4.4](https://firstpair.org/read/rattle-eats-rust/#read-the-first-failure)　[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)

试着把返回的两个变量对调。二小于五，比较本身仍然完全正确。程序却把较小的二交了出来。这个输入足以推翻契约。

这次应该看返回目标。另一些错误可能发生在调用处，或者算术操作上。暂时在证明里留一个问号，可以查看还缺哪些事实，最后必须把空洞补齐。

`2 < 5` → `实际 2，期望 5` → `goal returns` → `? → 待完成的目标`

板书用 2 和 5 手算。实际 `pickbad` 在 `max-ensures-as-written` 附近给出 `grind_qf` 失败，提示 0 和 2。把这个候选值代回代码才能确认它真能走到出错分支。策略失败本身也可能只是遗漏了需要的引理。


**随堂练习 4**　自动策略没能完成证明，下一步先做什么？

- A　立即删掉保证
- B　直接宣布定理为假
- C　定位目标，尝试构造满足前提的反例

<details><summary>查看答案</summary>

C　策略可能缺少事实，也可能面对真的错误。能具体重现反例时才有明确的修改依据。

</details>

## 5　两箱饮料各分一半　01:47

[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)

再换一道题。两箱各有二百五十五瓶，每箱都只取一半，零头留在原箱。每份最多一百二十七瓶，两份相加最多二百五十四。

把这条范围事实写在求和之前，后续证明就能引用它。这条事实帮助检查内部运算。调用者能依赖什么，还得看函数对外声明的保证。

`255 / 2 = 127` → `127 + 127 = 254` → `prove! { left + right < 256 }` → `known.prove`

分开取整和先合并再取整并不总相等。两箱各一瓶，例程得到 0，先合并则得到 1。把这个分歧写进测试，就知道 `ensures` 究竟要保护哪一条规则。

[native/pick/src/main.rt](../examples/04-15/native/pick/src/main.rt)

```rattle
#[total]
fn boxes(a: u8, b: u8) -> u8
    ensures { result ≡ a / 2 + b / 2 }
{
    let left = a / 2;
    let right = b / 2;
    prove! { left + right < 256 };
    left + right
}

#[unconfined]
fn main() {
    println!("max {}", max(2, 5));
    println!("tie {}", max(5, 5));
    println!("boxes {}", boxes(255, 255));
}
```

**随堂练习 5**　prove! 能直接给调用者增加一条返回保证吗？

- A　不能，要写进对外契约
- B　能，会自动生成 ensures
- C　能，会自动打印断言

<details><summary>查看答案</summary>

A　中间事实只在证明上下文中可用。对外的承诺由函数契约给出。

</details>

## 6　哪一次构建算数　02:14

[指南 §1.4.1](https://firstpair.org/read/rattle-guide/#axioms)　[指南 §1.1](https://firstpair.org/read/rattle-guide/#setting-up-a-crate)　[原书 §4.4](https://firstpair.org/read/rattle-eats-rust/#read-the-first-failure)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#axioms)

开发时可以只重查一个函数，这样定位更快。跳过证明也能很快看到输出，却没有获得经过检查的结论。

如果构建声明了公理，还要弄清楚哪些事实是直接假设的。收尾时回到完整的带证明构建，记录所用版本和假设，再把程序输出和预期对一遍。

`.dev → 局部迭代` → `--unproved → 跳过证明` → `axioms → 额外假设` → `证明检查 ＋ 输出比对`

开发时按函数缩小范围。交付前取消筛选，检查完整目标的证明配置及其公理。若外部契约没有被证明，逐条判断凭什么接受它。[官方证明说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)列出了默认策略、手写证明与公理的关系。


**随堂练习 6**　只运行了带筛选条件的开发目标，交付前还欠哪一步？

- A　把源码另存为 .rs
- B　完成正常的全包带证明构建
- C　仅保留终端最后一行

<details><summary>查看答案</summary>

B　增量检查用于缩短反馈时间。完整构建和假设清单才说明被检查的范围。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/07.ipynb) 或 [Python 脚本](lab/07.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[pick](../examples/04-15/native/pick/src/main.rt) · [pickbad](../examples/04-15/native/pickbad/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/07.py
python3 native/check.py --verbose pick pickbad
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/06/) · [第 08 课](https://ymf1234.github.io/ai-infra-labs/rattle/08/)
