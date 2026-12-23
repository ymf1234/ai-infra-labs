# Rattle 11 · 只取第一项，第二项去哪了？

[第 11 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/11/) · [B 站 P11](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=11) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/11/lab/11.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](11.srt)

从一个返回数对首项的函数，读懂 Drop 约束、泛型布局和闭包契约。再用两种商品排序理解命名实现。


## 1　这个小函数丢了什么　00:00

[指南 §1.5](https://firstpair.org/read/rattle-guide/#the-language)　[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[指南 §1.5.4](https://firstpair.org/read/rattle-guide/#monomorphization-is-optional)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#the-language)

给你一对数字，只要第一个七，第二个十二可以放在一旁。现在把十二换成一张还没兑现的取餐券。函数原样照写还能行吗？

既然许诺接收任意类型的组合，就必须考虑第二项恰好是线性值的情况。这节课从一个只取第一项的泛型函数开始，看看被丢下的值有什么要求。

`(7, 12) → 7` → `(7, Ticket) → 7` → `T，U` → `谁处理 U ？`

先把两个位置标上去向。第一项随返回值交出去，第二项留在函数末尾。若它是一张尚未使用的券，在这里悄悄消失就会漏掉一份责任。


**随堂练习 1**　为什么用两个数字试成功了还不能去掉泛型约束？

- A　所有数字都必须消费
- B　泛型只能处理整数
- C　另一个调用可能传入线性值

<details><summary>查看答案</summary>

C　验证泛型函数时要考虑满足声明条件的全部类型。

</details>

## 2　把约束写在真正需要的地方　00:26

[指南 §1.5.2](https://firstpair.org/read/rattle-guide/#types-are-linear-unless-they-implement-drop)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#types-are-linear-unless-they-implement-drop)

本例给第二个类型参数加上允许丢弃的约束。第一项直接交还给调用者，它仍然可以是一张需要消费的券。

返回保证又补了一层意思。交出去的必须恰好是传进来的第一项。删掉第二项的约束再构建，注意编译器指出的是哪一个没有被处理的值。

`first<T, U: Drop>` → `(T, U) → T` → `result ≡ pair.0` → `删去 U: Drop`

编译器检查函数体时只能依赖签名给出的保证。`unused` 这个名字没有豁免效果。试着删除 `U: Drop` 里的约束，对照 `unbound` 的丢弃诊断。

[native/pair/src/main.rt](../examples/04-15/native/pair/src/main.rt)

```rattle
fn first<T, U: Drop>(pair: (T, U)) -> T
    ensures { result ≡ pair.0 }
{
    let (keep, unused) = pair;
    keep
}

#[unconfined]
fn main() {
    let small = first((7u8, 12u16));
    let large = first((300u16, false));
    println!("{} {}", small, large);
}
```

**随堂练习 2**　如果改成只返回第二项，哪一项通常需要 Drop 约束？

- A　第一项 T
- B　第二项 U
- C　两个都必须 Copy

<details><summary>查看答案</summary>

A　第一项将被丢下，第二项会随返回值移交给调用者。

</details>

## 3　验证一次，机器码可以有几份　00:50

[指南 §1.5.4](https://firstpair.org/read/rattle-guide/#monomorphization-is-optional)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#monomorphization-is-optional)

课堂写了两个调用。一次返回一个字节，数值是七。另一次把首项换成更宽的整数，返回三百。

编译器可以生成共享的机器代码，把类型大小和方法等信息带到运行时。编译器也可以为具体类型特化。代码有几份，和泛型函数按约束验证一次，是两件事。

`u8 → 7` → `u16 → 300` → `共享实现` → `允许特化`

把例子的两次调用按实参拆开。第一组是 `u8` 和 `u16`，第二组是 `u16` 和 `bool`。两个第二项都满足约束，输出 `7 300`。若想判断具体编译到底有没有特化，还要检查实际产物。读性能报告时也要知道，这版可执行文件有函数名，但没有行号表和栈展开表，内联函数会记在调用者名下。


**随堂练习 3**　两个不同类型的调用一定生成两份独立机器代码吗？

- A　未必，可以共享实现
- B　一定生成两份
- C　一定只有一份

<details><summary>查看答案</summary>

A　特化是一种可选优化，不能从调用次数推断实际生成的代码份数。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/11/#experiment)　把需要消费的取餐券轮流放在第一和第二个位置，预测什么时候可以调用 first。

## 4　长度变了，引用怎么传　01:16

[指南 §1.5.5](https://firstpair.org/read/rattle-guide/#every-type-has-a-size)　[指南 §1.6](https://firstpair.org/read/rattle-guide/#what-is-missing)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#every-type-has-a-size)

同一个函数能借用一张短小票，也能借用一张很长的小票。切片引用带着数据的位置和长度，元素变多不要求把这张小票整体塞进参数。

官方指南还讲到动态接口指针。它也有两个机器字，但携带的辅助信息和长度不同。有些过大或嵌套过深的泛型布局要到运行时才发现，即使通过验证也可能中止。

`&[T]` → `数据位置 ＋ 长度` → `Box<dyn Trait>` → `类型布局的限制`

这里的 `[T]`、`str` 和 `dyn Trait` 不能单独作为普通类型参数。比如 `&[T]` 是两个机器字组成的库结构。面对泛型接口，先核对它是否明确支持这种指针形式。


**随堂练习 4**　把切片从三项换成三十项，什么需要随之变化？

- A　记录的元素个数
- B　引用自身一定扩大十倍
- C　必须换一种整数加法

<details><summary>查看答案</summary>

A　引用的表示大小与切片长度分开，变化的是长度值以及所指向的数据。

</details>

## 5　一件商品，两种排序　01:47

[指南 §1.5.9](https://firstpair.org/read/rattle-guide/#other-features)　[原书 §1.3.1](https://firstpair.org/read/rattle-eats-rust/#other-differences-a-port-can-expose)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#other-features)

菜单按饮料名排，咖啡在茶之前。做促销单时，便宜的茶又该排在前面。

Rattle 允许给同一种类型的不同接口实现命名，让使用者明确选用哪套规则。不过手写排序仍要证明相应定律。例如前两次比较成立，第三次不能突然反过来。

`按名称` → `按价格` → `命名实现` → `A < B，B < C ⇒ A < C`

拿 A、B、C 三项手算。若 A 排在 B 前，B 排在 C 前，C 却排在 A 前，就出现了环。手写 `Ord` 的数学关系在 `specs/Impls.antt`，定律在 `proofs/Impls.antt` 里处理。


**随堂练习 5**　给另一套排序规则命名后，可以跳过传递性证明吗？

- A　只要是低价优先就可以
- B　使用整数价格就自动免除
- C　不可以

<details><summary>查看答案</summary>

C　名称用于区分实现。手写的排序关系仍要满足对应的定律。

</details>

## 6　能调用，不代表随时能调用　02:11

[指南 §1.5.9](https://firstpair.org/read/rattle-guide/#other-features)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#other-features)

再把计数器包装成闭包。类型告诉你，它接收一个字节。但闭包也可能有自己的调用条件，例如满额时不能再加一。

如果调用方要求随时都能调用，就要明确加上无条件调用的约束。最后沿每个分支检查借用。一个分支返回引用，另一条路径仍可能允许修改，这要看实际控制流。

`F: Fn(u8)` → `requires` → `Unconditional` → `按路径看借用`

如果调用者能保证输入总是小于 255，就可以在调用点满足特定闭包的前提。希望接收任意字节时，再考虑限制闭包为 `Unconditional`。无额外调用条件并不说明闭包有你想要的返回值。


**随堂练习 6**　想让泛型代码无须额外证明参数条件就调用闭包，应查哪个约束？

- A　Drop
- B　Unconditional
- C　Copy

<details><summary>查看答案</summary>

B　Fn 描述如何调用。Unconditional 排除额外的调用前提，和能否复制是不同的问题。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/11.ipynb) 或 [Python 脚本](lab/11.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。原生复测需要按[环境说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html)准备 Linux 工具链。

原生工程　[pair](../examples/04-15/native/pair/src/main.rt) · [unbound](../examples/04-15/native/unbound/src/main.rt) · [完整诊断与输出](../examples/04-15/native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)

```bash
python3 lab/11.py
python3 native/check.py --verbose pair unbound
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/10/) · [第 12 课](https://ymf1234.github.io/ai-infra-labs/rattle/12/)
