# 第四十季 · 给图书馆的三选一模型做昇腾迁移验收

**当前决定为暂缓切换。** 已实跑标准库基准与 PyTorch CPU，九条输入的单精度输出符合本课约定。CPU 半精度有三条首选变化。本机缺少昇腾硬件和适配扩展，尚无目标设备的正确性、时间线、吞吐或负载证据。

## 五分钟复核

在这个目录执行以下命令。查看和核对记录只用 Python 标准库，建议 Python 3.11 或 3.12。将课号换成 781 到 800 之间的任意整数即可查本课材料。

```sh
python3 lab.py show 793
python3 lab.py verify
python3 -m unittest -v test_lab
python3 lab.py compare cpu.json
python3 acceptance.py check cpu.json --backend cpu
```

`verify` 用标准库重新计算，检查基准、原始对照和二十份课内记录。跨平台的数学库可能有末位差异，基准复算允许 1e-14 的绝对或相对误差。实际逐层比较统一读取冻结的 reference.json。对照命令的退出码以两种单精度路径和故障反例为准，半精度结果单列。以下两条**预期失败**，分别验证半精度改词和把 CPU 记录冒充目标报告会被阻止。

```sh
python3 acceptance.py check cpu.json --backend cpu --require-half
python3 acceptance.py check cpu.json --backend npu
```

若希望观察缺列如何定位，可以生成一份错误副本。程序应指出第九题的概率长度不符。

```sh
python3 - <<'PY'
from lab import read, write
report = read("cpu.json")
report["float32"]["rows"]["T9"]["prob"].pop()
write("short-row.json",report)
PY
python3 lab.py compare short-row.json
```

## 输入、权重与判定

全部短句、参数和故障均为自编教学材料，不依赖外部权重。这个模型只计算线索的总和，无法学习句子顺序，也没有真实读者的人工标注。课程测的是同题重算的一致性。按钮名称按编号 0、1、2 对应借阅、归还、咨询。

| 题号 | 原输入或构造式 | 专门检查的条件 | CPU 单精度 | CPU 半精度 |
|---|---|---|---|---|
| T1 | 借书 | 偏向借阅 | 借阅 | 借阅 |
| T2 | 还书 | 偏向归还 | 归还 | 归还 |
| T3 | 借还 | 两列线索相同 | 归还 | 借阅 |
| T4 | 空字符串 | 补满八个零 | 咨询 | 咨询 |
| T5 | 借？ | 全角问号 | 借阅 | 借阅 |
| T6 | 还、一个换行、借 | 换行仍占位置 | 归还 | 借阅 |
| T7 | 七个书后接还 | 关键字在第八位 | 归还 | 归还 |
| T8 | 八个书后接还 | 关键字在第九位 | 咨询 | 咨询 |
| T9 | 续 | 两列各有一半线索 | 归还 | 借阅 |

1. `lab.py` 的 DATA、VOCAB、E、W、B、WORDS 保留全部原文和模型定义。取前八个 Python 字符，未知字记 1，空位补 0，借、还、续分别记 2、3、4。E 的五行依次为 (0,0)、(0,0)、(1,0)、(0,1)、(0.5,0.5)。
2. 沿八个位置分别求和得 a、b。矩阵乘积是 (2a, 2b, −a−b)，偏置为 (0, 0.0001, 0.25)。转概率之前先减去行最大值。首选取最大概率的第一个位置。标准库按标量算，PyTorch 独立调用 embedding、sum、矩阵乘、加偏置、softmax、argmax。两端复用编码规则，用测试单独检查特殊输入。
3. 每道题按 ids、embedding、sum、mm、logits、prob、choice 依次核对，共 324 个位置。addmm 路径把乘法和加偏置合成一次上层调用，只核对能直接读到的六个阶段共 297 个位置。没有假定底层内核数目。
4. 编号和首选必须为相等的整数。浮点要求有限，且 `abs(实测 - 参考) <= atol + rtol * abs(参考)`。课堂 FP32 用 1e-6 和 1e-5，FP16 用 0.001 和 0.001。这是本试验的判定条件，不应照搬给其他模型。验收程序还检查概率范围、概率总和、实际选择与概率是否相容。
5. `swapped` 人为反转查表输出的末维。第一处失败应是 T1 的 embedding[0][0] 从 1 变成 0，最终 T1、T2、T5、T7 改词。CPU 上另有一项真报错，故意将矩阵乘法右侧改为双精度，原文保存在 cpu.json 的 negative 字段。

