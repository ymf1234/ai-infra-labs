# 第十八季实战拓展 · 球馆问答服务交接

交付目标是复现第 360 课的五张卡，验证一条只慢一毫秒的候选能被拦住，再沿第 341 至 359 课的源码定位失败点。

|学习路径|入口|准备条件|
|---|---|---|
|确定性复算|[gate.py](gate.py)|Python 3.10 或更高版本，标准库即可|
|源码走读|[逐课源码导读](源码导读.md)|已列出固定提交、文件和函数位置，打开上游页面需联网|
|故障练习|[面试与故障演练](面试与故障演练.md)|先运行练习，再展开参考思路|
|回归测试|[test_gate.py](test_gate.py)|19 个用例，含本机回环 HTTP 测试|
|选做实测|[serve_gpu.sh](serve_gpu.sh)|准备好模型与镜像的 Linux NVIDIA 测试机|

## 先验证课内样本

进入本目录，按顺序运行以下命令。第一条和第二条使用同一份记录。为保留原始结果，程序只允许以新文件名保存。

```sh
python3 -B gate.py --save baseline.json
python3 -B gate.py --read baseline.json
python3 -B -m unittest -v
```

固定模式 fixture 返回 5/5，教学时间窗一秒，每秒达标五条，结论为“进入复验”。这里的时刻和答案是写好的控制样本。首段时限四十毫秒，完整时限一百八十毫秒，两者均允许等号。第三条命令会在随机回环端口自动启动测试服务器并在完成后关闭。

依次试试以下故障。预期每次都以非零退出码停止，原始清单异常直接拒绝。命令不会修改正在运行的服务。

|命令|预期发现|
|---|---|
|`python3 -B gate.py --fault late`|编号 4 完成时间从 180 变成 181 毫秒，只剩四条达标|
|`python3 -B gate.py --fault wrong`|编号 0 方向从东改为西|
|`python3 -B gate.py --fault length`|编号 2 碰到长度上限|
|`python3 -B gate.py --fault eof`|编号 1 缺少流结束记录|
|`python3 -B gate.py --fault duplicate`|最后一条改用前一条的编号|
|`python3 -B gate.py --fault drop`|只交了四份记录|
|`python3 -B gate.py --fault short`|第五个问题被换成短句|

## 跑一次本机 HTTP 压测

```sh
python3 -B gate.py --loopback --arrival steady --workers 2 --save steady.json
python3 -B gate.py --loopback --arrival burst --workers 2 --save burst.json
```

每次临时启动一个仅绑定到 127.0.0.1 的问答服务。它按题目匹配预制答案，在流中先送助手角色，再送正文、停止类别和结束帧。调用方先请求健康与模型目录，再做一次非流式对话预热，随后才启动五条计时样本。两种负载的间隔分别为五十毫秒与零毫秒。对比两份文件时，先看发送排队，再看服务耗时。

|字段|观察点|
|---|---|
|`config.arrival_ms`|相对本轮开始的计划到达时刻|
|`rows[].delay_ms`|计划时刻到实际执行请求前的差，含客户端排队与调度开销|
|`rows[].first_ms`|实际执行请求前到客户端解析出首段非空白正文，包含建连时间|
|`rows[].end_ms`|同一起点到确认结束帧并关闭连接|
|`window_ms`|整轮计时长度，包含到达间隔与末条收尾|
|`goodput_per_second`|通过内容、状态和时限三项的条数除以本轮秒数|

同一台机器的负载也会引起抖动。回环模式测到的是标准库 HTTP 测试链路。不要将其当成模型推理速度，或将不同到达模式的绝对成绩归因于模型版本。单个请求的连接和读取空闲超时设为十二秒，响应总字节设上限。短答场景只处理一条纯文本候选。生产客户端还应增加整条调用的绝对截止时间、更多响应格式和中断传播。

### 可选的 CPU 容器

下列操作仅使用预先存在的 Python 基础镜像，运行阶段禁用外部网络。

```sh
docker build --pull=false --network none -t local/gym18:cpu .
docker run --rm --read-only --network none --cap-drop ALL local/gym18:cpu
docker run --rm --read-only --network none --cap-drop ALL local/gym18:cpu python -B -m unittest -v
```

## 可选的真实 vLLM 服务

只在独立且已准备好的 Linux 测试机运行。课程固定使用 [vLLM v0.19.0 的构建入口](https://github.com/vllm-project/vllm/blob/2a69949bdadf0e8942b7a1619b229cb475beef20/docker/Dockerfile#L841)。选择这个版本是为了让源码行号和实验条件保持一致。正式环境应重新评估版本、依赖和隔离要求。

1. 核对 NVIDIA 驱动、容器工具链、显存余量与 [官方容器说明](https://docs.vllm.ai/en/v0.19.0/deployment/docker/)。准备 `docker.io/vllm/vllm-openai` 的 v0.19.0 多架构索引，摘要为 `sha256:d9a5c1c1614c959fde8d2a4d68449db184572528a6055afdd0caf1e66fb51504`。启动脚本仅使用本地已有镜像。
2. 将 [Qwen2.5-0.5B-Instruct 的指定修订](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775) 完整准备在测试机的独立目录中。权重和配置使用实际文件，避免只挂载指向外部缓存的符号链接。脚本只能做初步文件检查，版本与完整性需另外核实。
3. 为 GPU 0 安排独占时段，确认宿主 8001 端口可用。将下方示例路径替换为模型绝对路径，前台启动。脚本使用只读权重挂载，模型别名为 gym，容器内监听 8000，宿主仅在回环 8001 发布。

```sh
sh serve_gpu.sh /srv/models/Qwen2.5-0.5B-Instruct
```

等待服务日志显示就绪，再在同一测试机另一个终端运行下列命令。程序仅调用 127.0.0.1:8001。对照组与候选组需要单独保留部署配置、模型修订、驱动版本与启动日志，运行前人工核对。报告的 api 字段记录参考版本，不能单凭这个字段证明机器实际运行的版本。

```sh
python3 -B gate.py --live --arrival steady --workers 2 --save run01.json
python3 -B gate.py --read run01.json
```

测试结束后在启动终端用 Ctrl+C 停止该容器。真实小模型可能多写标点、答错方位或超过课堂时限，报告会按原要求记录失败。切勿为了通过而删掉错误样本。观察到的变化须在相同到达表和并发条件下复测。批量采样可继续阅读[官方在线压测参数](https://docs.vllm.ai/en/v0.19.0/cli/bench/serve/)和第 359 课对计时点的说明。

## 验证边界

本机与隔离 Linux CPU 环境均执行了标准库工程测试，回环 HTTP 走真实套接字，回答由测试服务提供。GPU 启动脚本已做语法检查、七个无效参数或环境用例，以及模拟命令行参数核对。未拉取模型和 GPU 镜像，未运行显卡推理服务。脚本不会自动切换流量、修改配置、更新模型或向外发布材料。

## 交付前复跑

已在本机独立 Linux 环境用 Podman 构建 Python 3.12 slim 镜像，断网、非特权用户和只读根文件系统下执行课堂演示，19 项 CPU 容器测试全部通过。未调用 GPU。
