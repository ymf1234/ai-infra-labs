# 第三十八季 · GPU 实机性能诊断

从一条用户请求追到一个设备内核，再回到用户等待时间。第 741–760 课共用这份工程。**本机没有 NVIDIA GPU。** 本机执行过标准库分析、三份公开报告的只读字段核验和 CPU 张量校验。所有 CUDA 采集命令均为目标机复测方法，尚未在本机执行成功。没有把 CPU 时间当作显卡时间。

## 先完成一次可复核的诊断

在本目录运行下列命令。基础部分只用 Python 标准库，本次验证使用 Python 3.12.11。

```sh
python3 lab.py show 741
python3 lab.py run 747
python3 timeline.py
python3 lab.py verify
python3 -B -m unittest -v test_lab
```

- `show` 从 [results.json](results.json) 查看来源、五步输出与解释。`run` 运行 [practice.py](practice.py) 中对应的五个函数。`verify` 重新演算全部 100 格并与留档逐项比较。
- 在 [timeline.py](timeline.py) 的副本中给 `DEMO` 加一段 `("other",58,65)`。原教学窗口 T1 为 120 微秒，五条可见活动共覆盖 64 微秒，空白 56 微秒。增加另一条流后只剩 49 微秒空白。再加一段落在现有区间内的工作，检查覆盖时长不会重复增加。
- [test_lab.py](test_lab.py) 用 500 组确定的随机区间逐点核对合并结果，并构造漏回传、未闭合、多设备、截断、输入不同、异常耗时和缺失配对等情况。SQLite 用例为手工建表，未从第三方原始报告导出。

## 第 760 课交付报告

### 一、同负载公开实机对照

