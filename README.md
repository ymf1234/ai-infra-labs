# 大模型推理入门 · 20 课

为什么聊得越久，显存越紧？同一个模型，多来几个人怎么就慢了？跟着小猫橘子，从第一张卡片学到实测一张显卡能服务多少人。

**[进入互动课堂](https://ymf1234.github.io/ai-infra-labs/)**　·　[看 20 集视频](https://www.bilibili.com/video/BV1fmUWzMEub/)　·　[下载完整配套资料](https://github.com/ymf1234/ai-infra-labs/archive/refs/heads/main.zip)

## 先花 10 分钟

1. 打开 [第 1 课](https://ymf1234.github.io/ai-infra-labs/classrooms/01/)，点「看显存」，把一条对话改成四条。先猜缓存用量，再点开验证。
2. 完成 4 道随堂题。每个课堂都能单独练习，视频在 B 站按课号播放。
3. 用 [第 1 课 Colab](https://colab.research.google.com/github/ymf1234/ai-infra-labs/blob/main/labs/AI-Infra-01-Colab.ipynb) 从上到下运行代码，改一个参数再试一次。第 1 课只需要 CPU。

## 按课练习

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
