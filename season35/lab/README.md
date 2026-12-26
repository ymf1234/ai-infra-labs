# 跟踪一张报价单经过的训练流程

AI Infra 第三十五季 · 强化学习后训练系统 · 第 681–700 课

先看一张容易误判的报价。六位成人、五名学生和两名免票者，应收 222 元。第 6 组第 0 张与第 1 张都报 222，第一张得 1 分，第二张却得 0 分。拿到这两条记录，你可以一路追到出票动作、采样权重、独立评分、重试、去重和参数更新。

## 第一次运行

在本目录打开终端。作者使用 macOS 上的 CPython 3.12.11，运行进程报告 Darwin、x86_64。只用 Python 标准库、单机 CPU 和临时目录，无需网络、GPU、模型下载或外部服务。请从可启动子进程的本地终端运行整套实验。单课笔记本可分格练习，其中第 686 和 696 课需要能启动本机 Python 子进程，第 698 课需要可写的临时目录。

```sh
python3 -B lab.py show 681
python3 -B lab.py show 700
python3 -B lab.py verify
python3 -B -m unittest -v
python3 -B lab.py run --out run01
python3 -B lab.py run --delay-ms 0 --out run02
```

- `show` 读取 [results.json](results.json) 中指定课号的作者记录。用 681 到 700 之间的号码任选一课。
- `verify` 从 [trace.json](trace.json) 的初始条件重建派发、抽签、计价、提交与期望分，核对 20 课摘要和三种模式首趟完整日志。它还核对三次测量的用时与速率计算。该命令不启动训练进程。
- `unittest` 的 26 项检查包含真实进程队列、四种窗口与年龄组合、字段篡改、重复提交、恢复对照和计时核对。正常结束时输出 `OK`。故障练习只让工程自身创建的短任务退出。
- `run` 启动完整测量和故障演练，打印第 699 课统计。指定新目录才另存完整日志与逐课摘要。已有同名目录会报错，请换名以保留前次数据。查看自己的结果可用 `python3 -m json.tool run01/results.json`。不带 `--out` 仅打印。
- 遇到超时先查看报错来自哪次收发，正常实验的队列或管道等待期限为 30 秒。电脑负载和系统的进程权限会影响启动。不要把缺失结果补成 0 分。读回原始记录时允许极小的浮点舍入差异，同一趟的连续训练与断点续跑则逐项精确比较。

## 用一组数据读懂工程

| 课号 | 先执行 | 跟进代码和可核对结果 |
| --- | --- | --- |
| 681–685 | `python3 lab.py show 685` | [policy.py](policy.py) 的 `task → draw → grade → update`。首组起点 4 到 7，得分 1、0、0、1。两项梯度都是 0.25，参数变成 0.1。 |
| 686–690 | `python3 lab.py show 690` | [pipeline.py](pipeline.py) 的 `Workers` 和 `run`。父进程训练，子进程各负责采样、评分。逐次领取时间共 24 项。 |
| 691–695 | `python3 lab.py show 693` | 看 `state.log` 中的 `sample_v`、`before`、`lag`、`ratio`、`status` 和 `after`。宽松模式组 2 和组 5 年龄相同，动作概率比不同。 |
| 696–698 | `python3 lab.py show 698` | 看 `reassign`、`save_snapshot` 和 `recover`。重试的退出码为 17、0，重复结果到达前后版本均为 7，恢复终点与连续训练完全相同。 |
| 699–700 | `python3 lab.py show 700` | [lab.py](lab.py) 的 `measure`、`reconstruct` 和 `summarize`。核对六组四张票、每次提交去向、接纳速率及留出题期望。 |

训练和留出名单、票价、采样器及故障情境均为自编教学材料。沿用第 33 季虚构的团体票规则，本目录独立运行。名单顺序为成人、学生、免票者。每名成人 30 元，学生 15 元，免票者不计入付费人数。付费满十人选 G 团体票，每位付费者减 3 元，其余选 S 普通票。计价器按原名单逐项核对票种、付费人数、原价、优惠、应收及类型。布尔值不能代替金额 0。

| 人数特征 | 训练题 | 留出题 |
| --- | --- | --- |
| 九人 | B (9,0,1)、D (8,1,0) | F (7,2,2)、H (0,9,1) |
| 十人 | A (10,0,0) | E (5,5,1) |
| 十一人 | C (6,5,2) | G (11,0,0) |

