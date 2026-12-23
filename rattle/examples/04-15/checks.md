# Rattle 共读课 · 教材版本与实测范围

2026 年 12 月 23 日整理。[第 1 课核查](../01/checks.md)与[第 2–3 课核查](https://ymf1234.github.io/ai-infra-labs/rattle/examples/02-03/checks.html)单独记录。后续 12 课从所有权讲到交接验收。返回[全课目录与章节对照](https://ymf1234.github.io/ai-infra-labs/rattle/#sources)。

## 读的是哪一版

- [Anthropic 项目](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)是研究预览。课程固定到 `3237c1496bb7566637d2bacf51c67d8c984d4e56`。先看[官方指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md)，细节查[参考手册](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md)。第 10 课对应其中的 [A loop](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)。
- [《The Rattle Guide》](https://firstpair.org/read/rattle-guide/) 是 First Pair Press 将该指南整理成的阅读版。引用 §1.1–1.7 时按它的编号，规则以官方源码为准。许可见[来源说明](https://firstpair.org/read/rattle-guide/#source-and-license)。
- [《Rattle Eats Rust》](https://firstpair.org/read/rattle-eats-rust/) 为 Alexy Khrabrov 所写的独立教程，采用 2026-12-19 普通版。书中咖啡店案例贯穿多章。[教材仓库首版](https://github.com/firstpair/rattle-eats-rust/tree/bdf289b724336f280b7901b53fe7d51fa0dd3664)另有配套代码。教材的核查范围见[§9.4](https://firstpair.org/read/rattle-eats-rust/#reproduce-the-checks)。[§9.5](https://firstpair.org/read/rattle-eats-rust/#a-receipt-for-your-own-build)用于设计毕业验收记录。
- 第 14 课对读[后端细化定理](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md)、[威胁模型](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)与[自举说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/README.md)。书中对上游构建的描述与课堂实测分开记载。

## 为什么这样安排

第 1 课的球馆订票用来认识契约。第 2、3 课已经分别讲过漏单和满额。第 4 课起先补回移植和数学证明的基础，再回到柜台。第 9、11–13 课专门补上指南里的类型、泛型、并发和向量。第 15 课在原书单杯规则上新增整批接单，零杯拒绝和整单接收是课堂选择。该案例只承诺一次函数调用的返回值，不提供数据库事务保证。

全课按主题重排，可从目录直接按原书的 9 章或指南的小节跳转。第 9 章为致谢与复现资料，课程将其落实为版本记录、可重跑的检查与交接练习。讲义用中文重述并设计新实验，未收录图书全文。改编上游代码保留[许可](native/LICENSE)与[声明](native/NOTICE)。

## 第 4–15 课实测

| 内容 | 结果 | 核查入口 |
|---|---|---|
| Rattle | 隔离的 x86-64 Linux 虚拟机内，两轮复测 22 个工程。13 个成功运行，9 个按预期拒绝，其中 3 个违反所有权或泛型规则，6 个证明不通过 | [安装与复测](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/native/README.html) · [摘要](native/%E5%A4%8D%E6%B5%8B%E6%91%98%E8%A6%81.txt) · [诊断全文](native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt) |
| 证明对照 | 另外在临时副本传错归纳起点、留下证明空洞、写错向量首项、错拒刚好满额的订单，四次都捕获到预期失败 | [独立复核](native/%E8%AF%81%E6%98%8E%E5%A4%8D%E6%A0%B8.txt) |
| Lean 4.36.0 | 检查带证据的索引与任意自然数列表的累加定理。`ledger` 无公理依赖。两份错误副本也按预期失败 | [Lean 源码](math/Count.lean) · [实际输出](math/%E6%9C%AC%E6%AC%A1%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt) |
| Rust | 独立报表共 8 个测试通过，含 511 张短小票，另与 Python 对照 12 组输入 | [Rust 源码](math/report.rs) · [运行说明](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/math/README.html) |
| Python | 12 个脚本，12 本 Jupyter 笔记本，合计 60 个代码格在本地执行。最后一格保留待修复实现与参考解法，故意出现的差异是练习的一部分 | [实验手册](https://ymf1234.github.io/ai-infra-labs/rattle/examples/04-15/lab/README.html) |
| 毕业工程 | 原入口演示 5 笔订单。保留 `add_batch` 与 `show`，在临时副本改用遍历入口，带证明构建，用 Python 逐行核对布尔值和新数。共 65,536 组，接受 32,640，拒绝 32,896，无差异 | [原程序](native/shift/src/main.rt) · [遍历脚本](native/check.py) · [原入口文件头](native/ELF.txt) |

## 哪些结论需要另外检查

1. Rattle 使用固定版本的社区预编译工具链，依赖第三方产物和预检查材料。课堂用 `rattle-run --proved` 及包内脚本复测。没有从零执行官方 Bazel 自举，也没有重新独立证明工具链本身。压缩包不含编译器。请只在隔离环境使用可信输入。
2. 每个工程只证明写入的契约。第 6 课的自然数定理与固定字节表达式覆盖范围不同。第 12 课的普通锁示例展示了一次执行，未证明整个程序无死锁。第 14 课展示可执行文件格式，未核实机器模型的全部假设。
3. 网页交互和 Python 都是独立教学模型，未在云端 Colab 测试。上限 200 是第 15 课的网页扩展题，原生遍历对应上限 255。
4. 证明生成器也有能力边界。有些有效的代码无法自动产生可检查的证明，大型目标还可能触发 AnTT 步数上限。先在[官方限制](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md#what-is-missing)中查清适用范围，再判断是实现、规格还是证明材料需要改动。

视频使用合成普通话讲解和中文字幕。课堂中的 Python 练习在本地执行，Colab 链接供读者自行实验。
