# 第四十四季　扩散模型与图像生成服务

湖畔夜跑是虚构赛事，地点、日期与赛程仅供练习。先打开[横版海报](wide.png)与[竖版海报](portrait.png)，找出橘月、红色弯道、左上方的小图案和出发时间。现在把时间改成 20:00，哪些部分可以保留？

|交付层|来源与复用方式|
|---|---|
|[无字底图](lake.png)|由内置 imagegen 根据[完整提示词](prompt.txt)原创生成，1536 × 1024，RGB。保留原始 PNG，未获取可重放的底图种子和内部模型版本。没有使用外部人物、赛事标志或第三方插画。|
|左上角点阵|本机 CPU 训练与采样。仅用自编的 8 × 8 圆月和弯道合成数据。模型会生成带瑕疵的几何图案，能力限于这两类。|
|活动文字|[活动单](event.json)单独保存标题、日期、时间、地点和距离。[版式模板](layout.html.in)由生成程序填入文字和图片路径，浏览器打开生成的横版或竖版成品。横版把字放在天空，竖版上半部独立排字。|
|交付件|[横版页面](wide.html)和[竖版页面](portrait.html)与原图放在同一目录，可离线查看。对应 PNG 是 Chrome 对页面的实际截图。浏览器使用系统中文字体，未打包字体。|

## 先跑最小实验

在本目录运行。推荐 Python 3.12，以下命令只需要标准库。无需 GPU、账号、外部权重或联网。最后一项在本机回环地址上启动一次服务，自动释放端口。

```sh
python3 -B lab.py show 861
python3 -B lab.py sample --label 圆月 --seed 44 --steps 8
python3 -B lab.py sample --label 弯道 --seed 44 --steps 8
python3 -B lab.py poster my-night-run --time 20:00
python3 -B lab.py check
python3 -B -m unittest -v
python3 -B exercise.py
```

1. `show` 读取[逐课记录](results.json)。把课号换成 861 到 880 中的任何一个。查看记录不会重新训练。
2. `sample` 输出九个状态。井号表示正数，小点表示非正数。确认时间从 32 走到 0。两次只换标签，最终 64 个位置中有 22 格明暗不同。
3. `poster` 在**新目录**生成两份内嵌原始图像的独立 HTML。为避免覆盖，重复执行请换一个新目录。打开两份页面，核对旧时间消失、东门与距离不变。复现实验会重新计算小图案，若只做文字变更，可用 `service.poster(shape, dots, event, embed=True)` 直接重用已有的八行点阵。
4. `check` 重跑采样与队列、读取训练日志和已有截图、核查文件摘要，并将 20 条记录逐项比较。想保留自己的一轮结果，可运行 `python3 -B lab.py replay > my-records.json`。原有记录应留作对照。
5. 自动测试覆盖错误输入、重复提交、满载、取消、失败清理、重试、时钟、页面、素材和 HTTP。使用普通解释器运行，不开启 `-O`。结课脚本会把六份页面逐个下载到内存核对，结果应与[本机验收记录](acceptance.json)一致。终端中的 400、409、429 包含预期的错误示例。

### 如何故意做错

```sh
python3 -B lab.py sample --steps 0
python3 -B lab.py poster bad-time --time 19:60
python3 -B -m unittest -v test_lab.Requests.test_sampler_fault
```

前两条应返回非零退出码。步数范围是 1 至 32，分钟范围是 00 至 59。第三条注入预测异常，确认任务变成失败、活动位置归还、下一张可以完成。若想在第二次预测步骤出错，可在测试里第一张提交后先执行一次 `q.tick()`，再进入模拟异常的代码块。

## 从数据到采样

