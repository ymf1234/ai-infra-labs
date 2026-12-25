# 球馆前台 · 第 541–560 课本机实验

周末几点开门？公告写着 08:00。一次真实测试里，大一点的量化文件给出了 22:00，那恰好是周末闭馆时间。先把两列回答藏起模型名看一遍，再决定让谁值班。

## 五分钟复盘

在这个 `lab` 文件夹打开终端。只需 Python 3.10 或更新版本的标准库。以下命令读取 [课程记录](results.json) 和 [实验脚本](frontdesk.py)，无需安装模型、无需联网。

```bash
python3 frontdesk.py blind
python3 frontdesk.py show 559
python3 frontdesk.py show 560
python3 -B -m unittest -v test_lab.py
```

先看匿名表，每题分别记录「是否符合要求」和「错了会怎样」。再看第 559 课揭晓栏和第 560 课的验收结果。`show` 支持从 541 到 560 的任一课号。七项自动测试会复算词元、时间、分数和兜底查询等，不重新做推理。

## 交班时先用公告

演示公告是虚构的，存放在脚本的 `CARD` 里。下面这个小菜单可独立运行。第一行列出八个字段，第二行应返回 `08:00`，第三行应返回「请咨询人工」。使用完整字段名，整句提问也会转人工。

```bash
python3 frontdesk.py lookup
python3 frontdesk.py lookup 周末开门
python3 frontdesk.py lookup 年卡
```

这里只按字段精确查找。实际交班时还需主管确认公告版本和生效时间，变化后更新相应答案，逐条复测。没有确认的价格、预约和退款问题一律交给工作人员。

## 在自己的电脑上做推理

以下按 macOS 或 Linux 的终端写。作者用 Intel Mac、32 GiB 内存、6 核 12 逻辑处理器和本地编译的 llama.cpp 验证。先保持联网完成安装和下载，之后加载本地文件。

### 第一步　确认推理程序

