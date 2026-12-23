# Rattle 04 · 一张取餐券能用几次？

[第 4 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/04/) · [B 站 P4](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=4) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/04/lab/04.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](04.srt)

同一个号码可以抄两份，取餐的权利能抄两份吗？用咖啡店的取餐券，区分借用、移动和丢弃。


## 1　杯子还在，券却丢了　00:00

[原书 §1.2](https://firstpair.org/read/rattle-eats-rust/#may-i-walk-away)　[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

橘子买了一杯茶，手机里留下了两张相同的订单截图。店员抄走号码查单，当然没问题。

如果拿着第二张截图又领一杯，店里就亏了。跟着原书第一章，把可以抄写的号码，和只能使用一次的凭证分开。

`T07 → tea` → `7 → 7, 7` → `Ticket → drink` → `号码与凭证`

铅笔写下两个问题。柜台能不能从同一张券读出两个`7`？能不能用这张券拿走两杯？前一个问题看`id`的类型，后一个看`Ticket`的消费方式。


**随堂练习 1**　哪种数据适合自由复制？

- A　还没兑换的取餐权
- B　用于查找的号码
- C　只能使用一次的许可

<details><summary>查看答案</summary>

B　复制号码只增加可读信息。若复制取餐权，就多出了一个能被独立消费的值。

</details>

## 2　看一眼，还是拿走？　00:20

[原书 §1.2](https://firstpair.org/read/rattle-eats-rust/#may-i-walk-away)　[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

把券借给店员查号，函数接收一个共享引用，所有者仍是你。只读借用结束后，你还可以拿它再查一次。

真正兑换时，把整张券按值交出去，所有权随之移动。如果接下来又用原来的变量兑换，编译器会指出它已经被移走。

`&Ticket` → `read(&t) → 7` → `redeem(t)` → `t → 已移走`

比较两个形参。`read`只需要`&Ticket`，返回可复制的号码。`redeem`拿走完整的券，解构后只交出号码。程序连续输出`seen 7`、`seen 7`、`paid 7`。

[native/ticket/src/main.rt](../examples/04-15/native/ticket/src/main.rt)

```rattle
struct Ticket {
    id: u8,
}

fn read(ticket: &Ticket) -> u8 {
    ticket.id
}

fn redeem(ticket: Ticket) -> u8 {
    let Ticket { id } = ticket;
    id
}

#[unconfined]
fn main() {
    let ticket = Ticket { id: 7 };
    println!("seen {}", read(&ticket));
    println!("seen {}", read(&ticket));
    println!("paid {}", redeem(ticket));
}
```

**随堂练习 2**　读两次再兑换，哪一步消耗了券？

- A　第一次读号码
- B　按值交给兑换函数
- C　第二次读号码

<details><summary>查看答案</summary>

B　共享借用只临时提供读取能力。传递非 Copy 的券本身才发生移动。

</details>

## 3　只看不领，能离开吗？　00:42

[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[原书 §1.2](https://firstpair.org/read/rattle-eats-rust/#may-i-walk-away)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

原生 Rattle 里，普通自定义结构体默认是线性的。顾客取餐，就在领取路径里消费它。

顾客取消，也要在这条正常返回的路径里交代券的去向。一种做法是把所有字段都解构出来，接下来分别处理这些字段。

`struct Ticket` → `true → redeem` → `false → cancel` → `let Ticket { number } = t;`

把最后一行复制一次，第二个实参尝试使用已经移走的值。直接删掉最后一行，券又没了去处。前者报`moved`，后者报`can't be dropped`。两种失败一个在调用点，一个在离开作用域时。


**随堂练习 3**　一条分支兑换，另一条什么也不做，默认线性券能正常离开作用域吗？

- A　不能，另一条路径还欠一次处置
- B　能，源码里出现过兑换
- C　能，号码已经打印

<details><summary>查看答案</summary>

A　要逐条检查正常返回的路径。在其中一条路径消费，无法替另一条路径完成义务。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/04/#experiment)　先借两次，再兑换。补一张同号券，看看订单核销记录能拦住什么。

## 4　允许丢弃会改变什么　01:03

[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[指南 §1.5.3](https://firstpair.org/read/rattle-guide/#panics-abort)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

线性值要求交代一次，原变量移走后就不能再用。派生 Drop 后，允许值在作用域结束时被丢弃。

实现 Copy 的值可以自由复制，不能带自己的析构器。还要小心，发生恐慌时进程直接终止，不会一层层退栈执行清理。

`linear · 一次` → `Drop · 允许丢弃` → `Copy · 可以重复` → `panic → abort`

存根只用于查号，可以选`#[derive(Drop)]`。如果还要按值反复传递同一个变量，就要另外考虑`Copy`。发生 panic 时程序中止，不能靠析构完成收银核销。

[native/allowdrop/src/main.rt](../examples/04-15/native/allowdrop/src/main.rt)

```rattle
#[derive(Drop)]
struct Stub {
    id: u8,
}

#[unconfined]
fn main() {
    let stub = Stub { id: 7 };
    println!("seen {}", stub.id);
}
```

**随堂练习 4**　给券派生 Drop，能让原变量移动两次吗？

- A　能，它变成可复制值
- B　能，析构会补办一张
- C　不能，只放宽了丢弃规则

<details><summary>查看答案</summary>

C　Drop 放宽了必须显式消费的要求，没有增加复制能力。恐慌退出也不保证执行析构。

</details>

## 5　文件后缀与证明是两件事　01:25

[原书 §1.1](https://firstpair.org/read/rattle-eats-rust/#where-the-rust-goes)　[原书 §1.3](https://firstpair.org/read/rattle-eats-rust/#same-expression-different-promises)　[原书 §1.4](https://firstpair.org/read/rattle-eats-rust/#who-did-the-proving)　[指南 §1.2](https://firstpair.org/read/rattle-guide/#starting-without-proofs)　[原书 §1.1.1](https://firstpair.org/read/rattle-eats-rust/#will-a-cargo-project-build-unchanged)　[指南 §1.6](https://firstpair.org/read/rattle-guide/#what-is-missing)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#starting-without-proofs)

在 Rattle 下，扩展名为点 R S 的文件采用 Rust 方言，声明的类型默认可以丢弃。原生扩展名的文件，也能显式选择这个方言。

同一个字节加法，方言里越界会触发恐慌，普通原生写法则要先证明不越界。最后还得检查构建有没有启用证明，文件后缀不会替你决定这件事。

`.rs → Rust 方言` → `#![dialect(Rust)]` → `255 + 1` → `--proved`

`.rs` 由 Rattle 按 Rust 方言读入。要保留这种语义并写契约，可在 `.rt` 中放 `#![dialect(Rust)]`。移植现有项目先挑一个不靠构建脚本和过程宏的小函数，在独立目标里比较两边的输入输出。参见[第 2 课](https://ymf1234.github.io/ai-infra-labs/rattle/02/)。这版尚没有包管理器、过程宏或构建脚本。若项目依赖生成代码、打包布局或特定机器指令，先核对[当前缺口](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)，再决定能否抽出那段逻辑。


**随堂练习 5**　想保留 Rust 方言并添加手写契约，选哪一项？

- A　用 .rt 并显式选择 Rust 方言
- B　直接在 .rs 文件里加契约
- C　添加 --unproved

<details><summary>查看答案</summary>

A　.rs 不接受手写契约。选择 .rt 并显式指定方言能分开调整语法与证明。

</details>

## 6　两张新券的反例　01:52

[原书 §1.5](https://firstpair.org/read/rattle-eats-rust/#start-with-one-function)　[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

现在有人根据七号订单，新建了一张券。另一个请求又建了一张，号码也正好是七。

每个值都只兑了一次，可店里依旧交出了两杯茶。要防止同一订单重复兑现，还得约束发券入口，或在兑换时统一检查并更新订单状态。

`t1 = Ticket { number: 7 }` → `t2 = Ticket { number: 7 }` → `1 + 1 = 2` → `按订单记录兑换`

板书用 `number` 表示号码，工程里的字段叫 `id`。复制两次构造语句，各自兑换一次，两次消费在值层面都合法。订单层还要满足同一个编号第一次从未兑改为已兑，以后都拒绝。若两人同时办理，检查和更新还需要作为一次操作完成。


**随堂练习 6**　两个独立创建的同号值各兑一次，线性类型拦得住吗？

- A　号码相同就共享所有权
- B　仅靠线性规则拦不住
- C　默认会自动查重

<details><summary>查看答案</summary>

B　类型跟踪的是每个值的使用方式。订单是否重放取决于创建和兑换流程。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/04.ipynb) 或 [Python 脚本](lab/04.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[ticket](../examples/04-15/native/ticket/src/main.rt) · [reuse](../examples/04-15/native/reuse/src/main.rt) · [lost](../examples/04-15/native/lost/src/main.rt) · [allowdrop](../examples/04-15/native/allowdrop/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/04.py
python3 native/check.py --verbose ticket reuse lost allowdrop
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/03/) · [第 05 课](https://ymf1234.github.io/ai-infra-labs/rattle/05/)
