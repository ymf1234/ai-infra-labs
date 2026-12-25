# 球馆咨询分流器 · 第 561–580 课

“我的水杯丢了”该走失物招领。只交换词表中两个字的编号，同一份模型就把这句话送去了票务柜台。第 575 课保留了这次错判的输入和输出，第 580 课演示如何在加载模型前发现问题。

## 从这里开始

先把本季 `lab` 目录完整下载到本机，在这里打开终端。以下三个命令只用 Python 标准库。第一条读八道参考题，第二条看词表错配，第三条看交付检查。

```bash
python3 route.py show 564
python3 route.py show 575
python3 route.py show 580
```

`show` 接受从 561 到 580 的任一课号，读取[首轮记录](results.json)。复测保存在[第二轮记录](repeat.json)，可运行 `python3 route.py show 578 --input repeat.json`。两轮都实际训练和导出，模型、词表和参考文件逐字节一致。计时数据是各自测得的。

## 在没有 PyTorch 的环境里做预测

下面使用 macOS 或 Linux 的终端命令。实测系统为 Intel Mac，6 核 12 逻辑处理器，Python 3.12.11。安装时需要网络，模型是本课程用[32 条自拟数据](data.json)中的 24 条训练得到的，已经随目录提供，无需获取外部权重。

### 1. 建立推理环境

```bash
python3.12 -m venv serve
serve/bin/python -m pip install -r requirements.txt
serve/bin/python -I route.py check
serve/bin/python -B -m unittest -v test_route.py
```

`serve` 是一个新的虚拟环境。它的直接依赖为 NumPy 1.26.4 和 ONNX Runtime 1.19.2，安装工具还会解析间接依赖。检查时应看到 `torch_available` 与 `onnx_available` 都为假。ONNX Runtime 直接读取计算图，前台无需另外安装用于编辑计算图的 `onnx` 包。

对照[11 项测试](test_route.py)，先检查文件清单、清洗规则和参考输入，再做静态图拒绝、动态图可变长度、错词表以及真实预测测试。只装标准库时可以执行前七项，余下四项依赖推理环境。

### 2. 查输入，再问模型

```bash
serve/bin/python route.py encode '周末几点打烊？'
serve/bin/python route.py predict '工作日几点开门？' '学生票多少钱？'
serve/bin/python route.py predict '明天能预约吗？' '我的水杯丢了'
serve/bin/python route.py predict '🪁'
```

标签编号依次是 0 营业时间、1 票务、2 预约、3 失物招领。`logits` 是四个未归一化分数，取最大项所在位置作为去向。最后一条输入没有已知字，客户端直接转人工。这条规则挡不住所有题外话。遇到多重需求、涉及退款或需要核实事实时，应由现场人员确认。这个模型只决定咨询的去向。

### 3. 只带六个文件交班

下列命令复制到新建的 `desk29` 文件夹。如果该目录已存在，先选其他名字，保留原来的版本。请从可信来源取得整套文件，清单只校验内容是否匹配。

```bash
mkdir desk29
cp route.py route.onnx vocab.json golden.json manifest.json requirements.txt desk29/
serve/bin/python -I desk29/route.py check
serve/bin/python -I desk29/route.py predict '我的水杯丢了'
```

| 文件 | 用处 |
|---|---|
| [route.py](route.py) | 清洗、按字编码、调用模型、校验文件和参考样本 |
| [route.onnx](route.onnx) | 带参数的动态图，输入批量及长度可变 |
| [vocab.json](vocab.json) | 词表、清洗规则、默认宽度和柜台顺序 |
| [golden.json](golden.json) | 八条原始输入、编码、参考分数、参考预测和人工标签 |
| [manifest.json](manifest.json) | 其他五个文件的 SHA-256 摘要 |
| [requirements.txt](requirements.txt) | 推理所需直接依赖 |

通过条件为原始八题全部编码一致，输出为 8 行 4 列的有限浮点数，32 个分数都在容差内，八个预测与参考结果一致。检查还会单独报告正确标签数。若清单报错，先换回整套可信版本，再复检。不要用一份来源不明的词表自行重写清单。

## 从训练到导出，完整重做一次

