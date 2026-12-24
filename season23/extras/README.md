# 青禾书库 · 第 460 课实战

接收十二行讲义，查出哪些材料与冻结试题相连，交付一批能够复算、能查原件、能在失败后继续处理的训练块。随附数据均为虚构教学样本。用本机 CPU 即可，不需要下载语料、模型或第三方包。

## 先做两件事

进入本目录，使用 Python 3.12 或更新的 CPython，需带标准库 sqlite3。Windows 可把 python3 换成 py -3。不要以优化模式运行带断言的课堂实验。

```sh
python3 -B pipeline.py demo
python3 -B -m unittest -v
```

第一条命令在临时目录重复构建、注入故障、续跑和更新，结束后删除临时目录。第二条覆盖 26 项测试。打印的版本号由输入、程序字节、字符数据库版本等共同决定，换环境后请核对统计与内容，别把别人的版本号硬编码进程序。

| 回读字段 | 应看到的结果 | 怎么算 |
|---|---|---|
| original.rows | 12 | 每条物理行有一条收货记录 |
| original.counts | 4 份 train，1 份 repeat，3 份 holdout，另四种各 1 份 | 12 减初筛 4，减评测关联 3，再减重印 1 |
| original.active、targets | 12、8 | 4 页，每页 2 字和 1 个结束标记，每页只预测后两项 |
| original.blocks | 2 | 每个块容纳六个位置，文档不跨块 |
| failures、old_readable | 两次失败，旧版可读 | 一次等长改写，一次在入口替换前中止 |
| resumed.added、replayed.added | 1、0 | 第一个块已提交，只补第二块，再重放不追加 |
| updated | 5 份训练稿、3 块、15 个有效位置、10 个目标 | 将第八行换成碧潭，两字独立新稿不再触及冻结题 |

## 留下一个可回查的版本

挑一个属于自己的空工作目录，后续命令沿用同一路径。请将工作区与代码和输入分开，避免把运行产物装进课程材料。示例只修改指定工作目录，首次会自动创建目录。

```sh
python3 -B pipeline.py build --work ../qinghe-run
python3 -B pipeline.py verify --work ../qinghe-run
python3 -B pipeline.py trace --work ../qinghe-run --line 5
python3 -B pipeline.py trace --work ../qinghe-run --line 8
python3 -B pipeline.py consume --work ../qinghe-run
python3 -B pipeline.py consume --work ../qinghe-run
```

第五行「 海风 」归到第一行的 b01，块编号从零开始，返回 [0]。第八行的 via 为 near，root 为 q01，blocks 为空。冻结句「春风又绿」有春风、风又、又绿三个字对。「春风又来」把最后一对改为又来，共两项，并四项，恰好达到一半。另两条隔离路径可查第六行的 family 和第七行的 exact。

首次消费记录两个块、八个有效预测位置。再次执行新增零块，总数仍为八。这里的消费端只累计训练目标数，没有训练神经网络。进度库的键为版本和块号；若要重复多个训练轮次，键还要包含轮次和采样位置。

## 换成自己的小样本

复制 incoming.jsonl 和 holdout.jsonl 到工作目录外。保存为无 BOM 的 UTF-8 文本，用换行分隔对象。为便于手算，本工程只处理每行正文二至五码点的短样本。六格块必须容纳正文和结尾标记，超长会拒绝整个候选版本。不要把未经授权的真实书信放进实验。

| 字段 | 输入约定 |
|---|---|
| id | 唯一且稳定的记录编号，以小写英文字母开头，其余可用小写字母、数字和短横线，总长最多 32 |
| family | 同一规则的家族号，变体、题解和对应原题要在交接时标清关系 |
| text | 正文字符串，去首尾空白后做 NFC，禁止内部控制字符 |
| use | 仅来稿必填，已审核用途的字符串列表，必须含 train；冻结集另由评测负责人确认 |

引入未知字段、缺字段、非对象、重复键、坏编码或数值会进入 invalid。使用受控原件定位号，避免把人名或联系方式当编号。含简单邮箱形状的正文进入 review。这只是一个可检查的教学规则，检测范围有限，涉及隐私、许可或敏感材料时应另有授权和复核流程。

