# Rattle 第 2 课 · 小票上有两杯茶，怎么只算了一杯？

[第 2 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/02/) · [B 站 P2](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=2) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/02/lab/counter.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/02-03/practice.zip)

[回到全课目录](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](02.srt) · [笔记本](lab/counter.ipynb)

## 先写答案，再写循环

**这一课跟着 Alexy Khrabrov 的《Rattle Eats Rust》做咖啡店实验。** [第 2 章](https://firstpair.org/read/rattle-eats-rust/#2-the-rust-developer-takes-the-first-shift)教你把计算从打印中拆出来，[第 4 章](https://firstpair.org/read/rattle-eats-rust/#4-one-file-two-compilers)把同一个文件交给两个编译器。最后借用 [§7.1–7.2](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop) 的办法，试着推翻自己的修复。

打烊前有三笔订单。先用手指划过 `["tea", "coffee", "tea"]`。查 `"tea"` 得 2，查 `"milk"` 得 0。现在让收银机只打印第一个答案。假如你只看到一个 2，能确认它数对了吗？

先定规则。**给定一排字符串和一个目标词，返回整项与目标完全相等的次数。** 顺序不影响总数，重复项要分别计入。不要在这个函数里读文件、分词或打印。这样即使收银机坏了，拿纸条也能算出答案。

| 输入 | 查询 | 应得 | 这行能检查什么 |
|---|---|---:|---|
| `[]` | `"tea"` | 0 | 一次都不进入循环 |
| `["coffee"]` | `"tea"` | 0 | 进了一次，没有命中 |
| `["tea"]` | `"tea"` | 1 | 唯一一项也是最后一项 |
| `["", "tea", ""]` | `""` | 2 | 空字符串依然占一项 |

**随堂练习 1**　查茶时，哪种情形能单独检查循环一次也不进入的路径？

- A　只有咖啡
- B　空小票
- C　只有一项空字符串

<details><summary>查看答案</summary>

B　空切片没有元素，第一次循环就不会发生。

</details>

## 对照官方例题，为什么 1 和 3 都可能对？

翻到 [《The Rattle Guide》§1.2](https://firstpair.org/read/rattle-guide/#starting-without-proofs)，再看 [Anthropic 的词频程序](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/first_programs/word_frequency/src/main.rt)。那里演示的 `normalize` 会保留字母，再转成小写。[另一本书的 §2.4](https://firstpair.org/read/rattle-eats-rust/#move-one-boundary-at-a-time) 刻意保留原样。

把同一组 `["Tea", "tea!", "tea"]` 交给两条规则，查询词固定为小写 `tea`。第一条规则只数最后一项。第二条会把首字母改小写、删掉感叹号，三项都匹配。两份程序回答了两个不同的问题。

[打开网页实验 · 比较两种匹配规则](https://ymf1234.github.io/ai-infra-labs/rattle/02/#normalize)

下面是把官方示例拆开写的课堂版。先建空字符串，再逐个查看字符，保留符合条件的字符，最后转小写。我们直接向它传三个已经分好的词，没有复刻原程序的文件读取、分词或报表。


```rattle
#![dialect(Rust)]

fn label(s: &str) -> String {
    let mut out = String::new();
    for ch in s.chars() {
        if ch.is_alphabetic() {
            out.push(ch);
        }
    }
    out.to_lowercase()
}

fn main() {
    let orders = ["Tea", "tea!", "tea"];
    let mut hits = 0usize;
    for item in &orders {
        let key = label(*item);
        println!("{}", key);
        if key == "tea" {
            hits += 1;
        }
    }
    println!("normalized = {}", hits);
}
```


更难的一步。输入 `t-e-a`，只做小写转换仍有连字符。先删掉所有非字母，就连成了 `tea`。产品需要哪一种，应该在写代码前决定。

**随堂练习 2**　在原书的精确匹配规则下，Tea、tea!、tea 里有几项等于 tea？

- A　1 项
- B　2 项
- C　3 项

<details><summary>查看答案</summary>

A　大小写和标点都算在比较里。

</details>

## 看懂小票上的两层引用

回到 [原书 §2.1](https://firstpair.org/read/rattle-eats-rust/#take-the-input-out-of-the-program) 的精确匹配。下面是课堂版 `counter`，前半是计数函数，后半的 `main` 用七次调用替我们保存了检查用例。


```rust
fn count(orders: &[&str], target: &str) -> usize {
    let mut total = 0usize;
    for item in orders {
        if *item == target {
            total += 1;
        }
    }
    total
}

fn main() {
    let orders = ["tea", "coffee", "tea"];
    println!("tea = {}", count(&orders, "tea"));
    println!("milk = {}", count(&orders, "milk"));
    println!("empty = {}", count(&[], "tea"));
    println!("case = {}", count(&["Tea", "tea!", "tea"], "tea"));
    println!("blank = {}", count(&["", "tea", ""], ""));
    println!("solo = {}", count(&["tea"], "tea"));
    println!("other = {}", count(&["coffee"], "tea"));
}
```


1. **从里面往外读 `&[&str]`。** `&str` 是借来的文字，`[&str]` 是这些引用排成的切片，最外面的 `&` 让函数借用整段切片。调用者还可以拿同一张小票查别的词。
2. **在循环里拆掉一层。** 遍历这个借来的切片，`item` 是指向元素的引用，类型是 `&&str`。取一次 `*item` 得到可以和 `target` 比的 `&str`。原书的 `for &word in words` 在取元素时就拆掉外层引用。两种写法都无需复制一份文字。
3. **用 `usize` 存条数。** `mut` 允许累计。每遇到一次相等，才把 `total` 加一。循环结束后的 `total` 没有分号，它的值就是返回值。

可以在每次迭代前给自己出题。**到现在为止，计数器是否等于已经读过的项目中茶的数量？** 没读时为 0，读完第一项为 1，读完咖啡还是 1，最后变成 2。这个说法给出了循环不变量的思路。本课没有把它写成 AnTT 的循环证明。

**随堂练习 3**　for item in orders 里，item 的类型是什么？

- A　String
- B　&str
- C　&&str

<details><summary>查看答案</summary>

C　元素本来是 &str，遍历共享切片又加了一层引用。

</details>

## 交给两个编译器，再核对同一份输出

[原书 §1.4](https://firstpair.org/read/rattle-eats-rust/#who-did-the-proving) 和 [官方参考手册](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#starting-with-no-proofs) 把三个问题分开。**文件选什么方言？构建有没有检查证明？究竟承诺了什么？**

让 Rust 编译一次。在解压后的 `Rattle进阶` 下打开终端，装有 Rust 和 Python 3 即可。这里会生成临时可执行文件，并且测试另外两份带错的实现。

```bash
python3 native/compare.py
```

再把同一个 `main.rs` 交给 Rattle。下面的命令使用社区包装器，需先按[原生实验说明](../examples/02-03/native/README.md)设置 Linux 环境。没有这个环境可以直接打开[本次记录](../examples/02-03/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)，再继续后面的网页实验。

```bash
rattle-run --proved native/counter
rattle-run --proved native/miss
rattle-run --proved native/patch
```

| 文件 | 适用规则 | 课堂用法 |
|---|---|---|
| `main.rs` | Rattle 按 Rust 方言处理，文件里不能写手工契约 | 两个编译器读同一份小票代码 |
| `main.rt` 的开头显式写 `#![dialect(Rust)]` | 使用 Rust 方言，可以加入契约 | 上面的 `fold` |
| 普通 `main.rt` | 原生 Rattle 规则，普通加法有范围证明义务 | 下一课的 `cups` |

按 [§4.2](https://firstpair.org/read/rattle-eats-rust/#give-bazel-the-same-source) 的做法，课堂目录附有 `proofs/Lib.antt`，让自动策略尝试解决剩余目标。它不会自行发明“返回正确杯数”这条规格。社区工具默认跳过证明，务必显式添加 `--proved`。这里也没有把一般的 Cargo 工程直接交给 Rattle。

### 把构建结果和答案一起读

本次把原书 `counter` 的源码和自动策略按原样拿来，Rust 基线与 Rattle 的带证明构建都打印了茶 2、牛奶 0。课堂版再加了五个检查点。三份 `.rs` 都通过了 Rattle 的安全检查，分别与 Rust 对同一文件的七行输出一致。

| 文件 | 三杯小票查茶 | 同一单查牛奶 | 只买一杯茶时查茶 |
|---|---:|---:|---:|
| counter | 2 | 0 | 1 |
| miss | 1 | 0 | 0 |
| patch | 2 | 1 | 1 |

**同一份错误代码交给两个编译器，得到了一样的错误答案。** 表格里的 1 杯牛奶是最醒目的例子。对照两份输出可以检查这几个输入在移植后有没有改变，还要有独立答案才能判断对错。上节的 `fold` 另经 Rattle 运行，三次打印 `tea`，然后显示 `normalized = 3`。


**随堂练习 4**　Rattle 对没有计数契约的 .rs 程序完成了安全证明。能直接推出什么？

- A　所有小票的杯数都正确
- B　这次检查覆盖了相应的安全义务
- C　程序永远不会 panic

<details><summary>查看答案</summary>

B　结论受声明、构建方式和模型假设限制。

</details>

## 删到只剩一项，错误还在吗？

[§7.2](https://firstpair.org/read/rattle-eats-rust/#a-test-that-breaks-a-plausible-repair) 提出两种有迷惑性的写法。先试第一种。每读一项就把 `seen` 加一，然后限制它必须严格小于总长度。最后一次恰好相等，所以永远漏掉最后一项。


```rust
fn count(orders: &[&str], target: &str) -> usize {
    let mut total = 0usize;
    let mut seen = 0usize;
    for item in orders {
        seen += 1;
        if seen < orders.len() && *item == target {
            total += 1;
        }
    }
    total
}
```


第二种写法在循环后给非空小票补一。它能把第一次查茶的结果从 1 改回 2。马上在同一张小票上查牛奶，答案也会从 0 变成 1。补丁偷偷假设最后一杯永远是你要找的那种饮料。

[打开网页实验 · 修改小票](https://ymf1234.github.io/ai-infra-labs/rattle/02/#experiment)

**最短反例有多短？** 空小票不能区分这三版。只留一杯茶，就能抓到漏末项。只留一杯咖啡，就能抓到补一。修复办法是删掉额外的 `seen` 判断，逐项比较，也去掉事后补偿。

**随堂练习 5**　哪张小票能让“漏末项再补一”凭空多算一杯茶？

- A　只有一杯茶
- B　空小票
- C　只有一杯咖啡

<details><summary>查看答案</summary>

C　末项和查询不匹配，仍然补了一杯。

</details>

## 用 511 张小票验收修复

[原书 §7.1](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop) 的巧思是让标准答案来自另一条计算路径。先指定长度，再用一个二进制数来生成小票。0 代表茶，1 代表咖啡，**茶数等于总长度减去 1 的个数**。这样算答案完全用不到字符串比较。

比如长度 3，掩码 2 写成 `010`。有一个 1，所以茶数为 2。长度必须保留。同一个整数 0 可以表示空单，也可以表示连续八杯茶。脚本从最低位开始读，手算时保留固定位数即可。

| 二元小票中查茶 | 错误张数 | 原因 |
|---|---:|---|
| 按项比较 | 0 / 511 | 每一项都检查一次 |
| 漏末项 | 255 / 511 | 所有以茶结尾的小票 |
| 非空补一 | 255 / 511 | 所有以咖啡结尾的小票 |

长度从 0 到 8，数量是 `1 + 2 + 4 + … + 256 = 511`。去掉空小票，把末尾的茶换成咖啡，剩下的 510 张恰好能两两配对。这解释了两版程序为何错的数量完全一样，错的对象却没有重叠。

**再走一步。** 在任意位置撕开小票。左边的茶数加右边的茶数，应该等于整单的茶数。长度为 3 的小票有 4 个撕开位置，含开头与末尾。这一检查借用了 [§7.3](https://firstpair.org/read/rattle-eats-rust/#from-a-split-receipt-to-a-loop-invariant) 的思路。运行[本地 Python 模型](lab/counter.py)会检查 4,097 个切分位置。

```bash
python3 lab/counter.py
```

动手改 [counter.ipynb](lab/counter.ipynb) 最后一格，目标是七个固定样例和 511 张小票都正确。再按 [§4.3](https://firstpair.org/read/rattle-eats-rust/#run-the-experiment) 把课堂程序第一张小票的末项换成咖啡，重新编译，茶应从 2 变为 1。改回样例后再运行整套检查。枚举只覆盖这两种饮料和这些长度，不能替任意输入的计数正确性作证明。

**随堂练习 6**　为什么用掩码生成小票，还要另外保存长度？

- A　开头的零也可能代表订单
- B　防止把咖啡匹配成牛奶
- C　让编译器自动补上计数契约

<details><summary>查看答案</summary>

A　一杯茶和八杯茶的掩码都可以是 0。

</details>

## 对照原书和实测记录

- [《Rattle Eats Rust》原书代码](https://github.com/firstpair/rattle-eats-rust/tree/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/counter)只查茶与牛奶。本课另加五个输入和两份错误实现。[Rust 记录](../examples/02-03/native/Rust%E5%AF%B9%E7%85%A7.txt)包含七个用例及 511 张小票的枚举，[Rattle 记录](../examples/02-03/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)记录固定用例的带证明构建。
- [《The Rattle Guide》§1.7](https://firstpair.org/read/rattle-guide/#source-and-license) 说明了它与 [Anthropic 官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#starting-without-proofs) 的关系。前者把官方指南整理为独立读本，两处讲的是同一份规则。
- [原书首版验证范围](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/README.md#L21)与[本课复核记录](../examples/02-03/checks.md)分开列出。上游为[未经安全审计的研究预览](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。只在隔离环境中处理可信的练习代码。

[上一课 · 球馆里的契约](https://ymf1234.github.io/ai-infra-labs/rattle/01/)　|　[下一课 · 第 256 杯](https://ymf1234.github.io/ai-infra-labs/rattle/03/)
