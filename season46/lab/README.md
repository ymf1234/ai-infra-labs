# 第四十六季 · 湖畔夜跑离线助手

拿一张虚构赛事卡练习端侧部署。电脑上先执行一轮问答，核对“几时”为什么会在四位模拟下漏答，再把同一份题单交给 Android。**本季没有使用任何个人手机。十分钟后变慢多少、用掉多少能量，目前都没有本季真机读数。**

| 可核查的范围 | 结果 |
| --- | --- |
| 电脑 CPU，Python 3.12.11 | 12 题取回正确资料，4 题正确拒答。四位模拟仅漏掉“几时”，八位模拟恢复全部 16 题。 |
| Intel macOS，PyTorch 2.2.2 | 原模型与本机 JIT 追踪图各通过 16 题，均检查形状、数值和最终字段。 |
| Linux x86_64 虚拟机，Python 3.11.16 | 两种 .pte 文件均已导出，模型原版、导出图和 ExecuTorch 桌面运行库各通过 16 题。把两份成品复制到新目录后，独立进程分别答对 12 题、拒答 4 题。 |
| 安卓源码 | javac 25.0.3 按 Java 17 编译，用 Android SDK 35 和官方 ExecuTorch Android 1.0.0 的 classes.jar 做接口检查。两套模型都通过生成工程后的资源逐字节核对。 |
| 可追溯真机资料 | [PyTorch 公开实验](https://pytorch.org/blog/unleashing-ai-mobile/)中的三星 S24+ 汇总，负载为 Llama 3.2 1B。原始来源、条件与重算见下文。 |
| 仍需实测 | Gradle 打包、JNI 和手机执行、离线首问、连续查询、内存与温控、设备执行轨迹、能量及跨机对照均未验收。 |

## 先在本机做完 16 题

以下命令从 lab 目录运行。标准库部分建议 Python 3.12。读记录、答题和分析文件都不需要联网、模型下载或账号。

```sh
python3 -B lab.py check
python3 -B lab.py ask 在哪集合
python3 -B lab.py ask 哪天封路
python3 -B lab.py ask 几时
python3 -B lab.py ask 几时 --bits 4
python3 -B lab.py ask 几时 --bits 8
python3 -B lab.py show 907
python3 -B lab.py replay
```

顺次核对查询结果为“星湾公园东门”“待现场确认”“19:30”“待现场确认”“19:30”。`show` 可取 901 到 920 任一课。`results.json` 中的 `scope` 指出资料来源。`replay` 重新计算确定性算例，同时重新组织静态实验说明，不会自动运行手机或重新下载公开数据。测试覆盖题单、错误输入、模型与题单打包、日志分析和缺段等 14 项。测试里的 600 行为算法用合成数据，不能作为采样结果。

- `event.json` 沿用第 44 季的虚构手编资料，原始出处名 lake.png 只标识以前的教学图片，本程序不读取图片。公告未提供年份、路况、延期和个人报名状态。
- `cases.json` 是独立的期望值表。0–2 号查日期，3–5 号查开跑时刻，6–8 号查地点，9–11 号查距离，12–15 号必须拒答。修改输入后不可为了通过测试而把预测抄进期望值。
- `assistant46.py` 完整匹配 12 个短语，命中一个位置就置 1，无命中全零。手设无偏置线性层将 float32 [1,12] 转为 [1,4]，顺序为 date、time、place、distance。仅一项达到 0.5 时取公告原文，其余提示待确认。Android 通过固定列表选择，未实现自由对话。单做这个功能时直接查表更简单，线性层用于逐步检查导出、输入约定和移动运行库。
- 使用同一全局比例因子取整再还原。`几时` 权重特设为 0.52，四位对称刻度 1.05/7 = 0.15，取整到 3 再恢复为 0.45。验证了拒答边界变化，不能由此宣称整数内核、文件缩小或手机提速。

## 公开样本怎么复核

打开 [2024 年 10 月 28 日 PyTorch 文章的 Results 与 Quantized Model Performance 两节](https://pytorch.org/blog/unleashing-ai-mobile/)，核对 `public.json` 和以下两条命令。

```sh
python3 lab.py show 903
python3 lab.py show 905
```

- 三星 S24+，Llama 3.2 1B，文章当时的 ExecuTorch 主干，Arm CPU、XNNPACK 和 KleidiAI。速度测试预热 1 次，提示 64，序列 128，8 个可用 CPU 中使用 6 个。量化模型读入超过 350 token/s、解码超过 40 token/s，是文章给出的界限。64/350 仅为读入粗算，不能换算成屏幕首字实测。
- 文件体积约 2.3 和 1.1 GiB。**常驻内存峰值对应最大序列长度 2048**，BF16 约 3.1 GiB，SpinQuant 约 1.9 GiB。用这两个取整后的数估算降幅约 38.71%。本助手测量的是进程分摊内存 PSS，不能直接替代 RSS。
- 公开文章没有给出本助手题单、逐轮日志、十分钟温度变化或同条件能量。不要将这些数据填进目标设备表，也不要用两个不同来源的汇总给手机排名。

## 第一步 · 在兼容电脑回放和导出

**从第 906 课的接口约定开始。** 先在 `host-export.json` 对照文件名、字节数和 SHA-256。`lake.pte` 为 1984 字节，图中出现 `executorch_call_delegate`，文件中可见 `XnnpackBackend`。`portable.pte` 为 1600 字节，图中可见 `permute_copy` 和 `mm`。同样的 48 个手设权重，请求后端分区反而增加了 384 字节。仅比较文件大小还无法判断哪一个在手机上更快。

本季增补实验在 Linux x86_64 虚拟机中完成，使用 Python 3.11.16、PyTorch 2.9.0+cpu、ExecuTorch 1.0.0、TorchAO 0.14.0+cpu 和 flatc 24.3.25。固定词表和权重均来自 `assistant46.py`。请先用下方命令回放随附文件，再把自己导出的结果存入独立目录，避免覆盖原件。只加载来源可信的模型，随包摘要用于发现复制错误。

电脑端旧环境验证可用 `python3 -B export46.py --host-only`。本机 PyTorch 2.2.2 配 Python 3.12 执行 torch.export 时报错 `Python 3.12+ not yet supported for torch.compile`，故只在这一分支做 JIT 追踪检查。它不生成移动文件。ExecuTorch 1.0 的 [PyPI 发行文件](https://pypi.org/project/executorch/1.0.0/#files)没有 Intel macOS 轮子。另在支持的开发主机准备下述环境，例如带 Python 3.11 的 Linux x86_64。首次获取依赖需要网络与磁盘空间。

```sh
python3.11 -m venv .et46
. .et46/bin/activate
python -m pip install "torch==2.9.0" "executorch==1.0.0"
python -m pip check
python -B replay_pte.py
mkdir -p my-export
python -B export46.py --out my-export/lake.pte
python -B export46.py --portable --out my-export/portable.pte
```

回放脚本单独加载两份现成文件，对照每题的参考向量和最后的公告字段。各应看到一次 `12 answers, 4 refusals, all matched`。若出现找不到 `flatc`，先核对当前虚拟环境已激活，再执行 `flatc --version`。本次分目录安装后，把 ExecuTorch 自带的 `executorch/data/bin` 加入该进程的 PATH 即可完成转换。

运行中有两条警告。TorchAO 跳过了版本不匹配的可选 C++ 扩展，故这里验证的是浮点路径。运行库还提示 `InternalConsistency` 校验不可用，题单通过只能证明这些输入的计算结果匹配。真机归属仍需另采执行轨迹。

本季固定 1.0.0，保持转换器和手机运行库一致。参考[导出和后端分区](https://docs.pytorch.org/executorch/1.0/tutorials/export-to-executorch-tutorial.html)及[桌面运行库接口](https://docs.pytorch.org/executorch/1.0/runtime-python-api-reference.html)。脚本核对 PyTorch、导出图、落盘文件三处结果，最后应看见 `ExecuTorch host: 16 passed`。文件生成后仍可能回放失败，失败文件不要打包。

先保留两次打印的图，查看委托调用和未委托的片段。优化版请求 XNNPACK 走 CPU，便携版不指定该分区器。若生成图中没有预期委托，先核对版本、形状和支持范围。若缺内核，保留首次报错，检查便携版是否也失败。部署归属需用[启用调试事件的运行时和 ETDump](https://docs.pytorch.org/executorch/1.0/model-debugging.html)对齐同一构建的 ETRecord，必要时再采设备工具轨迹。默认示例不会输出这些内部事件。

## 第二步 · 构建安卓调试应用

使用 [Android 接口与 AAR 说明](https://docs.pytorch.org/executorch/1.0/using-executorch-android.html) 和 [AGP 8.7 兼容表](https://developer.android.com/build/releases/agp-8-7-0-release-notes)。准备 JDK 17、Gradle 8.9、Android SDK Platform 35、Build Tools 34.0.0、platform-tools，设置 ANDROID_HOME。脚本新建工程，不会覆盖同名目录。Gradle 会从 Google 和 Maven Central 获取依赖。

```sh
python3 -B make_android.py lake.pte Lake46
gradle -p Lake46 :app:assembleDebug
APK=Lake46/app/build/outputs/apk/debug/app-debug.apk
apkanalyzer manifest permissions "$APK"
python3 -c 'import sys,hashlib; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$APK"
```

使用 SDK 命令行工具中的 apkanalyzer 检查最终合并清单没有 INTERNET 权限，再记录 APK 与模型两个摘要。生成器写入固定词表、公告、题单、模型摘要及模型文件。APP 不要求网络权限，读取应用资源并核对摘要后在工作线程加载。摘要用于检查文件配对，使用者需自行确认输入确为可信构建。换便携版时用另一目录和单独记录，避免覆盖首装条件。

只检查 Java 接口时，可从[官方 1.0.0 AAR](https://repo.maven.apache.org/maven2/org/pytorch/executorch-android/1.0.0/executorch-android-1.0.0.aar)提取 classes.jar，使用 Android Platform 35 的 android.jar。以下为本季采用的检查形式。

```sh
mkdir -p api-check
javac -encoding UTF-8 -proc:none --release 17 -cp "$ANDROID_HOME/platforms/android-35/android.jar:classes.jar" -d api-check MainActivity.java
```

本次 classes.jar 的 SHA-256 为 `515b1dc37c35448f965505eefa84a7bdeedfd9924c83e2eb8c45d72804e44222`。这个命令无需 JNI，不生成 APK。宿主命令示例以 Unix 系统为准。

## 第三步 · 仅在获准的专用测试机执行

用 Android 10 或以上、arm64-v8a 或 x86_64 的空白测试环境。只连接一台明确获准的设备。先确认尚未安装本示例，已有数据时改用干净的测试机或独立测试用户，不要清除已有数据。使用调试包，记录完整起始条件。

```sh
adb shell getprop ro.product.cpu.abilist
adb shell getprop ro.build.version.sdk
adb install "$APK"
```

1. 安装后先不打开。由测试人员确认测试机的蜂窝、Wi-Fi 和其他联网路径不可用，保留验证方式。避免用会自动启动应用的部署操作。执行下方启动命令，记录系统首次显示耗时和界面显示的准备耗时。两者起点不同，不能相加。
2. 在列表选“哪里集合”，点“查公告”，应返回星湾公园东门。改选“现在延期了吗”，应显示待现场确认。再逐项查完 16 道题，记录空白、异常退出和错误，不能只数成功写入的行。参见 [Android 首帧测量](https://developer.android.com/topic/performance/issues/launch-time)。
3. 固定首查是否预热、起始热状态、亮度、供电和环境。点击“十分钟测试 / 停止”。按下标循环，写完一行再等一秒提交，按单调时钟在 600 秒后停止提交。记录屏幕的终止原因和实际结束时刻。手动停止、退到后台、内存紧张或热状态达到严重时可能提前结束，失败与中断都要记录。示例负载为短分类，不等于连续生成大模型推理。
4. 另开独立轮次，在运行中滚动下拉列表，结合[系统跟踪](https://developer.android.com/topic/performance/tracing)对齐主线程、帧时间线、计算线程、调度及可用频率事件。再测试切后台、返回、选择后旋转和系统回收后恢复。系统提供恢复状态时仅保留下标与模型标识，需重新查询。固定题单才适合这样保存，若只重排题目而模型未变，需另加题单版本和稳定题号。后台不会自动恢复连测。
5. 低内存检查在查询前，不能避免首次装载失败，也不执行动态模型切换。课堂分级只是一项策略演练。模型拷贝在正常界面销毁时清理，异常结束后可能残留。自动追加日志适合短期测试，需预留存储，并按授权管理留存期限。

```sh
adb shell am start -W -n course.lake46/.MainActivity
# 在设备上完成上述查询，等最后一轮完全停止后读取本示例自己的调试日志
adb exec-out run-as course.lake46 cat files/runs.jsonl > device-a.jsonl
python3 -B lab.py analyze device-a.jsonl --limit 100 > device-a-summary.json
```

## 第四步 · 审核设备日志与测量范围

一台设备的一次安装使用一份原始文件，重复导出会包含以前的行，不可直接拼接。应用只记录固定题号、机型、系统版本、模型摘要和测量字段，不记录设备序列号。一次手动提交为一组，n 为负一。连续查询组 n 从零递增。中断或崩溃可能丢失最后一行，应用外的测试记录同样重要。

| 字段 | 核对方法 |
| --- | --- |
| group、n、case、at_ms | 分组、轮次、题号、从本组开始到提交的毫秒。连续组按题号取模。程序拒绝乱序、组内换模型和不合法时钟。 |
| forward_ms、predraw_ms | 前向调用含数组读取。提交到绘制前回调包括排队和更新界面，实际可见时刻需另用录像或显示轨迹。P95 用最近秩。 |
| ok、answered、useful | 题单处理正确、是否给出资料、满足两项且绘制前耗时不超过约定值的数量。正确拒答另计，100 毫秒为练习时限。 |
| pss_kb | [Debug.getPss](https://developer.android.com/reference/android/os/Debug) 的每题后采样。零读数不计峰值。采样最大值可能漏掉短暂峰值，尤其是首次装载。 |
| thermal、battery_raw | [PowerManager 的热状态码](https://developer.android.com/reference/android/os/PowerManager)及可用时的电池广播温度原始整数，二者都不能当作处理器结温。另记录传感器来源与单位，缺读数就留空。 |
| windows | 首分钟和末分钟分别取提交时间 [0,60000) 和 [540000,600000) 毫秒，按题号给出样本数、中位数和相对变化。含已写出的错误行，先查 errors。缺段、起始中位数为零时百分比留空。只有全部条件对齐后才可解释。 |

**能量另测。** 默认 energy_j 保持空值。用设备支持的[供电轨分析](https://developer.android.com/studio/profile/power-profiler)或独立仪表覆盖相同完整区间，记录供电位置、电池充放电情况、采样率、起止时间和电源边界。USB 调试可能影响供电，必要时离线完成两轮后再接回读取。按功率与时间积分，空闲对照与工作轮保持相同长度、亮度、前台与供电。用下式手算示例验证，参数依次为工作焦耳、空闲焦耳、有效次数。

```sh
python3 -B -c 'from measure46 import energy; print(energy(18, 7.2, 3))'
```

期望每次 3.6 焦耳。有效次数为零、基线异常或读数缺失返回 None。只测部分供电轨时清楚写明是哪几条，不可与整机能量排名。对两台设备至少分别保留原始日志、空闲对照、仪表文件和同题汇总。若要声称热降频，需核查频率、调度和温控轨迹，排除队列阻塞。

## 现场记录表

复制后逐轮填写。未测、失败、通过三种状态分别记录。

| 现场项目 | 设备甲 | 设备乙 |
| --- | --- | --- |
| 机型、系统、ABI、构建和模型摘要、题单版本 | 未测 | 未测 |
| 初态、供电、亮度、环境、网络检查方式、预热 | 未测 | 未测 |
| 首装首帧、准备、首问、真实屏幕可见时间 | 未测 | 未测 |
| 资料题、拒答题、超时、错误、失联请求 | 未测 | 未测 |
| 运行起止、停止原因、样本数、首尾同题变化、P95 | 未测 | 未测 |
| PSS、热状态、电池温度范围和传感器单位、频率证据 | 未测 | 未测 |
| 能量范围、工作和空闲焦耳、有效次数、单位能量 | 未测 | 未测 |
| 切后台、重建、内存压力、失败记录和复测结论 | 未测 | 未测 |

单独签收电脑题单和源码检查。若未取得授权设备证据，保留这份空表，不能据此承诺真机表现。