[NVIDIA 计算图入门实验](https://developer.nvidia.com/blog/cuda-graphs/) 使用 Tesla V100、CUDA 10.1、每块 512 线程。固定 500000 个元素，执行 1000 步，每步启动同一短内核 20 次。主机对循环计时再平摊至每次内核调用。分析器所见内核本身约 2.9 微秒，不能当作完整调用的主机时间。

|对照|每个内核分摊的主机时间|按 20000 次反推总时长|解释|
|---|---:|---:|---|
|每次提交后等待|9.6 微秒|约 192 毫秒|主机不能提前提交下一次|
|只在步末等待|3.8 微秒|约 76 毫秒|流内顺序仍然保持，提交与设备执行有机会重叠|
|重复提交计算图|3.4 微秒|约 68 毫秒|包含首次构建，对照应选上一行|

首两行只改变等待位置，主机平均耗时降低约 60.4%，加速比约 2.53。再改成计算图约 1.12 倍。构建约 400 微秒已经计入第三行。结论适用于原文的短内核负载，不能外推到另一款设备、短生命周期请求或本季的校准层。原文给出经过舍入的平均值，缺少逐轮耗时、输出对照和功耗上限，无法复算尾延迟或批准生产变更。

[NVIDIA 求平均与矩阵乘法案例](https://developer.nvidia.com/blog/analysis-driven-optimization-finishing-the-analysis-with-nvidia-nsight-compute-part-3/) 提供了第 741、748、751、753 课的另一组证据。V100-SXM2-32GB、驱动 455.23.05、CUDA 11.1，求平均约 5.22 毫秒、矩阵乘法约 220 微秒。以 4 GiB 输入除以 5.22 毫秒，输入有效速率约 822.8 GB/s。设备内拷贝测试为 739.2 GB/s。两者工作负载与计数口径不同。该文另列 32000000 字节锁页传输，上传 12.4 GB/s，回传 13.2 GB/s。

[NVIDIA 内核融合案例表一](https://developer.nvidia.com/blog/kernel-fusion-in-nvidia-cuda-optimizing-memory-traffic-and-launch-overhead/) 用 GeForce RTX 4090 计算绝对值之和，分开执行为 2.28 与 1.23 毫秒，手动融合后 1.18 毫秒。第 757 课复算约 2.97 倍。这个案例的运算和中间数组访问量与本季乘加层不同。

### 二、可追溯的第三方采样

在 [IISc 教程](https://github.com/csl-iisc/gpu-profiling-tutorial) 中找到下列三份公开报告。工程仅保留来源、摘要和数值事实。报告可能含采集者环境、路径与网络信息，不打包原始文件，不转发原始环境。若要独立核验，仅把三份报告按原名保存在本机独立的 `samples` 目录，无需下载或运行仓库内的可执行文件。

|报告|核对到的记录|用途|
|---|---|---|
|[系统样本](https://github.com/csl-iisc/gpu-profiling-tutorial/blob/main/nvtx_gemm.nsys-rep)|Nsight Systems 2022.4.2，RTX A6000，209142 字节|仅核验文件、工具及程序标识，不声称已解码完整时间线|
|[甲](https://github.com/csl-iisc/gpu-profiling-tutorial/blob/main/pinned_gemm_report.ncu-rep)|Nsight Compute 2022.4.1，RTX A6000，pinned_gemm 32768|每线程束 L1TEX 依赖等待约 51.5 / 55.9 周期，理论和实际占用率分别为 100% 与 33.2%|
|[乙](https://github.com/csl-iisc/gpu-profiling-tutorial/blob/main/tiled_gemm_report2.ncu-rep)|Nsight Compute 2022.4.1，RTX A6000，tiled_gemm 16384|MIO 队列等待约 23.5 / 39.3 周期，理论占用率 66.7%，列出多项限制|

```sh
python3 evidence.py samples
```

[evidence.py](evidence.py) 先核实 [reports.json](reports.json) 中相应的 SHA-256，再按已知版本提取二进制中可读的诊断数字和元数据。若摘要或格式有变就停止。该程序仅适配以上三个特定文件，无法替代官方报告解析器。甲乙的程序、参数和主要等待原因不同，拒绝把百分比相减或计算版本之间的加速倍数。复算示例见第 753–755 课。

### 三、本机校准层与复测决策

[目标脚本](target.py) 使用一层逐位置仿射变换 `y = b + x * w`。输入、权重与偏移由连续下标模 257、23、19 生成，均用 float32，权重和偏移驻留在目标设备。参考值由同一组已舍入的 float32 张量转为 float64 后计算。

|路径|每次请求的输入上传计划|计算表达|要验证的单一变化|
|---|---:|---|---|
|base|2|先乘再加|独立缓冲区中的第一份上传无人读取，故意保留这一错误|
|reuse|1|先乘再加|删除无人读取的上传，保持结果回传|
|fused|1|torch.addcmul|只改计算表达，是否真的合为一次内核启动需查时间线|

本机以 Python 3.12.11、PyTorch 2.2.2 CPU 和 NumPy 1.26.4 运行，见 [cpu.json](cpu.json)。三个长度 32768、32771、1048576 分别覆盖对齐、尾部和大输入。9 个组合均通过逐项核验，最大绝对误差约 1.53 × 10⁻⁷。两个独立进程输出相同。这些结果仅确认算式、数据依赖与校验方法。

```sh
python3 target.py cpu
python3 -B -m unittest -v test_tensors
```

附加测试需要 PyTorch 与 NumPy。可在独立环境按 [PyTorch 安装向导](https://pytorch.org/get-started/locally/) 选择与本机及驱动兼容的构建。测试覆盖错误形状、元素交换、错误类型、非有限值、过期输入和重复执行。逐项误差界限为 `1e-6 + 1e-5 * abs(ref)`，先拒绝非有限值，出错时停止。精确复现另查输出摘要。更换模型时需要重新确定容差。

当前建议保留 base 作为对照，先验证 reuse，再评估 fused。**本机 GPU 延迟、设备活动条数、显存流量与硬件计数器尚无测量值。**

## 在目标机重测

使用自己有权使用的 Linux NVIDIA GPU 机器。预先安装 CUDA 版 PyTorch、NumPy、驱动及设备支持的 Nsight Systems 和 Nsight Compute。先确认工具与硬件支持情况，避免共享卡上的其他任务干扰。本例仅选一张卡，下面假设已分配索引 0。多卡、MIG 和容器环境需先核对可见设备映射。功耗只读，不改变功率上限、时钟或系统权限。

### 1. 记录设备与工具

```sh
export CUDA_VISIBLE_DEVICES=0
nvidia-smi --help-query-gpu
nvidia-smi --query-gpu=index,name,driver_version,power.limit,power.draw,temperature.gpu,clocks.sm,clocks.mem --format=csv
nsys --version
ncu --version
python3 -c 'import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())'
```

对照 [NVIDIA 查询字段说明](https://docs.nvidia.com/deploy/nvidia-smi/index.html) 和已装驱动的帮助。若字段不支持，保留 N/A，遇到无效字段名就按当前版本调整脚本的 snapshot 函数并记录差异。脚本保存查询结果的所有可见行，按分配的设备核对两端状态。前后两次瞬时快照不能证明中间没有降频。请另记同卡负载、运行编号和工具版本。

### 2. 采集一次完整请求

为避免覆盖，使用新的目录名。各版本先做 5 次热身，再给一条待分析请求添加标记。每个 trace 进程只处理一种长度和一种路径。默认 32768，可加 `--size 32771` 或 `--size 1048576` 并更换输出目录。

```sh
mkdir run01
for case_name in base reuse fused
do
  nsys profile --trace=cuda,nvtx --sample=none -o "run01/$case_name" python3 target.py trace "$case_name" --out "run01/$case_name.json"
  nsys export --type sqlite -o "run01/$case_name.sqlite" "run01/$case_name.nsys-rep"
  python3 timeline.py "run01/$case_name.sqlite"
done
```

先用 [Systems 用户指南](https://docs.nvidia.com/nsight-systems/UserGuide/index.html) 检查丢失事件警告。在主机线程上找到唯一的 request 和内部 h2d、compute、d2h。沿 CUDA 启动接口的关联编号核对设备活动、进程和上下文。设备执行可超出主机子标签，外层请求在回传完成后才关闭。上传的有效字节预期从 262144 降到 131072，回传保持 131072。对照实际方向、字节、批处理条数与内核名。若锚点不全、命令失败或采集截断，先查明原因再重录。

[timeline.py](timeline.py) 按 [Systems 导出表说明](https://docs.nvidia.com/nsight-systems/AnalysisGuide/index.html) 只读查询 NVTX、KERNEL 和 MEMCPY，要求单进程、单上下文、闭合的同步选区。核对该窗口内的活动，不自动证明因果关系。未统计其他进程、MEMSET 或未跟踪事件。输出为纳秒，教学 T1 用微秒。表名、方向枚举或列不匹配时请按导出版本查实际表结构，不能把解析失败当成空闲。

### 3. 只分析一个匹配的计算启动

```sh
ncu --list-sections
ncu --nvtx --nvtx-include "compute/" --launch-count 1 --set full -o run01/first python3 target.py trace reuse
ncu --import run01/first.ncu-rep --page details
```

按 [Compute 命令行手册](https://docs.nvidia.com/nsight-compute/NsightComputeCli/index.html) 确认范围过滤。检查是否确实选中目标内核，若有多个启动，可依据匹配顺序加 `--launch-skip 1` 选下一项，输出名另取。依次查看启动统计、占用率、调度器、线程束状态、访存和屋顶线。先看调度器是否缺少就绪工作，再确认主要等待和产生数据的指令。对比同一精度和层级的读写字节与运算计数。工具可能重放并调整缓存，参见 [Compute 分析指南](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html)。若缺计数器权限，注明未采到，仍可做下一步独立计时。

### 4. 关闭分析器，完成配对复测

```sh
python3 target.py bench --out run01/bench.json
```

每长度三条路径各热身 5 次，计入独立的 warm 字段。base 对 reuse、reuse 对 fused 各 20 对，按 AB、BA 交替，同一长度共 80 次正式请求，三个长度共 240 次。每轮先同步清理旧工作，再用主机计时器包住输入上传、算术和回传完成确认。计时包含轻量事件记录与 Python 提交成本，未包含权重初始化、输入构造、正确性核验和输出摘要。流内三段事件间隔为毫秒，主机延迟为微秒。两套读数不能相加。每轮独立请求，不代表并发吞吐或真实服务队列。

查看每组 rows 和 summary，记录输入摘要、各版本中位数、最近秩 P95、胜出对数、配对节省时间中位数和输出摘要种数。P95 只取 20 个值中的第 19 名，不能据一次运行估计稳定长尾。至少另开独立进程、更换输出文件复查顺序和温度漂移。预热不足时，先做更长预实验，再固定同一新协议重跑两版。

验收时逐长度填写下表。只在输出正确、重复批次的改善一致、慢请求符合事先约定时保留改动。若小输入回退，保留旧路径并测量分支判断的成本。若仅减少传输但用户延迟未下降，只报告传输变化。任何复测都请先保留原始记录，并在对外分享前检查元数据。

|运行编号与卡号|输入摘要及长度|对照路径|输出来回与内核证据|误差与摘要|两版中位数和 P95|配对差值与回退决定|
|---|---|---|---|---|---|---|
|目标机待测|32768|base / reuse|待采|待验|待测|保留 base|
|目标机待测|32768|reuse / fused|待采|待验|待测|保留对照|
|另分两种长度重复|32771、1048576|各做两组|待采|待验|待测|逐长度判断|