小策略只学习票种、优惠两个开关。每个付费人数对应两个参数，初值为 0。付费人数和票面原价由程序直接计算。两个开关给定人数后独立抽签，选 1 表示打开。独立计价器对五字段全匹配给 1 分，其余给 0 分。若业务目标只是按结构化名单正确收费，直接调用 `fare` 更可靠。这里故意训练一张会犯错的小表，用来研究采样与更新的关系。

每趟按 A、B、C、D 顺序循环 6 遍，24 组各 4 条。组号和位置从零开始，种子为 `4*(组号+1)+位置`。每条使用独立的 `Random(seed)`，顺序取两次 `random()`，严格小于门槛时打开。原始抽签值保存在 `rolls`，动作在 `bits`，所选分支当时的概率在 `behavior`。

### 复算一轮

对付费人数对应的两个参数分别进行下面的计算。每次只更新该行的参数和动量。令 j 为动作位置，i 为组内的候选位置。

```text
p[j] = 1 / (1 + exp(-w[j]))
q[i,j] = p[j]                     若 a[i,j] 为 1
q[i,j] = 1 - p[j]                 若 a[i,j] 为 0
rho[i] = (q[i,0] * q[i,1]) / (behavior[i,0] * behavior[i,1])
g[j] = sum_i(rho[i] * reward[i] * (a[i,j] - p[j])) / 4
m[j] = 0.5 * m[j] + g[j]
w[j] = w[j] + 0.4 * m[j]
```

分子按更新前的当前参数计算，分母用派发时的行为策略。这里使用二元选择、整条路径的重要性权重和带动量的梯度上升。没有价值网络、组内减均值或权重裁剪。第 687 课的组内对照仅用于分析。第 695 课的接纳条数也需与权重集中度指标 `sum(rho)**2 / sum(rho**2)` 区分。长序列直接相乘可能下溢，极大权重可能使更新不稳定，本演练仅使用两步。

### 走一遍真实记录

```sh
python3 -B - <<'PY'
from pathlib import Path
import json
raw = json.loads(Path("trace.json").read_bytes())
state = raw["runs"]["async"]["state"]
job, rows = state["seen"]["6"]
print(job)
for r in rows:
    print(r["id"], r["seed"], r["bits"], r["quote"], r["reward"])
print(state["log"][6])
strict = raw["runs"]["strict"]["state"]
total = kept = 0
for entry in strict["log"]:
    records = strict["seen"][str(entry["group"])][1]
    points = sum(r["reward"] for r in records)
    total += points
    if entry["status"] == "apply":
        kept += points
print("严格模式满分总数、接纳的满分数", total, kept)
PY
```

宽松异步六组派发版本 4，提交前 6，年龄 2。十一人参数值在这段间隔没变，四个概率比均为 1。票种依次 G、S、S、G，四张应收均为 222 元。严格模式另计满分 28 张，接纳的满分票 18 张。严格模式接纳总数 64 包含零分票。

## 真实进程与受控实验的区别

主进程持有训练状态，采用 `spawn` 启动采样和评分两个子进程，分别报到，检查三个进程标识互不相同。派发时固定这一组对应的版本和参数值，采样时不换版。任务队列、评分队列、结果队列均有界，其中评分队列容量是两组。在途上限同时约束所有阶段。主进程按单采样器、单评分器的顺序核对任务，先验证轨迹，再按组提交并补发新组。阶段之间可以并行，同组四个位置由采样器顺序生成。

- 第 688 课另开四线程，前三张返回后放行第四张，再人为等待 10 毫秒。这个实验单独测量组屏障。第 689 课另用容量二的进程队列，在消费暂停时触发 `Full`，释放一个位置再补投。没有把该次故障当成常规训练期间的队满次数。
- 训练计时从子进程报到后、首次派发前开始，到末次提交结束。用 `perf_counter_ns` 在主进程测量，包含消息传递、等候、复算校验与提交，不含进程启动、收尾、留出评测和故障演练。领取时间包含反序列化，不能当成 CPU 或 GPU 空闲率。
- 第 696–698 课从真实日志重建前六次提交完成的切点，待办为已经采样的组 6、7、8。单写者将当前权重、动量、版本、已处理组、日志、待办一起写临时文件，刷新后同目录替换再读回。随机状态由组号与位置决定。这里通过已知切点和窗口重建后续派发位置。
- 对组 6 去掉已有奖励，独立评分子进程通过管道确认领取后以 17 退出，父进程保留原组，改用尝试号 2 派给新进程。新进程重新评分并正常退出。提交后再送一次原回执，验证相同消息不再改变模型，冲突则报错。另启动工作进程续采组 9 到 23，按原顺序比较全部状态。清空动量的反例使用同一批后续轨迹回放。
- 这里验证了受控评分进程退出、明确提交边界的文件往返和工作进程重启。未模拟主进程任意时刻掉电、目录项持久化、跨机乱序或网络分区。主进程持有完整历史，内存用量随组数增加。生产环境还需独立验证持久化、一致性与回收策略。

