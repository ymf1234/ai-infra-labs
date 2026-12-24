# 把球馆提示模型装进十七个字节

第 381–400 课配套工程 · 橘猫 AI 实验室

北、南、东、西四座门各有一块提示屏，输入门名，屏幕需要预测下一个服务词。能答对四道题的原始计数模型占 32 字节。换成四位编码后，11 字节版在南门出现并列，17 字节版才满足全部要求。先用标准库复算这笔账，再把相同的比较方法用在小型因果 Transformer 上。

## 第一次运行

在当前目录打开终端。基础工程使用 Python 3.10 或更新版本的标准库，已用 Python 3.12 运行。无需下载权重或接入网络。

```sh
python3 -B qlab.py
python3 -B qlab.py --budget 16
python3 -B methods.py
python3 -B -m unittest -v
```

第一条命令返回 JSON。先看最末尾的 `accepted` 字段，原预算下应只有 `row`。第二条将预算收紧一个字节，可接受列表应为空。如果员工问「不是还有更小的那份吗」，打开 `candidates.table.grade.samples` 的南门记录，比较它的两个最高候选。这里的准入规则要求目标严格胜出。

|候选|参数段字节|四题唯一首选正确数|困惑度|是否交付|
|---|---:|---:|---:|---|
|原始 FP16 计数|32|4|1.781683|容量超限|
|全表一把尺度|11|3|1.592314|南门并列|
|四行独立尺度|17|4|1.714286|通过|

四个服务词甲、乙、丙、丁分别表示验票、出场、存包、问询。训练时给每个「门名、下一个词」组合增加一个基础计数。测试固定为北甲、南乙、东丙、西丁，每题只计一个词元。南门为关键题，必须单独通过，同时要求四题都正确，困惑度不高于 1.8。这个刻意缩小的数据集用来检查验收逻辑。模型不存在处理自然语言问答的通用能力。

### 把字节真正写入文件

选择一个还没有使用的目录名。导出会新建目录并回读两份参数，已有目录会被拒绝。

```sh
python3 -B qlab.py --export run-400
python3 -B qlab.py --inspect run-400/table.bin
python3 -B qlab.py --inspect run-400/row.bin
python3 -B qlab.py --inspect run-400/row.bin --ppl-max 1.7
```

最后一次应因困惑度超限被拒绝。命令能成功执行只表示产出了验收报告，业务判断请读取报告里的 `accepted`。当新目标被量化成零概率，代码将无界困惑度编码成 JSON 的 `null`，并将对应条件判为失败。

### 按字节核对

模型形状固定为四行四列，按北南东西的行序、甲乙丙丁的列序寻址。词表和这些顺序由读取程序预先持有。首字节的值只能为 1 或 4，指定随后的尺度份数。每份尺度用小端 FP16 存储。最后八字节每个包含两个编号，首项占低四位。整数编码以四位补码解释，计数模型还要求全部编号非负。程序取绝对峰值除以七，先决定编号，再把尺度写成半精度。仅这里的正计数模型不会使用负端。

|版本|标记|尺度段|编号段|
|---|---|---|---|
|全表|`01`|`0040`|`1701220010020131`|
|逐行|`04`|`00409238b739db3a`|`1701752231171272`|

实际读取时先检查长度、布局和有限正尺度，再拒绝不合法的负计数和全零行。试着在 `test_order_can_change_predictions` 中追踪半字节互换，观察为什么结构合法仍然会输出错误。这个格式是第 400 课的定制练习，通用推理框架还需要自己的张量描述和算子布局。

## 复算 GPTQ 与 AWQ 的关键步骤

`methods.py` 用有理数给小矩阵提供可以手算的参照。先做第 391 课的两列实验。

1. 固定第一列，按其量化前后的残差求解其余连续权重。给定输入列的乘积和矩阵 H，已固定坐标 K 与自由坐标 F 满足 `H_FF × 调整量 = H_FK × (原值_K − 当前整数值_K)`。求解器在每一轮从原值重新计算，使用高斯消元。自由列线性相关时会拒绝求解，可以添加正阻尼。
2. 交换固定次序，重建平方和从 37/64 变为 117/64。再枚举两列共 225 组窄范围整数，对照本例的全局最小值 37/64。逐列算法在其他输入上未必总能取到全局最优。代码为压低穷举成本，只支持至多三列枚举。
3. 换到第 394 课的两列正权重。分别试倍率 1、3、15，再以胜出倍率比较三个裁剪上限。校准最优参数为倍率 15 和上限 29/2，均方误差 481/900。独立输入一和二十的绝对误差达到 299/30，超过两分限制。请保留这一条失败样本。

求解器验证了误差传播的数学方向。参考 GPTQ 使用逆矩阵的三角因子以及块外延迟更新来减少重复工作。AWQ 例子只保留激活引导的缩放、同组舍入和裁剪机制，使用手工候选及窄范围对称网格。下方源码中可查看真实模块的候选构造与实际权重格式。

