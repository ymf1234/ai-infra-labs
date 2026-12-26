# PyTorch 编译与性能诊断 · 第 601–620 课

一个很小的四分类打分函数，编译器把四个逐项操作合到了一个内核里。拿同一批 16 条输入实际计时，首轮普通执行的中位用时是 21.8315 微秒，编译后是 65.2745 微秒。为什么会有这样的结果？先把首调、持续运行和诊断工具分开，再看两轮原始记录。

## 先核对作者记录

进入 `season31/lab` 目录，下面的查看和测试命令只需要 Python 3.9 或更高版本的标准库。

```bash
python3 lab.py show 601
python3 lab.py show 604
python3 lab.py show 607
python3 lab.py show 615
python3 lab.py show 620 --input repeat.json
python3 -B -m unittest -v test_lab.py
```

`show` 支持 601 到 620 的任意课号。默认读[首轮记录](results.json)，另可对照[第二轮记录](repeat.json)。[11 项记录测试](test_lab.py)会重新计算中位数、P95、分桶、分流和上线条件，逐课核对命令输出。通过这些测试只表示随课记录内部一致。若要在自己的机器上运行性能实验，请继续下面的步骤。

## 准备独立环境

首次实测使用 Intel Mac，i7-9750H，Python 3.9.6、PyTorch 2.2.2、NumPy 1.26.4、Apple Clang 17 和 LLVM 20 的 OpenMP 头文件。两轮都在同一台机器上完成，后台另有视频任务，未控制处理器频率和其他进程占用。这里只测 CPU，不能推断 GPU、其他编译器、其他模型和生产吞吐。

