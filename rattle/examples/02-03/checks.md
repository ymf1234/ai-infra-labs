# Rattle 第 2、3 课 · 资料与实验核查

资料及实测日期为 2026 年 12 月 23 日。两课为橘猫AI实验室的独立中文读书实验。第 1 课为原有球馆案例，单独保留核查结果。

## 书和官方资料怎样对应

| 来源 | 角色与版本 | 课堂里用到什么 |
|---|---|---|
| [Anthropic Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) | 最初发布的研究预览，核对时 main 指向 3237c1496 | 按[指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md)和[参考手册](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md)核查方言、自动证明、算术、契约及限制 |
| [《The Rattle Guide》§1.7](https://firstpair.org/read/rattle-guide/#source-and-license) | First Pair Press 对 Anthropic 指南的独立整理，按原书说明调整了链接 | §1.2 的 [normalize](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/first_programs/word_frequency/src/main.rt) 和 §§1.3、1.4、1.5.1 的契约、证明及溢出规则。这是同一来源的另一种阅读形式 |
| [《Rattle Eats Rust》普通版](https://firstpair.org/read/rattle-eats-rust/) | Alexy Khrabrov，First Pair Press，2026-12-19。第 9.2 节固定到同一份 Rattle 源码 | 第 2 课选 §1.4、第 2、4 章及 §7.1–7.3。第 3 课选第 6 章。按问题重排，保留例题，教学讲解和练习自行编写 |
| [教材仓库首版说明](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/README.md#L21) | 源码固定到 `bdf289b724336f280b7901b53fe7d51fa0dd3664` | 作者记录的是 Rust 测试与独立数学证明。原书的 Bazel 目标未记录 Rattle verdict。下列结果为本课另做的实验 |

## 先测书里的程序

只取教材仓库中有关的五份文本，核对版本和文件摘要。用 [book.py](native/book.py) 可在本地检出上重做前两项，详见[原生实验说明](native/README.md)。[教材复核输出](native/%E6%95%99%E6%9D%90%E5%A4%8D%E6%A0%B8.txt)和[第一次完整日志](native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)分别保存。

1. **original**。原书 [counter/src/main.rs](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/counter/src/main.rs) 与证明配置未改内容。先用本机 rustc 1.96.0 单独运行该源文件，再把同一份文件交给 Linux 上的 Rattle。两次均输出 `tea: 2` 和 `milk: 0`。
2. **originalmix**。原书 [quota 的库源文件](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/quota/src/lib.rt) 按原内容放到 `src/quota.rt`，在 [till 的入口](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/examples/till/src/main.rs) 顶部增加 `mod quota;`，附原库的自动证明配置。单个包中一个 Rust 方言入口、一个原生 Rattle 模块，带证明构建成功，输出 `accepted 255` 和 `full`。
3. **originalcore**。另把原库的两个函数放在单一原生文件内，末尾另加课堂入口，分别传 254 与 255。两条输出与上面相同。这一步单看两个输入，没有模拟第二次读取第一次结果。

这些实验使用的是社区包装器和单包构建。原书的外部 Bazel 模块、库与入口的跨包依赖解析没有在此复现。也没有重做第 3 章的独立 Lean 或 AnTT 数学证明。原书全文与第三方工具链均未打包。

## 再测课堂版

[12 个案例检查脚本](native/check.py) 用 `rattle-run --proved --threads 3`，成功项要求退出码为 0 且标准输出逐字匹配，预期失败项要求退出码为 1 且诊断中出现相应证明目标。8 个程序通过构建，4 个因指定目标未成立而被拒绝。[复测摘要](native/%E5%A4%8D%E6%B5%8B%E6%91%98%E8%A6%81.txt)另存。

- **第 2 课**。原生工具运行 `counter`、`miss`、`patch`，三者各自与 Rust 编译相同源文件时的七个固定输出一致。`miss` 和 `patch` 都是有意保留的错误算法。另用 Rust 编译三份课堂计数函数，分别检查 511 张二元小票，答错数依次为 0、255、255。枚举数据见 [Rust 实验](native/Rust%E5%AF%B9%E7%85%A7.txt)。`fold` 单独使用 Rattle，规范化后为 3。
- **第 3 课**。Rattle 运行 `cups`、`guard` 均正确接受至 255、随后拒绝并保留 255。`gap` 缺少满额保证，虽能构建却保存 0。`sweep` 的 256 行输出与独立期望一致。`unchecked`、`forbidden`、`reset`、`stuck` 分别触发加法越界、调用前提、满额保证、未满保证的证明目标。
- **本地工具**。macOS 上单独创建 x86-64 Linux 虚拟机，AVX2、4 个虚拟 CPU、8 GiB 内存。以只读方式提供源码和工具链，在断网沙箱中运行。采用[社区预编译包](https://github.com/mikamika06/rattleup/releases/tag/rattle-3237c1496)，核对压缩包、编译器和包内文件清单，摘要见[安装说明](native/README.md)。这些校验不能替代对构建者和依赖的信任。没有从源码自举或用官方 Bazel 重新构建。上游[信任边界](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)仍适用。研究预览未经安全审计，仅用于隔离的可信练习。
- **验证范围**。计数答案和打印内容由测试比对。未证明任意长度的字符串计数正确、柜台持久化、并发、支付交易或打印设备的行为。网页用本地 JavaScript 计算，笔记本用 Python 做独立模型。

视频使用合成普通话讲解和中文字幕。课堂中的 Python 练习在本地执行，Colab 链接供读者自行实验。
