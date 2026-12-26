# 第三十七季 · 断网比赛日的语音前台

东馆今晚几点关门？领队带来五位成人、五位学生，多少钱？能直接订场吗？

本地可以读出有效的周末公告，按虚构规则试算 195 元。无法核实余位时，请明确告知顾客本次没有预约、没有收款，转服务台人工核实。演示只提供咨询，完全没有库存、售票、支付或离线补单权限。问题和公告均为自编教学数据，语音由本地模型合成。

## 第一次值班

在本目录打开终端。使用 Python 3.12，基础练习只用标准库。以下命令会在上级目录新建输出，重复演练时换一个尚不存在的名称。

```sh
python3 -B lab.py show 721
python3 -B -m unittest -v
python3 -B desk.py ../shift-7
python3 -B desk.py ../shift-expired --minute 60
python3 -B desk.py ../shift-8 --version 8 --minute 60
python3 -B lab.py replay
python3 -B handoff.py ../check-local.json
```

1. `show` 可查看 721–740 的 [作者记录](results.json)。[14 个测试](test_lab.py) 同时重跑标准库功能并核对已保存的模型记录、合成波形和拒收的旧片段。
2. [desk.py](desk.py) 读取两条已保存的识别结果，向临时本机 HTTP 服务发出五次真实查询，用版本、出处和完整文字匹配已有声音。第一轮进入输出目录查看 `report.json`，播放 `1.wav` 和 `2.wav`。第七版到期后不输出声音，第八版换到晚上八点，也不会复用第七版的录音。
3. [lab.py](lab.py) 的 `replay` 重新计算 11 项记录，实际发出回环请求、触发半程退出并重试更新。见第 739 课的 `replay_keys`。[handoff.py](handoff.py) 再把工程复制到带空格的临时路径，启动新进程跑测试和回放，产出接班报告。**这些步骤使用已有模型输出**。重新推理见下文。
4. 点击试听 [周末问题](hours.wav)、[第一轮答复](hours-answer.wav)、[场地问题](court70.wav)、[第二轮答复](court70-answer.wav) 和 [改口片段](switch.wav)。最后一份由前 400 毫秒旧声音与完整新回答拼接，等待空档省略。文件里没有真实顾客或现场麦克风录音。

## 手工咨询

在第一个终端执行 `python3 -B lab.py serve`，复制输出的完整回环地址。它固定使用 [第七版](v7.json)。在本目录打开第二个终端执行以下代码，按提示粘贴地址。测试结束后在第一个终端按 Ctrl+C 收回服务。

```sh
python3 -B -c '
import json, lab
from urllib.parse import urlsplit
port = urlsplit(input("粘贴本机前台地址 ")).port
for q in ["周六几点打烊", "失物招领在哪里", "还有余位吗", "年卡多少钱"]:
    print(q, lab.ask(port, q))
print(lab.ask(port, "团体票报价", counts=[5,5,0]))
print(lab.ask(port, "周末几点关门", minute=60))
'
```

服务只绑定 127.0.0.1 的空闲端口，供单机受控教学客户端使用。POST `/ask` 的 JSON 请求需要 `text` 和 `minute`，可附 `counts`。默认客户端取比赛第 30 分钟。报价三栏依次为成人、学生、免票人数，必须是 0–999 的整数，总人数至少一人。GET `/index` 提供演练用的 [第八版候选](v8.json)。两版都来自本机，取回候选不会直接改变服务正在读取的版本。

| 交班要问 | 应得结果 | 失败时先查 |
|---|---|---|
| 周末几点关门 | 第七版 N01 晚上十点，第八版 N01 晚上八点 | 版本、比赛时钟、东馆限制 |
| 工作日几点关门 | N06 晚上九点 | 日期和动作词是否完整 |
| 失物招领在哪里 | N07 东门 | 是否误复用上一轮 |
| 七十号场地在哪里 | C70 二楼，从西门进入 | 十七号没有对应材料，须转人工 |
| 团体票报价，5、5、0 | P33 团体、10 人付费、原价 225、优惠 30、预估 195 元 | 检查三栏和 [计价函数](price.py) |
| 周末几点关门顺便订个场 | 待核实，未预约，未收款 | 检查整句后才允许分类 |
| 年卡多少钱 | 未覆盖，交给人工 | 禁止从单次票价自行推算 |

## 离线前准备模型

