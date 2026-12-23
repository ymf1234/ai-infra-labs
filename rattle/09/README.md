# Rattle 09 · 总数是偶数，操作就对了吗？

[第 9 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/09/) · [B 站 P9](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=9) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/09/lab/09.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](09.srt)

杯子成对入库。用官方 Even 例子把“总是偶数”和“这次加了两个”分别交给类型和方法。


## 1　原样不动也能过关吗　00:00

[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)

仓库只收成对的杯子。早上空仓，数字是零。橘子送来一对，管理员却忘了更新记录。

下班检查发现，账上的数字依旧是偶数。这条检查为什么没抓到漏单？今天读官方指南的偶数例子。

`库存 0` → `入库 2 个` → `0 % 2 = 0` → `偶数 ≠ 增加两个`

想象仓库摄像头只拍到两张快照，开始有 8 杯，结束仍是 8 杯。每张照片里的总数都能两两分组。仅凭这一点，无法确认中间入库过一对。要写出两张照片之间的关系。


**随堂练习 1**　入库前为零，入库一对之后原样返回零，违反的是什么？

- A　本次入库的变化量
- B　偶数性质
- C　字节上界

<details><summary>查看答案</summary>

A　零是合法偶数，不能由此推出一次操作已经完成。

</details>

## 2　在结构体里写下约束　00:20

[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)

结构体里有一个正常的字节字段，运行时从这里读取杯数。再加一个幽灵字段，记录一条只在证明中使用的事实。

把数字除以二，余数必须为零。构造这个类型的值时，要证明它满足条件。之后拿到合法的偶数对象，就能依赖这条性质，不用每次再从头判断。

`n: u8` → `ghost even` → `n % 2 ≡ 0` → `构造者证明，使用者依赖`

把数据字段和证明字段分开读。`n` 存放可执行的数，`ghost even` 记录构造这个值时必须说明的性质。它不额外存储一份运行时的奇偶标志。

[native/even/src/main.rt](../examples/04-15/native/even/src/main.rt)

```rattle
use std::marker::Model;

#[derive(Drop)]
pub struct Even {
    n: u8,
    ghost even: { n % 2 ≡ 0 },
}
```

**随堂练习 2**　ghost 字段会在仓库运行时多存一份余数吗？

- A　会，它就是第二个计数器
- B　会，它记录时间
- C　不会，它参与证明

<details><summary>查看答案</summary>

C　程序实际保存 n。构造或修改对象时需要论证相应的不变量。

</details>

## 3　为什么能把整个对象写成零　00:46

