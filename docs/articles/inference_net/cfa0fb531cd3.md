---
vendor: inference_net
title: Google FLUTE：LLM 推理的查找表量化
original_title: 
url: https://inference.net/content/google-flute-fast-quantization-llm-inference
date: 2026-03-27
lang: zh
captured: 2026-12-04
extractor: readability-v1
translator: mt
status: translated
body_sha: 520ff9c02519
---

## 内存带宽瓶颈会减慢您的 LLM 推理速度

在自回归解码（每个 LLM 使用的逐个令牌生成循环）过程中，GPU 很少受计算限制。它受内存带宽限制。每个生成的令牌都需要将完整的权重矩阵从 HBM（高带宽内存）加载到计算单元中，处理 KV 缓存的单行，并将结果写回。在小批量大小（低于 32）下，算术强度太低，无法使张量核心饱和，因此您要为每个前向传递支付带宽税。

这就是为什么权重量化对于生产LLM服务如此重要。将权重从 16 位压缩到 4 位可以将移动的数据减少 4 倍，从而显着降低内存带宽需求。但并非所有量化方法都能在内核级别同样很好地利用这种压缩。

**FLUTE（灵活查找表引擎）** — 由麻省理工学院、卡内基梅隆大学和麻省理工学院 CSAIL 的研究人员在 EMNLP 2024 上发布 — 采用了一种根本不同的方法。 FLUTE 没有将权重压缩到统一的整数网格中，而是使用基于查找表 (LUT) 的反量化，以定义生产 LLM 解码的批量大小提供快 2-4 倍的 GEMM 内核，并在 LLaMA-3 上提供更好 1.5-2 倍的端到端吞吐量。

本 Google FLUTE 快速量化 LLM 推理指南涵盖了在生产中评估和部署 FLUTE 所需的一切：

- LUT 量化与统一整数量化有何不同 - 以及为什么差距在 3 位时最为关键
- FLUTE速度优势背后的三项CUDA内核优化
- LLaMA-3.1 和 Gemma-2 的质量基准数据（WikiText-2 困惑度、LLM 评估）和吞吐量
- 硬件兼容性、组大小警告和要避免的配置
- 分步：通过 vLLM 或 HuggingFace 安装、量化和服务

