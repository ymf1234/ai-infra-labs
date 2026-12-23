# Rattle 入门｜只订一席，票怎么没了？

[第 1 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/01/) · [B 站 P1](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=1) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/01/lab/tickets.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/01/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [配套字幕](01.srt) · [Python 实验](../examples/01/lab/README.md) · [原生工程](../examples/01/native/README.md)

球馆还剩 **8 席**。橘子买了一张票，系统却把余票清成了 **0**。开发者给扣票函数写了一句要求——“买完之后，余票要比原来少”。你能找到一句更准确、又能让机器检查的要求吗？

从一个函数开始，先找出这句话漏掉的情况，再写出契约、读懂证明失败，最后把它改成一次订多席。读过一点代码就能跟上，无需学过 Rust 或数学证明。


## 先看懂一个函数

Rattle 是 Anthropic 开源的研究预览语言。它沿用了许多 Rust 写法，允许在函数旁边写下调用和返回时要满足的数学条件。编译器把这些条件转成待证明的目标，由证明助手 AnTT 检查提交的证明。先想清楚，**一次成功的订票操作应该怎样改变余票数？**

### 从打印一句话开始

打开 `native/hello/src/main.rt`。文件后缀是 `.rt`。从 `main` 开始执行，`println!` 会打印文字并换行。这里用了 `#[unconfined]`，允许入口执行输出等操作。后面把计算单独放在一个函数里，这样就能给它写更具体的保证。


```rattle
#[unconfined]
fn main() {
    println!("Hello, Rattle!");
}
```


如果已经安装本课使用的社区工具链，在解压后的 `Rattle入门` 目录运行 `rattle-run --proved native/hello`，应当看到 `Hello, Rattle!`。还没有环境也可以先用互动实验推演。第七节和[原生实验说明](../examples/01/native/README.md)提供 Linux 复现方法。

### 拿走一张票

下面是刻意少写条件的第一稿。先用手算一遍 `take(8)`，然后试试 `take(0)`。


```rattle
#[total]
pub fn take(left: u8) -> u8
{
    left - 1
}
```


- `pub fn take` 定义公开函数。参数名是 `left`，冒号后面的 `u8` 表示八位无符号整数，范围为 0 到 255。
- `-> u8` 规定返回值也得装进这个范围。最后一行 `left - 1` 没有分号，表达式的值直接作为返回值。写成 `left - 1;` 就丢掉了这个结果。
- `#[total]` 还要求这里的普通同步函数不会发生 panic，并且在没有线程饥饿的条件下终止。栈或堆等资源耗尽仍可能使程序中止。

八减一得七，零减一却落到了 `u8` 范围以外。即使 `main` 只传了 8，没有注明条件的函数本身依然要对 **所有** `u8` 输入负责。在普通 Rattle 的带证明构建里，`-` 会产生算术安全方面的证明目标。不能指望它在这里悄悄回绕成 255。

> 读源码时先看方言。上面用的是普通 Rattle。如果看到 `#![dialect(Rust)]` 或以 `.rs` 为入口，项目使用了 Rust 方言，溢出和越界等操作的处理方式会不同。

**练习 1**　只在 main 中调用 take(8)，为什么还要考虑 0？

- A　没有前提时，take 的参数允许 0
- B　u8 会自动把 8 变成 0
- C　因为输出函数必须接收 0

<details><summary>查看答案</summary>

A　仅凭当前调用样例，无法把函数允许的输入范围缩小。

</details>

## 让错误实现也过关

### 第一步，把前提写清楚

成功扣票之前，必须还有票。给函数加上 `requires { 0 < left }`，每个经过验证的调用方都要说明自己为何能满足这条前提。它不会自动弹出“已售罄”，也不会在运行时替你做判断。

### 第二步，故意把承诺写得太宽

`ensures` 描述函数正常返回时应成立的关系。这里的 `result` 指返回值。把“余票要减少”写成 `result < left`，再让函数不管输入是什么，一律返回 0。