|课号|在工程里核对|
|---|---|
|861–862|查看原始活动单，按 `tiny.mix` 把同一组噪声混入固定几何样本。五个时刻的明暗翻转数为 0、0、9、21、36。这是一组共享噪声的边缘分布示例。|
|863|[训练代码](train.py)用随机种子 440 初始化网络，441 生成固定检查题，442 连续生成训练样本。两个类别等概率抽取，约 20% 的输入隐藏类别。|
|864|512 × 512 × 3 与 64 × 64 × 4 的元素数相差 48 倍，仅作形状推演。微型网络在像素格上运行，没有运行 VAE。|
|865–868|[采样代码](tiny.py)用 32 档时间表，累计保留量为 cos²(1.52 × t / 32)。从标准高斯启动，末端保留量约 0.0026，启动分布是近似。两次网络调用分别使用空条件和指定类别，再按 u + g(c − u) 合并噪声预测。|
|869–870|原图的月亮框由可见弧线人工估计，深度顺序由场景设计指定。中央遮罩仅对 64 个实验数值做替换，16 个允许修改的格子里 15 个浮点值改变，外部改变 0 个。未运行 ControlNet 或完整生成式重绘。|
|871|固定圆月、引导 1.5，种子 44 至 51，取 2、4、8、16 步，分别测试额外噪声权重 0 和 1，共 64 次采样。每个交并比保留四位再求平均。|
|872–873|显存和合批为课堂算例。实际队列在 CPU 上逐单运行。|
|874–875|查看 [service.py](service.py) 中的 `submit`、`cancel` 与 `tick`。清理分支关闭迭代器并归还活动位置。|
|876–878|查看文字字段、横竖画布和对比度函数。竖版纯色区标题与时间的理论对比度分别约为 16 和 9.38。横版有纹理，需要单独目检。|
|879–880|按 879 记录逐项核对来源、参数和 SHA-256。再用 [exercise.py](exercise.py) 做完整的本机 HTTP 验收。|

网络输入为 64 个带噪值、时间的两个三角函数值和两位类别编码。三个线性层维度依次为 68 → 96 → 96 → 64，中间用 SiLU，输出加回带噪输入后预测噪声。训练时最小化预测噪声和实际噪声的均方差。采样把干净估计截到 −1 和 1 之间，再按 DDIM 形式更新，保留原预测方向。这里使用自编简化实现，未调用在线生图服务复跑课程。

展示图案使用圆月、种子 44、8 步、引导 1.5、额外噪声 0。试试 `python3 -B lab.py sample --guide 5 --seed 44`，它对固定居中圆盘的交并比从 0.7143 降至 0.5417。带随机项的四步组在本次八个种子上平均为 0.7479，最低为 0.6818。固定参考会惩罚位置偏移，不能把该指标解释为艺术质量。

### 可选的本机再训练