[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[指南 §1.3](https://firstpair.org/read/rattle-guide/#contracts)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)

构造函数明明返回一个结构体，为什么契约却说结果等于零？关键在模型。它决定契约用哪一种数学对象来描述这个类型。

这里选择自然数，让结构体里的杯数直接代表整个对象。所以结果等于零，说的是模型里的数字。运行时代码仍然返回那个结构体。

`Even { n: 0 }` → `Model` → `Value = ℕ` → `result ≡ 0`

`Model` 选自然数作为观察结果，让契约可以直接比较对象所代表的数。`result ≡ 0` 指模型值为零，和对象占多少字节、放在哪里没有关系。

[native/even/src/main.rt](../examples/04-15/native/even/src/main.rt)

```rattle
impl Model for Even {
    ghost Value = { ℕ };
    ghost Even = { λ n. n };
}

impl Even {
    #[total]
    pub fn new() -> Even
        ensures { result ≡ 0 }
    {
        Even { n: 0 }
    }
```

**随堂练习 3**　实现 Model 以后，程序中的 Even 自动变成了什么？

- A　仍是结构体
- B　自动变成任意精度整数
- C　自动变成字符串

<details><summary>查看答案</summary>

A　模型提供规格视角，不会替换可执行代码中的存储布局。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/09/#experiment)　从偶数 252 出发，依次选原样返回、加一、加二。记下是哪条约束最先排除了错误。

## 4　多进一对，还装得下吗　01:13

[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[指南 §1.5.1](https://firstpair.org/read/rattle-guide/#operators-need-proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)

让仓库一次增加两个。为了不超过二百五十五，先要求原数最多二百五十三。别忘了，原数还必须是偶数，所以真正能进来的最大值是二百五十二。

加完之后得到二百五十四，仍然是偶数，也没有超出一个字节。反过来看，二百五十四虽然是合法的库存，已经不能再收一对了。

`self ≤ 253` → `最大合法偶数 252` → `252 + 2 = 254` → `254 + 2 = 256`

不超过 253 就足以再加二。结合“必须是偶数”，最大的合法起点其实是 252。尝试 254 时先失败的是调用前提，不能假设操作一定会返回。

[native/even/src/main.rt](../examples/04-15/native/even/src/main.rt)

```rattle
#[total]
    pub fn add_pair(self) -> Even
        requires room { self ≤ 253 }
        ensures step { result ≡ self + 2 }
    {
        Even { n: self.n + 2 }
    }
}

#[unconfined]
fn main() {
    let two = Even::new().add_pair();
    println!("{}", two.n);
}
```

**随堂练习 4**　哪个值能构造成 Even，却不满足本次入库前提？

- A　253
- B　254
- C　252

<details><summary>查看答案</summary>

B　254 能被 2 整除，却大于 253。253 先过不了类型不变量，252 则可以继续入库。

</details>

## 5　用两个错误定位两道关　01:40

[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[指南 §1.4](https://firstpair.org/read/rattle-guide/#proofs)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#invariants-and-models)

第一个错误只加一个。先拿掉精确的变化保证，看看类型自己能不能拦住。从零出发得到一，构造新对象的时候，偶数条件就过不去。

第二个错误把原值重新装回去。这回类型条件完全满足。保留必须增加两个的返回保证，验证器才会指出这次交付的数字不对。

`+ 1 → 奇数` → `invariant` → `+ 0 → 偶数` → `step → 应增加 2`

`odd` 刻意拿掉方法的 `step` 并加一，触发 `invariant_of-result`。`stay` 直接还回合法对象，失败的是 `returns-clause-step`。两种诊断定位到不同层次。


**随堂练习 5**　想单独测出方法契约的作用，应选哪个错误？

- A　加一得到奇数
- B　原样返回
- C　把字段名拼错

<details><summary>查看答案</summary>

B　原样返回刻意保留类型不变量，剩下的差异正是新旧值的关系。

</details>

## 6　让契约经得起反例　02:07

[指南 §1.3](https://firstpair.org/read/rattle-guide/#contracts)　[指南 §1.3.1](https://firstpair.org/read/rattle-guide/#invariants-and-models)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#contracts)

以后设计自己的库存类型，可以先问，哪些数字根本不应该出现？再问，在合法的库存中，哪些能继续接单？

最后写下新旧数字之间的联系，别让一个什么也没做的函数蒙混过关。带着零、二百五十二、二百五十四这三个数字去做实验，分别看清起点、最后一次成功和拒绝。

`允许哪些状态？` → `允许哪些调用？` → `调用后怎样变化？` → `0、252、254`

再试一个只给结果加上界的契约。若规定新值最多是原值加二，原样返回仍被允许。要排除这种行为，改成等于原值加二，再让两个反例各失败一次。


**随堂练习 6**　只检查结果是偶数，还缺哪条能排除原样返回的规格？

- A　新值仍在字节范围
- B　新值恰好等于旧值加二
- C　旧值是偶数

<details><summary>查看答案</summary>

B　输入状态、输出状态各自合法，仍缺少连接两端的变化量约束。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/09.ipynb) 或 [Python 脚本](lab/09.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[even](../examples/04-15/native/even/src/main.rt) · [odd](../examples/04-15/native/odd/src/main.rt) · [stay](../examples/04-15/native/stay/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/09.py
python3 native/check.py --verbose even odd stay
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/08/) · [第 10 课](https://ymf1234.github.io/ai-infra-labs/rattle/10/)