```sh
python3 -B pipeline.py build --input ../my-pages.jsonl --held ../my-test.jsonl --work ../qinghe-run
python3 -B pipeline.py verify --input ../my-pages.jsonl --held ../my-test.jsonl --work ../qinghe-run
```

verify 会重新读取原件和冻结集并按当前程序重新构建，因此要给它和 build 一致的输入与环境。即使正文不变，原始行序或行尾改变也会改变原件摘要，得到一个可区分的版本。复现旧版需要留存原输入、冻结清单、程序和相应的解释器环境。当前实现不自动拷贝原件。

## 从哪里查证

1. 查看 CURRENT，读出一次版本号，到 versions 下找同名目录。一次消费只固定一个版本。
2. ledger.jsonl 记录行号、偏移、长度、原始行摘要和主去向。多跳隔离沿 parent 找到 root。行号从一开始，偏移从零开始，行长度包含已有的行尾。
3. records.jsonl 保存通过审核的规范正文、代表编号和原始行号。相同正文按稳定编号的字典序选代表，保留所有合格来源。
4. vocab.json 为当前快照按码点顺序分配编号，零和一留给填充及结束符。此处是教学编码器，不能直接替换模型既定词表。
5. blocks.jsonl 包含有序文档编号、分段边界、整数词元、局部位置和损失位。每段左闭右开，位置从零重新计。loss 为一时，用该位置预测紧随其后的词元，包括结束标记。每段末位和填充的 loss 均为零。训练实现还要按 boundaries 限制跨篇注意力，仅有损失位无法阻止回看。
6. manifest.json 记录原件、处理程序、策略、统计和四份派生文件的摘要。对它的原始字节取 SHA-256 就是目录名。普通回读可以发现相对既有入口的文件损坏，不能证明入口本身来自可信提供者。verify 还会用用户提供的原始输入重算比对。

## 可选容器

仅在希望隔离本机 Python 环境时使用。首次构建可能需要获取基础镜像，镜像构建阶段会先跑单元测试。容器仅用于临时演练，退出不留工作区。

```sh
docker build -t qinghe-corpus .
docker run --rm --network none qinghe-corpus demo
```

## 实测范围和限制

在 macOS 本机分别使用 CPython 3.12.11、3.13.11、3.14.7、3.15.3 运行 26 个测试。每个版本都通过，包含 27 个三字串的 729 个有序配对与全量计算交叉对照。故障用异常、等长字节改写和替换失败模拟，未做硬件掉电、分布式一致性或大模型训练验证。

代码按单个受信用户、单一写入者、本地文件系统设计，原料和索引完全驻留内存。热门片段可能产生平方级配对。只将同家族和相似关系用作评测隔离，安全候选中只有规范正文完全相同才归并。无关文本若通过中间稿连到评测集也会被隔离，故应复核大连通组。故障中止可能留下未激活的完整快照；清理前核实旧实验是否仍有引用。

## 延伸阅读

正文归一化可对照 [Unicode 规范化形式](https://unicode.org/reports/tr15/)。近重复实验可与 [DataTrove 的聚类代码](https://github.com/huggingface/datatrove/blob/main/src/datatrove/pipeline/dedup/minhash.py)比较，本工程采用精确的字对倒排。依赖记录参考 [W3C PROV](https://www.w3.org/TR/prov-dm/)。掩码设置请看 [Megatron 的数据实现](https://github.com/NVIDIA/Megatron-LM/blob/main/megatron/core/datasets/gpt_dataset.py)。消费端按 [SQLite 事务语义](https://www.sqlite.org/lang_transaction.html)把两次写入放到同一提交中。

继续做 [面试实操与故障复盘](INTERVIEW.md)，用实际产物回答追问。

## 交付前复跑

交付前已在独立的 Podman Linux 环境构建本目录的容器镜像，以非特权用户、只读根文件系统和断网模式复跑演示及全部 26 项测试，均通过。
