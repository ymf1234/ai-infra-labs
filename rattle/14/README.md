# Rattle 14 · 证明走到机器码的哪一步？

[第 14 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/14/) · [B 站 P14](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=14) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/14/lab/14.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](14.srt)

跟着一笔被拒绝的订单穿过中间表示和机器模型，读清后端定理的方向、成立条件和无法保证的事情。


## 1　再看第三课的那笔订单　00:00

[原书 §8.1](https://firstpair.org/read/rattle-eats-rust/#follow-one-decision)　[原书 §6.2](https://firstpair.org/read/rattle-eats-rust/#make-the-public-operation-answer-every-input)

柜台已经卖出二百五十五杯。现在又来一单，我们沿着这次拒绝往下追。先看业务函数。它返回一个空结果，表示没有新的可用计数。

再看调用者。它把空结果翻译成满额提示，并且保留原来的数。如果把提示改成接单成功，里面的拒绝函数还可能完全正确。该检查哪一层？

`admit(255)` → `None` → `full 255` → `输出在哪一层？`

这里沿用第 3 课。先用 254 得到 `Some(255)`，再用 255 得到 `None`。第一个调用改变了传给第二次的参数。顺着 `order` 的两条路径看，最后打印的保存值为 255。

[03 / native/cups/src/main.rt](../examples/02-03/native/cups/src/main.rt)

```rattle
#[total]
fn next(n: u8) -> u8
    requires space { n < 255 }
    ensures step { result ≡ n + 1 }
{
    n + 1
}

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

**随堂练习 1**　返回空结果，是否就保证顾客看到了满额提示？

- A　是，空结果自带提示
- B　是，类型会自动打印
- C　没有，还要检查调用者与输出渠道

<details><summary>查看答案</summary>

C　业务返回值、输出请求和最终交付是三个观察点。

</details>

## 2　在哪里证明程序　00:30

[原书 §8.1](https://firstpair.org/read/rattle-eats-rust/#follow-one-decision)　[原书 §8.2](https://firstpair.org/read/rattle-eats-rust/#read-the-theorem-in-the-direction-you-need)

源码先由前端整理成中间表示。函数走哪条分支、何时返回，在这里有明确的含义。程序的契约在这一层得到证明。倘若前端读错了源码，就可能证明了另一个程序。

后端的任务，是把这里允许的行为和可执行文件的实际行为联系起来。配套记录截取了毕业项目的文件头。它能帮你认出文件格式，却无法单独证明里面的加法正确。

`.rt → MIR` → `契约对照 MIR` → `MIR → ELF` → `7f 45 4c 46`

下方是真正导出的第 15 课 `shift` 样例，展示同一种文件格式。前四字节是 ELF 标记，偏移 18 开始的 `3e 00` 表示小端序下的 x86-64 机器号。文件摘要标识这份样本，无法单独证明行为。

[native/ELF.txt](../examples/04-15/native/ELF.txt)

```text
7 + 0 rejected 7
7 + 2 accepted 9
253 + 2 accepted 255
254 + 2 rejected 254
255 + 1 rejected 255
ELF
 7f 45 4c 46
ELF header bytes 0..19
 7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00
 03 00 3e 00
SHA-256
d02a3bb5d5c76d5bb1b1d46852d1c32df83fc76b19ce260d25bc7cc5f6a77082  shift
```

**随堂练习 2**　如果前端读错一个比较符，主要牵涉哪项假设？

- A　源码到中间表示的转换可信
- B　打印机有纸
- C　线程数充足

<details><summary>查看答案</summary>

A　证明使用前端产生的程序与契约，所以前端属于信任基础。

</details>

## 3　按正确的方向读定理　01:03

[原书 §8.2](https://firstpair.org/read/rattle-eats-rust/#read-the-theorem-in-the-direction-you-need)

先拿可执行文件的一次公平执行来问。假定满足环境条件，进程也没有被杀死。对没有故障的中间程序，后端定理要求能找到一次对应的公平执行。

重点看各线程可观察到的系统调用及其顺序。运行时管理内存和线程等操作另有处理。如果模型排除了某种错误行为，才有机会据此排除机器上对应的错误。别把推理方向倒过来。

`一次公平执行` → `寻找对应的 MIR 执行` → `请求与回复的顺序` → `允许哪些结果？`

读[官方细化定理](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md#the-theorem)。量词的顺序是“每次满足条件的可执行文件运行，都存在相应的 MIR 运行”。它要求源 MIR 不会故障，排除了带外部代码的情形，运行时自身的部分系统调用也另行处理。仅找出一条理想路径，无法排除其他坏路径。


**随堂练习 3**　从哪一边出发找对应，才能排除机器额外产生的坏行为？

- A　从机器的公平执行出发
- B　只挑一条正确的中间执行
- C　从一张正确收据出发

<details><summary>查看答案</summary>

A　需要覆盖定理范围内的每一次机器执行，找出相应的中间执行。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/14/#experiment)　沿着一个返回值追到柜台。改动环境条件，检查“打印正确”和“顾客已收到”分别需要哪份证据。

## 4　模型能覆盖这台电脑吗　01:36

[原书 §8.3](https://firstpair.org/read/rattle-eats-rust/#two-implementations-of-a-machine-model)

硬件假设具体到处理器的指令集要求。能打开这个视频，和能满足那些要求是两回事。内核行为也有假设。官方按指定版本预期的行为来描述它。

同一套机器模型有两份实现。一份经过实验测试，推理用的另一份假定与它一致。对照测试能发现差异。没有发现差异，仍然不能宣称两份模型已被证明等价。

`x86-64-v3` → `Linux 6.18` → `Lean 与 AnTT` → `假定一致 ≠ 已证等价`

逐条查看[环境假设](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md#the-machine)。例如不能有调试器任意改写运行中进程的内存，启动时标准文件描述符应处于打开状态。课堂虚拟机实测只能告诉你这些例子能否运行，未核实机器模型覆盖全部执行。


**随堂练习 4**　官方如何处理两份机器模型的一致性？

- A　将一致性作为假设
- B　已经证明等价
- C　只比较了文件名

<details><summary>查看答案</summary>

A　官方说明测试了 Lean 版本，并假定与实际使用的 AnTT 版本一致。

</details>

## 5　谁生成了编译器　02:08

[原书 §8.4](https://firstpair.org/read/rattle-eats-rust/#who-compiled-the-compiler)

现在追问编译器自己从哪里来。构建的第一步，是用拉斯特编译出证明系统。再由这个系统运行参考编译器，产生自举所需的第一个编译器程序。

后面用编译器编译自身，最后比较两次优化构建得到的字节是否一致。一致是复现的证据。两次构建也可能继承同一个错误，因此还要区分后端源码和编译器二进制各自的保证。

`Rust → AnTT` → `参考编译器` → `再编译，再比较` → `共同的错误`

沿[自举说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/README.md)从 Rust 构建的 AnTT 追到参考编译器，再追到自举编译器。区分机检过的后端源码、执行证明检查的工具和最终写文件的驱动。这里读的是上游构建记录，本课程没有重新自举整套编译器。


**随堂练习 5**　两次优化构建字节相同，能排除什么？

- A　编译器里一切错误
- B　内核的所有缺陷
- C　这两份产物之间的字节差异

<details><summary>查看答案</summary>

C　相同的输入错误或共同缺陷也能稳定复现。

</details>

## 6　纸质小票最后到手了吗　02:40

[原书 §8.5](https://firstpair.org/read/rattle-eats-rust/#close-the-till)

假设程序发出了正确的写请求。这个事实和顾客拿到正确收据之间还有多远？设备可能缺纸，系统调用也可能阻塞。证明描述调用，外界的效果还要单独核实。

栈空间不足可能使程序很早就中止。后端定理也没有许诺多久之内能完成。交接时，分别留下函数结果、实际运行记录和交付检查。每一份证据只回答它能回答的问题。

`发出写请求` → `设备与纸张` → `资源与时限` → `端到端检查`

把一张收据拆成三个验收项。函数返回拒绝、调用者发出正确写请求、纸面文字完整。栈溢出等资源问题允许程序提前终止，系统调用也可能不返回。若需求是两秒内打完，必须另外测量实际系统延迟。


**随堂练习 6**　证明覆盖了正确的写请求，怎样确认纸质收据最终可读？

- A　只检查文件头
- B　另外核验实际打印和交付
- C　比较两次编译的耗时

<details><summary>查看答案</summary>

B　外部设备的最终效果不由系统调用轨迹单独保证。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/14.ipynb) 或 [Python 脚本](lab/14.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。第二行读取已导出过的样本记录。另见[官方威胁模型](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)与[细化定理](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md)。

```bash
python3 lab/14.py
cat native/ELF.txt
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/13/) · [第 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/15/)
