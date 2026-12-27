# 快递站的错单 · TensorRT-LLM 推理部署

让系统只报四位取件码，本机候选回答更快，却把丙单的 `8005` 抄成丁单的 `0319`。先看 [S3 的原始输入、输出和计时](cpu-sample.json)，用独立题单给两个候选打分，再看要不要切换服务。

## 可以立即复算的部分

在本目录使用 Python 3.11 或更新版本，复算、单元测试和 20 份课程记录只用标准库。作者使用 Python 3.12.11。

```sh
python3 -B lab.py show 761
python3 -B lab.py show 770
python3 -B lab.py show 780
python3 -B lab.py score
python3 -B lab.py score --deadline 1800
python3 -B lab.py score --deadline 2200
python3 -B lab.py errors
python3 -B lab.py check
python3 -B -m unittest -v
```

`show` 接受 761–780。用 `recalculate` 输出重新整理的整季记录。`check` 与 [results.json](results.json) 比较，静态资料摘录仍需按下文核对原文。`errors` 演示超长输入、较短序列、错单与缺失指标。15 项测试含文件损坏、摘要不符、重复题号、超时、截断、缺失块数和不配对报告等反例。测试中的假响应只检查记录处理。

|证据|实际做了什么|能支持的判断|
|---|---|---|
|[NVIDIA 表格摘录](official.json)|用固定文本和 SHA-256 提取官方两行数据|指定负载的每卡离线输出吞吐|
|[原始模型清单](snapshot.json)与[权重头](header.json)|核对六份非权重文件，按公开字节范围读取前 65,536 字节并逐项验算 290 个张量区间|架构、形状、存储类型和标识。原始大权重未完整下载或校验|
|[本地样本](cpu-sample.json)和[恢复记录](recovery.json)|Intel x86_64 Mac 上用 llama.cpp 跑两个官方 GGUF，主动断开流，重启旧文件，读取实际 CPU KV 缓冲区大小|本次两份量化文件的逐题表现和本地重启结果|
|[目标机程序](target.py)|对照 NVIDIA 1.2.0 文档、命令行源码，测试客户端和报告处理|本机 PyTorch 2.2.2 检查 CUDA 不可用，未运行目标机服务、显卡基准、FP8 或真实流量回退|

## 第 761–766 课　核对来源

