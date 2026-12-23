# 一张小票，两种检查

[第 5 课](https://ymf1234.github.io/ai-infra-labs/rattle/05/)在 Lean 里判断下标能否使用，[第 6 课](https://ymf1234.github.io/ai-infra-labs/rattle/06/)证明任意起点都能接着累加。[第 8 课](https://ymf1234.github.io/ai-infra-labs/rattle/08/)让 Rust 实际生成一张饮品报表，并检查超限时的处理方式。

在本目录运行以下命令。两份例子独立，Lean 不需要 Mathlib，Rust 不需要 Cargo 项目。版本、命令、输出和临时反例见[本次运行记录](%E6%9C%AC%E6%AC%A1%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。脚本与笔记本见 [Python 对照实验](../lab/README.md)。

## 第 5 课 · 访问第三项

用 [Lean 4.36.0](https://github.com/leanprover/lean4/releases/tag/v4.36.0) 检查 [Count.lean](Count.lean)。一次运行覆盖第 5 和第 6 课。

```sh
lean --version
lean Count.lean
```

先看前两个结果。

| 提问 | 结果 | 原因 |
|---|---|---|
| 取 `["tea", "coffee", "tea"]` 的下标 2 | `"tea"` | 调用方用 `by decide` 提供 `2 < 3` 的证据 |
| 用可选索引 `[3]?` 查同一份列表 | `none` | 没有第 4 项，接口允许报告缺失 |

**自己试一次**　在副本中只把第一条 `#eval` 的下标 2 改成 3，保留 `by decide`。这相当于要求 Lean 给出 `3 < 3` 的证明。再运行副本，比较这次的检查失败和上表正常返回的 `none`。

课堂原生工程把茶编码成 1、咖啡编码成 0。Lean 示例直接取出字符串，两个例子共享同一份订单顺序。额外的首尾不同用例用于防止取错位置后恰好得到相同饮品。

## 第 6 课 · 接上早班的七杯

| 本文件 | 课堂与 AnTT 中的名字 | 含义 |
|---|---|---|
| `batch xs` | `total xs` | 本批新增杯数 |
| `drive start xs` | `scan start xs` | 加上早班记录后的杯数 |
| `ledger xs start` | `scan-eq` | 对任意自然数列表和起点，两种算法给出一致的总数 |

第三个求值结果是 **9**。首项为 1，接班数从 7 变成 8。归纳假设要能从更新后的 8 出发，才能继续处理 `[0, 1]`。所以证明对列表做归纳时保留了可变的起点 `generalizing start`。最后的 `Nat.add_assoc` 只改变加法的括号位置。

**自己试一次**　在一份新的副本里去掉 `generalizing start`，查看 `ih (start + a)` 为什么不能再这样调用。恢复后查看 `#print axioms ledger` 的输出。它报告的是 Lean 定理所依赖的公理，不能替代对另一个证明系统的检查。

留意这个失败副本的运行记录。报错后还能看到 **9**，因为求值用的是 `drive` 的定义。此时定理检查已经失败，Lean 为了继续处理后文而引入了 `sorryAx`。恢复证明后，才能同时看到退出码 0 和 `'ledger' does not depend on any axioms`。

定理处理自然数。把起点从 7 改成 254，数学总数变为 256，超出一个字节。如何识别名称、怎样处理超限和最终打印什么都要另外约定。对照 [AnTT 的算术模型](../native/scan/specs/Lib.antt) 与 [第 6 课实验](../../../06/lab/06.ipynb)。

## 第 8 课 · 稳定输出，遇到溢出就停止

用 [Rust 源码](report.rs) 生成小票。这里采用 Bash 或 zsh，把编译产物放在新的临时目录中。

```sh
d="$(mktemp -d)"
rustc --version
rustc --edition=2021 -D warnings report.rs -o "$d/report"
rustc --edition=2021 -D warnings --test report.rs -o "$d/report_tests"
"$d/report_tests" --test-threads=1
"$d/report"
"$d/report" "tea Tea tea!"
"$d/report" ""
```

不传参数时使用示例 `tea coffee tea`，先打印 `coffee 1`，再打印 `tea 2`。显式传入空字符串才表示空小票。饮品名称可以重复，大小写和标点均保留。

1. [`split_whitespace`](https://doc.rust-lang.org/std/primitive.str.html#method.split_whitespace) 产生指向原文的切片。报表拥有各行的数对，名称仍借自输入文本。
2. [`HashMap`](https://doc.rust-lang.org/std/collections/struct.HashMap.html) 中每个名称有独立的字节计数。[`checked_add`](https://doc.rust-lang.org/std/primitive.u8.html#method.checked_add) 在结果越界时返回空选项，`ok_or(drink)?` 把当前名称作为错误提前返回。
3. 读取全部成功后才排序和打印。名称是唯一的排序键，所以无需保留同名行之间的先后关系。

**自己试一次**　接着执行下面的命令，故意传入 256 杯茶。程序向标准错误报告 `tea`，退出码为 2，标准输出没有半张报表。

```sh
"$d/report" "$(printf 'tea %.0s' {1..256})"
echo "$?"
```

测试还交换了两种饮品到达第 256 杯的顺序，并用位掩码独立核对了长度 0 至 8 的 511 张二元小票。若想比较实现，可打开 [第 8 课 Python 实验](../../../08/lab/08.ipynb)。

## 阅读出处

按 Alexy Khrabrov 的《Rattle Eats Rust》普通版 [§3.1](https://firstpair.org/read/rattle-eats-rust/#a-ticket-with-a-proof-attached)、[§§3.2–3.4](https://firstpair.org/read/rattle-eats-rust/#separate-the-string-problem-from-the-arithmetic)、[§§5.1–5.4](https://firstpair.org/read/rattle-eats-rust/#choose-what-to-keep) 和 [§6.3](https://firstpair.org/read/rattle-eats-rust/#wire-a-rust-caller-to-the-native-library) 设计。关于 Rattle 的证明义务和已知限制，参见 [Anthropic 指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md)。

本目录分别提供数学证明和 Rust 参照程序。要判断某份 Rattle 程序是否验证通过，还需查看该程序自己的构建结果和声明的契约。