```rattle
#[total]
pub fn take(left: u8) -> u8
    requires { 0 < left }
    ensures { result < left }
{
    0
}
```


代入 8，返回 0。把这两个数放回契约，得到 `0 < 8`，成立。更意外的是，只要 `left` 大于 0，清零就总能满足这条契约。**一份证明可以完全符合写下的条件，却遗漏顾客真正关心的事情。**

在[互动课](https://ymf1234.github.io/ai-infra-labs/rattle/01/#experiment)中切换清零和减一，比较每种实现满足两条契约的次数。

### 第三步，找最小反例

剩 1 席时，买完就该是 0，清零和减一碰巧给出相同答案。剩 2 席时，顾客只买 1 席，应当留给下一位 1 席。清零没有留下这一席。**2 是能区分两种实现的最小合法输入。**

| 订前余票 | 固定清零 | 正确扣一席 | 能看出错误吗 |
| --- | --- | --- | --- |
| 0 | 不调用 | 不调用 | 检查入口能否拒绝 |
| 1 | 0 | 0 | 不能 |
| 2 | 0 | 1 | 能，最小反例 |
| 8 | 0 | 7 | 能，多扣了七席 |
| 255 | 0 | 254 | 能，覆盖上界 |

**练习 2**　固定返回 0，为什么可以满足 result < left？

- A　Rattle 会自动忽略清零
- B　调用前提已经保证 left 大于 0
- C　因为所有合法订单都只有最后一张票

<details><summary>查看答案</summary>

B　把 result 换成 0，后置条件就是前置条件。

</details>

## 把“少了”改成“恰好少一席”

把刚买的票加回去，应该恰好得到原来的数量。这种写法让检查条件和计算代码看起来不一样，复核时更容易发现“抄错了同一个符号”之类的问题。


```rattle
#[total]
pub fn take(left: u8) -> u8
    requires { 0 < left }
    ensures { result + 1 ≡ left }
{
    left - 1
}

#[unconfined]
fn main() {
    println!("{}", take(8));
}
```


花括号里有两种语言。函数体的 `left - 1` 是 Rattle 要做的运算。契约里的 `result + 1 ≡ left` 是 AnTT 命题，`≡` 表示相等。这里的 `u8` 值在契约中按自然数解释，写下 `result + 1` 不会让机器再做一次可能回绕的八位加法。复制符号时保留 UTF-8 编码。

### 拆开看一遍证明

1. 从 `requires` 和类型可知，`1 ≤ left ≤ 255`。
2. 两端都减 1，得 `0 ≤ left - 1 ≤ 254`。所以减法能安全地给出一个 `u8`。
3. 把返回值代回后置条件，得到 `(left - 1) + 1 ≡ left`。已知 `left` 至少为 1，所以等式成立。
4. 调用 `take(8)` 时，调用方还要说明 `0 < 8`。换成 `take(0)`，第三步依然能证明函数在约定范围内正确，但这次调用无法满足第一步的前提。

这几步是人读得懂的论证。工程里还要让机器检查相应目标。打开 `native/single/proofs/Lib.antt`，可以看到一条导入语句。


```antt
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic
```


它让默认策略 `auto` 尝试解决没有手写证明的目标。策略负责找证明，AnTT 负责检查。更复杂的分支、循环或自定义数据结构可能需要单独写证明。

### 做一个只改一行的实验

先构建 `weak`。保持清零实现，把契约改成精确等式，得到 `wrong`。接下来只改函数体，恢复减一，得到 `single`。三份源码已分开放好，实验时不必反复覆盖文件。

| 样例 | 实现 | 返回保证 | 预期结果 |
| --- | --- | --- | --- |
| `weak` | `0` | 只要求更少 | 通过，打印 0 |
| `wrong` | `0` | 恰好扣一席 | 返回目标未通过 |
| `single` | `left - 1` | 恰好扣一席 | 通过，打印 7 |

在 Linux 终端使用社区包装器时，逐行执行。第二条刻意失败，第三条演示修复。安装方式和官方构建命令见最后一节。

```bash
rattle-run --proved native/weak
rattle-run --proved native/wrong
rattle-run --proved native/single
```

### 读懂报错里最有用的一行

在本次 Linux 原生实验中，`weak` 打印 0，`single` 打印 7。中间的 `wrong` 没有生成可运行的结果。先找输出中以 `goal` 开头的那一行。

```text Rattle 原生诊断节选 · wrong
goal returns, line 6 : ⟦result + 1 ≡ left⟧ where left = args.left, result = 0
```

从右往左读。实际返回的是 0，代回方括号里的等式，就要求每一个合法的 `left` 都等于 1。继续读下一段，工具给出了 `known.args.left` 为 2 的反例，恰好和我们手算的一致。别的目标要查不同的地方。

| 诊断里找什么 | 它在问什么 | 到哪里改 |
| --- | --- | --- |
| `returns` | 返回值真的满足等式吗 | `wrong` 第 6 行，清零改为减一 |
| `println!take-requires` | 调用时能证明 0 小于 0 吗 | `bad_call` 第 11 行，调用前先分流 |
| `overflow_sub-result` | 做减法时余票至少为 1 吗 | `unsafe_sub` 第 4 行，补前提或先判断 |

行号对应学习包里的 `src/main.rt`。完整输出保留在 [运行记录](../examples/01/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。

如果构建失败，先排除路径、拼写、依赖和语法问题。遇到尚未证明的目标，再判断它在问什么。算术安全、调用前提、返回值保证分别可以去 `unsafe_sub`、`bad_call`、`wrong` 对照。**目标没解出来本身不足以说明函数有错**，也可能是自动策略需要帮助。反例则能直接指出承诺与实现如何冲突。

**练习 3**　满足前置条件的输入中，最小哪一个能推翻清零实现的精确后置条件？

- A　take(0)
- B　take(1)
- C　take(2)

<details><summary>查看答案</summary>

C　返回 0 时，0 加 1 无法还原 2。

</details>

## 卖完最后一席，和没买到有什么区别？

原函数只负责合法请求。真实入口还要接住 0。下面的 `book` 先读余票，售罄时只打印拒绝信息，进入 `else` 才调用 `take`。因为 `left` 属于 `u8`，排除 0 就足以知道它是正数。


```rattle
#[total]
pub fn take(left: u8) -> u8
    requires { 0 < left }
    ensures { result + 1 ≡ left }
{
    left - 1
}

#[unconfined]
fn book(left: u8) {
    if left == 0 {
        println!("sold out");
    } else {
        let remaining = take(left);
        println!("ok {}", remaining);
    }
}

#[unconfined]
fn main() {
    book(0);
    book(1);
    book(8);
    book(255);
}
```


`let remaining` 保存这次的返回值。注意 `if left == 0` 里的双等号是会执行的比较，和契约里表达数学等式的 `≡` 用法不同。`println!` 中的 `{}` 会被后面的值替换。


```text
sold out
ok 0
ok 7
ok 254
```


第一行表示「这次没订到」，第二行表示「订票成功，售出了最后一席」。如果统一只返回数字 0，顾客就无法区分这两种情况。这里的输出用样例核对，`take` 的契约本身没有约定屏幕上的文字。

### 再往前一步，直接改库存

前面每次都返回新数字。如果要直接修改调用者的库存变量，就需要可变借用。先找 `mut`、`&mut` 和星号。


```rattle
#[total]
pub fn sell(left: &mut u8)
    requires { 0 < left.old }
    ensures { left.new + 1 ≡ left.old }
{
    *left = *left - 1;
}

#[unconfined]
fn main() {
    let mut stock: u8 = 8;
    sell(&mut stock);
    println!("{}", stock);
}
```


- `let mut stock` 让这个变量可以修改。`&mut stock` 把一段独占的可变访问权借给 `sell`。普通的 `&` 借用只允许读取。
- `*left` 读写引用指向的那个值。变量留在调用者那里，函数结束后继续打印它。
- 对 `&mut`，契约中的 `left.old` 是调用前的值，`left.new` 是借用结束时的值。这里没有返回一个新数字，契约跟踪的是同一份库存的变化。

即使两种写法都能把 8 改为 7，它们也没有解决数据库里的并发超卖。两个进程同时读到最后一席，各自正确地算出零，仍然可能发出两张票。要进一步约束这一点，需要给共享状态的更新方式单独建模。

**练习 4**　可变借用的契约里，left.new 描述哪个时刻？

- A　借用结束时
- B　刚进入函数时
- C　下一位顾客下单时

<details><summary>查看答案</summary>

A　left.old 与 left.new 可以把同一份库存的前后状态联系起来。

</details>

## 动手题 · 一次可以买几席？

现在允许一次买 `n` 席。约定买 0 席或超过余票都要拒绝，正好买光必须成功。先列出一组合法输入、一组超订输入和一组能暴露“永远减一”的输入。

在[互动课](https://ymf1234.github.io/ai-infra-labs/rattle/01/#lesson5)中试试 (8, 3)、(2, 3)、(8, 0) 和 (2, 2)。

如果你在用笔记本，打开 [tickets.ipynb](lab/tickets.ipynb)，从头运行。第 4 个代码格故意把扣票量写死为 1。找出第一组失败输入后，先自己改 `my_booking`，再展开参考解。也可以在解压后的 `Rattle入门` 目录运行 `python3 lab/tickets.py`。

### 多席参考解与四个边界


```rattle
#[total]
pub fn take_many(left: u8, n: u8) -> u8
    requires positive { 0 < n }
    requires available { n ≤ left }
    ensures { result + n ≡ left }
{
    left - n
}

#[unconfined]
fn book(left: u8, n: u8) {
    if n == 0 {
        println!("reject");
    } else if n > left {
        println!("reject");
    } else {
        let remaining = take_many(left, n);
        println!("ok {}", remaining);
    }
}

#[unconfined]
fn main() {
    book(8, 3);
    book(2, 3);
    book(8, 0);
    book(2, 2);
}
```


`positive` 和 `available` 给两条前提命名，分别要求购买量为正、余票充足。去掉第一条后，单看 `take_many` 的契约，`n = 0` 也成了合法输入。虽然这里的 `book` 仍会拒绝零张，其他调用者却可以传 0。只保留第一条，减法又可能下溢。两条都成立时，`0 ≤ left - n ≤ 254`，加回 `n` 恰好恢复原数。


```text
ok 5
reject
reject
ok 0
```


订前余票从 0 到 255，购买量也从 0 到 255，共有 65,536 个输入组合。对每个库存量 `k`，合法购买量正好有 `k` 种。加起来有 32,640 组应该成功，32,896 组应该拒绝。Python 对照实验逐一检查这些组合。这个数字描述 Python 模型的覆盖范围。



### 加一道需求变更

产品经理说，每个账号一次最多订三席。如果用户要订五席，是整单拒绝，还是只给三席？两种规则都能做到“最多三席”，对顾客却不一样。先选定一种行为，再写等式或分支。下一节只计算界面上**最多能选几席**，不自动改变订单。

**练习 5**　订 n 席时，为什么只写 n ≤ left 还不够？

- A　它会让卖光最后一席失败
- B　它会让订 0 席也符合条件
- C　它不能防止 n 大于余票

<details><summary>查看答案</summary>

B　加上 0 < n，才能排除空订单。

</details>

## 读一次手写证明

还剩 8 席，单人限购 3 席，选择器最大值是 3。只剩 2 席时，最大值应该变成 2。把显示上限写成 `cap(left, limit)`，计算两数中较小的一个。


```rattle
#[total]
pub fn cap(left: u8, limit: u8) -> u8
    ensures { result ≡ specs.offer left limit }
{
    if left < limit { left } else { limit }
}

#[unconfined]
fn main() {
    println!("{}", cap(8, 3));
    println!("{}", cap(2, 3));
}
```


### 规格放在哪儿？

`specs.offer left limit` 是 AnTT 函数的应用方式，参数之间用空格分开。契约不能直接调用这里的 Rattle 函数 `cap`。在 `specs/Lib.antt` 里定义一份独立规格，说明选择器的上限是什么意思。


```antt
-- Adapted from anthropics/rattle tests/programs/separate/a.
-- Copyright 2026 Anthropic PBC. SPDX-License-Identifier: Apache-2.0
-- This example specifies a ticket cap (minimum), not a maximum.
from Prim.Native.Nat use ℕ
from native.Bool use ltb
from std.Bool use cond

abbrev pub offer : ℕ → ℕ → ℕ
offer left limit = cond (ltb left limit) left limit
```


`ℕ → ℕ → ℕ` 表示传入两个自然数，得到一个自然数。`ltb` 作小于比较，`cond` 依据比较结果取两个候选值中的一个。读完这行先自己代入 `(8, 3)` 和 `(2, 3)`。如果规格也把两支写反了，再正确的证明也会把你引到错误的目标。

### 谁来证明两个分支？


```antt
-- Adapted from anthropics/rattle tests/programs/separate/a.
-- Copyright 2026 Anthropic PBC. SPDX-License-Identifier: Apache-2.0
-- Updated to prove both branches of cap in the quota crate.
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.quota.crate.needs as needs
from std.Logic use inl, inr

pub cap {𝓁} : needs.cap-needs {𝓁}
cap = record {
  returns = λ known. elim known.if-left-limit.branch [
    inl way ↦ grind_qf
  | inr way ↦ grind_qf
  ]
}
```


先读 `returns`。它负责返回值目标。`known` 带着这条路径上已知的事实，`elim` 按条件的两个分支分别处理，`grind_qf` 尝试用每个分支里的等式与算术事实完成证明。证明引用的包名和生成的目标名都与实际代码有关，改名后需要一并检查。

- **条件成立**时，库存小于限额，函数取库存，规格也取库存。
- **条件不成立**时，库存大于或等于限额，函数取限额，规格也取限额。平局包括在这里。
- **自己动手**，只把函数体第一支的 `left` 改成 `limit`，保留规格。试着用 `(2, 3)` 解释失败。恢复后再构建。也可以保持实现正确，在证明副本里把第一处 `grind_qf` 改成 `?`，观察它留下的目标。

这两个改动都会导致检查失败，下一步却不一样。改错分支时，本次实测给出了 `left = 0`、`limit = 2` 的反例。展示上限本该是 0，程序却给了 2。把证明换成问号时，工具只列出待填的目标和已知条件。此时计算代码依然正确。恢复原版再运行，两次打印的结果如下。


```text
3
2
```


本节的规格和证明结构改编自官方 [separate/a](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/separate/a) 的取大值示例。这里换成了取小值并提供两组输入。源码目录附带许可和声明。

**练习 6**　带证明的构建成功后，复核业务时最应该先看什么？

- A　文件大小
- B　自动策略花了几秒
- C　规格、前提和实际构建选项

<details><summary>查看答案</summary>

C　先核对承诺的内容，再核对证明是否启用以及依赖哪些假设。

</details>

## 在 Linux 上复现实验

本专题固定官方提交 [3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。先解压学习包，在含有 `native` 和 `lab` 的目录打开终端。浏览器实验只需要浏览器。执行 `.rt` 需要支持 AVX2 的 x86-64 Linux 环境。macOS 或 Windows 读者可以先完成互动课，再到具备条件的 Linux 环境跑下面的命令。

### 路线 A · 使用预编译工具链

下面使用 [rattleup 的社区发布包](https://github.com/mikamika06/rattleup/releases/tag/rattle-3237c1496)。它由第三方构建，含预先检查过的标准库材料。文件摘要能核对下载内容，无法替代对发布者与构建环境的信任。只在一次性的隔离环境里运行，别挂载私有代码、凭据或共享缓存。已装好该版本的读者可以直接从第二段运行。

需要 Bash、curl、GNU tar、zstd、sha256sum。以下把工具解压到新的临时目录，无需管理员权限。压缩包约 925 MB，本次解压约占 3.7 GiB，另外还要为临时文件和编译缓存留空间。复制整段到同一个 Bash 会话。

```bash
(
  set -eu
  test "$(uname -sm)" = "Linux x86_64"
  grep -qw avx2 /proc/cpuinfo
  mkdir -p .tools
  test ! -e .tools/rattle-x86_64-linux
  tmp=$(mktemp -d "$PWD/.tools/install.XXXXXX")
  file="$tmp/rattle.tar.zst"
  curl -fLSs --retry 3 -o "$file" \
    https://github.com/mikamika06/rattleup/releases/download/rattle-3237c1496/rattle-x86_64-linux.tar.zst
  echo "71fce15c5c67b74e81a5236d9e5d1a3018adb6ad7244cd82bafa6cd810b3d78f  $file" | sha256sum -c -
  tar --no-same-owner -I zstd -xf "$file" -C "$tmp"
  cd "$tmp/rattle-x86_64-linux"
  echo "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  bin/rattle" | sha256sum -c -
  sha256sum --quiet -c SHA256SUMS
  cd ../..
  mv "$tmp/rattle-x86_64-linux" ./
)
```

上面的解压步骤保留压缩包。如果 `.tools/rattle-x86_64-linux` 已存在，先检查版本，避免覆盖。新开终端时，回到学习包根目录再运行下面的 `export`。如果工具已在系统路径中，可以省略它。

```bash
export PATH="$PWD/.tools/rattle-x86_64-linux/bin:$PATH"
rattle-run --proved native/hello
rattle-run --proved native/weak
rattle-run --proved native/single
```

这三个程序依次应打印 `Hello, Rattle!`、`0`、`7`。再**单独**运行下面这条，观察精确契约如何拒绝清零。预期命令以非零状态结束。

```bash
rattle-run --proved native/wrong
```

请保留 `--proved`。这个社区包装器默认跳过证明，且不会核验 `#[test]` 项。本专题把每个案例写成独立程序，目录名与包名一致。运行其他例子时把 `wrong` 换成对应的目录名。打印文字还要与预期输出比对。

一键检查整套例子需要 Python 3.9 或更高版本。在解压后的 `Rattle入门` 目录执行下面的命令。

```bash
python3 native/check.py
```

### 路线 B · 按官方说明从源码构建

需要独立的 x86-64 Linux 环境、AVX2、网络、Git、GCC、Bash 4.4 以上、GNU coreutils 8.31 以上、rustup 和以 `bazel` 为命令名的 Bazelisk。官方给出的源码自举参考条件为 32 GiB 内存，12 核约 4 至 6 小时。已有编译器时，官方列出的常规环境要求是 16 GiB 内存、约 10 GB 磁盘。为源码、依赖和缓存多留磁盘空间。

在解压后的 `Rattle入门` 目录的 Bash 中执行。代码会新建 `rattle-src`，把示例复制进内层 Rattle 工作区。已有同名目录时先换一个空目录以免混用。

```bash
(
  set -eu
  course=$PWD
  git clone https://github.com/anthropics/rattle.git rattle-src
  cd rattle-src
  git checkout --detach 3237c1496bb7566637d2bacf51c67d8c984d4e56
  cd rattle
  (cd ../antt && rustup target add x86_64-unknown-linux-musl)
  ./bootstrap.sh
  echo hello | bazel run //tests/programs/cat
  mkdir ticketlab
  for src in "$course"/native/*/src; do
    cp -R "${src%/src}" ticketlab/
  done
  bazel run //ticketlab/hello:hello
  bazel run //ticketlab/single:single
)
```

后续在 `rattle-src/rattle` 里用 `bazel build //ticketlab/wrong:wrong` 复现错误，或用 `bazel run //ticketlab/gate:gate` 运行入口。此时编辑的是 `ticketlab` 中的副本。普通构建会检查证明，别加 `--output_groups=code`、`proved = False` 或 `--unproved` 来消除报错。两条路线的信任范围和输出格式有差异，本课的实测采用路线 A。

### 文件怎么找

| 包内路径 | 打开它的时机 |
| --- | --- |
| `src/main.rt` | 阅读程序、函数签名与契约 |
| `proofs/Lib.antt` | 查看自动策略或手写证明 |
| `specs/Lib.antt` | 阅读契约所调用的规格定义，见 `quota` |
| `BUILD.bazel` | 检查官方构建路线使用的包名、依赖与构建方式 |

`BUILD.bazel` 里的 `//bazel:rules.bzl` 按内层官方工作区解析。在解压后的 `Rattle入门` 目录直接执行 `bazel run` 找不到规则时，先检查所在目录。不要用 `cargo run` 来编译这里的普通 `.rt` 文件。

### 原生验证记录

本次实跑使用独立的 x86-64 Linux 虚拟机与断网沙箱。核对了社区发布包、编译器及包内清单的摘要，再执行 `rattle-run --proved --threads 3`。以下分别列出通过并运行的程序，和预期会被拒绝的程序。表中“通过”指所写的证明目标通过检查并且样例输出与预期相符。

| 示例 | 观察结果 | 核对重点 |
| --- | --- | --- |
| `hello` | 通过，输出 `Hello, Rattle!` | 带输出的入口 |
| `weak` | 通过，输出 `0` | 契约过宽，程序把余票清零 |
| `wrong` | 按预期拒绝 | 返回保证不成立，试 left = 2 |
| `single` | 通过，输出 `7` | 精确契约，扣一席 |
| `bad_call` | 按预期拒绝 | 调用方在 0 席时仍调用 take |
| `unsafe_sub` | 按预期拒绝 | 没有排除 0，减法可能下溢 |
| `gate` | 通过，输出 `sold out / ok 0 / ok 7 / ok 254` | 先拒绝售罄，再检查成功分支 |
| `many` | 通过，输出 `ok 5 / reject / reject / ok 0` | 成功、超订、零张、刚好买光 |
| `borrow` | 通过，输出 `7` | 可变借用结束后读取库存 |
| `quota` | 通过，输出 `3 / 2` | 可售上限的两个分支 |

多行输出用斜杠分隔。使用了社区包预先准备的依赖与标准库，未从源码自举编译器，也未执行官方 Bazel 构建。完整诊断及退出码保存在 `native/运行记录.txt`。


### 通过验证，到底能放心到哪一步？

**先核对规格，再读验证结果。** 把需求交给 AI 前，可以先给它这段约束。它能减少一种常见错误，即为了让构建通过，顺手把要求放宽。

> 请保留 `take` 的签名、前置条件、后置条件和 `#[total]`。先给出错误实现的最小反例，再只改实现或证明。禁止跳过证明、引入公理或缩小输入范围。分别报告真实构建结果、程序输出和未解决的目标。

Rattle 的形式化语义定义在编译器中间表示 MIR 上。源码翻译成 MIR 的正确性仍要信任前端。经过验证的后端在相应假设下把结论连接到 x86/Linux 模型，真实系统与模型的吻合也有假设。链接外部代码、跳过证明、耗尽资源或根本没写进契约的业务要求，都有各自的边界。

这个版本是研究预览，官方说明存在已知缺口，未做安全审计。建议在隔离的实验环境里学习，避免用于生产部署或验证不受信任的代码。这里不把编译速度目标当作跑分结果。

### 接着读一手资料

- [项目定位与限制](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md) · [构建说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md)
- [官方入门指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md) · [语言参考](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md) · [AnTT 入门](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/primer.md)
- [信任边界与已知问题](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md) · [折纸与移位的练习](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/proving/proof-terms/tests/examples/scalars/shifts)

回到开头。现在你应该能说明为什么 `0 < 8` 成立，系统却弄丢了本该留下的七张票。下次审查一条契约时，先试着写出一个满足它、却让用户吃亏的实现。