模型联测使用 macOS x86_64、Python 3.12.11、CPU。识别和合成使用独立环境，避免与分类器的运行库互相影响。先在能联网的兼容电脑上准备软件与模型。若已经备好文件，可跳过下载，按清单核对已有路径。大文件不随本工程分发。

```sh
python3.12 -m venv ../route-env
python3.12 -m venv ../voice-env
export ROUTE_PY="$(cd ../route-env/bin && pwd)/python"
export VOICE_PY="$(cd ../voice-env/bin && pwd)/python"
"$ROUTE_PY" -m pip install numpy==1.26.4 onnxruntime==1.19.2
"$VOICE_PY" -m pip install numpy==1.26.4 sherpa-onnx==1.12.31 sherpa-onnx-core==1.12.31
python3.12 -B prepare.py ../speech-models ../text-models --download
export SPEECH_ROOT="$(cd ../speech-models && pwd)"
export GGUF_ROOT="$(cd ../text-models && pwd)"
python3.12 -B prepare.py "$SPEECH_ROOT" "$GGUF_ROOT"
```

[prepare.py](prepare.py) 仅在指定 `--download` 时下载缺失材料。它与联测程序都按 [清单](manifest.json) 校验路径、长度和 SHA-256。核心 10 份，语音 5 份共 86,711,462 字节，GGUF 1 份共 491,400,032 字节。语音目录下 `asr` 放模型和符号表，`tts` 另放对应的模型、符号表和词典。已有文件内容异常时先隔离副本再重取。请独立确认清单来源，它不会自行验证发布者身份。作者使用已有的对应版本实物复测，未在全新电脑重新下载安装。