如果您正在评估 [LLM 部署管道](https://inference.net/content/llm-quantization/) 的量化方法，FLUTE 基于 LUT 的方法是 AWQ 和 GPTQ 的一个引人注目的替代方案 - 特别是在 3 位和 A100/RTX 4090 硬件上。

## FLUTE 有何不同：查找表量化解释

**FLUTE（灵活查找表引擎）** 是一个开源 CUDA 内核库，用于加速查找表量化 LLM 的推理。 FLUTE 不是使用线性整数比例解码权重，而是通过任意查找表映射压缩权重，从而在典型的推理批量大小下实现 2-4 倍更快的 GEMM 操作，同时支持比统一整数方案更灵活、分布匹配的量化。

大多数量化方法（GPTQ、AWQ、bitsandbytes）使用**均匀整数量化**：权重映射到均匀间隔的整数网格，并在运行时使用线性公式进行解码：

文本

```
W ≈ float(Q) · scale + zero_point
```

整数网格简单且硬件友好。问题是它很僵化。在 4 位时，您将获得 16 个均匀分布的级别。在 3 位时，只有 8 个。如果您的权重分布不均匀（对于神经网络权重来说通常不是均匀的），您就会在人口稀少的区域上浪费量化级别，而拥挤的级别则无法解析分布的高密度中心。

**查找表 (LUT) 量化**完全打破了这一限制。每个压缩索引都映射到存储在小表中的任意值，而不是固定的线性解码：

文本

```
W ≈ table[Q] · scale
```

该表可以编码*任何*分布 - 正常浮点（nf4）、标准浮点、整数或完全学习的值。这是 QLoRA NF4 格式背后的见解：正态浮点量化在信息理论上对于正态分布权重来说是最佳的，因为它将更多级别放置在分布的高密度中心，而不是在稀疏尾部浪费它们。 LUT 量化将此原理推广到任何分布，包括适合校准数据的自定义表格。

渲染图...

**为什么这在 3 位上最重要：** 在 4 位上，统一量化已经捕获了足够的水平，因此在大多数架构中质量下降是适度的。下降到 3 位（8 个级别），等间距约束就会变得非常痛苦。非高斯权重分布的精度损失很快就会复合，而均匀的网格根本无法像正确拟合的查找表那样忠实地表示权重分布。

**FLUTE 支持的量化格式**涵盖 LUT 类型的全部空间：

- **整数：** int2、int3、int4
- **浮点：** fp2、fp3、fp4
- **普通浮点：** nf2、nf3、nf4
- **完全自定义（学习）表**

旗舰格式是 **NFL（学习正态浮点）**：它从 nf 量化级别初始化查找表 - 利用高斯分布权重的正态浮点编码的理论最优性 - 然后使用校准数据的直通梯度估计来学习每组尺度。这将理论上最佳的关卡布局与数据驱动的细化相结合，在 W4（4 位）上提供近乎无损的质量，在 W3（3 位）上提供有竞争力的质量——在这些位宽度上使用统一整数量化在结构上是不可能实现质量增益的。

## FLUTE 的 CUDA 内核内部：可实现 2-4 倍速度的三项优化

LUT 量化的概念吸引力很明显。实际的挑战是基于 LUT 的去量化比统一解码“更慢”，而不是更快。每个表查找都会引入内存间接寻址。位解包增加了指令开销。多个 warps 竞相读取同一个共享内存表会产生导致序列化执行的存储体冲突。

FLUTE 的核心技术贡献是一组三个 CUDA 内核优化，可消除这些开销 - 使 LUT 反量化不仅与统一量化竞争，而且在生产批量大小方面速度更快。

### 1.离线权重矩阵重构

在推理开始之前，FLUTE 会在量化时**离线**重构量化权重矩阵，以匹配融合 dequant+GEMM 内核的精确访问模式。

标准量化权重存储在针对压缩密度优化的布局中。在运行时，将这些位解压缩到矩阵乘法所需的图块布局中意味着每次前向传递时都会跨步内存访问和位移链。每个操作的运行时重新排序开销很小，但会在每个生成的令牌上的每个权重张量上累积。

FLUTE 只支付一次该成本。离线重组重新排列量化权重张量，以便运行时解包不需要重新排序 - 内核按顺序读取并直接解包到具有零步长访问的 GEMM 瓦片中。位操作完全摊销到量化时间，在您准备模型时运行一次。

### 2.查找表向量化

标量表查找（一次处理一个权重元素）导致大量指令吞吐量未实现。 FLUTE 使用 SIMD 内在函数对查找操作进行矢量化，每条指令处理多个权重元素。

这会成比例地减少指令数量并保持 GPU 执行单元更好的饱和度。与第一步中的无跨步布局相结合，反量化路径变得真正轻量级——以指令预算的一小部分接近简单整数缩放和移位的吞吐量。

### 3. 跨共享内存库的查找表重复

在 GPU 共享内存中，多个 warp 同时读取同一内存地址会产生存储体冲突 - 内存系统必须序列化这些请求，从而阻止 warp 并减少占用。在简单的 LUT 实现中，线程块中的所有扭曲共享一个表副本，并且每个权重查找都成为潜在的冲突点。

FLUTE 在共享存储体之间复制查找表，以便每个扭曲从其自己的非冲突存储体中读取。使其实用的关键见解是：在 3 位和 4 位精度下，查找表很小 — 分别有 8 或 16 个条目。在所有可用的共享内存库中复制它的成本极低，只需几百字节，但可以使所有扭曲同时读取，而无需序列化。

### 内核融合：力量倍增器

这三个优化输入到**融合内核**，该内核在单次传递中执行反量化和矩阵乘法。反量化权重张量没有中间物化。解压缩的值直接在 GEMM 块内生成，并立即由矩阵乘法消耗，从而消除了双核方法（反量化 → GEMM）所需的 HBM 往返。

渲染图...

![FLUTE 内核加速与批量大小](https://inference.net/assets/flute-kernel-speedup-vs-batch-BLFnwpOF.png)

*图 1：FLUTE 内核加速与批量大小 — FLUTE W4G128 与 A100、LLaMA-3.1 权重形状上的基线 GEMM 对比。在批处理 ≤ 32 范围内实现 2–4 倍加速，主导自回归 LLM 解码。*

**综合结果：** 与批量大小 ≤ 32、组大小 128 的基线相比，GEMM 内核速度提高了 2-4 倍。这正是主导自回归 LLM 解码的机制：在小批量大小时，内存带宽是瓶颈，而不是算术吞吐量。在这些批量大小下，FLUTE 的优化 LUT 解码路径比任何统一量化内核更快地将权重移动到计算单元中。

FLUTE 如何通过三个步骤实现 2-4 倍更快的内核速度：

- **离线重组** — 在量化时对权重张量重新排序一次；运行时零跨步访问开销
- **LUT 矢量化** — 每个 SIMD 指令处理多个权重元素，最大化指令吞吐量
- **LUT 复制** — 跨共享存储体复制查找表，从而实现并行扭曲访问而不会发生存储体冲突

## FLUTE 基准测试结果：速度、吞吐量和量化质量

单独来看，内核加速是引人注目的，但从业者需要反映真实生产行为的数字。以下是 FLUTE 基准在速度和质量维度上展示的内容。

### 内核级和端到端速度

在 GEMM 内核级别，FLUTE 在批量大小低于 32、组大小为 128 时实现了 **2–4 倍的基线加速**。端到端，在采用 NFL W4G64 量化的 LLaMA-3 上，测试显示，在测试配置中，与未量化的 BF16 基线相比，吞吐量提高了**1.5–2 倍**。

这些收益既反映了内存带宽需求的减少（每个令牌通过权重传输路径移动的字节更少），也反映了与顺序去量化然后相乘方法相比，融合去量化+GEMM 内核的效率。

### 量化质量：WikiText-2 困惑度和 LLM 评估

没有质量的速度对于生产模型来说是不可行的。 NFL W4G64（FLUTE 推荐的配置）的质量故事在所有测试的架构中都很强大。

对于 LLaMA-3.1 推理基准：

- **LLaMA-3.1 8B：** NFL W4G64 与未量化相比仅增加 **0.07 WikiText-2 困惑点**（6.31 与 6.24）
- **LLaMA-3.1 70B：** NFL W4G64 增加 **0.27 WikiText-2 困惑点**（3.09 vs 2.82）
- **Gemma-2 27B：** NFL W4G64 在困惑度方面几乎与 BF16 相匹配 — WikiText-2 PPL 分别为 5.69 与 5.70 — 在 LLM 评估平均准确度上仅存在 1.6 分的差距（74.11 与 75.71 基线）

这些都是非常好的数字。特别是 LLaMA-3.1 8B 结果（0.07 PPL delta）接近测量的本底噪声，并不是有意义的退化。

W3 配置显示出较大的质量差距，但仍然可行 - 特别是在 70B+ 模型大小下，权重分布统计数据更加规则，并且 LUT 编码可以更好地覆盖分布。 8B 处的 W3 是您会看到最显着的质量成本的地方；在小模型尺寸下使用 3 位之前，请仔细测试您的任务评估。

|型号|量化| WikiText-2 PPL ↓ | C4 PPL ↓ | LLM 平均评估 ↑ |与 BF16 PPL Delta | 对比
| --- | --- | --- | --- | --- | --- |
| LLaMA-3.1 8B | BF16（基线）| 6.24 | 6.24 — | — | — |
| LLaMA-3.1 8B | NFL W4G64 | NFL 6.31 | 6.31 — | — | +0.07 |
| LLaMA-3.1 8B | NFL W3G64 | 6.89 | 6.89 — | — | +0.65 |
| LLaMA-3.1 70B | BF16（基线）| 2.82 | 2.82 — | — | — |
| LLaMA-3.1 70B | NFL W4G64 | NFL 3.09 | 3.09 — | — | +0.27 |
| LLaMA-3.1 70B | NFL W3G64 | 3.31 | 3.31 — | — | +0.49 |
|杰玛-2 27B | BF16（基线）| 5.70 | 5.70 — | 75.71 | — |
|杰玛-2 27B | NFL W4G64 | NFL 5.69 | 5.69 — | 74.11 | 74.11 −0.01 |
|杰玛-2 27B | NFL W3G64 | 6.12 | 6.12 — | 72.40 | +0.42 |

*PPL = 困惑度（越低越好）。 LLM Eval Avg = 标准 LM 评估工具任务的平均准确度（越高越好）。 Gemma-2 27B NFL W4G64 实现了与 BF16 基线基本相同的 WikiText-2 PPL。*

![LLaMA-3.1 端到端吞吐量比较](https://inference.net/assets/flute-throughput-comparison-Cu-mxhkX.png)

*图 2：LLaMA-3.1 端到端吞吐量比较 — 单个 A100 80GB 上的令牌/秒，批量大小 1。在 8B 和 70B 模型大小上，FLUTE NFL W4G64 的吞吐量比未量化的 BF16 提高了 1.5–2 倍。*

### 竞争环境

**AWQ** 在 RTX 4090 上的 W4A16 上实现了与 FP16 相比 2.7 倍的吞吐量 — 在优化的硬件实现上实现了强大的性能。但AWQ仅使用均匀量化；它的 3 位质量无法与 FLUTE 的 NFL W3 相媲美，因为它缺乏 LUT 量化所支持的灵活值编码。

**GPTQ** 在 OPT-175B 上以 3 位实现高达 3.25 倍的生成加速 — 令人印象深刻的吞吐量数字。然而，3 位 GPTQ 在 LLaMA 系列模型上显示出明显的困惑度下降，其中 FLUTE 的 NFL W3 由于具有相同的 LUT 灵活性优势而表现得更好。

3 位质量差距是 FLUTE 最明显优于这两种替代方案的地方，特别是在 70B+ 模型尺寸下。在 4 位上，所有三种方法都提供近乎无损的质量，差异主要在于硬件覆盖范围和生态系统支持。

## FLUTE 硬件要求、GPU 支持和已知限制

在开始安装之前，请验证您的硬件和配置是否符合 FLUTE 的要求。 CUDA 内核是形状专用的，并非所有 GPU 和配置组合的行为都相同。

### 支持的 GPU（通过 pip）

pip 分布式轮子针对三个 GPU 系列：

|图形处理器 |点安装 |优化 |笔记|
| --- | --- | --- | --- |
| NVIDIA A100（40GB/80GB）| ✅ | ✅ |全面优化；主要生产目标|
| NVIDIA A6000（48GB）| ✅ | ✅ |全面优化；生产就绪 |
| NVIDIA RTX 4090（24GB）| ✅ | ✅ |避免 W4G256（数值不稳定）|
|英伟达 H100 | ❌ | ❌ |需要源构建；尚未手动调整瓷砖尺寸 |
|其他 NVIDIA GPU | ⚠️ | ⚠️ | v0.4.1 自动调整提供部分实验覆盖 |
| AMD / 苹果芯片 | ❌ | ❌ |不支持 |

H100 需要从源代码构建。即使构建成功，性能也无法达到 A100/RTX 4090 车轮的优化水平，因为 H100 特定的瓷砖尺寸尚未经过手动调整。 v0.4.1 自动调整功能可以生成 H100 图块配置 - 从源代码构建后运行它。

### 输入数据类型

- **torch.float16** — 推荐。所有支持的 GPU 上的最佳吞吐量。除非您有特定原因不这样做，否则请使用此选项。
- **torch.bfloat16** — 支持，但明显比 float16 慢。仅当您的管道出于兼容性原因需要 bfloat16 数字时才使用。

### 位宽度和组大小

|配置|状态 |推荐|
| --- | --- | --- |
| W4G64（4 位，第 64 组）| ✅ 稳定 | **推荐默认** — 最佳质量/速度 |
| W4G128（4 位，128 组）| ✅ 稳定 |与 G64 相比，节省更多内存 |
| W4G32（4 位，第 32 组）| ✅ 稳定 |极品;最高内存开销|
| W4G256（4 位，组 256）| ⚠️ **避免** | A100 上的数值不稳定； RTX 4090 的正确性问题 |
| W3G64（3 位，第 64 组）| ✅ 稳定 |最大压缩；验证 8B 质量 |
| W2（2 位）| ⚠️实验|仅源构建；尚未做好生产准备 |
| torch.float16 输入 | ✅ | **推荐** — 所有支持的 GPU 上的最佳吞吐量 |
| torch.bfloat16 输入 | ✅ |支持，但明显比 float16 慢 |

⚠️ **不要使用 W4G256。** 此配置已记录 A100 上的数值不稳定和 RTX 4090 上的正确性问题。它出现在配置空间中，但对于生产使用并不安全。

**推荐默认值：** W4G64 可获得最佳质量/速度平衡，或者 W4G128（如果您需要节省更多内存）。这些是 FLUTE 基准测试所基于的配置，也是预量化 HuggingFace 模型使用的配置。

### 多 GPU 张量并行

|配置|张量并行 |笔记|
| --- | --- | --- |
|单GPU | 1 |所有型号尺寸（内存允许）|
| LLaMA-3.1 70B | 2–4 个 GPU |推荐用于生产|
| LLaMA-3.1 405B | 4–8 个 GPU |此型号尺寸所需 |

### 形状专业化

FLUTE 的 CUDA 内核分片大小针对 LLaMA-3/3.1 和 Gemma-2 的特定矩阵维度进行了调整。具有不同隐藏尺寸的模型——其他变压器架构、具有修改尺寸的微调变体——可能会达到未经测试的形状。 v0.4.1 自动调整系统可以生成新形状的配置，但它仍处于实验阶段，需要验证。

### CUDA 版本支持

- **CUDA 12.1:** 默认 `pip install flute-kernel` 目标
- **CUDA 11.8：** 可通过备用 PyPI 索引 URL 获取
- **CUDA 12.4：** 可通过备用 PyPI 索引 URL 获取

验证您的 PyTorch 安装目标与您安装的 FLUTE 轮的 CUDA 版本相同。

## 安装 FLUTE：pip、CUDA 版本和源代码构建

FLUTE v0.4.2（2025 年 2 月 18 日发布）是当前的稳定版本。安装需要支持 CUDA 的 PyTorch 以及三个受支持的 CUDA 版本之一。

### pip 安装（推荐）

选择与您的 CUDA 版本匹配的命令：

巴什

```
#!/bin/bash
# FLUTE v0.4.2 Installation
# Choose the command matching your CUDA version.

# CUDA 12.1 (default — recommended for most A100 and RTX 4090 setups)
pip install flute-kernel

# CUDA 11.8
pip install flute-kernel --index-url https://flute-kernel.s3.amazonaws.com/cuda118/index.html

# CUDA 12.4
pip install flute-kernel --index-url https://flute-kernel.s3.amazonaws.com/cuda124/index.html

# Verify installation
python -c "import flute; print('FLUTE version:', flute.__version__)"
# Expected output: FLUTE version: 0.4.2
```

默认 pip 命令针对 CUDA 12.1，是大多数 A100 和 RTX 4090 设置的正确选择。对于 CUDA 11.8 或 12.4，请使用 FLUTE GitHub README 中记录的备用索引 URL — 这些从单独的索引提供预构建的轮子。

**验证您的安装：**

蟒蛇

```
import flute
print(flute.__version__)  # Expected: 0.4.2
```

如果导入失败并出现 CUDA 或 PyTorch 版本不匹配错误，请确认您的 PyTorch 安装目标与 FLUTE 轮的 CUDA 版本相同。不匹配是最常见的安装失败模式。

### 源构建（H100 或 2 位）

对于 H100 GPU 或 2 位量化，请使用 FLUTE GitHub 存储库 (`HanGuo97/flute`) 中的说明从源代码构建。预计编译时间为 15-30 分钟，具体取决于您的构建环境。

在针对 H100 的源构建之后，运行 v0.4.1 自动调整一次：

巴什

```
python -m flute.autotune
```

这会分析您的 GPU 并为您的特定 GPU 和矩阵形状生成缓存的图块配置。分析运行一次并存储结果；后续导入从缓存加载，没有任何开销。

## 如何使用 FLUTE 量化LLM并运行推理

FLUTE 提供了三种不同的路径来在量化模型上运行推理。正确的选择取决于您需要多快开始使用以及您需要对量化参数进行多少控制。

### 路径 1：从 HuggingFace 加载预量化模型（最快启动）

FLUTE 推理的最简单路径：从 HuggingFace Hub 加载预量化的 NFL W4G64 检查点。可用的预量化模型包括：

- LLaMA-3 和 LLaMA-3.1（8B、70B、405B）
- Gemma-2 (9B, 27B)

加载使用 FLUTE 的 HuggingFace 集成，其工作方式类似于标准 `AutoModelForCausalLM.from_pretrained()` 调用：

蟒蛇

```
"""
Load a pre-quantized FLUTE model from HuggingFace Hub.

Available pre-quantized NFL W4G64 checkpoints:
  - squeeze-ai-lab/llama-3-8b-w4-g64-nf-v2
  - squeeze-ai-lab/llama-3-70b-w4-g64-nf-v2
  - squeeze-ai-lab/llama-3.1-8b-w4-g64-nf-v2
  - squeeze-ai-lab/llama-3.1-70b-w4-g64-nf-v2
  - squeeze-ai-lab/gemma-2-9b-w4-g64-nf-v2
  - squeeze-ai-lab/gemma-2-27b-w4-g64-nf-v2
"""

import torch
from transformers import AutoTokenizer
import flute.integrations.huggingface as flute_hf

model_name = "squeeze-ai-lab/llama-3.1-8b-w4-g64-nf-v2"

# Load tokenizer (standard HuggingFace)
tokenizer = AutoTokenizer.from_pretrained(model_name)

# Load FLUTE-quantized model — replaces linear layers with
# FLUTE's fused dequant+GEMM layers automatically
model = flute_hf.from_pretrained(
    model_name,
    device_map="auto",
    torch_dtype=torch.float16,  # float16 recommended; bfloat16 supported but slower
)

# Model is ready for inference — use standard HuggingFace generate() API
prompt = "Explain lookup table quantization in one sentence:"
inputs = tokenizer(prompt, return_tensors="pt").to(model.device)

with torch.no_grad():
    output = model.generate(
        **inputs,
        max_new_tokens=128,
        do_sample=False,
    )

print(tokenizer.decode(output[0], skip_special_tokens=True))
```

`from_pretrained()` 调用处理加载量化权重、用 FLUTE 的融合 dequant+GEMM 层替换标准线性层，并准备用于推理的模型。无需手动操作重量。该模型可立即与 HuggingFace 的 `generate()` API 或任何接受标准 `PreTrainedModel` 的管道一起使用。

这是在提交完整量化管道之前评估 FLUTE 时建议的起点。

### 路径 2：通过 CLI 量化您自己的模型

如果您需要量化自定义或微调检查点、调整量化参数或目标 3 位精度，FLUTE 提供了 CLI 工具：

巴什

```
#!/bin/bash
# Quantize a dense HuggingFace model to FLUTE NFL format using the CLI tool.
# Requires: flute-kernel installed, PyTorch with CUDA, calibration data (optional)

# W4G64 — recommended default (best quality/speed balance)
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-8B \
    --save_directory ./llama-3.1-8b-flute-w4g64 \
    --num_bits 4 \
    --group_size 64

# W4G128 — slightly more memory savings, minimal quality difference vs G64
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-8B \
    --save_directory ./llama-3.1-8b-flute-w4g128 \
    --num_bits 4 \
    --group_size 128

# W3G64 — maximum memory savings; validate quality on your eval set before production
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-70B \
    --save_directory ./llama-3.1-70b-flute-w3g64 \
    --num_bits 3 \
    --group_size 64

# NOTE: Do NOT use --group_size 256 with --num_bits 4 (W4G256).
# W4G256 has documented numerical instability on A100 and correctness
# issues on RTX 4090. Use G64 or G128 instead.
```

关键标志：

- `--num_bits 4` 或 `--num_bits 3` — 3 位需要兼容的硬件，并且最好为 70B+
- `--group_size 64` 或 `--group_size 128` — **避免 256**
- `--save_directory` — 量化检查点将被写入的路径

CLI 量化器使用校准数据学习 NFL 等级。为了获得最佳结果，请提供来自目标域的校准数据 - 学习的尺度适应校准期间看到的权重分布，而不仅仅是训练前的分布。典型的 128-512 个序列校准集就足够了。

量化后，使用路径 1 中的相同 `from_pretrained()` 积分加载生成的检查点。

### 路径 3：通过 vLLM 大规模服务

对于生产 [vLLM 部署](https://inference.net/content/vllm-docker-deployment/)，FLUTE 集成为一流的量化后端。使用单个附加标志启动 FLUTE 量化模型服务器：

巴什

```
#!/bin/bash
# Serve a FLUTE-quantized model via vLLM with OpenAI-compatible REST API.
# Requires: vllm installed (pip install vllm), FLUTE-quantized checkpoint available

# Single GPU — LLaMA-3.1 8B (NFL W4G64)
python -m vllm.entrypoints.openai.api_server \
    --model squeeze-ai-lab/llama-3.1-8b-w4-g64-nf-v2 \
    --quantization flute \
    --dtype float16 \
    --port 8000

# Multi-GPU tensor parallel — LLaMA-3.1 70B (recommended: TP=2 or TP=4)
python -m vllm.entrypoints.openai.api_server \
    --model squeeze-ai-lab/llama-3.1-70b-w4-g64-nf-v2 \
    --quantization flute \
    --dtype float16 \
    --tensor-parallel-size 2 \
    --port 8000

# Multi-GPU tensor parallel — LLaMA-3.1 405B (recommended: TP=4 or TP=8)
python -m vllm.entrypoints.openai.api_server \
    --model squeeze-ai-lab/llama-3.1-405b-w4-g64-nf-v2 \
    --quantization flute \
    --dtype float16 \
    --tensor-parallel-size 4 \
    --port 8000

# Test the running server:
curl http://localhost:8000/v1/completions \
    -H "Content-Type: application/json" \
    -d '{
        "model": "squeeze-ai-lab/llama-3.1-8b-w4-g64-nf-v2",
        "prompt": "FLUTE quantization achieves",
        "max_tokens": 50
    }'
```

`--quantization flute` 标志告诉 vLLM 使用 FLUTE 的融合 dequant+GEMM 内核。生成的服务器公开了完整的 OpenAI 兼容 REST API——客户端无需进行任何更改。您可以将其放入任何现有的 OpenAI API 客户端或路由层中。

对于多 GPU 服务，请与 `--tensor-parallel-size` 配对：

- 70B 型号：`--tensor-parallel-size 2` 或 `4`
- 405B 型号：`--tensor-parallel-size 4` 或 `8`

### 配置快速参考

|使用案例|配置|笔记|
| --- | --- | --- |
|最佳质量/速度平衡| W4G64 NFL |所有型号尺寸的推荐默认值 |
|最大程度节省内存| W3G64 NFL |质量差距较大；在您的评估集上进行验证 |
| 70B+ 制作服务 | W4G64 NFL + TP |启用张量并行以提高吞吐量 |
| H100（实验）| W4G64 来源 |构建后运行自动调整 |

## FLUTE vs AWQ vs GPTQ：您应该使用哪种量化方法？

所有三种方法都是针对仅权重压缩的训练后量化（PTQ）——权重被量化为较低的位宽；激活保留在 float16 中。量化策略、质量概况、硬件覆盖范围和框架支持方面的差异决定了哪一个最适合您的情况。

|尺寸|长笛|预警 | GPTQ |
| --- | --- | --- | --- |
| **量化类型** |基于LUT（灵活的查找表）|统一整数+激活感知缩放|均匀整数+二阶误差修正 |
| **位宽** | 4、3、2（2 位实验）| 4, 3 | 4, 3, 2 |
| **4 位质量** | ✅ 近乎无损 (NFL W4G64) | ✅ 近乎无损| ✅ 近乎无损|
| **3 位质量** | ✅ 强（LUT 匹配体重分布）| ⚠️中等（统一网格限制）| ⚠️ 中等（LLaMA 上 PPL 明显下降）|
| **支持的 GPU** | A100、A6000、RTX 4090（稳定）|广泛（任何通过 AutoAWQ 的 CUDA GPU）|广泛（任何通过 AutoGPTQ 的 CUDA GPU）|
| **H100 支持** | ⚠️ 源代码构建 + 自动调整 | ✅ 是的 | ✅ 是的 |
| **可学习的桌子** | ✅ 是（NFL 格式）| ❌ 否 | ❌ 否 |
| **vLLM 集成** | ✅ --量化笛 | ✅ --量化 awq | ✅ --量化 gptq |
| **HuggingFace 集成** | ✅ 长笛.integrations.huggingface | ✅ AutoAWQ / 变形金刚 | ✅ AutoGPTQ / 变形金刚 |
| **TGI 支持** | ❌ 还没有 | ✅ 是的 | ✅ 是的 |
| **多模式支持** | ❌ 仅限 LLaMA/Gemma 家庭 | ✅ 基于 LLaVA、VILA、CLIP | ✅ 广泛的架构支持 |
| **型号覆盖范围** | LLaMA-3/3.1、Gemma-2（已验证）|非常广泛|极其广泛 |
| **预量化高频模型** | ✅ 适度选择 | ✅ 海量选择 | ✅ 最齐全的选择 |
| **生产成熟度** | ✅ v0.4.2（2025 年 2 月）| ✅ 成熟 | ✅ 非常成熟 |
| **最佳用例** |使用 LLaMA/Gemma 在 A100/RTX4090 上进行 3 位推理 | 4 位的广泛硬件/模型覆盖范围 |最广泛的生态系统，不寻常的架构|

### 核心权衡

**FLUTE** 使用基于 LUT 的量化和可选的学习表 (NFL)。灵活的值编码是其决定性优势：在 3 位时，FLUTE 可以比任何均匀量化方案更准确地表示权重分布。代价是覆盖范围更窄——可在 A100、A6000 和 RTX 4090 上进行生产，仅在 LLaMA-3/3.1 和 Gemma-2 上进行全面验证。

**AWQ（激活感知权重量化）** 使用统一整数量化和激活感知缩放来保护显着权重免受剪切错误的影响。它在非常广泛的硬件范围（实际上是通过 AutoAWQ 的任何 CUDA GPU）上实现了强大的 4 位质量，并支持包括 LLaVA 和 VILA 在内的多模式架构。它的局限性是 3 位质量 - 如果没有灵活的值编码，它无法与 LLaMA 级模型上的 FLUTE NFL W3 相匹配。

**GPTQ** 在量化过程中应用分层二阶误差校正，以最大限度地减少重建误差。它拥有所有量化方法中最广泛的生态系统支持——AutoGPTQ、TGI、vLLM 和数十种推理框架。与 AWQ 一样，它使用统一的整数网格，因此与 FLUTE 的 W3 NFL 相比，3 位 GPTQ 在 LLaMA 系列模型上显示出有意义的困惑度下降。

### 决策指南

**在以下情况下选择 FLUTE：**

- 您需要 3 位量化且质量下降最小
- 您的目标硬件是 A100、A6000 或 RTX 4090
- 您正在运行 LLaMA-3/3.1 或 Gemma-2
- 您正在使用或计划使用 vLLM 进行服务
- 您想要学习或非均匀量化表的灵活性

**在以下情况下选择 AWQ：**

- 广泛的硬件兼容性至关重要（消费类 GPU、混合云 GPU 类型）
- 您需要多模态模型支持（LLaVA、VILA、基于 CLIP 的架构）
- 您想要最大的预量化模型选择
- 4 位质量足以满足您的使用情况（AWQ W4 与 FLUTE W4 相当）

**在以下情况下选择 GPTQ：**

- 您需要最广泛的模型架构支持（LLaMA/Gemma 之外的架构）
- 您正在与具有成熟 GPTQ 支持但有限 FLUTE 支持的框架集成
- 对于计算密集型工作负载，您需要激活量化模式 (W4A8)
- 您正在量化一个不寻常的架构，其中 FLUTE 的形状专用内核尚未经过验证

在 4 位上，所有三种方法都提供近乎无损的质量 - 选择取决于硬件、框架和模型覆盖范围。 **在 3 位上，FLUTE 的 LUT 方法显然更优越。** 这是方法选择真正改变您的生产质量底线的配置空间。

## FLUTE 变更日志：自 EMNLP 2024 以来的关键更新

自 EMNLP 2024 发布以来，FLUTE 一直在积极开发，从 2024 年 10 月到 2025 年 2 月共发布了 6 个值得注意的版本。

**v0.4.2 — 2025 年 2 月 18 日（当前稳定版）** PyTorch 版本兼容性更新；添加了对所有三个 CUDA 版本的预构建 Python 3.9–3.12 轮支持。这是建议通过 pip 安装目标。

**v0.4.1 - 2025 年 2 月 13 日** 引入 **自动调整**：一个分析系统，可为手动调整默认值未涵盖的 GPU 形状生成并缓存优化的图块配置。这是自发布以来最显着的可用性改进 - 这意味着 FLUTE 现在可以在 H100 和自定义模型架构上运行，甚至无需手动调整内核。自动调整运行一次并缓存结果；在生产系统上谨慎使用它，因为性能特征尚未像默认切片大小那样稳定。

**v0.3.0 — 2024 年 12 月 12 日** 在 C++ 级别集成快速 Hadamard 变换，由 BlackSamorez 贡献。这将 FLUTE 与 **HIGGS（Hadamard Incoherence with Grouped Gradients and Scales）** 研究框架联系起来，该框架已在 NAACL 2025 上被接受。Hadamard 变换对权重进行预处理，以减少量化前的分布偏度，从而提高低位宽（尤其是 3 位）的质量。

**v0.2.3 — 2024 年 11 月 18 日** 添加矢量反量化 (`vector_size=2`) 作为支持 HIGGS 集成的基础设施原语。

**v0.1.0 — 2024 年 10 月 5 日** 引入可学习的音阶（NFL 格式）和增强的 HuggingFace `from_pretrained()` 集成 — 这两个功能使 FLUTE 适用于大多数部署场景。

HIGGS 连接值得追踪：v0.3.0 中的 Hadamard 变换 + LUT 量化组合表明 v0.5（预计稳定自动调整）可能会带来进一步的 W3 质量改进以及更广泛的硬件覆盖范围。

## 关于 FLUTE 量化的常见问题

**长笛代表什么？**

FLUTE 代表**灵活查找表引擎**。完整的论文标题为“FLUTE：Fast Matrix Multiplications for Lookup Table-Quantized LLMs”，发表于 EMNLP 2024Findings。该代码可在 `github.com/HanGuo97/flute` 获取。作者：韩国、William Brandon、Radostin Cholakov、Jonathan Ragan-Kelley、Eric P. Xing 和 Yoon Kim。

**FLUTE 是 Google 产品吗？**

不会。尽管有时在搜索结果和报道中显示为“Google FLUTE”，但 FLUTE 是来自 MIT、CMU 和 MIT CSAIL 的学术开源研究 — 不是 Google 产品或项目。主要作者韩国在工作期间在麻省理工学院工作。没有 Google 产品参与。

**FLUTE 可以与 H100 GPU 配合使用吗？**

H100 支持需要从源代码构建 FLUTE。 pip 分布式轮子针对 A100、A6000 和 RTX 4090。即使使用源构建，H100 性能也无法达到优化水平，因为尚未针对 H100 架构手动调整图块尺寸。源构建后，运行 `python -m flute.autotune` 生成 H100 特定的图块配置 - 这部分弥补了差距。

**NFL 和 nf4 量化有什么区别？**

nf4（来自 QLoRA）使用固定的正态浮点量化级别，这些级别经过预先计算，对于正态分布的权重来说在信息理论上是最佳的。这些级别在设计时被冻结。 **NFL（学习正态浮点数，FLUTE）** 从相同的 nf4 级别进行初始化，但随后使用校准数据的直通梯度估计来学习每组尺度。运行时推理机制是相同的（都使用 LUT 查找），但 NFL 的学习尺度适应特定模型中的实际权重分布，恢复固定 nf4 级别无法恢复的质量。

**我可以将 FLUTE 与任何 HuggingFace 模型一起使用吗？**

目前，LLaMA-3/3.1 和 Gemma-2 系列已得到充分验证。 FLUTE 的形状专用内核需要与这些架构的手动调整的图块大小相匹配的矩阵维度配置。其他模型可能适用于 v0.4.1 自动调整，但结果是实验性的 - 在生产中使用之前根据未量化的基线仔细验证。

## FLUTE 量化入门

Google FLUTE 的 LLM 推理快速量化方法解决了量化领域的真正差距。统一整数量化在 4 位领域为实践者提供了良好的服务，但 3 位体系受到等步整数网格精度限制的限制。 FLUTE 基于 LUT 的方法与 NFL 学习的每组尺度相结合，提供近乎无损的 W4 量化和真正有竞争力的 W3 质量 - 2-4 倍的内核加速可直接转化为更高的吞吐量和更低的服务成本。

对于在 A100 或 RTX 4090 硬件上运行 LLaMA-3.1 或 Gemma-2 的团队来说，生产部署的路径很明确：

- **安装** `pip install flute-kernel`（与您的 CUDA 版本匹配）
- **尝试预量化** — 通过 `flute.integrations.huggingface.from_pretrained()` 加载 NFL W4G64 LLaMA-3.1 或 Gemma-2 检查点并运行快速质量评估
- **大规模服务** — 将 `--quantization flute` 添加到您现有的 vLLM 服务器命令中；无需其他更改
- **评估质量** — 将 WikiText-2 困惑度和特定于任务的指标与未量化的基线进行比较； W4G64 NFL 应该表现出最小的退化
- **跟踪开发** — v0.4.1 自动调整和 HIGGS 集成表明硬件覆盖范围和 W3 质量都在提高；观看 v0.5 的存储库

对于使用 FLUTE 优化的量化模型（包括 LLaMA-3.1 和 Gemma-2 变体）进行托管推理，[inference.net](https://inference.net/) 提供生产级 API 访问，而无需自托管量化服务的基础设施开销。

## 参考文献

- 韩国、William Brandon、Radostin Cholakov、Jonathan Ragan-Kelley、Eric P. Xing、Yoon Kim。 “FLUTE：查找表量化 LLM 的快速矩阵乘法。” *EMNLP 2024 年调查结果。* arXiv：2407.10960。
- FLUTE GitHub 存储库 — `HanGuo97/flute`。 [https://github.com/HanGuo97/flute](https://github.com/HanGuo97/flute)
- FLUTE GitHub 版本 — v0.1.0 至 v0.4.2。 [https://github.com/HanGuo97/flute/releases](https://github.com/HanGuo97/flute/releases)
- 蒂姆·德特默斯、阿蒂多罗·帕尼奥尼、阿里·霍尔茨曼、卢克·泽特尔莫耶。 “QLoRA：量化LLM的高效微调。” *NeurIPS 2023。*（NormalFloat4 参考。）
- Ji Lin、Jiaming Tang、Haotian Tang、Shang Yang、Wei-Ming Chen、Wei-Chen Wang、Guangxuan Shaw、Xingyu Dang、Chuang Gan、Song Han。 “AWQ：LLM 压缩和加速的激活感知权重量化。” arXiv：2306.00978。
- Elias Frantar、Saleh Ashkboos、Torsten Hoefler、Dan Alistarh。 “GPTQ：生成预训练 Transformer 的准确训练后量化。” *ICLR 2023。*

## 相关阅读和模型

返回所有文章

文章2026 年 6 月 16 日

最佳数据提取LLM：Schematron HTML 和表格基准

数据提取的最佳 LLM 取决于层。请参阅 Schematron V2 已发布的质量指标和可重复的工具来测试页面上的模型。

文章2025 年 8 月 18 日

提高 AI 效率的 LLM 量化初学者指南

了解 LLM 量化并使 AI 模型更小、更快。我们的初学者指南揭开了这一关键效率技术的神秘面纱。

文章2026 年 1 月 26 日

SGLang：高性能 LLM 推理完整指南

学习 SGLang 从安装到生产的整个过程。涵盖 RadixAttention 架构、vLLM 基准测试、Docker/Kubernetes 部署和故障排除。

文章2025 年 6 月 10 日

什么是 vLLM？主要特点及其如何增强 LLM 推理能力

vLLM 优化推理效率。了解它的优势以及它如何加速大规模人工智能计算。

探索无服务器模型

比较开放权重模型和前沿模型、上下文窗口和每个代币的定价。

推理通行证计划

编码代理和大容量 OpenAI 兼容 API 工作负载的可预测每月访问量。
