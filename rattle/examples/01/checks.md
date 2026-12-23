# 课堂核查记录

资料和实测日期为 2026 年 12 月 23 日。示例针对 [Anthropic 的研究预览提交 3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)，后续工具的诊断措辞可能有变化。

## 真实 Rattle 检查

- 使用 macOS 上单独创建的 x86-64 Linux 虚拟机，4 个虚拟 CPU，支持 AVX2，分配 8 GiB 内存。这个配置只说明本次小例子可以运行，不代表能从源码构建官方工具链。
- [社区包 rattleup](https://github.com/mikamika06/rattleup/releases/tag/rattle-3237c1496) 从 GitHub 下载。核对发行文件、包内清单和编译器摘要。在 Linux 隔离环境里用已下载的归档代替网络获取，复测安装说明中的解包、校验和安装路径。编译器与程序在断网沙箱内运行，课程源码及工具链以只读方式提供。
- 预编译归档 SHA-256 为 `71fce15c5c67b74e81a5236d9e5d1a3018adb6ad7244cd82bafa6cd810b3d78f`，编译器为 `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`。摘要匹配不构成官方签名。Bazel 源码自举路径按[官方说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md)编写，未执行。预编译路线依赖第三方构建及已检查的标准库材料。
- [原生实验说明和结果](native/README.md)　[10 个程序运行记录](native/%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)　[手写证明对照](native/%E5%88%86%E6%94%AF%E8%AF%81%E6%98%8E%E5%AF%B9%E7%85%A7.txt)　[一键检查](native/check.py)
- 实验使用 `rattle-run --proved --threads 3`。对成功项另外比较标准输出。对故意错误的案例，核对错误类别和目标，单有非零退出码不足以通过验收。
- `weak` 通过检查，同时确实打印了错误的库存数字。它满足的是一个过宽的条件。三个反例分别对应 `wrong` 的返回值、`bad_call` 的调用前提和 `unsafe_sub` 的减法安全。另用 `quota` 副本分别改错一支、留一处未完成证明，再恢复源码。
- 练习只处理顺序计算，未验证并发售票、支付、持久化、打印内容的形式化规格或生产安全性。请参阅[官方信任边界](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)。

## 对照实验

本地执行了 [Python 脚本](../../01/lab/tickets.py) 和 [笔记本](../../01/lab/tickets.ipynb)，输出一致。单席对照覆盖全部 255 个合法输入并另查 0。多席对照覆盖所有 65,536 组输入。未登录云端 Colab。网页里的两个实验使用本地 JavaScript 模型，独立于原生工具链。

视频使用合成普通话讲解和中文字幕。课堂中的 Python 练习在本地执行，Colab 链接供读者自行实验。
