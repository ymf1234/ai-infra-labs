# 第十九季实战拓展 · 给展馆报修台做一次模板对测

第 380 课结束时有两个候选模板。A 先写报修单，B 先写分类规范。三张工单分别给电工、木工、玻璃工，先按 A、B 的顺序各做一次，再按 B、A 的顺序各做一次。目标是找出能否扩大验证的候选，脚本不会更换模型、清理服务缓存或发布任何内容。

## 从离线回放开始

在本目录打开终端，使用 Python 3.10 或更高版本。默认只用标准库与虚构数据，不下载权重。测试中有两个用例会临时监听本机回环地址的随机端口，验证原生 HTTP 请求格式和拒绝重定向的行为。

```sh
python3 -B museum.py
python3 -B museum.py --save first.json
python3 -B museum.py --read first.json
python3 -B -m unittest -v
```

基线应收到 12 份回执，六对样本的平均节省为 10 毫秒，两个版本都在 100 毫秒内答对六次，结论为「扩大验证」。A、B 的模拟缓存词元占比分别为 0.125 和 0.625。它们和时长都是测试夹具里的假设值，不能作为真实硬件数据。保存路径需使用新文件名，避免覆盖上一次实验。

| 要检查的故障 | 执行命令 | 应捕捉的信号 |
|---|---|---|
| 玻璃报修误派电工 | `python3 -B museum.py --fault label` | 工种不符 |
| 一张超时一毫秒，另一张等量加速 | `python3 -B museum.py --fault timeout` | 平均收益仍过线，单项超时 |
| 工种文字正确却触及长度上限 | `python3 -B museum.py --fault length` | 未自然停止 |
| 最后一份回执缺失 | `python3 -B museum.py --fault lost` | 只收到十一份，收益留空 |
| 用首项覆盖末项 | `python3 -B museum.py --fault duplicate` | 总数仍为十二，同时报告重复和漏单 |

故障样本返回退出码 1，表示本次建议保留旧版。退出码 0 表示可以扩大验证，2 表示输入文件、参数或运行环境需要检查。计时从发出原生请求前到读完响应体为止，保留整数纳秒。正式比较用六个带符号的差值之和，先判定再格式化，防止把不足十毫秒的结果四舍五入成合格。模拟回放中的超时反例另调快了一份回执，专门测试平均速度无法掩盖的单项失败。

## 读懂原始记录

1. `batches` 生成工单、执行顺序和模板的组合，`payload` 根据运行编号生成唯一请求名。服务端同一时间看到的名字需要互异。
2. `body` 保留实际发送的两个段落，连同温度、最大新增量、流式开关一起复核。发出请求前，不把正确工种预填到单据里。
3. `response.meta_info` 保留原生生成返回的编号、结束原因和词元统计。此处要求结束原因为 `stop`，去除首尾空白后的全文与标注完全相同。A、B 都必须逐张达标。
4. `scores` 按版本累计字段完整、工种正确的回包，包括其中的超时样本。输入量与缓存量分别求和再相除。如果两组漏单或正确样本集合不同，不能用它们的占比给候选排名。缺失或串号都要先修正。
5. `report` 按唯一键配对，允许回执存储顺序发生变化。运行顺序由 `probe` 控制，归档本身不能证明服务端调度顺序。不要把别的服务端返回文件直接当作可信实验记录。

## 容器中的 CPU 练习

`Dockerfile` 只打包课堂回放和自动测试。准备好 Python 3.12 slim 基础镜像，在该目录执行下列命令。容器运行时仅需要回环和临时目录。

```sh
docker build --network=none -t museum-s19:cpu .
docker run --rm --network none --read-only --cap-drop ALL museum-s19:cpu
docker run --rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,noexec,size=32m --cap-drop ALL museum-s19:cpu python -B -m unittest -v
```

## 选做 · 在隔离测试机连接真正的 SGLang

本选做任务需要单独准备 Linux、兼容的 NVIDIA 显卡和驱动、Docker GPU 运行环境以及本地模型快照。课程为复现旧版源码固定了版本，不应把此配置直接用于公网服务。GPU 选做未做真机性能实测。本机默认回放无需执行本节。

- [SGLang v0.5.6 安装说明](https://github.com/sgl-project/sglang/blob/7ae368efde14f0b2abe769a5fbb99b8154b2a9b7/docs/get_started/install.md) 及[原生服务入口](https://github.com/sgl-project/sglang/blob/7ae368efde14f0b2abe769a5fbb99b8154b2a9b7/python/sglang/launch_server.py)。
- [官方容器版本](https://hub.docker.com/r/lmsysorg/sglang/tags?name=v0.5.6) 的清单摘要固定在启动脚本中。示例会使用设备零，端口只映射到宿主机回环地址。启动脚本不自动拉取镜像。
- [Qwen2.5-0.5B-Instruct 模型快照](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) 使用指定的对话标记。准备包含真实权重、配置和分词器文件的独立目录，文件须能从只读挂载中访问，避免指向挂载外的软链接。若换模型，请同时复核聊天格式和长度。

在测试机上预备镜像和模型。以下命令仅供有相应环境的学员主动执行，镜像和权重体积较大，拉取会产生磁盘与网络开销。第二条需要已经安装 Hugging Face 命令行工具。

```sh
docker pull lmsysorg/sglang@sha256:9a1525eb67f65fcee6c80e217520086f39c3e6cbb8b33e6dd5c8def3a6bf17b6
hf download Qwen/Qwen2.5-0.5B-Instruct --revision 7ae557604adf67be50417f59c2c2f167def9a775 --local-dir "$HOME/models/museum-qwen"
sh serve_gpu.sh "$HOME/models/museum-qwen" cache
```

等本机独立服务完成模型加载和自身预热后，在另一终端回到本目录运行。仅此参数会触发客户端访问已知的本机测试服务，每次串行发十二条虚构请求，不跟随跳转。不要连接工作负载正在使用的端口。

```sh
python3 -B museum.py --local-port 30000 --save first-cache.json
python3 -B museum.py --local-port 30000 --save warm-cache.json
python3 -B museum.py --read warm-cache.json
```

记录设备、驱动、容器清单摘要、模型提交、启动参数和运行时间。第一个文件表示本轮实验首次出现的工作负载，服务本身可能已经预热。第二个文件重复相同工单，可能连每张工单的完整前缀也被复用。两者都不能单独证明共享规范带来多少收益。若服务输出解释、截断或错误标签，脚本保留失败，不能据此直接比较速度。

可以在终端用 Ctrl+C 停止自己启动的测试容器，改为 `sh serve_gpu.sh "$HOME/models/museum-qwen" no-cache`，另存两个新文件对照。不要在共用服务上清缓存。正式研究还需分别准备独立服务、更多不同内容的新工单、固定预热预算、交换先后、重复运行，核对实际输入词元数与失败率。这里的十毫秒和一百毫秒都是课堂约定，实际阈值要按业务提前确定。

## 随附材料

- [源码导读与逐课入口](源码导读.md) 将 100 个实验定位到 SGLang v0.5.6 的对应实现。
- [面试与故障演练](面试与故障演练.md) 提供排查顺序和追问，先遮住答案再运行故障样本。
- [验收范围](验收范围.md) 列出哪些工作已在本机核实，哪些还需要专用测试机。

## 交付前复跑

交付前在本机的独立 Podman Linux 虚拟机中构建 Python 3.12 slim 镜像，禁用外部网络，使用非特权用户和只读根文件系统运行课堂演示。镜像内的 16 项 CPU 测试全部通过。
