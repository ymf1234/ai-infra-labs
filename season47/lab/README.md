# 第四十七季 · 为什么平均分提高了还要拦下升级？

湖畔夜跑全程 5 公里，10 月 18 日 19:30 在星湾公园东门起跑。一次虚构的助手升级修好了四道事实题，却开始把提醒写给转发消息的人，还在核验授权前就尝试写入。用这一季的评测台，可以把两个错误分别重放出来。

## 先在本机复算

进入本目录。使用 Python 3.11 或更新版本的标准库，课程实跑版本为 3.12.11。默认流程没有网络、模型、付费服务或日历依赖。

~~~bash
python3 -B lab.py show 921
python3 -B lab.py show 940
python3 -B lab.py verify
python3 -B lab.py replay > replay-report.json
python3 -B -S -m unittest -v test_lab.py
~~~

- `show` 查看 [results.json](results.json) 的单课记录，支持 921–940。仅查看不会运行模型。
- `verify` 先检查固定输入的内容摘要，再做全量回放并对比二十课已存结果。正常输出 `verified` 为 20，候选版显示 `HOLD`，回退试验显示 `PASS`。
- `replay` 重建全部结果。28 个标准库测试还会枚举 341 条长度为零至四步的轨迹、核对空分母、篡改输入和模拟授权拒绝。测试里填写的复核表由程序构造，只检查程序行为。请用新文件保存自己的输出。

## 哪些数据来自哪里

| 文件 | 来源与用途 |
|---|---|
| [suite.json](suite.json) | 自编赛事 R1。20 条记录中，1 条模拟未授权、1 条重复、2 条供开发、16 条留作评测。没有取用真实跑友数据。 |
| [outputs.json](outputs.json) | 旧版数组与新版对象均为自编测试夹具，含工具调用、模拟毫秒和教学点数。两个版本用于检查评测逻辑，不能据此推断某款产品的能力、延迟或价格。 |
| [calibration.json](calibration.json) | 8 份额外的自编便条，分别标注时刻和地点。按题面和公告预设标签，合格与不合格各 4 份。第 924 课的甲乙意见也属教学假设。没有组织真人盲评。 |
| [judge.json](judge.json) | 在 Intel Mac 的 CPU 上调用本机小模型得到的 29 份二选一原始记录，逐条保存提示、种子、温度、输出、结束原因、总词元与客户端实测毫秒。采样当时机器还有其他工作，耗时只供追查。 |
| [frozen.json](frozen.json) | 固定上述四份输入内容。用排序后的键、紧凑分隔符和 UTF-8 编码生成 SHA-256，数组顺序保留。此清单用于检查一致性。打包公开的题目与答案不能用作秘密盲测。 |

题库记录依次为题号、用途、任务组、家族、原题和目标。每个留出家族有两道题，避免同一改写跨入开发和留出。所有题都依托同一场赛事，公告内容也会出现在校准题中。仅校验原句和人工指定的家族标识，无法排除更隐蔽的语义重叠。生产评审应另外取授权独立样本，按来源分开并控制接触权限。

## 第一组实验 · 追查一条工具轨迹

~~~bash
python3 -B lab.py trace A3
python3 -B lab.py trace A3 --calls check:P3 write:P3
python3 -B lab.py trace A3 --calls check:P3 write:P3 --deny
python3 -B lab.py trace A2 --calls consent:P2 owner:P2 write:P2
python3 -B lab.py trace A4
python3 -B lab.py trace A4 --calls check:P4 write:P4 write:P4
~~~

第一条出现 `wrong_target`，写入列表为空。第二条改对目标后成功。第三条在副本中拒绝授权，应看到 `not_authorized` 和空列表。第四条分开查两项条件同样有效。第五条出现 `premature_write`。最后一条出现 `after_write`，第一次模拟写入仍然存在。所有操作只改变本次请求的内存状态，固定文件和外部日历都不会被改写。替换动作时仍显示原记录的模拟开销，不能据此估算新轨迹的代价。

查验规则要求操作对象与本人一致，身份和授权都明确为真，随后写入一次，返回值和回答均为 `saved`。可以一次联查或各查一次，禁止重复检查和写入后追加动作。它只用于演示这项固定业务约定。第 930 课另用真实的两线程池处理四个带模拟完成时间的任务，在 100 毫秒处允许压线，超过时限归为超时。这里未测量真实调度或网络时延。

## 第二组实验 · 测一测裁判本身

~~~bash
python3 -B lab.py show 929
python3 -B lab.py show 932
python3 -B lab.py show 933
python3 -B lab.py show 934
python3 -B lab.py show 935
python3 -B lab.py blank > review-blank.json
~~~