## 本机结果和反例

每种模式跑三次，每轮轮换顺序。常规实验每组在采样与评分阶段各请求额外等待 2 毫秒。每秒接纳量取三次的中位数，单位为轨迹条数。基线完整记录在 [trace.json](trace.json)，另两批复测的所有用时和逐题期望在 [repeats.json](repeats.json)。

| 模式 | 在途组数 | 年龄上限 | 接纳 / 丢弃 | 基线每秒 | 再跑每秒 | 额外延时设零每秒 | 四题平均期望 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sync 同步 | 1 | 2 | 96 / 0 | 698.2 | 489.2 | 1714.3 | 0.47871 |
| strict 严格异步 | 3 | 1 | 64 / 32 | 961.7 | 628.7 | 1483.2 | 0.40021 |
| async 宽松异步 | 3 | 2 | 96 / 0 | 1442.2 | 952.5 | 2496.1 | 0.48849 |

三批实验各包含三种模式、每种重复三次，训练状态在同一模式下相同。取消人为等待仍会调用 `sleep(0)`，调度和通信仍有成本。严格异步和同步的速度排序在这两种延时设置下发生变化，不能把某一次的倍率外推到其他机器。

留出质量按每个名单的四条可能动作枚举期望，四份名单等权，初始平均期望 0.25。训练和留出名单组合不同，但三种付费人数都见过，九人题占留出题一半。重复使用相同种子有利于核对系统行为，无法据此估计对不同随机种子和未知人数的泛化表现。

### 动手制造一个错误

下面在内存副本中修改六组的派发版号。运行时应看到“派发时快照与记录不符”。再试着取消版号改动，只改变一张奖励，观察报错位置。

```sh
python3 -B - <<'PY'
from pathlib import Path
import json
from lab import reconstruct
x = json.loads(Path("trace.json").read_bytes())["runs"]["async"]
x["state"]["seen"]["6"][0]["v"] += 1
try:
    reconstruct(x)
except ValueError as error:
    print(error)
else:
    raise AssertionError("没有发现错误")
PY
```

继续练第 694 课，可以运行 `python3 -B -c 'from pipeline import run; print([r["group"] for r in run(3,0)["state"]["log"] if r["status"]=="apply"])'`。只允许当前版本时，三组窗口留下 0、3、6、9、12、15、18、21 组。用旧日志筛选无法得到重跑之后的新派发状态。

## 官方资料与扩展练习

1. 第 681–685 课用 [Python 3.12 随机数复现说明](https://docs.python.org/3.12/library/random.html#notes-on-reproducibility)核对种子与随机序列，再看 [OpenAI Spinning Up 策略梯度推导](https://spinningup.openai.com/en/latest/spinningup/rl_intro3.html)。本课将动作分布简化为两个伯努利变量。
2. 第 686–690 课参考 [Python 多进程、管道和队列](https://docs.python.org/3.12/library/multiprocessing.html#pipes-and-queues)以及 [性能计时器](https://docs.python.org/3.12/library/time.html#time.perf_counter_ns)。队列长度只能辅助观察，不能代替回执核对。
3. 第 691–695 课对照 [verl 轨迹校正](https://verl.readthedocs.io/en/latest/algo/rollout_corr.html)和[数学说明](https://verl.readthedocs.io/en/latest/algo/rollout_corr_math.html)，分清行为策略、当前策略、重要性权重和样本取舍。这里的上限与窗口为自编实验参数。
4. 第 696–700 课参阅 [Python 同文件系统替换](https://docs.python.org/3.12/library/os.html#os.replace)和 [PyTorch 训练恢复指南](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html#saving-loading-a-general-checkpoint-for-inference-and-or-resuming-training)。本工程将优化器状态简化到每行两个动量值，没有安装或运行 PyTorch。
5. 集群为选做。先从 [verl 官方项目](https://github.com/verl-project/verl)及[异步训练说明](https://verl.readthedocs.io/en/latest/advance/v1_async_trainer.html)选择与设备匹配的版本和示例，记录代码提交、加速卡、驱动、模型和采样配置。在隔离测试集群用同一题单先跑同步，再只改在途上限，按组保留派发、返回、提交版本和采样概率。核对异常退出时是否保留待办、迟到回执会否重复更新，再比较接纳量和留出质量。这一步需要独立算力与环境验证，本季未运行 verl、真实大模型或跨机任务。