新建独立的训练环境，保留上面的 `serve` 推理环境。示例固定本课程实测的 [PyTorch 2.2.2 导出接口](https://github.com/pytorch/pytorch/blob/v2.2.2/torch/onnx/utils.py)，目的是复现相同的导出器与算子失败案例。其他版本的导出行为、节点名称和报错可能变化。请仅在独立教学环境运行本例自训模型。

```bash
python3.12 -m venv train
train/bin/python -m pip install -r requirements-train.txt
train/bin/python train.py --out run29 --runtime serve/bin/python
serve/bin/python -I run29/route.py check
python3 route.py show 574 --input run29/results.json
```

运行[训练脚本](train.py)会新建一个目录，默认名字为 `run29`。第二次可以换成 `--out run29b`。脚本不覆盖已有目录。若省去 `--runtime`，会使用训练环境自己的解释器做子进程复验，并据实记录依赖可见性。要验证训练框架确实缺席，需显式传入上面的推理环境解释器。

新目录会同时保留 [静态图](route-static.onnx)、动态图和完整测量记录。诊断时改权重、改词表均在内存或临时副本中完成。运行时另存的优化图可能含有目标硬件特定的处理，课程只用来核对节点，最终只分发正常导出的两份 ONNX。官方[旧版本安装说明](https://pytorch.org/get-started/previous-versions/)可用于核对设备对应的包，遇到缺少匹配版本时先查 Python 版本和处理器架构。

## 逐课复盘

| 课号 | 实际操作和观测 |
|---|---|
| 561–562 | 每类训练 6 条、留出 2 条。按训练集构造 77 行词表，8 维嵌入、掩码均值、4 类线性层，共 652 个参数。固定随机种子 29，用 Adam 整批训练 80 步。 |
| 563–565 | 去空白及中英文问号、逗号、句号和叹号，按字切分。补位为 0，未知为 1，默认长度 12，右侧补零或截断。按 1、2、3、8 分批时预测类别相同，个别分数有微小差异。 |
| 566–569 | 固定图只接受形状为 2×12 的 int64 输入，第三位顾客会触发批量维错误。动态图按输入的第 0、1 轴设置批量与长度，输出第 0 轴跟随批量。实测 1×5、3×12、4×18 成功，仍要使用有效编号。 |
| 570 | 本例导出器把 `torch.heaviside` 导出到算子集 17 时失败。原实现约定零处取零，输入只含非负整数编号，因此可换成 `(ids != 0).float()`。两种写法在八题上分数一致，遇到负输入不能作相同推断。 |
| 571–573 | 指定 CPUExecutionProvider，通过 `InferenceSession` 加载文件。32 个分数中有 10 个逐值完全相同，31 个通过单独的百万分之一绝对容差。增加十万分之一相对容差后全部通过。 |
| 574 | 在诊断图中额外输出查表和池化结果。在副本里只将“工”字对应向量的首个值增加 0.5。查表输出首先偏移，七个有效字取均值后偏差约 0.07143，最终分数偏差约 0.09932。 |
| 575 | 有意让两个编号对调，八条咨询中有三条输入改变，一条被分错。恢复词表后，原始分数逐值恢复。 |
| 576–578 | 对比图优化，采集三次执行的节点事件，再用九组线程和批量配置测量耗时。详细口径见下方。 |
| 579–580 | 在同一台电脑的独立解释器里只带六个文件验证，故意换错词表会被清单拦下，恢复后再验收。跨设备、跨系统和真实客流还需在现场另测。 |

每一项分数按 `abs(实测 - 参考) <= 1e-6 + 1e-5 * abs(参考)` 判断。容差是本课的教学选择，不自动适用于其他模型。此次最大绝对误差约 0.00000143。故意给首行第一个分数加 0.01，即使预测柜台不变，分数校验仍可发现异常。

## 性能实验怎样读

原图有 15 个节点，关闭和打开可选图优化后，保存的两份会话图都是 11 个节点。不能把共同消失的四个常量节点归给某一个开关。执行跟踪单独采集，筛选类别为 Node 且事件名以 `_kernel_time` 结尾的记录，三轮共 33 条，全由 CPU 后端执行。记录中有 6 条求和事件，每轮一条求向量和，一条求有效字数。

下表给出两轮计时。每格是一批的会话调用中位数，单位为微秒，含 Python 调用和取结果，不含建会话、预处理与排队。每组预热 20 次，随后记录 200 次原始纳秒数。`p95_us` 用排序后第 190 个值。批量 32 是把八条题目循环四次，额外并发请求数为零。

| 配置 | 首轮 | 复测 |
|---|---:|---:|
| 单线程，批量 8，关闭图优化 | 20.820 | 44.8955 |
| 单线程，批量 8，打开图优化 | 25.042 | 45.530 |
| 单线程，批量 32，打开图优化 | 43.6015 | 75.2865 |
| 双线程，批量 32，打开图优化 | 33.846 | 76.773 |
| 四线程，批量 32，打开图优化 | 33.4245 | 76.0905 |

前两行来自第 576 课，后三行来自独立测量的第 578 课。批量 32 下两轮最快的线程数不同。电脑同时有其他任务，未控制温度和后台负载。这张表只描述本机样本，部署前应在目标设备上按真实输入和延迟要求重新测试。

## 官方资料

- [Python 虚拟环境](https://docs.python.org/3/library/venv.html)和 [ONNX 模型检查器](https://onnx.ai/onnx/api/checker.html)分别说明环境与计算图的验证办法。
- [ONNX Runtime Python 接口](https://onnxruntime.ai/docs/api/python/api_summary.html)和 [NumPy 浮点比较](https://numpy.org/doc/stable/reference/generated/numpy.allclose.html)可用于复核会话、后端与误差计算。
- 进一步调优时可查[图优化](https://onnxruntime.ai/docs/performance/model-optimizations/graph-optimizations.html)、[性能跟踪](https://onnxruntime.ai/docs/performance/tune-performance/profiling-tools.html)和[线程设置](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)。
