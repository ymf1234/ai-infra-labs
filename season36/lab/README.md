# 第三十六季 · 实时语音 AI 基础设施

顾客在前台连续改口，旧答复会不会混进新一轮？先用两段问路录音和两段合成答复做一次回放，再分别测量生成和打断。球馆、场地、楼层和预约均为虚构。本工程不访问麦克风，也不办理预约。

## 十分钟跑完第一轮

进入本目录，准备 Python 3.12。以下命令只用标准库，不联网、不需要模型。新建输出目录时请换一个尚不存在的名字，以保护上次结果。

```sh
python3 lab.py show 701
python3 lab.py show 707
python3 lab.py check
python3 -m unittest -v
python3 lab.py replay ../voice-demo
python3 lab.py show 720
```

1. 打开 [十七号提问](court17.wav) 和 [七十号提问](court70.wav)。先听一遍，再读 [原始事件](capture.json) 中的 `streams`，对照 `partials` 和 `final`。首句里“场地”被写成“场低”，保留了正确的场地号。
2. 将生成的 `repaired.wav` 和原声对照。序号从零开始，故意让 75 号早于 74 号，再重复 75 号、丢掉振幅均方根最大的 76 号。空缺从 1520 毫秒开始，补入 20 毫秒静音只能还原位置。识别“场低”变成了“场跌”。
3. 回听 `noisy.wav` 的前 200 毫秒。原录音前十帧都是数字静音，噪声峰值设为 1200 后十帧全通过了振幅门槛。试着在交互式 Python 里执行下方代码，观察半强度噪声下的误报。
4. 比较 `protected.wav` 和 `unguarded.wav`，参照 `replay.json` 的 715、720。错误版本有 6 帧来自上一轮，行内三个数分别是输出帧编号、当前轮次、来源轮次。前 4 帧挤占新内容，只有末次的 2 帧增加总长度。可直接对照 [正确回放](corrected.wav)。
5. `check` 复算首轮 20 项记录，核对录音、首个有声帧、两份计时表与加噪记录的一致性。13 项测试还检查截断、同号跨轮、写入前切轮、错误版能否重现、带噪末轮改问号码等。默认复用已保存的模型输出，重新运行语音模型见下节。

```python
from audio_lab import read_wav, noise, blocks, rms, THRESHOLD
clip = read_wav("court17.wav")
for peak in (0, 600, 1200):
    first = list(blocks(noise(clip, peak)))[:10]
    print(peak, sum(rms(frame) >= THRESHOLD for frame in first))
```

## 在本机重新识别和合成

作者使用 x86_64 macOS、Python 3.12.11、NumPy 1.26.4、sherpa-onnx 与 sherpa-onnx-core 1.12.31，CPU 单线程模型配置，无 GPU。以下为 macOS 或 Linux 示例。首次安装包和下载模型需要联网，可在兼容机器上提前备齐。两份模型连同字表、词典共约 87 MB，另需 Python 环境和临时空间。公开工程只带样本和脚本。

```sh
python3.12 -m venv ../voice-env
source ../voice-env/bin/activate
python -m pip install numpy==1.26.4 sherpa-onnx==1.12.31
python prepare.py ../models --download
python prepare.py ../models
python record.py ../models ../measured
python lab.py replay ../measured-demo --capture ../measured
```

[prepare.py](prepare.py) 只有显式指定 `--download` 才访问公开模型站点。下载慢时可从文末两个固定版本页面手动取下表中的文件，保留相对路径。用 [models.sha256](models.sha256) 校验通过后，识别、生成、计时和回放只读本地资源。模型不匹配时先检查版本与路径，尤其要区分 `model.int8.onnx` 和同名目录下的浮点模型。

| 相对位置 | 作用 |
|---|---|
| `asr/model.int8.onnx`、`asr/tokens.txt` | 流式中文 Zipformer CTC 与字表 |
| `tts/model.int8.onnx`、`tts/tokens.txt`、`tts/lexicon.txt` | 中文 MeloTTS 的 ONNX 版本、音素表和词典 |

[record.py](record.py) 默认读取随包的六份输入，各建一条识别流，重新跑原声、丢帧和带噪实验，合成回答并测两种策略。新目录里有本机的 `capture.json`、三份首句和完整回答。若想连输入也重新合成，可用 `python record.py ../models ../new-voice --new-input`，随后用 `python lab.py replay ../new-demo --capture ../new-voice`。合成波形和时长可能波动。输出与作者不同先核对输入摘要、运行版本、语言内容和边界条件，勿把某个毫秒值作为通过标准。

只想识别一条录音时，在已安装依赖的环境里运行以下代码。对应 [voice.py](voice.py) 中的 `recognizer`、`listen`、`feed`。把 `hours.wav` 替换成 `switch.wav`，看识别器在哪一帧失去了明确改口的证据。

```python
from audio_lab import read_wav
from voice import recognizer, listen
asr = recognizer("../models")
print(listen(asr, read_wav("hours.wav")))
```

## 四个实验和失败条件

### 701–705　录音、断句与传输

