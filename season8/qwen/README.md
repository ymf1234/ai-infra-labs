# 第 148、160 课选做 · 用两个进程复算 Qwen 的第一层前馈网络

先读 [本机实测记录](results.json)，再决定是否下载模型。只做基础课和标准库实验无需安装下列依赖。

同一个球馆播报提示，原模型下一个词元选了「下午」。将第 0 层的前馈网络切成两份，两个进程用 CPU 计算各自的贡献，用 Gloo 求和后，换回原模型继续往下跑。这一次选择仍是「下午」，两次的最高分词元编号都是 102172。

## 如何核对

1. 读取 [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) 的固定修订，给模型输入 [脚本](run.py) 中的两条消息。第一遍保存第 0 层 MLP 实际收到的 45 × 896 个数、整层输出和最后一个位置的预测分数。
2. 对照 [Transformers 4.47.1 的 Qwen2 实现](https://github.com/huggingface/transformers/blob/v4.47.1/src/transformers/models/qwen2/modeling_qwen2.py)。课程写作行向量右乘权重，PyTorch 的 Linear 把权重存为「输出维 × 输入维」。沿 gate 和 up 权重的行、down 权重的列切分。两个进程读到同一份输入，各自负责 4,864 个中间单元中的 2,432 个。
3. 各自算门控激活与上投影的逐元素乘积，再做局部下投影。执行一次 all_reduce 求和，要求两端拿到相同的结果。与原始前馈层比较全部 40,320 项，最大绝对误差约 7.15 × 10⁻⁷。故意交换下投影的两半后，形状仍然合法，最大绝对误差升到约 3.39。
4. 在第二遍前向计算中，用钩子将该层输出换成分片求和结果。核对最后位置全部 151,936 个分数，本机最大绝对误差约 1.62 × 10⁻⁵。脚本要求前馈输出的绝对容差为 1e-5，最终分数为 1e-4，两者相对容差均为 1e-4，并额外检查最高分编号。

## 本机复现

本次在 macOS 的 CPU 上用 Python 3.12、PyTorch 2.2.2 和 Transformers 4.47.1 验证。建议使用独立的 Python 环境并选择本机有对应安装包的版本。需要支持 Gloo 的 PyTorch、回环通信以及数 GB 可用内存。首次联网运行会下载约 1 GB 的模型文件。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'numpy<2' 'torch==2.2.2' 'transformers==4.47.1' safetensors
python -B run.py --out replay.json
```

如已下载相同修订，可运行 `python -B run.py --model ./weights --out replay.json`。此时只读本地目录，核对五个文件的 SHA-256。脚本仅配置 macOS 与 Linux 的回环接口。模型与临时分片均未随课程分发。不同硬件、库版本和浮点运算顺序会影响末位数字。

这是单个提示的一层数值对照。主进程保留了完整模型，第二遍仍会计算原始 MLP，再用钩子替换它的输出。不能据此推断整模型并行后的内存、速度或其他请求上的输出质量。