如果已经有 `llama-server`，运行 `llama-server --version`，记下构建号。作者使用的提交是 `8efbf65`。在新目录构建同一版本，可参考[官方构建说明](https://github.com/ggml-org/llama.cpp/blob/8efbf65/docs/build.md)。以下命令需要 Git、CMake 和 C++ 编译器。可在 `lab` 目录执行，源码和编译文件放在同级新目录中。

```bash
git clone https://github.com/ggml-org/llama.cpp.git ../llama-court
git -C ../llama-court checkout 8efbf65
cmake -S ../llama-court -B ../llama-court/build -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_UI=OFF
cmake --build ../llama-court/build --config Release --target llama-server -j 4
export LLAMA_SERVER="$(cd ../llama-court/build/bin && pwd)/llama-server"
"$LLAMA_SERVER" --version
```

如果用现成的可执行文件，服务不在系统搜索路径时，也可以将环境变量 `LLAMA_SERVER` 设成它的完整文件名。新开终端后需重新设置。遇到不认识的选项，先看 `--help`，比对[本次版本的服务参数和接口](https://github.com/ggml-org/llama.cpp/blob/8efbf65/tools/server/README.md)。

### 第二步　只下载小文件，先把第一题跑通

```bash
python3 frontdesk.py machine
python3 frontdesk.py download --quant Q4_K_M
python3 frontdesk.py inspect
python3 frontdesk.py serve
```

`download` 会创建本地 `models` 目录，从 Qwen 官方仓库的固定版本取文件，核对字节数与 SHA-256。也可在两个终端中把 `FRONT_MODELS` 设为相同的已有权重目录。课程不附权重，先阅读[模型卡](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)、[Apache-2.0 许可原文](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5db79a29953eb74d5343926648285ec7e67/LICENSE)与[固定版本文件列表](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67)。两份合计约 1.09 GiB，编译及临时下载还需要额外空间。

| 量化 | 文件名 | 字节 |
|---|---|---:|
| Q4_K_M | qwen2.5-0.5b-instruct-q4_k_m.gguf | 491400032 |
| Q8_0 | qwen2.5-0.5b-instruct-q8_0.gguf | 675710816 |

默认服务只监听 `127.0.0.1:18028`，别名 `court`，显卡卸载层数 0，单槽，上下文 2048，提示和生成各用 4 个线程。关闭提示缓存和网页界面，传入本地文件及 `--offline`。同机其他进程也可能访问本地接口，演示只用虚构问题。

### 第三步　在第二个终端提问

保持第一个窗口运行，第二个窗口也进入 `lab`。

```bash
python3 frontdesk.py health
python3 frontdesk.py ask
python3 frontdesk.py ask '捡到钥匙送到哪里？'
python3 frontdesk.py tokens '周末几点开门？'
python3 frontdesk.py tokens '周末几点开门?'
python3 frontdesk.py template '工作日几点开门？'
python3 frontdesk.py ask --temperature 0.8 --seed 29
python3 frontdesk.py cancel
```

先看 `health` 中的 `ok`、`court` 和槽位数 1。启动初期若收到 503，稍等再查。连接被拒绝时检查服务窗口和端口。若端口已占用，可在两个终端都执行 `export FRONT_PORT=18029` 后重新启动实验。不要停掉别人的服务。

`tokens` 只数问题词元。`template` 用同一套公告、问题和生成上限，对比模板格式与直接拼接。`cancel` 读到三个非空片段就关闭首条连接，随后看槽位状态，再独立提问。想比较线程和窗口，可以在服务窗口按 Ctrl+C 退出，改用 `python3 frontdesk.py serve --threads 1 --ctx 2048`，或 `python3 frontdesk.py serve --threads 4 --ctx 8192`，每次只改一项。

### 第四步　整套重测

回到第一个窗口按 Ctrl+C 退出手动服务。先在联网时准备第二份权重。确认两个文件都能通过校验后，再按现场条件测试离线启动。

```bash
python3 frontdesk.py download
python3 frontdesk.py inspect --quant Q8_0
python3 frontdesk.py run --output my-results.json
python3 frontdesk.py blind --input my-results.json
python3 frontdesk.py show 559 --input my-results.json
python3 frontdesk.py show 560 --input my-results.json
```

`run` 会多次启停自己的服务子进程，还会用到全部逻辑处理器做短时对照。建议在空闲时测，不要和转码、备份、其他模型同时争用处理器。重复时换输出文件名，保留每一批原始记录。第一次运行可先做单题，确认环境没问题再跑全套。

## 怎样读这份记录

| 课号 | 复核要点 |
|---|---|
| 541–543 | 机器信息、教学预算、两份文件的版本与摘要。macOS 的空闲、非活跃和推测性页面分开记录，不能直接当作可用内存。 |
| 544–545 | 从启动子进程到健康检查返回就绪，再从发问到首个非空正文片段。课程样本里服务使用离线选项，在 macOS 另对服务子进程施加拒绝主动网络出站的沙箱策略。 |
| 546–549 | 直接读取 GGUF v3 头，核对问题词元和还原结果，比较两种格式、两个种子。基线温度为 0，另用温度 0.8 测试采样。 |
| 550 | Q4_K_M 的十题原文、停止原因和时间。每题独立请求，公告相同，最多生成 32 个词元。 |
| 551 | `process_launches` 是第一轮和随后三次重启，文件刚读过，未清操作系统缓存。`same_process` 是同一服务里连续四次提问。 |
| 552–553 | 服务计时和客户端计时分开。该构建预测 9 个词元，速度按后续 8 个间隔计算。客户端看到 8 段非空文本，分段与词元没有固定对应关系。 |
| 554 | 每档 3 次轮换顺序，固定生成 32 个词元，使用服务端速率中位数。没有控制温度、频率与其他进程的负载。 |
| 555 | 以同一短问题比较两个上下文容量。每轮用 ps 读服务进程常驻内存，间隔约 50 毫秒再加查询时间。最高样本可能漏掉瞬时尖峰，长窗口并未填满。 |
| 556–558 | 看监听配置、别名、槽位数量、增量文本和中断恢复。首次观察到槽位空闲的时间包含查询等待。 |
| 559–560 | 用隐藏量化名称的两列按固定规则复算，再展开对应关系。两列来自不同时间采集，未做人工双盲评审。 |

第 545 课的 `network_outbound_denied` 记录的是同一沙箱策略下的主动连接探针是否被拒绝，以及是否给服务套用该策略。探针只尝试连接回环地址。系统没有该功能时仅保留服务离线模式，记录为假。整机网络未关闭，整台设备断网重启、登录以及打印等现场依赖仍需另测。

## 为什么两个版本都没有直接交班

验收要求十题逐一正常停止，按要求只输出原值，并且每题首段都在 1500 毫秒内。严格评分只清理首尾空白和末尾中文句号。辅助评分额外接受完全匹配公告的「字段名＋中文冒号＋原值」，不接受错误字段、错误时间和任意附加解释。

| 版本 | 严格通过 | 允许匹配的字段名 | 首段达标 | 需要复核的行为 |
|---|---:|---:|---:|---|
| Q4_K_M | 8/10 | 9/10 | 10/10 | 周末开门多写了字段名，捡到钥匙时没有指出失物招领在东门 |
| Q8_0 | 8/10 | 9/10 | 10/10 | 周末开门错报成 22:00，工作日开门多写了字段名 |

## 再跑一次，快慢顺序会变吗

打开[第二轮记录](repeat.json)，或者运行 `python3 frontdesk.py show 559 --input repeat.json`。两轮二十条答案逐字一致，首段时间的排序却换了方向。

| 十题首段中位数 | 第一轮 | 第二轮 |
|---|---:|---:|
| Q4_K_M | 1049.90 毫秒 | 657.67 毫秒 |
| Q8_0 | 550.99 毫秒 | 1040.63 毫秒 |

第一轮较快的是 Q8_0，第二轮是 Q4_K_M。两轮都在同一台机器上进行，第一轮按课分批采集，第二轮整套重跑。期间有其他程序转码，后台负载、缓存和温度没有严格控制。仅凭这两轮无法确定反转的具体原因，也不能据此判断哪种量化普遍更快。

十道题来自同一份教学公告，只说明这十次请求的表现。建议让工作人员先使用明确字段的公告查询，把新问法、改写题、公告更新后的问题和未知事项加入下一轮测试。