## 本机实测与复现

首轮在 macOS x86_64、Python 3.12.11、PyTorch 2.2.2 的独立环境运行，框架 CPU 线程数设为一。工具只读取本地输入，显式使用推理模式。已有合适环境可从第三条命令开始。新建环境时须有适用于当前系统和架构的包。

```sh
python3.12 -m venv baseline
baseline/bin/python -m pip install 'torch==2.2.2' 'numpy<2'
baseline/bin/python -m pip check
baseline/bin/python run.py cpu --out local-cpu.json
python3 acceptance.py check local-cpu.json --backend cpu
```

若当前环境缺少半精度算子，用 `--skip-half` 单独重跑 FP32，并标明半精度未测。每次使用新输出名。保存的三轮 CPU 原始计时可在 cpu.json 和 repeat_timings.json 复核，课内讲解采用第一轮。另两轮各自重新启动进程，四条模型路径的张量和比较记录与首轮一致，附件只重复保存计时部分。

| 首轮批量 | 写法 | 批次中位数 μs | 第 95 百分位 μs | 窗口样本数/秒 |
|---|---|---:|---:|---:|
| 1 | mm + 偏置 | 35.894 | 59.576 | 25674.35 |
| 1 | addmm | 34.961 | 92.775 | 24129.18 |
| 3 | mm + 偏置 | 34.192 | 62.879 | 75593.48 |
| 3 | addmm | 32.7045 | 63.170 | 81522.63 |
| 9 | mm + 偏置 | 38.2355 | 106.591 | 197421.15 |
| 9 | addmm | 36.772 | 64.579 | 216441.47 |

每档取题单前 1、3 或 9 条，输入和权重预先放好。两种写法交替先后，各预热十次，再各记五十次。计时范围从开始前向到等待完成，CPU 同步函数为空操作，包含 Python 调度，省略输入准备、读回与排队。每档首轮和末轮抽查输出。原始耗时按微秒保存，P95 取排序后第 48 项，吞吐用五十批的输入总条数除以各批累计秒数。首轮 300 个计时样本，加两轮独立复测合计 900 个。批量九的第二轮普通与合并吞吐分别为 224376.23 和 223444.27，方向和第一轮相反。机器负载没有严格隔离，无法据此断言哪一种写法稳定更快。

## 昇腾机上的条件复测

