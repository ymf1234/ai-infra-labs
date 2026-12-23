# 咖啡店的 Rattle 实验

第 2 课的三份共享文件分别是 `counter`（逐项比较）、`miss`（漏末项）、`patch`（漏末项后非空补一）。打开命令行，进入含有 `native` 的目录。只想核对 Rust 的结果，可以先用 Rust 工具链和 Python 3 运行这一条命令。

```bash
python3 native/compare.py
```

脚本先交给 rustc 编译、运行每个 `src/main.rs`，再从同一源码提取计数函数，另接一个测试入口，检查长度 0 到 8 的二元小票。对照结果在 [Rust对照.txt](Rust%E5%AF%B9%E7%85%A7.txt)。

## 用 Rattle 复现

本专题固定官方提交 [3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。先解压学习包，在含有 `native` 和 `lab` 的目录打开终端。浏览器实验只需要浏览器。用 Rattle 编译需要支持 AVX2 的 x86-64 Linux 环境。macOS 或 Windows 读者可以先完成互动课，再到具备条件的 Linux 环境跑下面的命令。

### 路线 A · 使用预编译工具链

下面使用 [rattleup 的社区发布包](https://github.com/mikamika06/rattleup/releases/tag/rattle-3237c1496)。它由第三方构建，含预先检查过的标准库材料。文件摘要能核对下载内容，无法替代对发布者与构建环境的信任。只在一次性的隔离环境里运行，别挂载私有代码、凭据或共享缓存。已装好该版本的读者可以直接从第二段运行。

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
  sha256sum --quiet -c SHA256SUMS
  cd ../..
  mv "$tmp/rattle-x86_64-linux" ./
)
```

上面的解压步骤保留压缩包。如果 `.tools/rattle-x86_64-linux` 已存在，先检查版本，避免覆盖。新开终端时，回到学习包根目录再运行下面的 `export`。如果工具已在系统路径中，可以省略它。

```bash
export PATH="$PWD/.tools/rattle-x86_64-linux/bin:$PATH"
rattle-run --proved native/counter
rattle-run --proved native/guard
rattle-run --proved native/cups
```

第一条运行第 2 课的七个输入，后两条分别以等于和小于为条件，演示第 3 课的两种分支顺序。再**单独**运行下面这条，观察满额保证如何拒绝返回成功的零。预期命令以非零状态结束。

```bash
rattle-run --proved native/reset
```

请保留 `--proved`。这个社区包装器默认跳过证明，且不会核验 `#[test]` 项。本专题把每个案例写成独立程序，目录名与包名一致。运行其他例子时把 `reset` 换成对应的目录名。打印文字还要与预期输出比对。

一键检查整套例子需要 Python 3.9 或更高版本。在学习包根目录执行下面的命令。

```bash
python3 native/check.py
```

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
  mkdir cafelab
  for src in "$course"/native/*/src; do
    cp -R "${src%/src}" cafelab/
  done
  bazel run //cafelab/counter:counter
  bazel run //cafelab/cups:cups
)
```

后续在 `rattle-src/rattle` 里用 `bazel build //cafelab/reset:reset` 复现错误，或用 `bazel run //cafelab/guard:guard` 运行入口。此时编辑的是 `cafelab` 中的副本。普通构建会检查证明，别加 `--output_groups=code`、`proved = False` 或 `--unproved` 来消除报错。两条路线的信任范围和输出格式有差异，本课的实测采用路线 A。

### 与原书的区别

本课附带的 `BUILD.bazel` 用于放在官方内层工作区中，上文用 `//` 引用本地规则。原书 [§4.2](https://firstpair.org/read/rattle-eats-rust/#give-bazel-the-same-source) 用独立外部模块，引用以 `@rattle//` 开头。源码路线按文档整理，未在本次实验从头自举。社区预编译包装器会直接读源文件和证明目录，不用这些 Bazel 文件。

| 目标 | 代码位置 | 比较内容 |
|---|---|---|
| 小票与补丁 | `counter`、`miss`、`patch` 的 `src/main.rs` | 同一份文件在两个编译器下的七行输出 |
| 词频规则 | `fold/src/main.rt` | 显式选择 Rust 方言，整理三个单词后统计 |
| 第 256 杯 | `cups`、`guard` 的 `src/main.rt` | 调换两个分支的顺序 |
| 满额处理 | `reset`、`gap` | 满额答复同样错误，只差一条保证 |
| 未满处理 | `stuck` | 有位时仍返回原数 |
| 调用和算术 | `forbidden`、`unchecked` | 一个错误在调用处，一个在函数体内 |
| 逐一复查 | `sweep` | 打印每个字节对应的接单答复，由检查脚本逐行比对 |

`proofs/Lib.antt` 引用默认策略。运行时传整个示例目录才能同时带入这个文件。完整课堂记录见[运行记录](%E8%BF%90%E8%A1%8C%E8%AE%B0%E5%BD%95.txt)，原书代码与课堂版的复核分开记录。

### 可选 · 从出版社原始文件复核

本课依照 Alexy Khrabrov 的[教材仓库](https://github.com/firstpair/rattle-eats-rust/blob/bdf289b724336f280b7901b53fe7d51fa0dd3664/README.md)首版记录检出五份文件。需要已配置路线 A、Python 3 和 Git。在隔离环境中拿到可信源码，检查文件之后再运行。已有教材仓库时，直接用本地路径替换最后一行的参数。

```bash
git clone https://github.com/firstpair/rattle-eats-rust.git rer-book
git -C rer-book checkout --detach bdf289b724336f280b7901b53fe7d51fa0dd3664
python3 native/book.py rer-book
```

[book.py](book.py) 只读本地检出，逐一核对五份文件的 SHA-256，在临时目录构造两个实验。第一项把 `counter` 的主文件和证明配置按原样交给包装器。有 rustc 时先另跑 Rust 基线。第二项把原书 `quota/src/lib.rt` 作为 `quota.rt` 模块，在原书 `till/src/main.rs` 顶部加一行 `mod quota;`，并沿用原库的自动策略。预期输出依次为茶 2、牛奶 0，以及接受 255、已满。这里验证了单包两模块的写法。原书用 Bazel 组织成两个包，仍应按原书 §6.3 独立复现跨包构建。

[返回学习目录](https://ymf1234.github.io/ai-infra-labs/rattle/)