生成程序使用 [llama.cpp 的 8efbf65 构建说明](https://github.com/ggml-org/llama.cpp/blob/8efbf65/docs/build.md) 和 [同版服务选项](https://github.com/ggml-org/llama.cpp/blob/8efbf65/tools/server/README.md)。把该提交的源码解压到上级目录的 `llama-court`，安装 CMake 和兼容的 C++ 工具链后执行下列命令。已有兼容二进制时只需将 `LLAMA_SERVER` 指向可执行文件并确认版本。

```sh
cmake -S ../llama-court -B ../llama-court/build -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_UI=OFF
cmake --build ../llama-court/build --config Release --target llama-server -j 2
export LLAMA_SERVER="$(cd ../llama-court/build/bin && pwd)/llama-server"
"$LLAMA_SERVER" --version
```

换电脑后先在目标系统建立兼容的运行环境，再指定这五个环境变量。首次安装需要匹配目标系统、架构和 Python 版本的依赖包。请提前备好相应的离线安装包或在断网前装好。终端重开后需要重新设置路径。

## 重新推理与出站限制

```sh
python3.12 -B lab.py full ../run-local
python3.12 -B lab.py full ../run-restricted --isolate
python3.12 -B handoff.py ../other-path.json --models --isolate
```

第一条使用本地模型，无系统级网络限制。后两条仅适用于本机验证过的 macOS 环境，需要存在 `/usr/bin/sandbox-exec`。其他系统可去掉 `--isolate` 做普通回放，并把网络隔离标为未测。该选项对联测子进程及其后代设置出站限制，允许回环通信，不改全机网络。对测试地址 192.0.2.1 的连接须返回权限拒绝，超时或普通连接失败均不算通过。未做全机断网、清空文件缓存或物理重启。交接脚本的基础测试先在普通环境运行，完整联测再进入限制环境。

[engines.py](engines.py) 启动独立语音进程、分类器和单路 CPU 生成服务，模型上下文 1024，生成线程 2，温度 0、种子 37、最多 40 个输出词元。分类器对支持的时间和失物问法提供建议，交易要求与精确场地问法由服务单独判断。两段输入录音都经 [流式识别接口](voice.py) 重新识别，每次送入最多 20 毫秒音频，结束补半秒静音。最终文字发到本机前台，查到唯一公告才生成。逐字匹配且正常停止才收下候选，否则退回核实过的原文。

每次 `full` 在新目录写入 `run.json`、两份合成答复和改口波形。另跑 `handoff.py` 产生第 739 课对应的独立交接记录。完整联测要求三条生成请求均返回且前两条至少一条逐字通过。核对两条录音的最终问题、三个出处和十项业务检查。若模型改写更多，先对照原始候选和结束原因，保留失败的报告。若生成服务无法启动，先用 `desk.py` 保留文字能力，再核对构建号、权重和临时端口。完整复测命令会明确报错。

## 观察记录

| 检查 | [受限回放](results.json) | [普通复测](repeat.json) |
|---|---|---|
| 721–725　清单与分流 | “周末几点关门顺便订个场”被模型归为营业时间，整句检查改为待核实 | 相同 |
| 726　识别 | 两段合成问题均命中对应文字 | 相同 |
| 727　生成 | 3 条正常结束，2 条逐字一致，首条“关门”退回“闭馆” | 相同 |
| 728　试算 | 两组 270 元分别是普通票和团体票 | 相同 |
| 729–730　改口 | 留 12,800 字节，拒收 53,332 字节，接入 96,082 字节 | 最后一段 96,000 字节 |
| 731　程序内部总计时 | 35,614.54 毫秒 | 43,699.93 毫秒 |
| 732–735　故障 | 到期停答，4 条实时请求均未承诺，3 种生成故障均有原文，语音退出后文字能查 N07 | 相同 |
| 736–738　恢复与交替 | 暂存 409/819 字节时仍读第七版，重试读到第八版，交替事件接收、拒绝、接收 | 相同 |
| 739–740　交接 | 同机新路径另跑，N01、C70、N07 均匹配，10 项联测检查通过 | 普通复测 10 项通过 |

第 722 课的 4096 MiB 总量与 768 MiB 门槛是课堂预算。第 727 课的 `repeat_RSS_KiB` 来自普通复测，三次请求后模型进程驻留量分别为 676016、676628、678564 KiB。受限环境中 `ps` 被拒绝，三项保留为空。单点读数无法说明峰值。每种条件只列一轮参考记录，另有同机换路径复核。总耗时涵盖初始化、处理和故障注入，不能当成一次顾客响应时间，亦不能推断限制外连一定更快。

## 故障值班单

- **资料失效**　按模拟比赛分钟检查，第七版区间为 [0,60)，第八版为 [50,120)。时钟不可信、没有唯一有效出处或不支持的问法转人工。联网后也要核对候选，禁止依据旧余位收款或承诺订单。
- **内存不够**　额度不足时不尝试生成，模型异常和错误候选分别记原因。第 734 课用 `MemoryError` 注入，未真实耗尽内存。进程完全退出需要额外监管。
- **听不到顾客**　切到文字窗口问失物位置，确认 N07。第 735 课让已初始化的测试识别进程主动以 35 退出。重新开放语音前重跑两道问题并在目标设备试听。
- **恢复更新**　程序在临时目录用回环响应模拟候选源。第五十五分钟核对清单、严格递增的版本及有效期，在同目录写入暂存文件。单写入者用 [os.replace](https://docs.python.org/3.12/library/os.html#os.replace) 切换。故障子进程写到一半以 37 退出，正式文件仍是旧版。确认旧版是否仍有效，再完整重试，重新加载并复问周末时间。未演练真实掉电、目录持久性、多写入者或生产发布授权。
- **改口与交替**　会话内递增轮次，在写入前拒绝旧轮。此处采用单线程事件次序与虚拟声音出口，同轮重复包尚无片段级去重。没有真实并发压测、硬件打断、回声消除或实体场馆验收。

交班时写下机器、系统、解释器和模型版本，当前公告版本与到期刻度，查询样题、出处、回退原因、结果文件和未测项。目标电脑重新运行上述命令，按该机的输出签收。换目录只检验相对路径与新进程，跨机器仍待独立验证。

## 来源与许可

- 分类模型及词表取自本系列第 29 季自编咨询任务。检索沿用第 30 季东馆与西馆的教学公告和同义词，改为小型显式索引。报价函数沿用第 33 季。第 36 季提供两段本地合成提问、语音接口及采样处理，本季独立合成回答并生成切换回放。
- 生成使用 [Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) 的 Q4_K_M 文件，延续第 28 季本机推理方式。推理调用 [llama.cpp](https://github.com/ggml-org/llama.cpp)。
- 语音使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)、[中文流式 Zipformer CTC 识别模型](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01/tree/763e4e5169ede1a08c65ee03b20ee6adb797ad0a)、[MeloTTS 中文原模型](https://huggingface.co/myshell-ai/MeloTTS-Chinese) 与 [量化 ONNX 版](https://huggingface.co/csukuangfj/vits-melo-tts-zh_en/tree/a0d5c6a264c0ef92d70d8661d8cc502d79627cd6)。随包附 [MeloTTS 许可原文](MeloTTS-LICENSE.txt)。公开模型权重请按各自许可另行取得。