原始模型是 [Qwen2.5-0.5B-Instruct 固定快照](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775)，遵循[模型许可](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/LICENSE)。核对同一提交的 [config.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/config.json)、[生成配置](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/generation_config.json)和[模板](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/tokenizer_config.json)。七个运行文件的大小及标识来自[仓库文件元数据](https://huggingface.co/api/models/Qwen/Qwen2.5-0.5B-Instruct?blobs=true)，使用前核对返回的提交号。普通文件查 Git blob 标识，大权重查 LFS SHA-256。头部只覆盖结构，后续跑模型仍须整文件通过。

可选的联网核对在独立空目录进行。下面先取六份小文件和权重开头，若站点忽略 Range 或网络超时则停止，避免把局部文件当成完整权重。

```sh
set -eu
mkdir ../s39-source
python3 snapshot.py urls > ../s39-source/urls.txt
while IFS= read -r url; do
  name=${url##*/}
  if [ "$name" = model.safetensors ]; then
    curl -fLsS --range 0-65535 --max-filesize 65536 "$url" -o ../s39-source/header.bin
  else
    curl -fLsS "$url" -o "../s39-source/$name"
  fi
done < ../s39-source/urls.txt
python3 snapshot.py probe ../s39-source/header.bin
python3 evidence.py decode ../s39-source
```

`decode` 用原版词表反解两份 GGUF 共 16 组原始输入和输出，与程序构造的完整提示和实际可见回答逐字比对。反解一致无法证明原始分词器正向切分必然相同，目标机仍要保存输入编号。[Safetensors 格式说明](https://github.com/huggingface/safetensors#format)给出头部和偏移定义。文件的 988,097,824 字节减去头部 32,288 字节，余下 494,032,768 个 BF16 存储元素。

## 第 765–779 课　本机独立实测

[题单和客户端](parcel.py)只用自编号码及虚构旧记录。短题 S1–S4 各 77 个输入词元，L1–L4 在前方加 12 行旧单，各 211 个。顺序为 S1、L1、S2、L2、S3、L3、S4、L4。两份文件各在独立进程运行一轮，单槽，窗口 2048，CPU 两线程，禁用显卡卸载、提示缓存和网页界面。请求使用原始编号，温度零，重复惩罚一，最多新增 16 个词元。先各做两次 S1，再计八份正式请求。在同一进程单独用补全接口测完整流和中断流。只有本机回环监听，仍应使用隔离的测试环境，避免其他浏览器或本地程序访问无鉴权服务。

|CPU 文件|整轮毫秒|严格正确|1500 毫秒内正确|整轮每秒按时正确|错单|
|---|---:|---:|---:|---:|---|
|Q8_0|11372.850|7/8|3|0.264|无，S1 多了甲单前缀|
|Q4_K_M|8208.015|5/8|5|0.609|S3 误报丁单，S1 和 L1 多前缀|

期限从提交本地生成请求算到收到完整响应，单独的分词请求只计入整轮。不同于单题耗时，整轮还包括失败题和提交间隙。分组 P95 用最近秩，四条样本时就是最大值，不用于推断长期尾部。1800 毫秒时两边各有五份合格，2200 毫秒时分别为七和五。错单仍存在。只有单轮且没有控制后台负载，不能归因于后端或推断 GPU 速度。Q8 的首条生成比复问还短约 17.728 毫秒。重启进程不会保证文件缓存也冷。

如果已安装可信的 llama.cpp，可以在本地复测。作者使用 [8efbf65 服务接口](https://github.com/ggml-org/llama.cpp/blob/8efbf65/tools/server/README.md)，先检查 `llama-server --version` 和 `--help`。从[固定版本 GGUF 仓库](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67)取得以下两个文件，遵循[许可](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5db79a29953eb74d5343926648285ec7e67/LICENSE)，合计约 1.09 GiB，放在同级 `s39-gguf`。程序在启动前核对 [cpu.py](cpu.py) 中的完整 SHA-256。复测结果请换新文件名。

- `qwen2.5-0.5b-instruct-q8_0.gguf`
- `qwen2.5-0.5b-instruct-q4_k_m.gguf`

```sh
python3 -B cpu.py ../s39-gguf ../s39-repeat.json 2> ../s39-cpu.log
python3 -B lab.py score ../s39-repeat.json
python3 -B recover.py ../s39-gguf ../s39-restored.json
```

查看日志中与断开请求对应的取消和释放事件，同时查 `cut.done`、`idle_after_cut`、`again`。样本的 Q8 完整流首段为 614.236 毫秒，尾段为 886.305 毫秒，完整结束为 952.939 毫秒。中断流只读到“甲”便关闭连接，随后槽位空闲，复问仍有格式错误。[本次服务日志节选](cancel-sample.txt)记录两次运行分别取消和释放任务。本机按 2048 和 1024 窗口重启 Q8，两次 S3 恢复为 8005，S1 均仍输出“甲单0317”。[恢复脚本](recover.py)截取的 KV 缓冲区大小分别为 24 和 12 MiB，反映分配量。不同版本的日志若无该字段，保留缺测。

## 第 772–774 课　核验 NVIDIA 样本

使用 [NVIDIA v1.2.0 标签下的原始性能表](https://github.com/NVIDIA/TensorRT-LLM/blob/v1.2.0/docs/source/developer-guide/perf-overview.md#gpt-oss-20b)。在线生成的文档与固定源码表可能不同，课堂以 [official.json](official.json) 所列文件摘要为准。这里的版本是资料标签，原表未给这两行逐次运行的精确构建号、实际批量轨迹、客户端等待分布或可定位到唯一权重的完整提交号。

```sh
curl -fLsS https://raw.githubusercontent.com/NVIDIA/TensorRT-LLM/v1.2.0/docs/source/developer-guide/perf-overview.md -o ../s39-table.md
python3 evidence.py official ../s39-table.md
```

同一表头 GPT-OSS 20B，H100 SXM 80GB，TP1，表头标 FP8。PyTorch 后端，离线高负载，合成随机词元，输入输出长度标准差为零。每卡每秒输出词元含首个，不计输入。1024/1024 用 3000 条请求，11403 词元每秒每卡。8192/1024 用 1500 条，3366 词元每秒每卡。后者为前者的 29.52%。整个数据集的请求数与每轮实际批量要分开看。[压测口径](https://nvidia.github.io/TensorRT-LLM/1.2.0/developer-guide/perf-benchmarking.html)可辅助核对指标。

[服务指标示例](https://nvidia.github.io/TensorRT-LLM/1.2.0/commands/trtllm-serve/trtllm-serve.html)中第 154 次迭代，已用 3 块，每块 32 个位置，已用块容量 96 个位置。该文档样例没有说明实际写满多少位置，不能套用本课模型的每位置字节数。[量化矩阵](https://nvidia.github.io/TensorRT-LLM/1.2.0/features/quantization.html)需要同时查 Qwen-2/2.5 和 Hopper 两行。下方试验只改 FP8 KV 缓存。权重仍按原始快照读取。

## 第 761–780 课　目标机复测与回退

只在获准使用的独立 Linux x86_64 实验机上操作。需要 H100 SXM 80GB 整卡、可用驱动、Docker 和已配置的 NVIDIA Container Toolkit。先按[计算能力表](https://developer.nvidia.com/cuda/gpus)、[模型支持表](https://nvidia.github.io/TensorRT-LLM/1.2.0/models/supported-models.html)、[快速入门](https://nvidia.github.io/TensorRT-LLM/1.2.0/quick-start-guide.html)和[命令行源码](https://github.com/NVIDIA/TensorRT-LLM/blob/v1.2.0/tensorrt_llm/commands/serve.py)核对。固定版本用于复现实验，上生产前还需单独评估补丁和镜像。只读挂载本地模型，禁用联网与远程代码，避免凭据进入容器。镜像较大，先检查磁盘及组织的使用条件。

### 一　准备七份原始文件与容器

下列命令在宿主机的 `lab` 目录执行。先完成前面的 `s39-source` 步骤，另外下载约 988 MB 原始权重。遇到网络未完成、摘要不符或磁盘不足时，保留原有可用版本，另开目录重试，切勿把头部样本当作完整文件。

```sh
set -eu
mkdir ../s39-model ../s39-run
cp ../s39-source/*.json ../s39-source/merges.txt ../s39-model/
URL=$(grep '/model.safetensors$' ../s39-source/urls.txt)
curl -fLsS "$URL" -o ../s39-model/model.safetensors
python3 -B snapshot.py check ../s39-model
nvidia-smi --query-gpu=index,name,uuid,driver_version,memory.total --format=csv > ../s39-run/gpu-host.txt
cat ../s39-run/gpu-host.txt
IMAGE=nvcr.io/nvidia/tensorrt-llm/release:1.2.0
docker pull "$IMAGE"
PIN=$(docker image inspect --format '{{index .RepoDigests 0}}' "$IMAGE")
printf '%s\n' "$PIN" > ../s39-run/image.txt
```

下面用宿主机的 0 号卡举例。先核实该索引是获准独占的目标卡，必要时把 `device=0` 改成该卡的索引。查看容器内的设备标识，与 `gpu-host.txt` 对照，标识只留在本地。容器内使用独立共享内存，客户端和服务都在容器里，不发布端口。项目目录只读，输出使用专用空目录。

```sh
docker run --rm -it --network none --gpus device=0 --shm-size=4g \
  --ulimit memlock=-1 --ulimit stack=67108864 \
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/lab:ro" -v "$(cd ../s39-model && pwd):/model:ro" \
  -v "$(cd ../s39-run && pwd):/out" -w /lab "$PIN" bash
```

### 二　建立参考，再跑候选

下面命令在同一个容器内执行。核对容器与宿主设备标识，人工确认是目标封装。环境程序还会检查可见卡数量、名称、计算能力 9.0、推理包版本，实际执行一次张量乘法并取回 6。若版本命令或计算失败，先核对驱动和容器运行支持，不继续加载。程序要求新输出文件名。每个阶段单独起进程，退出后再启动下一个。

```sh
set -eu
nvidia-smi --query-gpu=name,uuid,driver_version,memory.total --format=csv
trtllm-serve --help > /out/help.txt
python3 target.py env /out/env.json
python3 target.py hf /out/hf.json > /out/hf.log 2>&1
python3 target.py trt /out/trt.json > /out/trt.log 2>&1
python3 lab.py compare /out/hf.json /out/trt.json
python3 target.py trt-kv8 /out/kv8.json > /out/kv8.log 2>&1
python3 lab.py compare /out/trt.json /out/kv8.json
```

`hf` 以 Transformers、原始 BF16 权重、贪心选择、重复惩罚一、最多新增十六个词元建立参考。`trt` 使用 [LLM API](https://nvidia.github.io/TensorRT-LLM/1.2.0/llm-api/reference.html) 的 PyTorch 后端，直接传编号。先逐题检查模板与输入，再看 `raw`、`stop`、`without_terminal` 和 `text`。首次分歧从一开始计数，空值表示没有找到差异。若一边仅移除了结束符，结合停止记录复查。`trt-kv8` 只改缓存类型，检查日志是否实际选择 FP8、是否发生回退，再看长短题和错单。参数接受、成功启动和结果通过是三项检查。实验中若选做的 FP8 步骤失败，保留失败日志，在容器中另开终端或重新进入相同镜像，仍可继续默认精度的独立实验。

### 三　同卡服务比较

`http-hf` 是只接受八份固定提示的单进程串行参考服务。`http-trt` 运行 `trtllm-serve /model --tokenizer /model --host 127.0.0.1 --port 18339 --backend pytorch --max_batch_size 4 --max_seq_len 512 --max_num_tokens 1024 --free_gpu_memory_fraction 0.25`。两边比较的是整套服务，吞吐差还包括调度、序列化、缓存和并发实现。检查目标日志中的实际参数和停止行为，发生输入数量不一致、结束异常或未知参数就保留错误。客户端在健康检查通过后查模型列表，首次请求与一次重复请求单列，再跑三轮。以下参考服务子进程在启动时会额外复核一遍快照，不能用就绪时间直接比较加载性能。每个命令管理自己的子进程，遇到端口占用先停止，避免调用已有服务。

```sh
set -eu
for c in 1 4; do
  for entry in hf-A trt-B trt-C hf-D; do
    route=${entry%-*}
    python3 target.py "http-$route" "/out/$entry-$c.json" --clients "$c" > "/out/$entry-$c.log" 2>&1
  done
  python3 lab.py compare "/out/hf-A-$c.json" "/out/trt-B-$c.json"
  python3 lab.py compare "/out/hf-D-$c.json" "/out/trt-C-$c.json"
  python3 lab.py compare "/out/hf-A-$c.json" "/out/hf-D-$c.json"
done
for group in short long mixed; do
  python3 target.py http-trt "/out/$group.json" --clients 4 --group "$group" > "/out/$group.log" 2>&1
done
```

并发客户端按题单次序提交给线程池，实际到达服务的次序可能不同。这是闭环复放，无法模拟固定到达率。单独三组各用四条请求，`mixed` 只取前两对，按实际题号比较对应的长短题，不把两个子集当成同分布样本。不同组请分别查 `report.rounds`，不要用成对程序强行比较。请求时间包含 HTTP 开销。每轮保存所有请求（含错误）、时间窗口、逐题长度、停止原因和客户端等待，组内 P95 只对有响应的样本计算，失败另列。首轮和复问只用于阶段诊断。不要把八次复问当成八个独立业务场景。

`http-trt` 另存完整流、首段后断开、随后普通请求及 `/metrics` 队列响应。该版本的指标仍可能不完整，`observed_max_blocks` 仅统计成功取回的记录，空值不代表零。指标读取可能移除记录，实验期间避免其他采集器同时轮询。检查 `report.stream_error`、`complete.done`、`cut.done` 和 `again`，结合服务日志中同一次请求的取消与资源释放记录。短回答可能在断开前自然结束，若日志不足则记为中断回收未确认。

### 四　停止条件与恢复

- 对比同卡、同快照、同分词输入和同负载。若出现错单、严格正确数下降、请求失败、输入不一致或回收状态未确认，保留旧路径并调查。按时正确数和尾部延迟另列，先满足所有质量约束再审查速度。教学期限 1500 毫秒需按实际业务重新约定。
- 参数超限先检查完整模板加输出预算，单条可过但同批等待时检查单轮总量与并发。如果启动失败，先定位是在权重读取、缓存预留、图捕获还是首次请求，保存申请字节、当时显存和错误栈。不要制造 OOM，隔离试验可单独缩小并发或上下文再复测。
- 上述 A、B、C、D 顺序从参考切过候选再起参考。若候选中途失败，确认本次子进程已退出、端口已释放，在同一容器运行 `python3 target.py http-hf /out/restored.json --clients 1`，再用 `python3 lab.py compare /out/hf-A-1.json /out/restored.json`。并发四的实验对应改用四和 `hf-A-4.json`。先核对 S3、S1、完整题集、窗口与失败数，再决定能否恢复接单。如需回退镜像，重新以先前已验证的镜像摘要和只读快照启动，输出换空目录。单机切换有空窗，真实环境还需停止新任务、排空在途、准备兜底实例与路由恢复，本文没有操作任何生产系统。

对当前快递站，严格取值可以通过已授权的订单查询完成。模型输出不得直接作为实际取件授权。课程全部使用自编题单，不含顾客数据或模型权重。