纯采样读取[已导出的权重](weights.json)。如需重训，使用支持 PyTorch 2.2.2 的独立环境。作者测试环境为 Python 3.12.11、macOS x86_64、PyTorch 2.2.2，单个 CPU 计算线程。不同系统可按 [PyTorch 历史版本安装页](https://pytorch.org/get-started/previous-versions/)选择适用的二进制包。

```sh
python3 -m venv .cpu
.cpu/bin/python -m pip install "numpy<2" torch==2.2.2
.cpu/bin/python -B train.py trained.json
.cpu/bin/python -B validate_weights.py
python3 -B lab.py sample --path trained.json --seed 44
```

训练脚本只接受新的输出路径。4,000 次更新，每批 128，共 512,000 个合成样本次。固定验证集 512 例，在第 0、1000、2000、3000、4000 次更新的均方差依次为 0.775364、0.233290、0.208877、0.196025、0.184825。相同环境中从头跑两轮，导出的 JSON 逐字节相同。验证脚本使用随包原权重和同一验证集重新计算末轮损失，标准库与 PyTorch 对 512 例的最大绝对预测差约 0.00000274。检查集来自同一合成分布，未测试自然图片。跨平台误差与复现范围见 [PyTorch 复现说明](https://docs.pytorch.org/docs/stable/notes/randomness.html)。

## 手动操作一张订单

在第一个终端运行 `python3 -B service.py`。它只绑定回环地址，打印随机可用端口。在第二个终端把打印出的完整地址复制给下方 `read` 命令，回车后逐条运行。服务在内存中保存记录，单线程，每次调用 `/step` 才推进一步。结束用 Ctrl+C。

```sh
read -r base
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{"key":"A","steps":8}' "$base/jobs"
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{}' "$base/step"
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{}' "$base/step"
curl --noproxy '*' -sS "$base/jobs/A"
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{"key":"A"}' "$base/cancel"
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{}' "$base/step"
curl --noproxy '*' -sS "$base/jobs/A"
```

进度应停在 2，状态从 running 到 cancelling 再到 cancelled。用新编号创建一张要交付的海报，等待进度到 8。

```sh
curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{"key":"D","time":"20:00"}' "$base/jobs"
for step in 1 2 3 4 5 6 7 8
do
  curl --noproxy '*' -sS -H 'Content-Type: application/json' -d '{}' "$base/step"
done
curl --noproxy '*' -fsS "$base/jobs/D/wide" -o demo-wide.html
curl --noproxy '*' -fsS "$base/jobs/D/portrait" -o demo-portrait.html
```

完整四单流程建议直接使用 `exercise.py`。也可重新启动服务，依次提交 A、B、C、D，等 A 完成两步再取消，处理清理后重试 D，最后推进 24 步。提交可选字段为 seed、steps、label、time，时间采用 24 小时制两位小时和分钟。服务默认八步，类别为圆月或弯道，种子为 0 至 4294967295 的整数。相同编号与相同参数返回已有任务，编号冲突为 400，未就绪或已取消的页面返回 409，容量或历史达到上限返回 429。

最多有 3 张尚未完成的订单，最多保留 48 个不同编号，历史不会自动清除。实验服务没有持久存储、身份验证或后台工作进程。它只适合本机教学。真实部署还需处理跨进程幂等、超时、持久队列、权限、重启恢复与资源隔离。

## 可选浏览器检查与设备补测

两次本机浏览器截图的横版逐像素一致。竖版标题区域有 11 个像素的通道值相差 1 级，文字和边界框相同。复用原始交付文件时按摘要检查，重新截图时还需核对文字、版式和像素差异范围。

已在 Chrome 160.0.8195.45、Playwright 1.66.1 测试横版 1536 × 1024 与竖版 1080 × 1440，并用 390 宽的浏览器窗口检查文字框越界及重叠。没有用真实手机或印刷品测试。复测时需安装 Chrome，使用独立输出目录。

```sh
python3 -m venv .browser
.browser/bin/python -m pip install playwright==1.66.1
.browser/bin/python -B browser_check.py my-screens
```

如已有兼容 CUDA 显卡与完整扩散管线，先按 [Diffusers 文生图指南](https://huggingface.co/docs/diffusers/en/using-diffusers/conditional_image_generation)准备本地模型并记录权重版本、调度器、精度、输入形状和批量。下方函数接收已加载管线的单次调用，每轮在调用内部重建固定种子的生成器。单卡串行且没有其他请求时记录基线、峰值和结束状态。取消实验可在同一调用里加入两步后停止的回调，并在回调退出后释放临时张量引用。这段是目标设备复测方法，本次没有执行 CUDA 测量。

```python
import torch

def measure(run):
    run()
    torch.cuda.synchronize()
    base = torch.cuda.memory_allocated()
    torch.cuda.reset_peak_memory_stats()
    result = run()
    torch.cuda.synchronize()
    peak = torch.cuda.max_memory_allocated()
    del result
    torch.cuda.synchronize()
    return dict(baseline=base, peak=peak, delta=peak-base,
                end_allocated=torch.cuda.memory_allocated(),
                end_reserved=torch.cuda.memory_reserved())
```

分配器保留量可能包含可复用缓存。按 [PyTorch 显存管理说明](https://docs.pytorch.org/docs/stable/notes/cuda.html#memory-management)分别观察已分配和已保留的量。还要记录进程外的占用，不能把单个张量大小、整机占用和框架统计混为一项。

## 资料与交接

- 前向混合与噪声预测参考 [DDPM](https://arxiv.org/abs/2006.11239)，跳步与噪声权重参考 [DDIM](https://arxiv.org/abs/2010.02502) 及 [Diffusers DDIM 调度器](https://huggingface.co/docs/diffusers/en/api/schedulers/ddim)。
- 条件引导参考 [Classifier-Free Diffusion Guidance](https://arxiv.org/abs/2207.12598)，潜变量形状举例参考[潜空间扩散](https://arxiv.org/abs/2112.10752)。
- 轮廓与深度控制参考 [ControlNet](https://arxiv.org/abs/2302.05543)，遮罩方向参考 [Diffusers 重绘指南](https://huggingface.co/docs/diffusers/en/using-diffusers/inpaint)。
- 文字对比度公式和普通文本参考值见 [W3C 对比度说明](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)。配色初筛不构成完整无障碍验收。
- 下一季短片可直接复用 `lake.png`、`event.json`、`prompt.txt`。底图原始活动单写 10 月 18 日 19:30，星湾公园东门，5 km。20:00 仅为改稿练习。月心约在原图 (1106, 388)，左上方留给标题，画面不含人物或文字。
