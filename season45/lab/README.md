# 第四十五季 · 视频生成与媒体处理流水线

先播放[湖畔夜跑短片](run.webm)，再打开[三条字幕](run.vtt)和[活动表](event.json)。片子 12 秒，960 × 540，24 帧每秒。三个镜头各占 96 帧。所有赛程都是虚构的。

| 镜头 | 全片帧号，含两端 | 主信息 | 直接读取的字段 |
| --- | --- | --- | --- |
| A | 0–95 | 湖畔夜跑，5 km | title、distance |
| B | 96–191 | 10 月 18 日，19:30 开跑 | date、time |
| C | 192–287 | 星湾公园东门集合 | place |

**任务**　先生成一份故意写成 19:00 的旧片，再按核定稿改为 19:30。两个版本都从原始镜头编码。第二次只重画 B，合成和质检仍遍历全片。换地点实验保留 19:30，另把集合点改成西门。

## 先看记录

在本目录运行。查看命令只需 Python 标准库，覆盖第 881–900 课。课堂里的五格算例可以独立运行，有些输入故意缩小或加入错误。每课实测条件和数据详见 [results.json](results.json)。

```sh
python3 lab.py show 881
python3 lab.py show 893
python3 lab.py show 900
```

## 环境与重做

实测环境为 Intel Mac、Python 3.12.11、Pillow 13.0.0、NumPy 2.5.5、FFmpeg 与 ffprobe 8.1.2。本机采用 STHeiti Medium 字体集合索引 0，字库不随工程发布。建议使用 Python 3.12 的独立环境。以下安装命令允许使用可获取的合适版本，字体和依赖差异会改变原始像素、体积与误差数值。

```sh
python3 -m pip install Pillow numpy
ffmpeg -version
ffprobe -version
ffmpeg -hide_banner -encoders
python3 -B lab.py check
python3 -B -m unittest -v
python3 -B lab.py replay ../run45
python3 -B compare.py ../run45/new/run.webm
python3 -B retake.py ../run45
python3 -B faults.py
```

- 请准备带 libx264、libvpx-vp9、libopus、AAC、FFV1、WebVTT 和 mov_text 支持的 FFmpeg，两个工具都需能从终端调用。关闭 Python 优化模式以保留检查。若提示缺字体，设置环境变量 `LAKE_FONT` 指向本机有权使用的中文字体文件，`LAKE_INDEX` 指定字体集合索引。缺字先用第 12、108、204 帧排查，改完字体换新目录复做。
- 完整实验和西门练习共保存五份原始镜头，每份 149,299,200 字节。预留约 1 GB 工作空间。只需 CPU。脚本使用单个写入进程，别让多个重建任务同时写同一缓存。重建目录必须不存在。若中途失败，保留原目录作诊断，换个空闲名称重试。检查附带的短片和查看记录无需生成这些中间文件。
- `replay` 依次生成 `old/run.mp4`、`new/run.mp4`、`new/run.webm`、字幕、音轨、镜头缓存、两份清单及新的 `results.json`。完整工程随附小体积 WebM，MP4 可按命令本地生成。旧片是错误示范，不能作为备用版本交付。
- `compare.py` 对照附带短片和重建件，分开报告文件摘要与解码数据。实测两次 WebM 的文件摘要不同。视频像素、单声道 PCM、导出的字幕、视频显示时间戳和时间基逐项相同，见 [rebuild.json](rebuild.json)。其他环境解码差异会导致比较命令返回非零，请先对照字体、绘图库、转码器和色彩设置。它用于精确复核，不给不同平台的视觉质量打分。
- `retake.py` 要在同一环境紧接重建运行，沿用完好的镜头缓存。预期 A、B 命中，C 重画，更新字幕和成片。实测见 [west.json](west.json)。字体改动会让更多镜头重新生成，这时先重建再试换地点。

## 跟着数据走