每份输入都是单声道 16000 Hz、有符号小端 PCM16，前置 200 毫秒静音，末尾填充到 4.01 秒。64160 个样本切成 200 个完整帧和一个 160 样本短帧。每帧独立求振幅均方根并向下取整，门槛为 350。录音文件的读取方式见 [Python wave](https://docs.python.org/3.12/library/wave.html)。

[改口样本](switch.wav) 最后有声帧右边界在 1920 毫秒。等待 2、4、12 帧安静的首次断句分别发生在 620、1060、1220 毫秒，全部早于末尾。仅靠安静计数会截断改口。文件全句识别会读到文件末尾，单独的计时实验用已知末尾加 12 帧静音。真实在线系统不能预知未来，应先在标注集上评估断句错误。

### 706–710　流式识别、场地号和改口

原声按 20 毫秒块送入，末尾直接送入 8000 个零样本，标记输入结束后排空可解码内容。`partials` 的横坐标是已送入的音频毫秒数。`final` 是文件结束时的整句。真实改口句“晚上七点，改成八点”识别成“晚上七点拜八点”，规则保留空值并等待澄清。只支持固定词表和明确的“改成”。第 710 课的 80 分门槛是教学示例，模型没有给出这里可直接使用的场地置信概率。任何实际写入订单都要另做确认。

### 711–715　首句和播放取消

[A 版回答](court17-answer.wav) 与 [B 版回答](court70-answer.wav) 来自本地规则和单说话人语音合成。本机先生成 44100 Hz 波形，再经低通滤波、线性插值和量化得到 16000 Hz PCM。第 713 课用人为到达表核算断供，增加 40 毫秒预缓冲后，中途缺口从 40 降到 0 毫秒。

[播放器](audio_lab.py) 把输入和输出分轨处理。每轮回答先交出 400 毫秒，再插入新提问，连续三帧达到门槛就切轮。入队和写入前都核对轮次。每轮留两帧模拟尚未返回的旧任务。软件按固定顺序执行事件，没有实际音频设备、网络、并发线程或直播会话。该取消动作停止后续输出，未中断正在执行的神经网络计算。

### 716–720　等待、回声与验收

计时从程序收到最后有声输入帧到写入第一个达到门槛的回答帧。按 20 毫秒节奏喂给本地识别器，使用单调时钟，内存接收播放数据，末尾写文件耗时不计。每轮用同一条十七号提问，现场合成三次，再精确匹配并复用该轮第一份首句波形三次。模型已加载，首次缓存准备成本另计。第 717 课测量程序端等待，扬声器出声和真人感知延迟尚未测量。

| 记录 | 现场合成等待中位数 | 已缓存首句等待中位数 | 未保护版串入旧帧 | 保护版串入旧帧 |
|---|---:|---:|---:|---:|
| [第一轮](results.json) | 5813.048 ms | 464.124 ms | 6 | 0 |
| [第二轮](repeat.json) | 6861.955 ms | 396.449 ms | 6 | 0 |

完整事件见 [首轮](capture.json) 和 [复测](repeat-capture.json)。随包提供首轮回答波形和三个首句文件，第二轮仅留记录。两轮重新合成后，波形摘要、队列清空量、回声触发位置和耗时可能变化。建议用完整文字、说话人、语速和模型版本匹配缓存，业务内容先查新公告。同一条输入各跑三次不能估算高峰期尾延迟。

- 第 718 课用半幅播放参考延迟四帧构造理想回声。精确对齐可消去它，错一帧仍然误停。真实房间中的反射、增益漂移、双讲、非线性和设备延迟还需另测。
- 第 719 课只测两道场地号和两道六月日号。相同录音叠加固定种子 36 的均匀整数噪声，峰值依次是 0、1200、6000。三组正确数分别为 4、0、0。中间档有 3 个空值，另一个把二十七号听成了十七号。强噪声组全部为空。这里已知问题类型，仅评分日号与场地号，不代表完整日期、口音或真实球馆准确率。
- 第 720 课按十七、七十、十七、七十重放两份录音及其识别结果。通过要求同时满足号码次序正确、无旧帧写入、拦下 6 帧、撤掉保护时重现 6 帧和最后一段完整。等待下一轮的空档已快进。验收只覆盖固定问路用例，带噪时要求复述的分支另测。场地号不清时先询问，识别出的合法错误数字仍需人工确认。

## 素材与依据

本实验只使用自编中文句子和本地 AI 合成语音。完整文案在 [record.py](record.py) 的 `TEXT` 以及 [audio_lab.py](audio_lab.py) 的 `answer`。没有采集私人录音。模型许可和仓库版本请从下列来源核对。

- [sherpa-onnx 项目](https://github.com/k2-fsa/sherpa-onnx) 与 [流式 Zipformer CTC 文档](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-ctc/zipformer-ctc-models.html) 提供接口和模型说明。[本次识别模型的固定版本](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01/tree/763e4e5169ede1a08c65ee03b20ee6adb797ad0a) 的 [模型卡](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01) 标注 Apache-2.0。
- [MeloTTS 中文原模型](https://huggingface.co/myshell-ai/MeloTTS-Chinese) 标注 MIT。参考 [sherpa-onnx VITS 说明](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html)，使用 [ONNX 转换仓库固定版本](https://huggingface.co/csukuangfj/vits-melo-tts-zh_en/tree/a0d5c6a264c0ef92d70d8661d8cc502d79627cd6) 中的 int8 文件。随包附 [MyShell.ai 许可原文](MeloTTS-LICENSE.txt)。