需要已分配的昇腾设备、匹配的驱动和固件、CANN 与 PyTorch 适配环境。先从目标机型和驱动支持范围选择软件，核对[官方配套表](https://github.com/Ascend/pytorch/blob/master/COMPATIBILITY.md)中同一行及 Python 对应表。表中有流动更新，保存自己用到的版本与查询日期。这里摘两行作第 782 课阅读练习。

| 扩展产品版本 | torch_npu 包 | PyTorch | CANN |
|---|---|---|---|
| 7.3.0 | 2.6.0.post5 | 2.6.0 | 8.5.0 |
| 7.2.0 | 2.6.0.post3 | 2.6.0 | 8.3.RC1 |

本课以第一行和 Python 3.11 为例。已有适配镜像时先查看其清单，不要向正在服务的环境覆盖安装。若从配好第一行 CANN 的 Linux 机器新建环境，先在当前终端加载该安装目录对应的环境脚本，再按机型核对下方示例所需的依赖和[可用安装包](https://pypi.org/project/torch-npu/2.6.0.post5/)。虚拟环境只负责 Python 依赖。设备、驱动、固件及容器设备映射仍需宿主机提供。预装镜像可以直接使用镜像中的解释器，略过建环境和安装两步。

```sh
npu-smi info
python3.11 -m venv target
target/bin/python -m pip install 'torch==2.6.0' 'torch-npu==2.6.0.post5'
target/bin/python -m pip check
target/bin/python -c 'import torch,torch_npu; print(torch.__version__,torch.npu.is_available(),torch.npu.device_count())'
. target/bin/activate
python run.py npu --index 0 --out npu.json
python lab.py compare npu.json
python acceptance.py check npu.json --backend npu
```

`--index` 是当前进程中的逻辑设备号。脚本检查可用性、编号、乘法探针 11 和可观察张量的位置，目标不可用时退出。本机执行目标入口实际停在导入 torch_npu，未产生任何目标报告。若执行中遇到不支持的节点，保留异常栈和最后一次成功的检查，缩小为保持形状、布局和类型的小题复现。若仅半精度有问题，可以增加 `--skip-half` 用新文件名复测其他分支。计划使用半精度时需额外执行以下严格检查。

```sh
python acceptance.py check npu.json --backend npu --require-half
```

验收程序从原始张量和五十次计时重新计算，不依靠内嵌的通过标志。即使通过，也只确认这份报告和本课样本满足检查条件。实际设备标识、运行日志和原始时间线必须随报告留存，不能只改 JSON 的设备名称。

### 另采集时间线

在配套的目标环境单独运行下列命令，每次使用新的输出文件和采集目录。采集范围为 FP32 普通路径五步，每步等待设备完成。脚本请求主机和 NPU 双侧活动与形状，实际格式和解析能力取决于安装版本。普通计时在采集窗口外，不能把带采集开销的轨迹时间直接当成绩。

```sh
for n in 1 3 9
do
  python run.py npu --out "profile-${n}.json" --profile "trace_${n}" --profile-batch "$n"
done
```

用 MindStudio Insight 打开实际导出的 trace_view.json，检查完整前向、设备流、复制方向和事件关联。区分初始化传输、主机提交、设备执行、等待与调试读回。需要验证回退时，单请求重放，关联同一张量的形状、调用栈、主机执行和两次传输。仅发现主机算子名称不足以证明回退。

以下命令中的进程 2、流 7 和 8、时间 0 到 10 都是**占位值**。按实际原始 JSON 的 pid、tid 和 ts 单位替换，指定设备流和同样数量的完整步骤，排除主机和外层范围事件。

```sh
python acceptance.py coverage trace_view.json --pid 2 --tids 7 8 --start 0 --stop 10
```

工具处理 JSON 列表或 traceEvents 数组中的完整时段事件 `ph=X`，裁剪窗口并求并集。练习中两段 0–6 和 4–8 覆盖 80% 的十格窗口。若导出格式不含可用完整事件，需要先检查采集和解析结果。这个比值只表示所选事件的时间覆盖，不能替代算力单元利用率。还应附上设备对应性能计数器的含义和原始数据，补测真实请求时延及回退策略，之后再评审是否切换。

## 资料和证据范围

- [昇腾社区《昇腾小模型迁移方案》第一部分](https://www.hiascend.com/developer/techArticles/20260227-1?envFlag=1) 发表于 2026 年 2 月 28 日。第 781、786 课参照文中的 Paraformer 语音识别案例，分析自动适配、设备设置与附属模型的关系。本季没有下载或运行该案例。
- [Ascend/PyTorch 官方仓库](https://github.com/Ascend/pytorch)提供环境安装和扩展说明。[设备管理实现](https://github.com/Ascend/pytorch/blob/master/torch_npu/npu/utils.py)可核对设备设置和等待操作。
- [昇腾性能采集接口](https://www.hiascend.com/document/detail/zh/Pytorch/60RC2/apiref/apilist/ptaoplist_000270.html)与[官方采集实现](https://github.com/Ascend/pytorch/blob/master/torch_npu/profiler/profiler.py)用于确认采集参数和导出方式。[MindStudio 的 PyTorch Profiler 指南](https://www.hiascend.com/en-sg/document/detail/en/mindstudio/2620/TITools/ascend_pytorch_profiler/docs/en/developer_notes/ascend_pytorch_profiler_user_guide.md)可辅助读取轨迹。不同版本的命名空间可能不同，请核查安装版本。
- `reference.json` 是标准库结果，`cpu.json` 是首轮 PyTorch CPU 记录，`repeat_timings.json` 是附加复测，`results.json` 为逐课摘录。NPU 性能和迁移状态保持待测。所有示意时间轴、环境清单和设备编号均为教学条件。