| 课次 | 入口与复核要点 |
| --- | --- |
| 881–882 | [event.json](event.json) 给出五项业务字段和一项参考图文件名。三段均取左闭右开时间区间。单帧原始 RGB 占 1,555,200 字节。 |
| 883 | [temporal.py](temporal.py) 在 CPU 生成 4,096 条近匀速轨迹估计协方差，再在独立 1,024 条上加入同一份高斯噪声。比较完整协方差和仅对角线的单步线性估计，中点均方误差约 0.178 与 0.410。 |
| 884–887 | [scene.py](scene.py) 按全片时钟计算弯道投影、灯柱、山体和水面，按镜头内时间处理白点与装饰。白点从 80 走到 880，三段各走一次。只从第 44 季原创 AI 无字海报 [lake.png](lake.png) 读取五个 RGB 点，不把参考图变形成视频。活动文字单独排版。 |
| 888–890 | [experiments.py](experiments.py) 取 WebM 视频第 47、48 帧的第 490 行，左上角编号为零。白点向右走 12 像素，11 点窗口的平均绝对亮度差从 21.727 降到 0。另在读数中减 65，误差变 65。两批真实重画 52 帧，重叠 8 帧，与 B 原始画面逐字节一致。第一段轨迹第 48 项人为多加 90，阈值 20，报警 48、49。 |
| 891–892 | `vfr()` 生成 25 帧每秒的六帧测试图，删掉原编号 2，保留显示时间戳，得到 0、40、120、160、200 毫秒。[media.py](media.py) 从 RGB 转为有限范围、BT.709 矩阵的 yuv420p，再回读范围与标签。只针对本片的标准动态范围绘制约定，未校准显示器，未做 HDR 映射。 |
| 893–894 | 分别检查声、画、字幕三个标记。只取 B 的 96 帧，固定 libx264、veryfast、相同色彩转换与无音轨容器，CRF 18 和 34 分别得到 421,760 和 102,072 字节。以 255 为峰值汇总亮度平方误差，PSNR 约 48.107 和 33.177 dB。结果只描述该镜头的亮度平面。 |
| 895–898 | 比较 [before.json](before.json) 和 [manifest.json](manifest.json) 的 shots、trace、checks、receipts。输入摘要、文件长度和原始像素摘要共同检查复用。乙每帧 1,335 个像素改变，按位置计数。节拍重新计算，结果相同。本地 SQLite 按版本号唯一登记，三次新增行数为 1、0、0，同编号不同摘要报冲突。无远端投递。 |
| 899–900 | [test_lab.py](test_lab.py) 含九项测试。实际解码逐帧找白点、统计近黑帧、检查三轨和字幕。另用 [faults.py](faults.py) 在解码流第 108 帧覆盖黑色，并独立把音频延后 150 毫秒再裁回总长。两种故障分别被拒绝，见 [faults.json](faults.json)。不修改原短片。 |

## 音画对齐和浏览器

声轨是代码按采样点合成的节拍和 1320 Hz 同步音，无人声。每段第 12 帧放大白点，字幕于 0.5、4.5、8.5 秒出现，各持续 3 秒。以 10 毫秒窗口检测，指定频率的峰值分别在 510、4510、8510 毫秒。三处检测峰偏差均为 10 毫秒，课内门槛 42 毫秒。峰值与声音起点含义不同。夜景的近黑判据为亮度样本低于 25 的比例严格超过 99.5%。二者都是本片的练习阈值。

如果希望加入旁白，请自行准备获授权的三句录音，按 A.wav、B.wav、C.wav 存在同一个目录。分别读活动、赛程和集合地点。每份为 48 kHz 单声道 16 位 PCM WAV，时长大于零、不超过 3 秒。副本先裁去前导静音，避免削波。运行以下命令，程序把三句起点放到对应字幕起点。自动化测试以合成输入检查了混音长度和超长拒绝。实际人声需逐句回听，若声音干扰提示音频率检测，可单独复核未混音的标记轨。

```sh
python3 -B lab.py mix ../narrated45 ../voices
```

[playback.py](playback.py) 是额外的浏览器检查，需本机 Chrome 和 Playwright。脚本仅在回环地址的临时端口提供本片和独立字幕，结束后关闭。实测 Playwright 1.66.1 驱动本机无界面 Chrome 静音播放至结束，288 帧、零掉帧，外挂字幕三条均触发，见 [player.json](player.json)。页面测试未覆盖内嵌字幕支持、扬声器、移动设备或线上播放。内嵌字幕由 FFmpeg 单独导出核对。

```sh
python3 -m pip install playwright
python3 -B playback.py
```

## 视频生成扩展与依据

本季实际运行的是三时刻坐标去噪、程序化场景与媒体处理。未实测大型视频扩散模型、GPU 显存、光流网络或人物跨帧身份。背景模型替换练习可按以下步骤开展。

1. 读 [Video Diffusion Models 第 3 节](https://arxiv.org/pdf/2204.03458)，在图 1 上标出空间和时间两个方向。对照 [Diffusers 视频生成指南](https://huggingface.co/docs/diffusers/en/using-diffusers/text-img2vid) 选取设备可承受的模型和帧数，核对模型卡许可、精度、显存与当前管线。
2. 需要首尾约束时，按 [Wan 接口中的首尾帧示例](https://huggingface.co/docs/diffusers/en/api/pipelines/wan) 选择明确支持该功能的权重与管线，用自有无字首尾图传给 image 和 last_image。记录权重修订、推理库、设备、精度、采样器、提示、种子、尺寸和帧数。先试一个镜头，过长或过短时另定剪辑与重采样规则。
3. 导出原始显示时刻，复核中间路径、遮挡和接缝，然后在单独图层排字。若改动了白点位置、画幅、时长或帧率，要同步修改本片专用的检测区域和时间断言。源片核验可参考 [ffprobe](https://ffmpeg.org/ffprobe.html)、[FFmpeg 帧率模式](https://ffmpeg.org/ffmpeg.html)、[色彩和缩放滤镜](https://ffmpeg.org/ffmpeg-filters.html#scale) 与[编码器文档](https://ffmpeg.org/ffmpeg-codecs.html)。字幕语法见 [WebVTT](https://www.w3.org/TR/webvtt1/)，本地登记冲突处理见 [SQLite ON CONFLICT](https://www.sqlite.org/lang_conflict.html)。
