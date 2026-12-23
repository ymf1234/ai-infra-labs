# Rattle 10 · 循环走到一半，凭什么相信它？

[第 10 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/10/) · [B 站 P10](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=10) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/10/lab/10.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](10.srt)

把小票从任意位置撕开，找出每一步都成立的等式。用官方阈值计数示例检验它，再故意删去一个上界。


## 1　两个计数器之间差一步　00:00

[原书 §7.1](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop)　[原书 §7.3](https://firstpair.org/read/rattle-eats-rust/#from-a-split-receipt-to-a-loop-invariant)

回到咖啡店。三笔订单，茶记一，咖啡记零，再来一杯茶。把小票撕成前后两段，连开头和末尾也算上，可以从四个位置撕。

只要没丢任何一笔，两段的茶杯数加起来，应该和整张小票一样。原书第七章把这个想法带进循环，让我们每次开始处理下一笔时都核对一次。

`1　0　1` → `0、1、2、3` → `已读 ＋ 未读` → `把撕口移到循环开头`

令 `A(xs)` 表示全表中严格大于阈值的项数。空表是 0，首项满足条件就加 1，其余交给尾部递归。它不需要知道可执行程序有没有迭代器。

[native/tally/specs/Lib.antt](../examples/04-15/native/tally/specs/Lib.antt)

```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0
-- Loop example adapted from REFERENCE.md with a new driver and package.

from Prim.Native.Nat use ℕ, ◌+◌
from std.List use List, [], ◌∷◌
from native.Bool use ltb
from std.Bool use cond

abbrev pub above : ℕ → List ℕ → ℕ
above _ [] = 0
above threshold (drink ∷ tail) = cond (ltb threshold drink) 1 0 + above threshold tail
```

**随堂练习 1**　三笔订单有几个切分位置？

- A　2
- B　4
- C　3

<details><summary>查看答案</summary>

B　切点可以出现在读过零、一、二、三项之后。空前缀和空后缀都要算。

</details>

## 2　写出每一步都成立的等式　00:27

[原书 §7.3](https://firstpair.org/read/rattle-eats-rust/#from-a-split-receipt-to-a-loop-invariant)　[官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)

还没读时，计数器是零，剩余订单里还有两杯茶。读掉第一杯茶，计数加一，后面的茶数减少一。

读掉咖啡，两边的茶数都没变，但剩余订单确实少了一笔。读完最后一笔，未读部分为空。等式右边的总数，终于就是计数器本身。

`0 + 2 = 2` → `1 + 1 = 2` → `1 + 1 = 2` → `2 + 0 = 2`

对 `[1,0,1]`，阈值为 0。四个切点的“已记、剩余贡献、剩余长度”分别是 `(0,2,3)`、`(1,1,2)`、`(1,1,1)` 和 `(2,0,0)`。前两列相加总是 2，最后一列每次减一。


**随堂练习 2**　读完中间的咖啡，哪个量一定减少？

- A　未读茶数
- B　未读订单长度
- C　已读茶数

<details><summary>查看答案</summary>

B　咖啡不会改变茶数，但迭代器确实前进了一步。

</details>

## 3　从茶的编码推广到阈值　00:51

[原书 §7.3](https://firstpair.org/read/rattle-eats-rust/#from-a-split-receipt-to-a-loop-invariant)　[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs)

官方参考手册的循环例子统计有多少读数严格大于阈值。把阈值设为零，就可以数茶。数学定义每次取出表头，超过阈值就贡献一，否则贡献零。

实际程序做一次遍历，遇到超过阈值的数才更新计数器。在证明文件里，把当前计数加上剩余列表的数学答案，和原始总数联系起来。

`limit = 0` → `above → 数学规格` → `for → 实际计数` → `count + above(rest)`

`count_above` 允许任意阈值。用 `[2,1,1,3]` 和阈值 1 测，只有 2 和 3 合格。若只测全是茶的输入，多写一个等号的错误就躲过去了。

[native/tally/src/main.rt](../examples/04-15/native/tally/src/main.rt)

```rattle
// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Loop example adapted from REFERENCE.md with a new driver and package.

#[total]
fn count_above(readings: &[u32], limit: u32) -> usize
    ensures { result ≡ specs.above limit readings.now }
{
    let mut count = 0;
    for &x in readings {
        if x > limit {
            count += 1;
        }
    }
    count
}

#[unconfined]
fn main() {
    println!("empty {}", count_above(&[], 0));
    println!("tea {}", count_above(&[1, 0, 1], 0));
    println!("above 1 {}", count_above(&[2, 1, 1, 3], 1));
}
```

**随堂练习 3**　阈值是 1，输入是二、一、一、三，严格超过阈值的有几项？

- A　2 项
- B　3 项
- C　4 项

<details><summary>查看答案</summary>

A　二和三超过一，两个恰好等于一的读数不应计入。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/10/#experiment)　阈值设为 0，把切点移过中间那杯咖啡。对比多写一个等号后，哪一行最早对不上。

## 4　等式之外还缺一条上界　01:19

[原书 §7.4](https://firstpair.org/read/rattle-eats-rust/#two-facts-that-the-equality-leaves-out)　[官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)

假设已经看过两笔，最多只能数到两杯茶。一般地，命中次数不会超过已读项目数。

把未读长度加到两边，就得到了证明文件里的第二个条件。只要还有下一项，计数就严格小于原长度。这让机器上的加一有了空间。

`已读 p 项` → `count ≤ p` → `count + 剩余长度 ≤ 总长度` → `还有下一项 → 还能加一`

第一行关系保住答案，第二行关系保护计数器。循环还有元素时，剩余长度至少为 1，因此 `count + 1` 不会超过原长度。移除第二行，`thin` 在 `overflow_add-count` 处受阻。

[native/tally/proofs/Invariants.antt](../examples/04-15/native/tally/proofs/Invariants.antt)

```antt
-- Copyright 2026 Anthropic PBC
-- SPDX-License-Identifier: Apache-2.0
-- Loop example adapted from REFERENCE.md with a new driver and package.

from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where

from Rattle.tally.crate.given use count_above-given
from Rattle.tally.specs use above
from Prim.Native.Nat use ◌+◌, ◌≤◌
from native.List use length
from std.Path use ◌≡◌

abbrev pub count_above {𝓁} : count_above-given {𝓁, _}
count_above = record {
  loop-x = λ now.
    (now.count + above now.limit now.x-iterator ≡ above now.limit now.readings.now)
    × (now.count + length now.x-iterator ≤ length now.readings.now);
}
```

**随堂练习 4**　只保留统计等式，删掉已读上界，课堂示例剩下什么证明困难？

- A　找不到源码
- B　打印顺序错误
- C　加一不溢出

<details><summary>查看答案</summary>

C　等式可以解释答案。当前策略还需要简单的长度界来证明加法安全。

</details>

## 5　咖啡不会让茶变少　01:41

[原书 §7.4](https://firstpair.org/read/rattle-eats-rust/#two-facts-that-the-equality-leaves-out)　[官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)

如果想证明循环能结束，拿剩余的茶杯数当尺子，行不行？一旦读到咖啡，剩余的茶杯数纹丝不动，就不能保证每一步都严格下降。

未读长度却会从三依次降到零，不管读到什么饮料都成立。这种有限切片遍历，官方示例不用再手写下降量。自己控制循环时要重新检查。

`还剩两杯茶？` → `遇到咖啡 → 不变` → `3 → 2 → 1 → 0` → `切片迭代器`

把“未读茶数”当终止度量，读到咖啡时它不变。未读元素个数却每轮严格减少，到 0 时循环结束，第一行等式正好化简成返回保证。这里分析的是有限切片的迭代过程。


**随堂练习 5**　在每轮恰好消费一项的循环里，哪个自然数适合作下降量？

- A　还没读的项目数
- B　已经卖出的茶数
- C　未读茶数

<details><summary>查看答案</summary>

A　需要每一步都严格减小而且有下界。读取非茶时，茶数不能提供这个保证。

</details>

## 6　让两种错误各自现形　02:08

[原书 §7.2](https://firstpair.org/read/rattle-eats-rust/#a-test-that-breaks-a-plausible-repair)　[原书 §7.4](https://firstpair.org/read/rattle-eats-rust/#two-facts-that-the-equality-leaves-out)　[官方参考 · A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)

先把严格大于偷偷改成大于等于，保留原来的数学定义。只放一杯咖啡，程序多记一笔。这次坏掉的是循环对统计等式的保持。

恢复比较符号，再只删掉长度上界，剩下的是加法能不能安全执行的问题。最后别忘了，证明针对数字切片。怎样把饮料名转换成数字，仍然需要单独检查。

`> 改成 ≥` → `[0]，阈值 0` → `删掉长度上界` → `文字 → 数字`

拿 `[0]` 推一步。进入循环时预期总数是 0，多写等号使本轮计数变成 1，尾巴已空，原等式无法保持。`tallybad` 报 `loop-x-preserved`。保留两种拒绝记录，区分逻辑算错和范围依据不足。


**随堂练习 6**　拿什么单项输入能抓出阈值 0 下多写的等号？

- A　[1]
- B　[0]
- C　空切片

<details><summary>查看答案</summary>

B　恰好卡在阈值上，两种判断才会给出不同结果。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/10.ipynb) 或 [Python 脚本](lab/10.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[tally](../examples/04-15/native/tally/src/main.rt) · [tallybad](../examples/04-15/native/tallybad/src/main.rt) · [thin](../examples/04-15/native/thin/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/10.py
python3 native/check.py --verbose tally tallybad thin
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/09/) · [第 11 课](https://ymf1234.github.io/ai-infra-labs/rattle/11/)
