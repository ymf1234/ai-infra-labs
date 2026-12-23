# Rattle 原生实验

本专题固定官方提交 [3237c1496](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)。先解压学习包，在含有 `native` 和 `lab` 的目录打开终端。浏览器实验只需要浏览器。执行 `.rt` 需要支持 AVX2 的 x86-64 Linux 环境。macOS 或 Windows 读者可以先完成互动课，再到具备条件的 Linux 环境跑下面的命令。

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
rattle-run --proved native/hello
rattle-run --proved native/weak
rattle-run --proved native/single
```

这三个程序依次应打印 `Hello, Rattle!`、`0`、`7`。再**单独**运行下面这条，观察精确契约如何拒绝清零。预期命令以非零状态结束。

```bash
rattle-run --proved native/wrong
```

请保留 `--proved`。这个社区包装器默认跳过证明，且不会核验 `#[test]` 项。本专题把每个案例写成独立程序，目录名与包名一致。运行其他例子时把 `wrong` 换成对应的目录名。打印文字还要与预期输出比对。

一键检查整套例子需要 Python 3.9 或更高版本。在解压后的 `Rattle入门` 目录执行下面的命令。

```bash
python3 native/check.py
```

### 路线 B · 按官方说明从源码构建

需要独立的 x86-64 Linux 环境、AVX2、网络、Git、GCC、Bash 4.4 以上、GNU coreutils 8.31 以上、rustup 和以 `bazel` 为命令名的 Bazelisk。官方给出的源码自举参考条件为 32 GiB 内存，12 核约 4 至 6 小时。已有编译器时，官方列出的常规环境要求是 16 GiB 内存、约 10 GB 磁盘。为源码、依赖和缓存多留磁盘空间。

在解压后的 `Rattle入门` 目录的 Bash 中执行。代码会新建 `rattle-src`，把示例复制进内层 Rattle 工作区。已有同名目录时先换一个空目录以免混用。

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
  mkdir ticketlab
  for src in "$course"/native/*/src; do
    cp -R "${src%/src}" ticketlab/
  done
  bazel run //ticketlab/hello:hello
  bazel run //ticketlab/single:single
)
```

后续在 `rattle-src/rattle` 里用 `bazel build //ticketlab/wrong:wrong` 复现错误，或用 `bazel run //ticketlab/gate:gate` 运行入口。此时编辑的是 `ticketlab` 中的副本。普通构建会检查证明，别加 `--output_groups=code`、`proved = False` 或 `--unproved` 来消除报错。两条路线的信任范围和输出格式有差异，本课的实测采用路线 A。

### 文件怎么找

| 包内路径 | 打开它的时机 |
| --- | --- |
| `src/main.rt` | 阅读程序、函数签名与契约 |
| `proofs/Lib.antt` | 查看自动策略或手写证明 |
| `specs/Lib.antt` | 阅读契约所调用的规格定义，见 `quota` |
| `BUILD.bazel` | 检查官方构建路线使用的包名、依赖与构建方式 |

`BUILD.bazel` 里的 `//bazel:rules.bzl` 按内层官方工作区解析。在解压后的 `Rattle入门` 目录直接执行 `bazel run` 找不到规则时，先检查所在目录。不要用 `cargo run` 来编译这里的普通 `.rt` 文件。

### 原生验证记录

本次实跑使用独立的 x86-64 Linux 虚拟机与断网沙箱。核对了社区发布包、编译器及包内清单的摘要，再执行 `rattle-run --proved --threads 3`。以下分别列出通过并运行的程序，和预期会被拒绝的程序。表中“通过”指所写的证明目标通过检查并且样例输出与预期相符。

| 示例 | 观察结果 | 核对重点 |
| --- | --- | --- |
| `hello` | 通过，输出 `Hello, Rattle!` | 带输出的入口 |
| `weak` | 通过，输出 `0` | 契约过宽，程序把余票清零 |
| `wrong` | 按预期拒绝 | 返回保证不成立，试 left = 2 |
| `single` | 通过，输出 `7` | 精确契约，扣一席 |
| `bad_call` | 按预期拒绝 | 调用方在 0 席时仍调用 take |
| `unsafe_sub` | 按预期拒绝 | 没有排除 0，减法可能下溢 |
| `gate` | 通过，输出 `sold out / ok 0 / ok 7 / ok 254` | 先拒绝售罄，再检查成功分支 |
| `many` | 通过，输出 `ok 5 / reject / reject / ok 0` | 成功、超订、零张、刚好买光 |
| `borrow` | 通过，输出 `7` | 可变借用结束后读取库存 |
| `quota` | 通过，输出 `3 / 2` | 可售上限的两个分支 |

多行输出用斜杠分隔。使用了社区包预先准备的依赖与标准库，未从源码自举编译器，也未执行官方 Bazel 构建。完整诊断及退出码保存在 `native/运行记录.txt`。