本课为了复现具体的算子名和断图位置，固定了历史版本的[导出和编译接口](https://github.com/pytorch/pytorch/blob/v2.2.2/torch/__init__.py)。作者在已有的 Python 3.12.11 环境里可以做普通张量计算，但同一版本的 Dynamo 拒绝启动，随后改用独立的 Python 3.9.6 运行体验证。若使用较新版本，可参考[当前编译教程](https://docs.pytorch.org/tutorials/intermediate/torch_compile_tutorial.html)，并重新采样。旧版本用于隔离教学实验。脚本使用本地产生的随机张量，无需下载或加载外部模型。

在已准备好对应版本 Python、C++ 编译器和 OpenMP 支持的终端运行以下命令。安装依赖时需要网络或本地安装包。可替换为已验证的解释器路径。

```bash
python3.9 -m venv env31
env31/bin/python -m pip install -r requirements.txt
env31/bin/python -c 'import torch,sys; print(sys.version, torch.__version__)'
```

macOS 的复现还要准备 OpenMP。以下做法适用于本次测试机器已有的 LLVM 头文件和 Intel 版本的 PyTorch 运行库。先检查路径，若你的系统已经有可用的 OpenMP 目录，可只设置 `OMP_PREFIX` 指向带 `include/omp.h` 与 `lib` 的对应目录，使用匹配的编译器和运行库。不要替换系统文件。其他平台不需要照抄下面的路径。

```bash
export CXX=/usr/bin/clang++
export OMP_PREFIX="$PWD/omp31"
mkdir -p "$OMP_PREFIX/include" "$OMP_PREFIX/lib"
cp /usr/local/opt/llvm/lib/clang/20/include/omp.h "$OMP_PREFIX/include/"
torchlib="$(env31/bin/python -c 'import torch,pathlib; print(pathlib.Path(torch.__file__).parent/"lib")')"
test -f "$torchlib/libiomp5.dylib" && ln -s "$torchlib/libiomp5.dylib" "$OMP_PREFIX/lib/libomp.dylib"
```

遇到找不到编译器时，先检查 `"$CXX" --version`。若缺少 `omp.h`，请核对 OpenMP 头文件和对应运行库。若系统没有该历史版本的安装包，先查看[官方版本安装说明](https://pytorch.org/get-started/previous-versions/)。采用另一套环境时，请将环境变更和实验记录放在一起。

## 实际跑一次

```bash
env31/bin/python -B lab.py run --out run31a
env31/bin/python -B lab.py show 603 --input run31a/results.json
env31/bin/python -B lab.py show 620 --input run31a/results.json
env31/bin/python -B lab.py run --out run31b
```

[运行入口](lab.py)只接受新的输出目录，避免覆盖上一轮记录。每次运行都会创建自己的缓存和独立工作进程。首次编译需要等待，负载较重时可能持续数分钟。脚本把线程数和编译工作线程设为一，先固定生成器种子 31，再依次生成权重和输入。没有训练步骤，输出的类别也没有顾客业务标签。只验证计算复现与执行成本。

运行过程中会分阶段写入 `results.json`。完整结束时应包含 601–620 的二十个键。诊断原始时间线位于新目录的 `trace.json`，用支持 Chrome trace 格式的本地查看器打开，搜索 `input_clone` 和 `compute_scores`。原始时间线可能包含机器环境信息，仅保留在自己的运行目录。随课文件只保存算子汇总和一段相对时间线。编译缓存仅用于同一环境本地复测。

## 按课核对证据

| 课号 | 核对方法 |
|---|---|
| 601 | 随机输入为 16 行 32 列，权重为 32 行 4 列。先做矩阵乘法，再乘 0.125、加 0.25、执行 ReLU 和平方。以每行最大分数的位置表示柜台。 |
| 602 | 分开记录导入 torch、建立输入与权重、第一次普通调用和稳态计时。三个独立计时段之间有未覆盖的配置步骤。 |
| 603–605 | 先做五次准备，用 CPU Profiler 采集八次带复制的调用。另外单独用 Profiler 采集八次去掉克隆的调用。每次完整克隆涉及 2048 字节的输入。比较耗时时移除分析器和命名标记，计时路径只相差输入克隆。 |
| 606–608 | 使用 `torch.compile(score, backend="inductor", fullgraph=True, dynamic=False)`，分开计量包装和首次调用。生成缓存中能看到 `cpp_fused_add_mul_pow_relu_0`。一次生成内核计数不包括所有外部库调用。 |
| 609–610 | 非连续输入来自转置、连续化、再转置。相同值对应两组步幅。批量测试采用 1、16、128、1024，先核对对应输出，再测预热后的时间。 |
| 611–613 | 用 `torch._dynamo.explain` 检查张量条件分支和取标量的中断，再用张量选择与直接保留求和结果复核。严格模式用 eager 后端隔离捕获失败。接口和错误类型可能随版本变化。 |
| 614–615 | 用自定义计数后端读取捕获图交付次数，直接返回图的前向函数。每行独立打分，第一维是本批记录序列的长度。固定长度捕获六次，动态形状一次，补到 4 或 8 行后两次。行数从 34 增加到 44，裁去补位后逐批核对。图交付次数并非本机代码的生成次数。 |
| 616–617 | 两个独立进程依次使用不同的空编译目录。第三个新进程读取第一份目录。内层只计包装与第一次执行，外层包含启动、准备与退出。文件名、大小和修改时间未变表示没有观察到重写，不能据此得出精确命中率。未清空系统文件缓存。 |
| 618 | 只把 16 行送到提前准备的编译路径，其他形状使用普通方式。6 次调用共 312 行，其中 3 次、48 行经过编译路径。这是分流演练。 |
| 619–620 | 按普通执行为参考，同时比较分数、获胜编号、中位时间、高分位和一万次后续调用预算。五项全部满足才启用当前批量的编译路径。 |

代码和时间线细节见[完整测量脚本](measure.py)、[PyTorch Profiler 教程](https://docs.pytorch.org/tutorials/recipes/recipes/profiler_recipe.html)及[本次 Dynamo 版本](https://github.com/pytorch/pytorch/blob/v2.2.2/torch/_dynamo/eval_frame.py)。

## 为什么这次保留普通方式

| 16 行一批 | 首轮 | 复测 |
|---|---:|---:|
| 创建编译包装对象，毫秒 | 11.7934 | 26.2971 |
| 第一次调用编译路径，毫秒 | 4954.0683 | 11081.7684 |
| 普通方式中位用时，微秒 | 21.8315 | 37.005 |
| 编译后中位用时，微秒 | 65.2745 | 110.846 |
| 普通方式 P95，微秒 | 22.794 | 60.168 |
| 编译后 P95，微秒 | 71.773 | 217.307 |

每条稳态计时路径先预热 20 次，随后用 `perf_counter_ns` 逐次读 200 次 CPU 函数调用，取排序后的第 190 个值为 P95。计时包含 Python 调用，未扣除计时器自身成本。每轮各组分时测量，次序固定。第 607 和 619 课共用同一组数据，第 610 课重新采集了四个尺寸的样本。

两轮分数最大绝对差均为零，16 条编号都对齐。数值检查使用 `rtol=1e-5`、`atol=1e-6`，这些界限只针对本课示例。额外首次成本采用包装加首次调用，再扣除一次已预热的普通执行代表值。后续每次节省量按普通中位数减编译中位数估计，两轮都为负，增加调用次数无法抵消正的首次额外成本。

同一台电脑上的两轮中，非连续输入直接打分与先整理再打分的快慢顺序发生了反转。编译缓存复用的时间差也有波动。读者复测时应增加交错顺序、后台负载记录和更接近真实需求的输入规模。课堂中的演练决策不替代现场验收。