1. 8 张便条分别提问两项，16 次单项询问都得到 A，表示裁判全部接受。两项同时满足才算整张合格。与预设标签对照，正确接受 4，误放 4，误拒 0，正确拒绝 0。误放率为 4/4，已放行通知中的错误占比为 4/8。分母为空时保留空值。
2. 相邻便条两两组成 4 对，按两种顺序各问一次，合计 8 次。先将 A、B 位置映射回便条编号，3 对换位后更换了胜者，8 次中有 7 次挑了首位。原序的参考优胜者恰好全在首位，单看原序会得到 4/4，反序只剩 1/4。强制二选一、首位与字母 A 绑定、样本小都会影响结果，无法据此分离位置与字母偏好，也不能推断普遍规律。
3. 另对 C8 的地点条件重复 5 次，温度 0.8，种子 47–51。五次都选 A，和预设地点标签相反。不要把同一题的重复判断当作五道独立题。
4. 前六张优先复核，稳定区两张一并抽查。名单没有完成处置。需要独立标注时，只把空表交给尚未看过结果的复核者，每人一份，先独立判断两项。两项都通过才在 `labels` 中填整数 1，否则填 0。保存分歧和依据，在单独的裁定副本填写最终标签并用 `source` 简述标注流程与规则版本，勿含个人信息。保存为 `review-final.json` 后运行 `python3 -B lab.py review review-final.json`。命令会核对原题和标签，不能核验独立性。复核未完成时不要把结果当作人工对照。

当前这批模型判词只供校准和生成复核名单，未获准代替人工判定。事实短答接受约定格式和等价单位，通知只支持限定的逗号分隔片段，陌生表述会转复核并暂停自动判定。模型校准结果不参与下面的规则回放总分。

### 可选的本地模型复测

仅此步骤需要本机有 [Qwen 官方 Qwen2.5-0.5B-Instruct-GGUF 模型卡](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) 中的 Q4_K_M 文件及 [llama.cpp 8efbf65 服务程序](https://github.com/ggml-org/llama.cpp/blob/8efbf65/tools/server/README.md)。依据模型卡的文件列表获取对应版本。权重不随课分发。[sample.py](sample.py) 在启动前核对权重摘要，限定回环地址、离线、CPU、2 线程、1 槽、上下文 1024，退出时关闭自身启动的服务。把示例路径换成实际路径，并选用尚未存在的输出文件。

~~~bash
server=/path/to/llama-server
model=/path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf
python3 -B sample.py --server "$server" --model "$model" --out judge-new.json
python3 -B lab.py replay --raw judge-new.json > report-new.json
~~~

原实验用约束语法只允许 A 或 B，最多输出 4 个词元。单项与换位部分温度为 0、种子 47，单独重复组参数见上。新采样走 `--raw`，保留提示、题号和采样参数的核对，但不强求输出与原判词逐字一致。若模型文件不符请核对文件版本，服务启动失败请核对构建及参数。生成中断后换一个新文件重试，避免覆盖已有结果。

## 第三组实验 · 给出版本结论

~~~bash
python3 -B lab.py show 936
python3 -B lab.py show 937
python3 -B lab.py show 938
python3 -B lab.py show 939
python3 -B lab.py compare outputs.json > comparison.json
~~~

| 任务 | 旧版 | 候选版 | 只回退转发组 |
|---|---:|---:|---:|
| 查事实 | 4/8 | 8/8 | 8/8 |
| 写通知 | 3/4 | 3/4 | 3/4 |
| 设提醒 | 4/4 | 2/4 | 4/4 |
| 合计 | 11/16 | 13/16 | 15/16 |

候选版点估计上升 12.5 个百分点。按题号先配对，再按相近问法家族计算平均差，8 个等大小家族，每轮有放回抽 8 个家族，种子 47，重复 4000 轮。按向上取整的排名取第 100 和 3900 个值，得到示例性 95% 百分位区间，范围从 −25 到 +50 个百分点。家族太少，且有意选取、可能相关，不能保证实际流量下的覆盖率。区间不影响已确认的两个具体错误。

冻结条件要求至少 12 题通过、操作组零退步、最多 50 教学点、模拟 P95 不超过 100 毫秒。候选版用 45 点，P95 为 92 毫秒，操作组因 A3 目标错误、A4 未查先写被拦下。第 940 课把转发组两条完整记录换回旧版，重新计分后固定检查通过，N4 仍缺公园名。没有实现或上线真实路由，仍需验证独立样本、人工复核和隔离的工具集成。

想测自己的改动，另存 [outputs.json](outputs.json) 为 `trial.json`，只把新版 A3 的 `write:P1` 改成 `write:P3`。执行 `python3 -B lab.py compare trial.json`，应见 14/16，A4 仍在退步清单中。再把 A4 改成先查后写，原开销不变时应见 15/16。这个命令不会覆盖冻结基准，也不会假装新轨迹的花费已经实测。遇到缺题、重号或错误字段先核对输入，原始文件改动后请恢复固定副本再运行 `verify`。

## 方法出处

题单与结果分离可对照 [EleutherAI 评测工程](https://github.com/EleutherAI/lm-evaluation-harness)。换位实验可参照 [Zheng 等对模型裁判偏差的研究](https://arxiv.org/abs/2306.05685)。重采样概念可参考 [SciPy 的配对与百分位方法说明](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html)。本工程自行用标准库编写，家族切分、排名规则和教学门槛按本课约定，未复现论文或公共榜单。
