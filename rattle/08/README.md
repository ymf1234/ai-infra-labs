# Rattle 08 · 整份菜单怎样稳定出报表？

[第 8 课互动课堂](https://ymf1234.github.io/ai-infra-labs/rattle/08/) · [B 站 P8](https://www.bilibili.com/video/BV1GbUDzKEBA/?p=8) · [在 Colab 运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/rattle/08/lab/08.ipynb) · [下载实验代码](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/practice.zip)

[全 15 课](https://ymf1234.github.io/ai-infra-labs/rattle/) · [字幕](08.srt)

把单项计数扩展到整份菜单。比较逐项查询和一次聚合，给溢出的饮品报错，再让每次打印的顺序相同。


## 1　店长要的是整张表　00:00

[原书 §2.3](https://firstpair.org/read/rattle-eats-rust/#count-the-references-then-count-the-work)　[原书 §5.1](https://firstpair.org/read/rattle-eats-rust/#choose-what-to-keep)

昨天只问卖了几杯茶，今天店长要看每种饮品的数量。如果每问一种都从头扫到尾，三种饮料就要读完整张小票三次。

原书第五章换了个办法。每遇到一笔订单，就把这杯饮料记到自己的那一行。这样只需读一遍订单，但计算键的哈希、比较文字和最后排序都需要时间。

`n 项，k 个查询` → `n × k` → `一遍聚合` → `还要比较和排序`

用 `T` 表示词数、`K` 表示不同饮品数。对每个名字重扫整张单会访问约 `K × T` 个词。聚合只遍历一次输入，随后还要排序 K 行。哈希和字符串比较本身也有成本。


**随堂练习 1**　长度 n 的小票，用原先单词计数函数分别查 k 种饮料，检查了多少项？

- A　n + k
- B　只看 k 项
- C　n × k

<details><summary>查看答案</summary>

C　每次查询都会完整扫描 n 项。这里计的是项目访问次数，没有把比较不同长度字符串的成本算进去。

</details>

## 2　谁拥有饮料名　00:27

[原书 §5.1](https://firstpair.org/read/rattle-eats-rust/#choose-what-to-keep)

把整张小票作为一段文本借进来，用空白把它分成单词。表里的键只是指向原文某段文字的引用，值是我们自己保存的字节。

整理成行以后，向量拥有这些数对，名字依然借自原文。如果原文马上要销毁，就把名字复制成自有字符串，或者让调用者继续保存原文。

`text: &str` → `HashMap<&str, u8>` → `Vec → 名字和数字` → `原文必须活得够久`

`Rows<'a>` 把返回的名字限制在输入仍有效的时期。读取时借用原文片段，表里另外保存计数。若输入要先被销毁，应在所有权边界把名字转成自己持有的字符串。


**随堂练习 2**　返回向量拥有每个数对，是否也拥有名字对应的字符？

- A　不拥有，名字仍借自原文
- B　拥有，所有向量都会深拷贝
- C　取决于是否排过序

<details><summary>查看答案</summary>

A　向量包含的是字符串引用与数字。重新排列数对不会改变引用的来源。

</details>

## 3　一杯茶怎样找到自己的行　00:53

[原书 §5.1](https://firstpair.org/read/rattle-eats-rust/#choose-what-to-keep)　[原书 §5.2](https://firstpair.org/read/rattle-eats-rust/#read-the-most-expensive-line-slowly)

第一杯茶到来，先按名字查表。如果还没有这一行，就插入初值零，拿到可以修改计数的引用。

确定能加一之后，把一写回这个位置。中间来了一杯咖啡，再来一杯茶。茶的那一行已经存在，所以从一接着算。

`entry("tea")` → `or_insert(0)` → `0 → 1` → `1 → 2`

把对一个键的操作读成三步。取可变位置，算可能失败的新值，成功后写回。`entry` 避开了“先判断存在，再按同名查询”的重复代码。

[math/report.rs](../examples/04-15/math/report.rs)

```rust
//! 第 8 课。用 Rust 标准库做一份能拒绝溢出的咖啡店报表。
//! 输入是完整小票。成功行中的名称和报错时的名称都借自原文。
use std::collections::HashMap;
use std::process::ExitCode;

type Rows<'a> = Vec<(&'a str, u8)>;

fn report<'a>(receipt: &'a str) -> Result<Rows<'a>, &'a str> {
    let mut sales: HashMap<&str, u8> = HashMap::new();
    for drink in receipt.split_whitespace() {
        let current = sales.entry(drink).or_insert(0);
        let after = current.checked_add(1).ok_or(drink)?;
        *current = after;
    }

    // 先读完整张小票，成功后才生成可打印的行。每种饮品只有一行。
    let mut table: Rows<'a> = sales.into_iter().collect();
    table.sort_unstable_by_key(|&(drink, _)| drink);
    Ok(table)
}
```

**随堂练习 3**　第二次遇见 tea，or_insert(0) 会发生什么？

- A　返回已有位置
- B　把已有数字清零
- C　自动增加到下一杯

<details><summary>查看答案</summary>

A　只有缺少这个键时才插入零。实际更新由接下来的赋值完成。

</details>

[打开实验](https://ymf1234.github.io/ai-infra-labs/rattle/08/#experiment)　分别输入 tea、Tea 和 tea!，再一次输入 256 杯茶。观察打印顺序和错误名。

## 4　第一个装不下的名字　01:14

[原书 §5.2](https://firstpair.org/read/rattle-eats-rust/#read-the-most-expensive-line-slowly)　[原书 §6.3](https://firstpair.org/read/rattle-eats-rust/#wire-a-rust-caller-to-the-native-library)

上节的字节上限又出现了。二百五十四再加一，恰好可以保存。如果已经有二百五十五杯，检查加法会返回空选项。

把空选项换成带饮料名的错误，就知道是哪一项超了限。错误一路返回到调用者，这次没有交出半张报表。谁先出错，取决于订单顺序。

`254 → Some(255)` → `255 → None` → `None → Err(name)` → `? → 提前返回`

如果茶和咖啡都已有 255 杯，下一笔是什么就决定报错名。`?` 直接交还第一个错误，之前累加的临时表也随之退出。主程序收到错误后写标准错误流，返回状态码 2。

[math/report.rs](../examples/04-15/math/report.rs)

```rust
fn main() -> ExitCode {
    let words: Vec<_> = std::env::args().skip(1).collect();
    let source = if words.is_empty() {
        String::from("tea coffee tea")
    } else {
        words.join(" ")
    };
    match report(&source) {
        Ok(rows) => {
            for (drink, cups) in rows {
                println!("{drink} {cups}");
            }
            ExitCode::SUCCESS
        }
        Err(drink) => {
            eprintln!("超过 255 杯，报表未导出。首个超限饮品为 {drink}");
            ExitCode::from(2)
        }
    }
}
```

**随堂练习 4**　茶先达到第 256 杯，咖啡稍后也会超限，报告哪个名字？

- A　茶
- B　按字母顺序选咖啡
- C　总是同时报告两个

<details><summary>查看答案</summary>

A　本例一旦遇到错误就退出，排序发生在全部累计成功以后。

</details>

## 5　同样的单，为什么顺序会变　01:39

[原书 §5.3](https://firstpair.org/read/rattle-eats-rust/#make-the-report-deterministic)

从哈希表取出所有行，不能指望它们恰好按菜单顺序排列。明确按名字排序，同一份输入才有稳定的展示顺序。

键在表里已经唯一，所以无需额外维护相同名字之间的先后。另外要注意，字符串次序、当地语言的排序习惯、大小写归并，是三项不同的需求。

`哈希表 → 若干行` → `sort_unstable_by_key` → `coffee 1 → tea 2` → `Tea 和 tea`

`tea Tea tea!` 分成三个名字。按 Rust 字符串的顺序排成 `Tea`、`tea`、`tea!`。顺序可重复不代表符合所有语言的本地排序习惯。这个例子只按空白分词，也没有应用官方词频例子的归一化。


**随堂练习 5**　为什么此处用不稳定排序也能得到确定的行序？

- A　因为哈希表本身有序
- B　因为只比较杯数
- C　每个名字只出现一行且按完整名字排序

<details><summary>查看答案</summary>

C　没有相同排序键的多行，排序时就没有需要保留的并列先后。

</details>

## 6　报表里先验证哪一块　02:05

[原书 §5.4](https://firstpair.org/read/rattle-eats-rust/#what-crosses-the-boundary)　[指南 §1.6](https://firstpair.org/read/rattle-guide/#what-is-missing)　[官方原文](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)

最后做一道对照。两个茶字中间隔着制表符和换行，能得到几项？按空白分词，会得到两个词，聚合成同一行的两杯。

要证明整张表正确，还得知道迭代器列出了什么，插入保留了什么，排序有没有丢行。所以这节课先让 Rust 提供参照答案。回到 Rattle，优先核对第三课已经拆出的字节边界。

`分词 → 订单` → `tea × 2` → `插入和排序的契约` → `先核对字节边界`

把“一个名字的下一杯”先交给第 3 课的接口，分词、遍历和排序仍保留在 Rust。给两边约定输入与失败语义，再写对照测试。本课实际运行的是独立 Rust 程序，尚未把它链接到 Rattle。这里有一道移植门槛。某个迭代器即使已经证明了安全性，如果库里还没写出“按顺序产生哪些元素”的功能契约，也难以靠它证明没有漏掉最后一杯。第 10 课会用规格明确的切片迭代示范。


**随堂练习 6**　为什么只证明字节加一无法证明报表完整？

- A　因为加法无法测试
- B　分词、插入、排序都可能改变结果
- C　因为表只能装一个键

<details><summary>查看答案</summary>

B　局部规则可以成立，其他处理仍可能漏单或改名。整条处理链需要各自的规格。

</details>

## 独立复现

用 [Jupyter 笔记本](lab/08.ipynb) 或 [Python 脚本](lab/08.py) 找出最后一道题里的错误。网页和 Python 都是教学模型。以下命令从解压后的 `Rattle完结` 目录执行，第一行只需 Python 3.9 或更新版本。另两条编译命令使用 Rust。参见[报表实测](../examples/04-15/math/%E6%9C%AC%E6%AC%A1%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)。

```bash
python3 lab/08.py
tmpdir=$(mktemp -d)
rustc --edition=2021 --test math/report.rs -o "$tmpdir/check" && "$tmpdir/check"
rustc --edition=2021 math/report.rs -o "$tmpdir/report" && "$tmpdir/report" tea coffee tea
```

[实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) · [数学与报表](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) · [核查记录](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/checks.html)

[上一课](https://ymf1234.github.io/ai-infra-labs/rattle/07/) · [第 09 课](https://ymf1234.github.io/ai-infra-labs/rattle/09/)
