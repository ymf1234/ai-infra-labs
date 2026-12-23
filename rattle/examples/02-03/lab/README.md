# 咖啡店的两道验收题

两份实验只需 Python 3 标准库。打开 [Google Colab](https://colab.research.google.com/)，上传相应的笔记本，选择 Python 3，依次运行五个代码格。用 CPU 即可。也可以在本目录用下列命令运行。建议使用 Python 3.9 或更高版本。

| 课堂 | 笔记本 | 本地脚本 |
|---|---|---|
| [第 2 课 · 小票计数](https://ymf1234.github.io/ai-infra-labs/rattle/02/) | [counter.ipynb](../../../02/lab/counter.ipynb) | [`python3 counter.py`](../../../02/lab/counter.py) |
| [第 3 课 · 第 256 杯](https://ymf1234.github.io/ai-infra-labs/rattle/03/) | [quota.ipynb](../../../03/lab/quota.ipynb) | [`python3 quota.py`](../../../03/lab/quota.py) |

笔记本保留了本地 Jupyter 运行结果。两份实验最后一格都留了一个故意写错的实现，供你改一行再运行。这里检查的是 **Python 模型的输入和输出**。要查看 Rattle 编译器和 AnTT 的验证情况，请回到对应课堂。

## 第 2 课 · 为什么两次都错了 255 张？

先在 `["tea", "coffee", "tea"]` 里查茶和牛奶。再试空小票、大小写、标点和空字符串。只有整项匹配才能记一杯。

二元小票只含茶和咖啡。用固定宽度的二进制数生成小票，再根据 1 的个数独立计算期望杯数。长度从 0 到 8，共有 511 张。下表统计每次查询茶的结果。

| 实现 | 算错张数 | 最短反例 | 期望与实际 |
|---|---:|---|---|
| 逐项比较 | 0 | 无 | 全部相符 |
| 漏掉末项 | 255 | `["tea"]` | 应为 1，得到 0 |
| 漏掉末项后遇到非空小票就补一 | 255 | `["coffee"]` | 应为 0，得到 1 |

正确实现另检查了咖啡数、牛奶数，以及 4,097 个切分位置。改好第 5 格的 `my_count` 后，七个固定用例和 511 张小票都应算对。

原书为 Alexy Khrabrov 的《Rattle Eats Rust》。这一课对应 [§1.4](https://firstpair.org/read/rattle-eats-rust/#who-did-the-proving)、[第 2 章](https://firstpair.org/read/rattle-eats-rust/#2-the-rust-developer-takes-the-first-shift)、[第 4 章](https://firstpair.org/read/rattle-eats-rust/#4-one-file-two-compilers) 和 [§§7.1–7.2](https://firstpair.org/read/rattle-eats-rust/#an-answer-independent-of-the-loop)。对照 [Anthropic 官方指南中的 Rust 方言](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md#starting-without-proofs)，思考内存安全能否排除少算一杯。

## 第 3 课 · 计到 255 后按下接单键

从 254 开始点两次。第一次得到 `Some(255)`，第二次得到 `None`，计数保留为 255。若第二次收到 `Some(0)`，收银台会把数字保存成 0。

下面每格统计满足所选条款的输入数。输入共有 256 个。某条款的前提不成立时，它不会限制返回值。

| 实现 | 同时要求两条 | 只要求 room | 只要求 full |
|---|---:|---:|---:|
| 正常接单 | 256 | 256 | 256 |
| 满时错误返回 `Some(0)` | 255 | 256 | 255 |
| 有空间却返回 `Some(n)` | 1 | 1 | 256 |

改好第 5 格的 `my_admit` 后，检查两次点击的返回值和全部 256 个输入。第 1 格的 `next_cup` 对应原书的 `next`，用 Python 异常演示调用条件不成立的情形。Rattle 的前置条件由已验证的调用方负责证明，不会自动插入这一运行时异常。

这一课对应 [《Rattle Eats Rust》§§6.1–6.4](https://firstpair.org/read/rattle-eats-rust/#6-the-256th-cup)，可对照 [Anthropic 官方指南的契约说明](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md#contracts)。