## 选做实验 · 训练一个两层因果 Transformer

已有 CPU PyTorch 环境时，在同一目录执行下列命令。没有安装 PyTorch 时可直接阅读 [本机测量记录](cpu-measurements.json)，不会影响基础练习。选做程序不读取网络数据，也不加载外部模型。

```sh
python3 -B decoder.py
```

模型包含两层因果自注意力、每层两个头、宽度 32。每条提示包含两对「门名、指示牌」和一个查询门名，目标是生成对应的指示牌。八个门和八种指示牌分别编号。训练集 5,888 条，留出集 384 条。相同门名和指示牌组合的两种排列与两种查询始终放在同一个集合。数据和权重初始化的随机种子均为 400。每批 128 条，训练 12 轮，取第 24 次更新、第 2 轮和第 12 轮三个固定快照，训练结束后再对留出集打分。

程序将 11 个二维参数张量，包括两个嵌入矩阵和输出投影，按张量或按行量化为对称 INT4，尺度存成半精度。对一维参数保留 FP32。每个矩阵都实际打包并重新解码，之后在 CPU 上用恢复出的 FP32 权重前向。字节数包含尺度及保留的一维参数，未计容器头、布局描述或运行时工作区。

下表为 Python 3.12.11 与 PyTorch 2.2.2 的本机 CPU 结果。相同环境重复训练两次，输出 JSON 逐字节相同。版本、数学库和设备变化均可能影响训练轨迹。

|快照|参数布局|参数载荷字节|正确数 / 384|困惑度|从对变错|从错变对|
|---|---|---:|---:|---:|---:|---:|
|更新 24|FP32|72,352|190|3.847644|—|—|
|更新 24|整张量 INT4|11,782|191|3.875382|8|9|
|更新 24|逐行 INT4|12,714|193|3.907625|5|8|
|第 2 轮|FP32|72,352|384|1.016302|—|—|
|第 2 轮|整张量 INT4|11,782|384|1.018616|0|0|
|第 2 轮|逐行 INT4|12,714|384|1.016264|0|0|
|第 12 轮|FP32|72,352|384|1.000430|—|—|
|第 12 轮|整张量 INT4|11,782|384|1.000547|0|0|
|第 12 轮|逐行 INT4|12,714|384|1.000462|0|0|

**先看更新 24 的逐行结果。** 总数多对三题，其中五道原来答对的题发生了退化。打开 JSON 中的 `snapshots.update24.int4_per_row.regressed` 就能看到这五道题的零起始索引。比较第十二轮时，三种模型都答对全套题，目标概率仍有细小差异。测试任务是合成的指示牌检索，这些变化不代表大语言模型线上表现。

`fp8_oracle` 还会逐字节比较独立解码公式与 PyTorch 两种 FP8 类型的 CPU 转换。两种格式各检查 256 个编码，连同负零、无穷与非数一起核对。E4M3FN 有 254 个有限编码、最大值 448，E5M2 有 248 个有限编码、最大值 57,344。这里没有调用 GPU，也没有测试原生低精度内核吞吐。

## 本地容器

镜像只包含标准库部分。首次构建需在本机准备 Python 3.12 slim 基础镜像，或由 Docker 自动获取。下列程序无需设备映射、服务端口或外部网络。

```sh
docker build -t infra20:lab .
docker run --rm --network none --read-only --tmpfs /tmp infra20:lab
docker run --rm --network none --read-only --tmpfs /tmp infra20:lab python -B methods.py
docker run --rm --network none --read-only --tmpfs /tmp infra20:lab python -B -m unittest -v
```

交付前用 Podman 在 Linux 容器中以普通用户运行，关闭网络、根文件系统只读、临时目录可写。基础示例和全部 17 个测试均通过。测试覆盖 256 对四位编号、2,025 对容量和质量门限、324 组三列补偿与次序组合，以及截断、错误位序、零概率和真实文件回读。选做的 PyTorch 实验在主机 CPU 上单独执行。

## 源码导读与复核路径

每行定位到本季实验所用的固定提交。建议先从一份已知输入推导，再打开对应函数比较目标、轴与边界条件。

