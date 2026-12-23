# Rattle 15 · 毕业项目：一次接两杯，接不接？

[第 15 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/15/) · [B 站 P15](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=15) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/15/lab/15.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](15.srt)

把单杯柜台扩成批量接口，写出三个分支，穷举两个字节的全部组合，最后给接班的人留一份可复核的记录。


## 1　接班前最后一个改动　00:00

[原书 §6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input)　[原书 §9.5](https://firstpair.org/read/rattle-eats-rust/#a-receipt-for-your-own-build)

店里来了两杯一单的新需求。已有二百五十三杯，再接两杯，刚好到上限。如果已经卖出二百五十四杯，新单只装得下一半。我们约定整单退回，原数不变。

还有一个常被漏掉的选择。零杯的单子到底算不算成功？本课约定拒绝。所以要一起交还两个结果。这单接没接，以及最新的累计值。

`253 ＋ 2 → 255` → `254 ＋ 2 → 254` → `7 ＋ 0 → 7` → `(bool, u8)`

原书第 9 章讨论出处和复现。下面的批量接口是本课程在第 6 章单杯例子上设计的毕业题。先约定整单接收、零杯拒绝、拒绝时旧数不变。把这三条写清，才能决定测试的答案。


**随堂练习 1**　剩一个名额，对方要两杯，本课要求什么？

- A　拒绝整单，计数不变
- B　尽可能接一杯
- C　先接受，之后回绕

<details><summary>查看答案</summary>

A　整单接收是本课选定的业务规则，需要写进契约。

</details>

## 2　三条保证覆盖所有输入　00:30

[原书 §6.1](https://firstpair.org/read/rattle-eats-rust/#contract-the-step)　[原书 §6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input)　[原书 §9.5](https://firstpair.org/read/rattle-eats-rust/#a-receipt-for-your-own-build)

第一条把零杯单单独列出。拒绝它，同时不得改动旧账。第二条管超限。如果数学上的和超过二百五十五，也要拒绝并原样返回。

第三条要求正数订单在容量足够时一定成功，而且新数正好是两数之和。倘若漏写第三条，一个永远说不的柜台反倒能通过前两条检查。

`empty` → `full` → `accept` → `总是拒绝？`

划分时先看 `n = 0`。由于 `current ≤ 255`，这一行绝不会同时超限。其余都是正数单，它们的和要么超限，要么没有超限，因此没有第四种情况。

[native/shift/src/main.rt](../examples/04-15/native/shift/src/main.rt)

```rattle
#[total]
fn add_batch(current: u8, n: u8) -> (bool, u8)
    ensures empty { n ≡ 0 → result ≡ (false, current) }
    ensures full { 255 < current + n → result ≡ (false, current) }
    ensures accept { 0 < n → current + n ≤ 255 → result ≡ (true, current + n) }
{
    if n == 0 {
        (false, current)
    } else if n > 255 - current {
        (false, current)
    } else {
        (true, current + n)
    }
}
```

**随堂练习 2**　哪条约束能抓住一直拒绝所有订单的实现？

- A　empty
- B　full
- C　accept

<details><summary>查看答案</summary>

C　例如当前七杯再来两杯，正确答案必须是成功并得到九。

</details>

## 3　先算还剩多少　00:58

[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[原书 §6.4](https://firstpair.org/read/rattle-eats-rust/#break-the-promise-on-purpose)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#operators-need-proofs)

契约中的数学加法可以得到五百一十，程序里的字节却容不下这个值。所以先用上限减去旧数。旧数本来就是一个字节，这一步不会减到负数。

请求超过余量，直接退回。刚好等于余量时要留下来继续处理。走到最后一个分支，两个数加起来一定放得下。这时才执行字节加法。

`current ≤ 255` → `255 − current` → `n > 余量` → `current ＋ n`

反例取 `(253, 2)`。若把 `>` 换成 `>=`，会拒绝这张刚好填满的订单。诊断见[证明复核](../examples/04-15/native/%E8%AF%81%E6%98%8E%E5%A4%8D%E6%A0%B8.txt)。再用下列五种输入检查零杯、普通、刚好、差一杯和已满。

[native/shift/src/main.rt](../examples/04-15/native/shift/src/main.rt)

```rattle
#[unconfined]
fn show(current: u8, n: u8) {
    let (ok, after) = add_batch(current, n);
    if ok {
        println!("{} + {} accepted {}", current, n, after);
    } else {
        println!("{} + {} rejected {}", current, n, after);
    }
}

#[unconfined]
fn main() {
    show(7, 0);
    show(7, 2);
    show(253, 2);
    show(254, 2);
    show(255, 1);
}
```

**随堂练习 3**　把超过余量误写成大于等于，哪组输入能立即发现？

- A　253 和 2
- B　254 和 2
- C　7 和 0

<details><summary>查看答案</summary>

A　刚好装满也是成功，等号必须留给接收分支。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/15/#experiment)　把比较符换成大于等于或试着永远拒绝，穷举所有输入。再把上限改到 200，检查交接时已超额的情况。

## 4　六万多组都能试一遍　01:26

[原书 §9.4](https://firstpair.org/read/rattle-eats-rust/#reproduce-the-checks)　[原书 §9.5](https://firstpair.org/read/rattle-eats-rust/#a-receipt-for-your-own-build)

两个输入各有二百五十六种可能。范围这么小，干脆全部试一遍。保留原来的业务函数，换一个遍历入口。每一行都用更宽的整数算法独立核对。

已有零杯，能接二百五十五种正数单。已有一杯，能接二百五十四种，一直加到零种。总数扣除这些成功组合，剩下的都是拒绝。还要逐条检查旧账有没有被改掉。

`256 × 256` → `65,536 次对照` → `32,640 接受` → `32,896 拒绝`

对每个旧值 `c`，可接受的正整数请求有 `255 − c` 个。把 255 加到 0 得 `255 × 256 / 2 = 32,640`。另一条独立检查用 Python 的数学和判断接单，再逐行核对 Rattle 的两个返回字段。运行[遍历脚本](../examples/04-15/native/check.py)时临时替换的是入口，五笔样例的可执行文件并没有被当作遍历程序。


**随堂练习 4**　只比较成功总数相同，可能漏掉什么？

- A　所有输入都未执行
- B　一笔错接与一笔错拒互相抵消
- C　字节取值范围发生变化

<details><summary>查看答案</summary>

B　汇总数相等不能保证每一对输入的布尔值和新计数都对。

</details>

## 5　怎样把结果留给接班人　01:57

[原书 §9.1](https://firstpair.org/read/rattle-eats-rust/#the-people-behind-these-pages)　[原书 §9.2](https://firstpair.org/read/rattle-eats-rust/#rattle-antt-and-the-machine)　[原书 §9.3](https://firstpair.org/read/rattle-eats-rust/#rust-and-lean)　[原书 §9.4](https://firstpair.org/read/rattle-eats-rust/#reproduce-the-checks)　[指南 §1.7](https://firstpair.org/read/rattle-guide/#source-and-license)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#source-and-license)

先记下官方项目和书的作者、版本与章节，再标出哪些需求是我们在课堂上新加的。接下来写清工具、命令、输入和返回值。不同语言做的检查要分别保存。

保留一个应该失败的程序。让接班人知道，这套检查真能抓住一个具体错误。最后注明实际运行环境、依赖的公理和没有覆盖的环节。换一台机器时就知道先看哪里。

`上游与改编` → `工具与输入` → `失败也要留下` → `环境与假设`

按原书的顺序给出交接记录。作者和项目见[资料对照](https://ymf1234.github.io/ai-infra-labs/rattle/#sources)，工具及版本见[实测说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)，边界样例和返回值见[原生记录](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。复查教程示例与复查课堂代码是两项工作，详见下方说明。


**随堂练习 5**　为什么交接时还要保留一个故意写错的程序？

- A　把它放进正式柜台
- B　检验对应检查是否真的生效
- C　用失败次数估计速度

<details><summary>查看答案</summary>

B　失败必须符合预期原因，缺文件或命令找不到都不算这个反例通过。

</details>

## 6　从一张单走到独立验收　02:30

[原书 §8.5](https://firstpair.org/read/rattle-eats-rust/#close-the-till)　[原书 §9.5](https://firstpair.org/read/rattle-eats-rust/#a-receipt-for-your-own-build)　[指南 §1.6](https://firstpair.org/read/rattle-guide/#what-is-missing)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)

最后给你一道迁移题。明天店长把当日上限从二百五十五改成两百。交接时却已经卖出两百零一杯。如果直接照旧拿上限减旧数，会发生什么？

先决定怎样处理这种旧账，再写保护分支。随后修改契约和对照算法，重跑所有字节组合。能从一个新需求找到一条旧假设，拿反例检验改动，再留下复现记录，就是这门课的毕业任务。

`规则改为上限 200` → `current = 201` → `先处理异常旧账` → `重新验收`

**迁移题答案**　先处理 `current > 200` 或 `n = 0`，原样拒绝。再检查 `n > 200 − current`。否则接单并相加。新规则允许 `200 × 201 / 2 = 20,100` 组，其余 45,436 组拒绝。若继续划分互斥契约，超额旧账必须单列或限定各条的前提。网页提供该扩展的模拟，原生工程保留上限 255。把交班起点设为 250，按顺序请求 4、2、0、1，应该只接第 1、4 笔，最终总数为 255。


**随堂练习 6**　新上限变成 200 时，先检查什么才能安全执行 200 − current？

- A　n 是偶数
- B　current 不大于 200
- C　n 比 255 小

<details><summary>查看答案</summary>

B　原来的 u8 上界只保证不超过 255。需要先处理旧值已经超过新上限的情况。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/15.ipynb) 或 [Python 脚本](lab/15.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[shift](../examples/04-15/native/shift/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

书中 §9.4 的复现路径从[教材仓库](https://github.com/firstpair/rattle-eats-rust/tree/bdf289b724336f280b7901b53fe7d51fa0dd3664)根目录的 `scripts/check.sh` 开始，另做第 3 章的 AnTT 检查。这里的命令只针对课堂改编工程。上游样例另见[第 2–3 课核查](https://ymf1234.github.io/ai-infra-labs/rattle/examples/02-03/checks.html)。

```bash
python3 lab/15.py
python3 native/check.py --sweep shift
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/14/) · [全课目录](https://ymf1234.github.io/ai-infra-labs/rattle/)
