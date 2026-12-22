# AI Infra · 大模型推理与工程实战 40 课

<!-- ai-infra-season2 -->
**[第一季 · 推理入门 01–20](https://ymf1234.github.io/ai-infra-labs/)　｜　[第二季 · 工程实战 21–40](https://ymf1234.github.io/ai-infra-labs/season2/)**

两季共 40 份课堂、Colab 笔记本与字幕。视频单独分发，仓库压缩包可离线做互动题。初学者建议按课号走，学过推理原理的读者可以直接从 [第 21 课](https://ymf1234.github.io/ai-infra-labs/classrooms/21/) 写第一行 PyTorch。

## 第二季 · 从 PyTorch 到推理优化实战

**[在 B 站看第二季 20 集](https://www.bilibili.com/video/BV1NpU6z8Ei2/)**

- **21–28**　让橘子的接球记录变成张量，测量内存、精度和运行时间。
- **29–35**　用一张小词表手写注意力，从零搭一个能自己停下来的小生成器。
- **36–40**　测流式延迟，模拟请求调度，在两个负载场景下交付一份能复测的优化报告。

第二季实验不需要下载模型，也不需要自备 GPU。CPU 可以跑通核心步骤。真实 CUDA 耗时和显存峰值需要在目标显卡上复测。第 40 课用教学模拟数据，可在[报告页](https://ymf1234.github.io/ai-infra-labs/season2/example/report.html)导入自己的 results.json，另附 [参考报告](season2/example/report.md) 和 [逐条记录](season2/example/results.json)。

| 总课号 | 互动课堂 | B 站视频 | Google Colab | 下载 |
| --- | --- | --- | --- | --- |
| 21 | [PyTorch 入门：亲手操作 GPU 上的张量](https://ymf1234.github.io/ai-infra-labs/classrooms/21/) | [P01](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=1) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-21-Colab.ipynb) | [笔记本](labs/AI-Infra-21-Colab.ipynb) · [字幕](subtitles/AI-Infra-21.srt) |
| 22 | [矩阵乘法：为什么 GPU 特别适合大模型？](https://ymf1234.github.io/ai-infra-labs/classrooms/22/) | [P02](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=2) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-22-Colab.ipynb) | [笔记本](labs/AI-Infra-22-Colab.ipynb) · [字幕](subtitles/AI-Infra-22.srt) |
| 23 | [显存实战：如何用 PyTorch 测量和管理 GPU 显存？](https://ymf1234.github.io/ai-infra-labs/classrooms/23/) | [P03](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=3) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-23-Colab.ipynb) | [笔记本](labs/AI-Infra-23-Colab.ipynb) · [字幕](subtitles/AI-Infra-23.srt) |
| 24 | [混合精度实战：FP32、FP16 和 BF16 有什么区别？](https://ymf1234.github.io/ai-infra-labs/classrooms/24/) | [P04](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=4) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-24-Colab.ipynb) | [笔记本](labs/AI-Infra-24-Colab.ipynb) · [字幕](subtitles/AI-Infra-24.srt) |
| 25 | [推理模式：为什么 eval() 还不够？](https://ymf1234.github.io/ai-infra-labs/classrooms/25/) | [P05](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=5) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-25-Colab.ipynb) | [笔记本](labs/AI-Infra-25-Colab.ipynb) · [字幕](subtitles/AI-Infra-25.srt) |
| 26 | [批量推理：怎样少算无用的填充？](https://ymf1234.github.io/ai-infra-labs/classrooms/26/) | [P06](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=6) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-26-Colab.ipynb) | [笔记本](labs/AI-Infra-26-Colab.ipynb) · [字幕](subtitles/AI-Infra-26.srt) |
| 27 | [GPU 计时：怎样测出可信的延迟？](https://ymf1234.github.io/ai-infra-labs/classrooms/27/) | [P07](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=7) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-27-Colab.ipynb) | [笔记本](labs/AI-Infra-27-Colab.ipynb) · [字幕](subtitles/AI-Infra-27.srt) |
| 28 | [性能分析：用 PyTorch Profiler 找出慢操作](https://ymf1234.github.io/ai-infra-labs/classrooms/28/) | [P08](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=8) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-28-Colab.ipynb) | [笔记本](labs/AI-Infra-28-Colab.ipynb) · [字幕](subtitles/AI-Infra-28.srt) |
| 29 | [从文字到张量：亲手实现词嵌入查表](https://ymf1234.github.io/ai-infra-labs/classrooms/29/) | [P09](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=9) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-29-Colab.ipynb) | [笔记本](labs/AI-Infra-29-Colab.ipynb) · [字幕](subtitles/AI-Infra-29.srt) |
| 30 | [手写注意力：一个词怎样读懂上下文？](https://ymf1234.github.io/ai-infra-labs/classrooms/30/) | [P10](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=10) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-30-Colab.ipynb) | [笔记本](labs/AI-Infra-30-Colab.ipynb) · [字幕](subtitles/AI-Infra-30.srt) |
| 31 | [因果掩码：怎样让模型看不到未来？](https://ymf1234.github.io/ai-infra-labs/classrooms/31/) | [P11](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=11) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-31-Colab.ipynb) | [笔记本](labs/AI-Infra-31-Colab.ipynb) · [字幕](subtitles/AI-Infra-31.srt) |
| 32 | [多头注意力：拆开、并行、再拼回去](https://ymf1234.github.io/ai-infra-labs/classrooms/32/) | [P12](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=12) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-32-Colab.ipynb) | [笔记本](labs/AI-Infra-32-Colab.ipynb) · [字幕](subtitles/AI-Infra-32.srt) |
| 33 | [生成下一词：温度和 Top-k 怎样影响选择？](https://ymf1234.github.io/ai-infra-labs/classrooms/33/) | [P13](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=13) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-33-Colab.ipynb) | [笔记本](labs/AI-Infra-33-Colab.ipynb) · [字幕](subtitles/AI-Infra-33.srt) |
| 34 | [增量解码：用 KV Cache 省下重复计算](https://ymf1234.github.io/ai-infra-labs/classrooms/34/) | [P14](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=14) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-34-Colab.ipynb) | [笔记本](labs/AI-Infra-34-Colab.ipynb) · [字幕](subtitles/AI-Infra-34.srt) |
| 35 | [迷你生成器：把词元、缓存和停止条件串起来](https://ymf1234.github.io/ai-infra-labs/classrooms/35/) | [P15](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=15) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-35-Colab.ipynb) | [笔记本](labs/AI-Infra-35-Colab.ipynb) · [字幕](subtitles/AI-Infra-35.srt) |
| 36 | [流式输出：怎样从时间戳算出 TTFT 和 TPOT？](https://ymf1234.github.io/ai-infra-labs/classrooms/36/) | [P16](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=16) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-36-Colab.ipynb) | [笔记本](labs/AI-Infra-36-Colab.ipynb) · [字幕](subtitles/AI-Infra-36.srt) |
| 37 | [请求调度：动手写一个连续批处理模拟器](https://ymf1234.github.io/ai-infra-labs/classrooms/37/) | [P17](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=17) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-37-Colab.ipynb) | [笔记本](labs/AI-Infra-37-Colab.ipynb) · [字幕](subtitles/AI-Infra-37.srt) |
| 38 | [显存预算：一张卡能放下多少条请求？](https://ymf1234.github.io/ai-infra-labs/classrooms/38/) | [P18](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=18) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-38-Colab.ipynb) | [笔记本](labs/AI-Infra-38-Colab.ipynb) · [字幕](subtitles/AI-Infra-38.srt) |
| 39 | [压测回放：为什么吞吐上去了，用户却等得更久？](https://ymf1234.github.io/ai-infra-labs/classrooms/39/) | [P19](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=19) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-39-Colab.ipynb) | [笔记本](labs/AI-Infra-39-Colab.ipynb) · [字幕](subtitles/AI-Infra-39.srt) |
| 40 | [第二季综合实战：交付一份可复测的推理优化报告](https://ymf1234.github.io/ai-infra-labs/classrooms/40/) | [P20](https://www.bilibili.com/video/BV1NpU6z8Ei2/?p=20) | [打开实验](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-40-Colab.ipynb) | [笔记本](labs/AI-Infra-40-Colab.ipynb) · [字幕](subtitles/AI-Infra-40.srt) |

## 第一季 · 大模型推理入门

为什么聊得越久，显存越紧？同一个模型，多来几个人怎么就慢了？跟着小猫橘子，从第一张卡片学到实测一张显卡能服务多少人。

**[进入互动课堂](https://ymf1234.github.io/ai-infra-labs/)**　·　[看 20 集视频](https://www.bilibili.com/video/BV1fmUWzMEub/)　·　[下载完整配套资料](https://github.com/ymf1234/ai-infra-labs/archive/refs/heads/main.zip)

### 先花 10 分钟

1. 打开 [第 1 课](https://ymf1234.github.io/ai-infra-labs/classrooms/01/)，点「看显存」，把一条对话改成四条。先猜缓存用量，再点开验证。
2. 完成 4 道随堂题。每个课堂都能单独练习，视频在 B 站按课号播放。
3. 用 [第 1 课 Colab](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-01-Colab.ipynb) 从上到下运行代码，改一个参数再试一次。第 1 课只需要 CPU。

### 按课练习

点课名进课堂。用手机可以直接看讲解、做题，运行 Colab 建议用电脑。每一课都有独立笔记本和视频字幕。

| 课号 | 互动课堂 | 自己试试 | 视频 | Colab | 文件 |
|---|---|---|---|---|---|
| 01 | [显存与上下文](https://ymf1234.github.io/ai-infra-labs/classrooms/01/) | 把同时聊天的人数从 1 改到 4，预测缓存占用。 | [P1](https://www.bilibili.com/video/BV1fmUWzMEub/?p=1) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-01-Colab.ipynb) | [笔记本](labs/AI-Infra-01-Colab.ipynb) · [字幕](subtitles/AI-Infra-01.srt) |
| 02 | [CPU 与 GPU](https://ymf1234.github.io/ai-infra-labs/classrooms/02/) | 把矩阵改大，看看计算和搬运各花多久。 | [P2](https://www.bilibili.com/video/BV1fmUWzMEub/?p=2) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-02-Colab.ipynb) | [笔记本](labs/AI-Infra-02-Colab.ipynb) · [字幕](subtitles/AI-Infra-02.srt) |
| 03 | [分词与词嵌入](https://ymf1234.github.io/ai-infra-labs/classrooms/03/) | 拆开一句中文，观察词元编号和向量。 | [P3](https://www.bilibili.com/video/BV1fmUWzMEub/?p=3) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-03-Colab.ipynb) | [笔记本](labs/AI-Infra-03-Colab.ipynb) · [字幕](subtitles/AI-Infra-03.srt) |
| 04 | [因果自注意力](https://ymf1234.github.io/ai-infra-labs/classrooms/04/) | 改变可见范围，观察“它”能看到哪些词。 | [P4](https://www.bilibili.com/video/BV1fmUWzMEub/?p=4) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-04-Colab.ipynb) | [笔记本](labs/AI-Infra-04-Colab.ipynb) · [字幕](subtitles/AI-Infra-04.srt) |
| 05 | [KV Cache](https://ymf1234.github.io/ai-infra-labs/classrooms/05/) | 对比保存前文与每次重算的工作量。 | [P5](https://www.bilibili.com/video/BV1fmUWzMEub/?p=5) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-05-Colab.ipynb) | [笔记本](labs/AI-Infra-05-Colab.ipynb) · [字幕](subtitles/AI-Infra-05.srt) |
| 06 | [大模型推理速度](https://ymf1234.github.io/ai-infra-labs/classrooms/06/) | 用时间线分清首字等待和后续输出间隔。 | [P6](https://www.bilibili.com/video/BV1fmUWzMEub/?p=6) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-06-Colab.ipynb) | [笔记本](labs/AI-Infra-06-Colab.ipynb) · [字幕](subtitles/AI-Infra-06.srt) |
| 07 | [连续批处理](https://ymf1234.github.io/ai-infra-labs/classrooms/07/) | 一个请求提前完成，比较谁能先补位。 | [P7](https://www.bilibili.com/video/BV1fmUWzMEub/?p=7) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-07-Colab.ipynb) | [笔记本](labs/AI-Infra-07-Colab.ipynb) · [字幕](subtitles/AI-Infra-07.srt) |
| 08 | [分页注意力](https://ymf1234.github.io/ai-infra-labs/classrooms/08/) | 改变每块大小，计算最后一块的空位。 | [P8](https://www.bilibili.com/video/BV1fmUWzMEub/?p=8) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-08-Colab.ipynb) | [笔记本](labs/AI-Infra-08-Colab.ipynb) · [字幕](subtitles/AI-Infra-08.srt) |
| 09 | [前缀缓存](https://ymf1234.github.io/ai-infra-labs/classrooms/09/) | 只改开头的一处，观察可复用的前缀。 | [P9](https://www.bilibili.com/video/BV1fmUWzMEub/?p=9) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-09-Colab.ipynb) | [笔记本](labs/AI-Infra-09-Colab.ipynb) · [字幕](subtitles/AI-Infra-09.srt) |
| 10 | [分块预填充](https://ymf1234.github.io/ai-infra-labs/classrooms/10/) | 让长文分段进入，比较聊天的最长停顿。 | [P10](https://www.bilibili.com/video/BV1fmUWzMEub/?p=10) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-10-Colab.ipynb) | [笔记本](labs/AI-Infra-10-Colab.ipynb) · [字幕](subtitles/AI-Infra-10.srt) |
| 11 | [推测解码](https://ymf1234.github.io/ai-infra-labs/classrooms/11/) | 改变草稿命中率，看看省下多少轮验证。 | [P11](https://www.bilibili.com/video/BV1fmUWzMEub/?p=11) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-11-Colab.ipynb) | [笔记本](labs/AI-Infra-11-Colab.ipynb) · [字幕](subtitles/AI-Infra-11.srt) |
| 12 | [模型量化](https://ymf1234.github.io/ai-infra-labs/classrooms/12/) | 压低精度，比较占用和还原误差。 | [P12](https://www.bilibili.com/video/BV1fmUWzMEub/?p=12) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-12-Colab.ipynb) | [笔记本](labs/AI-Infra-12-Colab.ipynb) · [字幕](subtitles/AI-Infra-12.srt) |
| 13 | [KV Cache 量化](https://ymf1234.github.io/ai-infra-labs/classrooms/13/) | 调大上下文，比较缓存占用和近似误差。 | [P13](https://www.bilibili.com/video/BV1fmUWzMEub/?p=13) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-13-Colab.ipynb) | [笔记本](labs/AI-Infra-13-Colab.ipynb) · [字幕](subtitles/AI-Infra-13.srt) |
| 14 | [闪电注意力](https://ymf1234.github.io/ai-infra-labs/classrooms/14/) | 按小块计算注意力，再与基准答案比较。 | [P14](https://www.bilibili.com/video/BV1fmUWzMEub/?p=14) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-14-Colab.ipynb) | [笔记本](labs/AI-Infra-14-Colab.ipynb) · [字幕](subtitles/AI-Infra-14.srt) |
| 15 | [预填充与解码分离](https://ymf1234.github.io/ai-infra-labs/classrooms/15/) | 加入传输耗时，判断分离两阶段的收益。 | [P15](https://www.bilibili.com/video/BV1fmUWzMEub/?p=15) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-15-Colab.ipynb) | [笔记本](labs/AI-Infra-15-Colab.ipynb) · [字幕](subtitles/AI-Infra-15.srt) |
| 16 | [多卡推理入门](https://ymf1234.github.io/ai-infra-labs/classrooms/16/) | 模拟分片、流水线和多副本的差异。 | [P16](https://www.bilibili.com/video/BV1fmUWzMEub/?p=16) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-16-Colab.ipynb) | [笔记本](labs/AI-Infra-16-Colab.ipynb) · [字幕](subtitles/AI-Infra-16.srt) |
| 17 | [运行开源小模型](https://ymf1234.github.io/ai-infra-labs/classrooms/17/) | 让 Qwen 输出第一份答案，改变输出上限。 | [P17](https://www.bilibili.com/video/BV1fmUWzMEub/?p=17) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-17-Colab.ipynb) | [笔记本](labs/AI-Infra-17-Colab.ipynb) · [字幕](subtitles/AI-Infra-17.srt) |
| 18 | [推理服务与流式输出](https://ymf1234.github.io/ai-infra-labs/classrooms/18/) | 记录第一个片段到达与整段回答完成的时刻。 | [P18](https://www.bilibili.com/video/BV1fmUWzMEub/?p=18) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-18-Colab.ipynb) | [笔记本](labs/AI-Infra-18-Colab.ipynb) · [字幕](subtitles/AI-Infra-18.srt) |
| 19 | [并发压测与瓶颈定位](https://ymf1234.github.io/ai-infra-labs/classrooms/19/) | 改变并发数，区分排队等待和实际计算。 | [P19](https://www.bilibili.com/video/BV1fmUWzMEub/?p=19) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-19-Colab.ipynb) | [笔记本](labs/AI-Infra-19-Colab.ipynb) · [字幕](subtitles/AI-Infra-19.srt) |
| 20 | [综合实战 · 为一张显卡选配置](https://ymf1234.github.io/ai-infra-labs/classrooms/20/) | 给四套配置设置要求，先排除不合格的答案。 | [P20](https://www.bilibili.com/video/BV1fmUWzMEub/?p=20) | [运行](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-20-Colab.ipynb) | [笔记本](labs/AI-Infra-20-Colab.ipynb) · [字幕](subtitles/AI-Infra-20.srt) |

## 实验环境与注意事项

- **01–16** 都不用下载大模型。第 02、14 课若想做 GPU 对照，需要 Colab 分配到相应的 GPU，Flash 内核还取决于硬件、数据类型和运行环境。第 15、16 课用单机模拟分工。
- **17–20** 首次运行要联网获取 Qwen2.5-0.5B-Instruct，模型权重约 1 GB。可以用 CPU 练习，速度会受设备和负载影响。免费 GPU 的可用性和机型由 Colab 决定，详见 [Colab 常见问题](https://research.google.com/colaboratory/faq.html?hl=zh-CN)。
- **第 20 课** 可下载 [CPU 复测报告](labs/AI-Infra-20-CPU复测.json)，在互动课堂「选方案」里导入，把等待上限从 4 秒改成 3 秒。检查是否还有一套能满足要求。CPU 结果只能筛选候选方案，显存峰值需在目标 GPU 实测。课堂里的显卡假设题用于练习。
- 点击 Colab 无法载入时，下载笔记本，在 [Google Colab](https://colab.research.google.com/) 选择「文件 → 上传笔记本」。只运行你已检查、信任的代码。请勿把密钥或私人数据写入公开笔记本。

## 离线使用

下载并完整解压 ZIP，打开根目录的 `index.html`。课堂插图和随堂练习可以本地使用。视频、云端实验和外部参考资料需要联网。初学者也可以直接运行 [第 1 课 Python 脚本](labs/lab.py)。

## 来源

课程编排参考 [caomaolufei/AIInfraGuide](https://github.com/caomaolufei/AIInfraGuide) 的 [AI Infra 学习路线](https://caomaolufei.github.io/AIInfraGuide/guides/ai-infra学习路线/)。本系列聚焦推理，课序与实验为独立编排。制作过程使用了 AI 辅助和合成配音。模型与第三方库请遵循各自的许可和使用说明。
