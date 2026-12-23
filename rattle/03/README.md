# Rattle 第 3 课 · 第 256 杯，收银机该怎么答？

[第 3 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/03/) · [B 站 P3](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=3) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/03/lab/quota.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/02-03/practice.zip)

[回到全课目录](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](03.srt) · [笔记本](lab/quota.ipynb)

## 计数已经是 254，连续接两单

本课跟着 Alexy Khrabrov 的 [《Rattle Eats Rust》第 6 章](https://firstpair.org/read/rattle-eats-rust/#6-the-256th-cup) 做实验。第 2 课在整张小票上数茶，用的是 `usize`。这次把任务缩到接单的那一刻，特意选一个只装得下 0 到 255 的计数器。先不管字符串和打印机。

| 顾客 | 按键前 | 接单函数的回答 | 收银机保存 |
|---|---:|---|---:|
| 第一位 | 254 | `Some(255)`，接单成功 | 255 |
| 第二位 | 255 | `None`，已满 | 255 |

**试着遮住最后一列。** 只知道第二次返回 `None`，能推出屏幕还显示 255 吗？得看收银机怎么处理这个结果。我们先把函数写对，再去核对调用者。

原书把这件事拆成三层。你可以先看 [§6.1](https://firstpair.org/read/rattle-eats-rust/#contract-the-step) 的 `next`，再看 [§6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input) 的 `admit`，最后看 [§6.3](https://firstpair.org/read/rattle-eats-rust/#wire-a-rust-caller-to-the-native-library) 的柜台。为了让每次改动只涉及一个文件，课堂版把三层放到同一个 `main.rt` 里。书中的跨包设置单独说明。

**随堂练习 1**　测试拒绝第 256 杯，应该传入哪个值？

- A　254
- B　255
- C　256

<details><summary>查看答案</summary>

B　参数是已经卖出的杯数。

</details>

## 同一个 n + 1，为什么要写两次？

[《The Rattle Guide》§1.3](https://firstpair.org/read/rattle-guide/#contracts) 讲契约里的数学值，[§1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs) 列出原生算术操作需要证明的条件。把它们放在一起读，下面两处加法就各有用处。


```rattle
#[total]
fn next(n: u8) -> u8
    requires space { n < 255 }
    ensures step { result ≡ n + 1 }
{
    n + 1
}
```


- **调用前**，`requires space` 把 `n < 255` 交给调用者证明。这个条件不会在运行时自动弹出错误提示。
- **执行时**，字节加法必须放得下。由 `n < 255` 得 `n ≤ 254`，所以 `n + 1 ≤ 255`。去掉前提，输入 255 就成了障碍。
- **返回时**，`ensures step` 要求结果的数学值等于自然数 `n + 1`。如果有人把函数体改为原样返回 `n`，它从不溢出，却没有完成加一。
- **终止性**，`#[total]` 要求无 panic，并在没有线程饥饿的假设下终止。它不会替机器预留栈空间。参看 [Anthropic 的契约说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)。

小练习。假设整个程序只写了一次 `next(254)`，能否删除 `requires`？不能。验证函数体时，编译器要考虑声明允许的每个输入。验证调用时，它才看这一次传的 254。

**随堂练习 2**　为什么函数体必须在 n 为 255 时避免普通的 n + 1？

- A　自然数不能表示 256
- B　机器会自动保留原值
- C　结果放不进 u8

<details><summary>查看答案</summary>

C　数学有答案，字节却没有对应的值。

</details>

## 让每个字节都有一个明确的答复

现在写柜台入口 `admit`。它没有给调用者加额外限制，任何 `u8` 都能问一次。返回类型 `Option<u8>` 可以表达“带一个数的成功”和“没有新数字”两种情况。


```rattle
#[total]
fn admit(n: u8) -> Option<u8>
    ensures room { n < 255 → result ≡ Some (n + 1) }
    ensures full { n ≡ 255 → result ≡ None }
{
    if n < 255 {
        Some(next(n))
    } else {
        None
    }
}
```


把 `→` 读作“如果左边成立，就要满足右边”。`room` 和 `full` 是两条保证的名字。注意 `Some (n + 1)` 是 AnTT 里的函数应用，`Some(next(n))` 是运行时构造值。前者描述答案，后者算出答案。

| 当前 n | 哪条保证生效 | 这一支可以交付什么 |
|---|---|---|
| 0 … 254 | `room` | 一个 `Some`，里面恰好是 n 加一 |
| 255 | `full` | 只能是 `None` |

**原书先判断满额。** [§6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input) 在另一支调用 `next`。走到那里只知道 `n ≠ 255`，还得借用 `u8` 的上界 `n ≤ 255`，合起来就有 `n < 255`。打开 [guard](../examples/02-03/native/guard/src/main.rt) 和 [cups](../examples/02-03/native/cups/src/main.rt) 对照。课堂版先问有没有空间，把调用所需的事实直接写在条件上。

换成更宽的输入会怎样？如果改成 `u16`，却仍把 255 当上限，那么 256 既不小于 255，也不等于 255。两条保证都没覆盖它。扩大类型时，先重新检查分支是否覆盖全部输入。

**随堂练习 3**　若只知道 n ≠ 255，还需要什么才能推出 n < 255？

- A　n ≤ 255
- B　n ≥ 0
- C　n 是偶数

<details><summary>查看答案</summary>

A　字节类型给出上界，分支排除了等号。

</details>

## 同一段错误代码，切换一条保证

按照 [§6.4](https://firstpair.org/read/rattle-eats-rust/#break-the-promise-on-purpose) 故意破坏满额分支。把 `None` 改成 `Some(0)`，其他地方不动。注意这条路径**根本没执行加法**。看到 0 就断定发生了溢出，会查错地方。

[打开网页实验 · 切换满额条款](https://ymf1234.github.io/ai-infra-labs/rattle/03/#experiment)

1. 选「满额返回零」，输入 255。保留两条保证，找出失败的那一条。
2. 仍然输入 255，只去掉 `full`。现在 `room` 的前提是假，它没有要求这一次返回任何特定值。错误没有消失。
3. 保持这份弱契约，遍历 256 种输入。对比契约与接单规则两栏。再换成「有位不加一」，观察漏掉另一条要求会造成多大影响。

原书先破坏实现，再恢复实现、删条款思考影响。课堂版增加了交叉实验，把错误实现留在原处，只删一行契约。这样能清楚看到是哪一句话挡住了哪一种错误。

| 实现 | 满足 room | 满足 full | 两条都满足 |
|---|---:|---:|---:|
| 按规则接单 | 256 | 256 | 256 |
| 已满却返回 `Some(0)` | 256 | 255 | 255 |
| 有位却返回 `Some(n)` | 1 | 256 | 1 |

表中统计每一条**蕴含式为真**的输入数，包含左边不成立的情况。例如 `full` 在 0 到 254 上自动成立，在 255 才实际限制结果。完整规则在全部 256 个输入上都规定了唯一的正确答复。

**随堂练习 4**　删掉 full，错误实现为什么能在 255 满足 room？

- A　Some(0) 等于 None
- B　room 的前提在 255 不成立
- C　编译器自动改写成拒绝

<details><summary>查看答案</summary>

B　蕴含式的前提为假，它没有限制此时的返回值。

</details>

## 接单答对了，屏幕还会错吗？

读原书 [§6.3](https://firstpair.org/read/rattle-eats-rust/#wire-a-rust-caller-to-the-native-library) 时先找出谁存了新数。书中 `quota` 提供原生 Rattle 库，`till` 是 Rust 方言的入口。另有一条给 Rust 编译器的对照路线，借助 `checked_add` 做替代实现。两条路线用的库不同。

下面是课堂版的柜台。它把保存后的数字返回给下一位顾客，特意多打一行 `saved`。这样不看源代码也能核对第二次操作后留下的值。


```rattle
#[unconfined]
fn order(before: u8) -> u8 {
    match admit(before) {
        None => {
            println!("full {}", before);
            before
        }
        Some(after) => {
            println!("accepted {}", after);
            after
        }
    }
}

#[unconfined]
fn main() {
    let first = order(254);
    let second = order(first);
    println!("saved {}", second);
}
```


[打开网页实验 · 连续接单](https://ymf1234.github.io/ai-infra-labs/rattle/03/#till)

**为什么还要看 `order`？** `admit` 的两条契约约束了返回的选项。打印哪个词、把什么值留给下一次调用，由 `order` 决定。把 `None` 分支最后的 `before` 改成 0，接单函数的契约仍然原封不动，最后保存的杯数却变成了 0。我们把这个漏洞留给网页实验单独演示。

**随堂练习 5**　admit 已经正确，拒绝之后存哪一个数由谁决定？

- A　打印字符的字体
- B　返回类型 Option
- C　调用者 order

<details><summary>查看答案</summary>

C　处理 None 的分支要主动保留旧值。

</details>

## 三种报错，分别回到哪一行？

解压后进入 `Rattle进阶`。浏览器能直接完成前面两个实验。复现编译检查请先按[安装说明](../examples/02-03/native/README.md)配置环境。这里用社区包装器显式打开证明，运行课堂版正例。

```bash
rattle-run --proved native/cups
rattle-run --proved native/guard
rattle-run --proved native/gap
```

接下来逐条运行。前三条分别暴露算术、调用、返回问题。第四条把尚有余地时的返回值写错。它们刻意保留失败，方便对照[实际诊断](../examples/02-03/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。

```bash
rattle-run --proved native/unchecked
rattle-run --proved native/forbidden
rattle-run --proved native/reset
rattle-run --proved native/stuck
```

### 从真实诊断里找证据

| 版本 | 实测结果 | 如何定位 |
|---|---|---|
| `unchecked` | 拒绝，`overflow_add-result` | 缺少输入上界，255 加一超出字节 |
| `forbidden` | 拒绝，`println!next-requires-clause-space` | 打印前调用了 `next(255)` |
| `reset` | 拒绝，`returns-clause-full` | 255 时给了 `Some(0)` |
| `stuck` | 拒绝，`returns-clause-room` | 试 0，应得 `Some(1)`，实际给了 `Some(0)` |

在 `reset` 的诊断中，先找 `goal returns-clause-full`。同一行后面的目标是 `n ≡ 255 → result ≡ None`。再往下，策略给出了 `known.args.n` 为 255，结果为 `std.Option.some 0`。读到这里就可以回到满额分支。它和我们手算的反例一致。

**只删掉 full，再编译。** [gap](../examples/02-03/native/gap/src/main.rt) 通过检查，依次输出 `accepted 255`、`accepted 0`、`saved 0`。恢复条款并把分支修成 `None` 后，`cups` 和 `guard` 都输出 `accepted 255`、`full 255`、`saved 255`。

想检查每一项，可运行 `rattle-run --proved native/sweep`。它把正确版本的 256 个输入和答复逐项打印。[check.py](../examples/02-03/native/check.py) 另外比对这些输出，并按上表检查四个反例的目标名称。预期的最后两行是 `254 -> 255` 和 `255 -> full`。


遇到未解决目标，先找能使前提成立、结论为假的输入。有这样的输入，就修正实现或核对需求。如果找不到，可能需要补充证明。自动策略没做完，单凭这一点不能断定程序有错。[官方 Proofs](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#proofs) 说明了如何看已知事实和待证目标。

**随堂练习 6**　能用哪一个合法输入识别“有位却返回原数”的错误？

- A　0
- B　255
- C　256

<details><summary>查看答案</summary>

A　应为 Some(1)，却得到 Some(0)。

</details>

## 动手修复第 255 杯

运行 [Python 模型](lab/quota.py) 或打开 [quota.ipynb](lab/quota.ipynb)。最后一格故意把 254 也当成已满。只改判断条件，让 254 成功、255 拒绝。最后比较全部 256 个输入。

```bash
python3 lab/quota.py
```

<details><summary>完成后再打开参考答案</summary>

把 `if n >= 254` 改成 `if n == 255`。在有效的字节输入上，`n >= 255` 也可以。第一位应得到 `Some(255)`，再试一次应得到 `None`，最终保存 255。单测 255 抓不到提前关门的错误，必须把 254 也留下。

</details>

- 原书的 [quota 源码](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/quota/src/lib.rt) 和 [till 源码](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/till/src/main.rs) 可与课堂文件并排看。[复核记录](../examples/02-03/checks.md) 标明哪些文件按原样运行、哪些调整了包结构。
- [官方参考手册](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#contracts) 解释契约边界。[研究预览说明](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) 提醒读者不要用于部署或验证不受信任的代码。

[回看第 2 课 · 找出漏单](https://ymf1234.github.io/ai-infra-labs/rattle/02/)　|　[返回全课目录](https://ymf1234.github.io/ai-infra-labs/rattle/)