|课号|阅读位置|手边的核对题|
|---|---|---|
|381–387|[整数推理中的仿射变换](https://arxiv.org/abs/1712.05877) · [onnx · _CommonQuantizeLinear](https://github.com/onnx/onnx/blob/ad0329d27a20c8f2f6b27087f708e58653dd4483/onnx/reference/ops/op_quantize_linear.py#L49) · [onnx · _pack_4bitx2](https://github.com/onnx/onnx/blob/ad0329d27a20c8f2f6b27087f708e58653dd4483/onnx/numpy_helper.py#L100) · [onnx · _unpack_4bit](https://github.com/onnx/onnx/blob/ad0329d27a20c8f2f6b27087f708e58653dd4483/onnx/numpy_helper.py#L68)|整数路径先舍入还是先加零点，首个四位值放在哪一半？|
|388–389|[LLM.int8() 论文](https://arxiv.org/abs/2208.07339) · [SmoothQuant 论文](https://arxiv.org/abs/2211.10438) · [smoothquant · smooth_ln_fcs](https://github.com/mit-han-lab/smoothquant/blob/c61476d728e42ae0d8a35e7e78494edcac3237b5/smoothquant/smooth.py#L19)|输入缩小时，归一化偏置与同一输入的各个投影要如何修改？|
|390–392|[GPTQ 论文](https://arxiv.org/abs/2210.17323) · [gptq · add_batch](https://github.com/IST-DASLab/gptq/blob/2d65066eeb06a5c9ff5184d8cebdf33662c67faf/gptq.py#L32) · [gptq · fasterquant](https://github.com/IST-DASLab/gptq/blob/2d65066eeb06a5c9ff5184d8cebdf33662c67faf/gptq.py#L60)|统计量的方向是什么，为什么块内更新不能全部延迟？|
|393–394|[AWQ 论文](https://arxiv.org/abs/2306.00978) · [llm-awq · get_act_scale](https://github.com/mit-han-lab/llm-awq/blob/d6e797a42b9ef7778de8ee2352116e0f48a78d61/awq/quantize/auto_scale.py#L29) · [llm-awq · _search_module_scale](https://github.com/mit-han-lab/llm-awq/blob/d6e797a42b9ef7778de8ee2352116e0f48a78d61/awq/quantize/auto_scale.py#L109) · [llm-awq · auto_clip_layer](https://github.com/mit-han-lab/llm-awq/blob/d6e797a42b9ef7778de8ee2352116e0f48a78d61/awq/quantize/auto_clip.py#L11) · [llm-awq · pseudo_quantize_tensor](https://github.com/mit-han-lab/llm-awq/blob/d6e797a42b9ef7778de8ee2352116e0f48a78d61/awq/quantize/quantizer.py#L61)|怎样从校准激活生成倍率，试完候选何时恢复原权重？|
|395–396|[FP8 格式论文](https://arxiv.org/abs/2209.05433) · [ONNX · 八位浮点](https://onnx.ai/onnx/technical/float8.html) · [TransformerEngine · Format](https://github.com/NVIDIA/TransformerEngine/blob/6e3364409b95ac088ab838091e18575ce94a8fe5/transformer_engine/common/recipe/__init__.py#L29) · [TransformerEngine · Float8CurrentScaling](https://github.com/NVIDIA/TransformerEngine/blob/6e3364409b95ac088ab838091e18575ce94a8fe5/transformer_engine/common/recipe/__init__.py#L292) · [TransformerEngine · DelayedScaling](https://github.com/NVIDIA/TransformerEngine/blob/6e3364409b95ac088ab838091e18575ce94a8fe5/transformer_engine/common/recipe/__init__.py#L177)|两种浮点的端点是什么，历史窗口用的是本批还是已经完成的批次？|
|397|[KIVI 论文](https://arxiv.org/abs/2402.02750) · [transformers · QuantizedLayer](https://github.com/huggingface/transformers/blob/c23aa74ff04364e6fcf88e97c5a4a256f0bbeb70/src/transformers/cache_utils.py#L953)|怎样分配键和值的分组轴，近期残留窗口何时转入量化存储？|
|398–400|[Hugging Face · 语言模型困惑度](https://huggingface.co/docs/transformers/perplexity) · [ONNX · 四位整数](https://onnx.ai/onnx/technical/int4.html)|困惑度如何按有效词元加权，哪些参数决定解码后的形状？|

## 面试与排障

- **模型缩小到六分之一，能否承诺快六倍？** 先列出权重以外的流量、解码和计算成本，并确认后端能直接执行该格式。这里用 CPU 还原到 FP32 后推理，只能回答精度和有效载荷。
- **候选困惑度更低，为什么不能直接替换？** 复核相同的分词方式和有效标签，再查看原本答对而候选答错的关键题。全表版就在南门失败。
- **两个程序能各自往返，为什么仍然无法互读？** 同一个程序的写入和读取可能恰好采用同一种错误约定。先比较独立已知的十六进制样品，再比较整数矩阵和逐列探针。
- **调整了量化分块大小，结果为什么会变化？** 分开检验分组轴、量化参数更新时机、列顺序和浮点归约误差。仅仅延迟已经确定的块外更新，在精确算术下不应改变结果。

## 交付前复跑

交付前在本机的独立 Podman Linux 虚拟机中构建 Python 3.12 slim 镜像，禁用外部网络，使用非特权用户和只读根文件系统运行课堂演示。镜像内的 17 项 CPU 测试全部通过。
