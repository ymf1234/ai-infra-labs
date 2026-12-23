# Rattle 原生实验 · 第 04 至 15 课

第一次动手，建议先比较 **ticket、reuse、lost**。三份源码都写了两次 `read(&ticket)`，只有第一份能完成构建。接着比较 **tally、tallybad、thin**，看看把一个比较符写错和少写一条证明依据有何不同。

[回到学习目录](https://ymf1234.github.io/ai-infra-labs/rattle/) · [全部编译诊断与输出](%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt) · [复测摘要](%E5%A4%8D%E6%B5%8B%E6%91%98%E8%A6%81.txt) · [交班程序的 ELF 头](ELF.txt)

## 按课找代码

表中“拒绝”表示**构建时**未能通过。程序在运行时答复顾客“拒绝接单”是另一件事。可先打开每行的源码，预测结果，再核对输出。

| 课 | 可运行的入口 | 反例与观察点 |
|---|---|---|
| 04 | [ticket](ticket/src/main.rt) 读两次再兑换一次。[allowdrop](allowdrop/src/main.rt) 让存根离开作用域 | [reuse](reuse/src/main.rt) 重复移动、[lost](lost/src/main.rt) 丢失线性值，均拒绝 |
| 05 | [at](at/src/main.rt) 由调用者保证下标在界内。[lookup](lookup/src/main.rt) 允许任意下标 | [badindex](badindex/src/main.rt) 把严格小于放宽到小于等于，拒绝 |
| 06 | [scan](scan/src/main.rt) 打印 9。[AnTT 证明](scan/specs/Lib.antt) 对任意自然数列表和起点成立 | 举例把起点改成 254，两笔加一后超出一个字节 |
| 07 | [pick](pick/src/main.rt) 打印最大值、平局结果和两箱各取一半的总数 | [pickbad](pickbad/src/main.rt) 对调两个分支的结果，拒绝 |
| 08 | 本课在学习包的 `math/report.rs` 运行 Rust 报表 | 不计入本页 Rattle 工程总数 |
| 09 | [even](even/src/main.rt) 从 0 增加到 2 | [odd](odd/src/main.rt) 破坏偶数性质，[stay](stay/src/main.rt) 没有增加，均拒绝 |
| 10 | [tally](tally/src/main.rt) 数出严格大于阈值的元素 | [tallybad](tallybad/src/main.rt) 多算等于阈值的项，[thin](thin/proofs/Invariants.antt) 省去上界，均拒绝 |
| 11 | [pair](pair/src/main.rt) 先后用两组类型调用泛型函数 | [unbound](unbound/src/main.rt) 缺少允许丢弃第二项的界，拒绝 |
| 12 | [workers](workers/src/main.rt) 取得两把锁并等待工作完成。[pause](pause/src/main.rt) 手动轮询两个异步任务 | 观察值不构成无死锁或调度公平性的证明 |
| 13 | [lanes](lanes/src/main.rt) 四个字节同时加一。[手写证明](lanes/proofs/Lib.antt) 核对四个结果 | 第一项从 255 回绕到 0，符合这个函数的契约 |
| 14 | 沿用第 03 课的杯数案例，也可用下方的 `shift` 查看文件头 | ELF 头能辨认文件格式，不能证明接单规则 |
| 15 | [shift](shift/src/main.rt) 先处理零杯和超额，再接收整批订单 | 先看五条输出，再遍历 65,536 组输入 |

## 运行环境

本专题固定官方提交 [3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。先解压学习包，在含有 `native` 和 `lab` 的目录打开终端。浏览器实验只需要浏览器。用 Rattle 编译需要支持 AVX2 的 x86-64 Linux 环境。macOS 或 Windows 读者可以先完成互动课，再到具备条件的 Linux 环境跑下面的命令。

### 路线 A · 使用预编译工具链

下面使用 [rattleup 的社区发布包](https://github.com/mikamika06/rattleup/releases/tag/rattle-3237c1496)。它由第三方构建，含预先检查过的标准库材料。文件摘要能核对下载内容，无法替代对发布者与构建环境的信任。只在一次性的隔离环境里运行，别挂载私有代码、凭据或共享缓存。已装好该版本的读者可直接运行下方的检查命令。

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
  echo "894c67342d0736805b0720beb747e27a06b678e7fa60569d4b3e4a82b6f83930  bin/rattle-run" | sha256sum -c -
  sha256sum --quiet -c SHA256SUMS
  cd ../..
  mv "$tmp/rattle-x86_64-linux" ./
)
```

上面的解压步骤保留压缩包。如果 `.tools/rattle-x86_64-linux` 已存在，先检查版本，避免覆盖。新开终端时，回到学习包根目录再运行下面的 `export`。如果工具已在系统路径中，可以省略它。

```bash
export PATH="$PWD/.tools/rattle-x86_64-linux/bin:$PATH"
rattle-run --proved native/ticket
rattle-run --proved native/scan
rattle-run --proved native/tally
rattle-run --proved native/shift
```

命令要指向**整个工程目录**，以便加载 `proofs/` 和 `specs/`。请保留 `--proved`。这个版本的社区包装器默认跳过证明，不处理 Bazel 配置或 `#[test]` 测试入口。一次构建成功只说明所选工程在这套工具链与假设下通过检查。需要证明的性质仍要自己写入契约。

### 检查单课或整套实验

除上述环境外，检查脚本需要 Python 3.9 或更高版本，只使用标准库。下面三条命令可单独运行。第一条检查第 04 课，第二条显示第 10 课的详细诊断，第三条检查全部工程并额外遍历交班程序。直接运行反例会产生非零退出码。脚本只有在诊断与预期相符时才把拒绝记作成功。

```bash
python3 native/check.py ticket reuse lost allowdrop
python3 native/check.py --verbose tally tallybad thin
python3 native/check.py --sweep
```

本次完整检查有 **13 个程序通过并核对输出，9 个反例按预期拒绝**。其中 3 个反例卡在所有权或泛型约束上，6 个卡在证明上。脚本要求每个构建在 240 秒内结束，超时或找不到工具链都会报错。其他版本的诊断措辞可能不同。复现本页记录用 `python3 native/check.py --verbose --sweep`。

本次实测用分配了 4 个虚拟 CPU 和 8 GiB 内存的 Linux 虚拟机，支持 AVX2。检查脚本使用 Python 3.14.6。编译、运行时用 `bwrap --unshare-all` 断开外网，把课程目录与工具链只读挂载进沙箱。这是预编译工具链的实测环境，源码自举的资源需求另见路线 B。

### 再试四次，只改动一处

先确认正常版本通过，再运行下面两条命令。[probe.py](probe.py) 在四份临时副本里各换一处，原工程保持不变。脚本逐一核对退出码和诊断，四个副本不计入 22 个工程。可以先读源码预测结果，最后看[四次复核的实际诊断](%E8%AF%81%E6%98%8E%E5%A4%8D%E6%A0%B8.txt)。

```bash
python3 native/check.py scan pick lanes shift
python3 native/probe.py
```

| 工程 | 改动 | 应当怎样读错误 |
|---|---|---|
| `scan` | 递归证明把更新后的起点换成旧起点 | `omega` 缺少能用上的归纳假设。它列出的数值未必构成真实反例 |
| `pick` | 把一条分支的证明换成 `?` | `this hole needs` 展示此处还需要证明什么，下面列出可用条件 |
| `lanes` | 契约把第一个结果改成 255 | 手写证明算出 0，和新契约不符 |
| `shift` | 将拒绝条件中的 `>` 改成 `>=` | `returns-clause-accept` 失败。已有 253 杯再加 2 杯，恰好装满也会被错误地拒绝 |

## 读懂失败的原因

- **第 04、11 课**　`reuse` 的第一次 `redeem` 已经拿走了券。`lost` 缺少最后的消费动作。泛型的 `unbound` 在解构后只取走第一项，第二项的类型却没有 `Drop` 界。三个例子连正常的所有权检查都没有走完。
- **第 05 课**　`badindex` 的目标 `in_bounds-orders` 需要下标严格小于长度。即使入口给出合法的 2，前提也允许在三项小票上读取下标 3。正确版用 [HasAt](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/core/specs/Sequences/Slice.antt#L34-L35) 把返回值和原位置联系起来。运行 `lookup` 时，找到编码 0 会打印 `found 0`，查不到才打印 `missing`。
- **第 07 课**　先看 [larger 的定义](pick/specs/Lib.antt)，再看 [max 的两条证明路径](pick/proofs/Lib.antt)。`pickbad` 在证明中的 `grind_qf` 处报错。诊断给出 `x = 0, y = 2`，实际返回 0，承诺返回 2。改回分支的取值即可。另一个函数 `boxes` 使用 `prove!`，中间事实只在证明中存在。
- **第 09 课**　`odd` 故意省略方法的步长保证，仅将偶数加一，仍然会在 `invariant_of-result` 失败。`stay` 把原来的偶数直接装回去，类型不变量成立，方法承诺的 `returns-clause-step` 却无法成立。
- **第 10 课**　对照 [规格](tally/specs/Lib.antt) 与 [循环不变量](tally/proofs/Invariants.antt)。`tallybad` 在 `loop-x-preserved` 失败，一张编码为 0 的单子、阈值 0 就足以反驳它。`thin` 的执行代码和正确版相同，缺了“已计数加剩余项数不超过原长度”这条上界，默认策略无法完成 `overflow_add-count`。这条错误本身不代表运行时真的发生过溢出。

## 哪些结论能带走

**第 06 课**　[scan-eq](scan/specs/Lib.antt) 在更短的列表上使用更新后的起点。AnTT 检查的是任意自然数列表上的累加关系。`opening` 的契约另外把一个固定字节运算接到 `scan 7 [ 1, 0, 1 ]`。这两项都没有验证文本到饮料编码的转换。

**第 12 课**　根据 [thread::join](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/thread.rt#L49-L68)，第一个闭包在新线程运行，第二个在当前线程运行。二者均先锁库存，再锁销量。这个例子用了普通 `Mutex`，输出 `free 0 sold 2 visits 2` 是观察结果。想进一步研究无死锁证明，可以对照官方 [counter 工程](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/counter)。它使用分级锁，入口标有 `#[total]`，通过退出状态给出结果。

`pause` 用 `&pin mut` 轮询两个独立的 future。第一个等在 `pending()`，第二个直接给出 `ready 7`。程序没有唤醒第一个任务，也没有实现执行器。

**第 13 课**　[整数向量加法](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/core/src/simd/integers.rt#L41-L53) 逐车道组合两个列表。[无符号车道规格](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/core/specs/Numbers/Simd.antt#L97-L102) 按位宽取模。在本课的手写证明中，先使用向量加法的后置条件，再代回数组构造和广播的保证，把四次加法都按 256 取模。这里只验证给定四个输入的结果，不据此推断程序加速了多少。

**第 15 课**　`shift` 的 `add_batch` 对两个字节的全部取值给出契约。拒绝要同时返回失败标志和原杯数。执行 `python3 native/check.py --sweep shift` 时，脚本会在临时目录里保留 `add_batch` 和 `show`，只把五个例子的入口改成两层遍历，再做一次带证明构建。Python 用整数加法独立计算每个输入应打印的整行，与新程序实际输出逐行比对。32,640 组接受，32,896 组拒绝。这份遍历记录属于临时入口，下面导出的是原来的五行演示程序。

### 第 14 课 · 检查交班程序的文件头

```bash
(
  set -eu
  tmp=$(mktemp -d)
  rattle-run --proved --threads 3 -o "$tmp/shift" native/shift
  od -An -tx1 -N4 "$tmp/shift"
  od -An -tx1 -N20 "$tmp/shift"
  sha256sum "$tmp/shift"
)
```

前四字节为 `7f 45 4c 46`，后面三个可打印字符是 ELF。第 5 字节 `02` 表示 64 位，第 6 字节 `01` 表示小端序。偏移 18 的 `3e 00` 对应 x86-64。记录中的 SHA-256 只标识那次生成的文件。命令在临时目录里保留可执行文件，课堂包不分发它。[格式说明](https://man7.org/linux/man-pages/man5/elf.5.html)

## 另一条构建路线

### 路线 B · 按[官方说明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source)从源码构建

需要独立的 x86-64 Linux 环境、AVX2、网络、Git、GCC、Bash 4.4 以上、GNU coreutils 8.31 以上、rustup 和以 `bazel` 为命令名的 Bazelisk。官方给出的源码自举参考条件为 32 GiB 内存，12 核约 4 至 6 小时。已有编译器时，官方列出的常规环境要求是 16 GiB 内存、约 10 GB 磁盘。为源码、依赖和缓存多留磁盘空间。

在学习包根目录的 Bash 中执行。代码会新建 `rattle-src`，把示例复制进内层 Rattle 工作区。已有同名目录时先换一个空目录以免混用。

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
  mkdir closinglab
  for src in "$course"/native/*/src; do
    cp -R "${src%/src}" closinglab/
  done
  bazel run //closinglab/scan:scan
  bazel run //closinglab/shift:shift
)
```

后续在 `rattle-src/rattle` 里用 `bazel build //closinglab/tallybad:tallybad` 复现错误，或用 `bazel run //closinglab/tally:tally` 运行入口。此时编辑的是 `closinglab` 中的副本。普通构建会检查证明，别加 `--output_groups=code`、`proved = False` 或 `--unproved` 来消除报错。两条路线的信任范围和输出格式有差异，本课的实测采用路线 A。

## 资料与许可

路线 B 仅按官方说明整理，未在本次实测中从零构建。官方仓库明确说明这是未经安全审计、存在已知缺口的[研究预览](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。请在隔离环境里学习，避免用于生产或验证不受信任的代码。验证边界见[官方威胁模型](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)。

- 第 06 课的累加关系参考 Alexy Khrabrov 的独立教材 [Rattle Eats Rust §3.4](https://firstpair.org/read/rattle-eats-rust/#carry-the-statement-into-antt)，这里使用课堂工程内的 AnTT 规格，并为固定算例增加了可执行入口。
- 第 07、09 课根据官方[指南](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md)和 [max 示例](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/separate/a)改写。第 10 课改编自[循环参考例](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md#a-loop)。保留上游 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
