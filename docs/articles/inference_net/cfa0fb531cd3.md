---
vendor: inference_net
title: FLUTE：快速查找表量化、基准与 vLLM 配置（非 Google 产品）
original_title: Google FLUTE: Fast LUT Quantization, Benchmarks & vLLM Setup
url: https://inference.net/content/google-flute-fast-quantization-llm-inference
date: 2026-03-27
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 7723e1b1d6d4
---

**FLUTE（Flexible Lookup Table Engine，灵活查找表引擎）** 是 MIT、CMU 和 MIT CSAIL 研究人员在 EMNLP 2024 发表的开源 CUDA 内核库，常被搜索为“Google FLUTE”，但并非 Google 产品。它加速基于查找表（LUT）量化的大语言模型。在自回归解码批量不超过 32 的情况下，原文报告 LLaMA-3 的 GEMM 内核加速 2–4 倍，端到端吞吐提高 1.5–2 倍，而 3-bit 检查点存在可测量的质量权衡。本文介绍内核、LLaMA-3.1 和 Gemma-2 基准、GPU、vLLM 部署以及自托管与无服务器 API 的选择。

## LLM 推理中的内存带宽瓶颈

自回归解码逐 token 生成时，GPU 通常受限于内存带宽，而非计算能力。每个 token 都要从 HBM（高带宽内存）读取完整权重矩阵，处理 KV 缓存中的相应行并将结果写回。小批量下（低于 32），算术强度不足以充分利用张量核心，每次前向都要承担内存带宽开销。

将权重从 16-bit 压缩至 4-bit，可将待搬运数据量降至四分之一，从而降低带宽需求。但不同量化方法的内核对压缩的利用效率不同。

FLUTE 并不把权重压缩到僵化的均匀整数网格，而是在融合反量化与 GEMM 的内核中，通过任意查找表恢复权重。本指南介绍：

- LUT 与均匀整数网格的区别及 3-bit 时的作用。
- 实现 2–4 倍内核速度的三项 CUDA 优化。
- LLaMA-3.1、Gemma-2 的质量指标（WikiText-2 困惑度、LLM Eval）及吞吐。
- 硬件兼容、分组大小的限制（尤其避免 `W4G256`）及 vLLM 设置。

评估 [LLM 部署的量化方法](https://inference.net/content/llm-quantization/)时，FLUTE 可作为 AWQ 或 GPTQ 的候选，尤其在 A100、RTX 4090 运行 3-bit 模型时。

## FLUTE 的特点：查找表量化

FLUTE 是用于加速查找表量化 LLM 推理的开源 CUDA 内核库。与线性整数比例恢复权重不同，它通过任意表映射压缩权重，可在典型推理批量下加速 GEMM，并更灵活地匹配非均匀权重分布。

GPTQ、AWQ、bitsandbytes 等多数方法使用**均匀整数网格**，运行时用线性公式解码：

```text
W ≈ float(Q) · scale + zero_point
```

整数网格简单、硬件友好，但 4-bit 仅 16 级、3-bit 仅 8 级。权重多集中在零附近而非均匀分布，等距网格可能在稀疏尾部分配过多级数。

**查找表量化**允许每个压缩索引映射到小型表中任意数值：

```text
W ≈ table[Q] · scale
```

表可编码任意分布，如正常浮点分布（`nf4`）、标准浮点、整数或学习得到的校准值。它推广了 QLoRA 的 NF4 核心思想：为权重高密度的高斯中心分配更多量化级别。

**3-bit 中级别布局尤为重要。** 3-bit 仅 8 级，4-bit 为 16 级。查找表可实现非均匀级别，但灵活性本身不能证明任务准确率或比其他方法更好，仍应测试实际检查点。

支持的格式：

- 整数：`int2`、`int3`、`int4`。
- 浮点：`fp2`、`fp3`、`fp4`。
- 正态浮点：`nf2`、`nf3`、`nf4`。
- 完全定制或学习得到的表。

主要格式 **NFL（Learned Normal Float，学习型正态浮点）** 从正态浮点级别初始化查找表，再通过校准数据上的直通梯度估计学习各分组比例。已发布 W4、W3 检查点的质量权衡不同，须比较原始测量并测试自身任务。

## CUDA 内核：三项带来 2–4 倍速度的优化

朴素 LUT 反量化反而可能更慢：每次查询增加一次内存间接访问，解包带来指令开销，多个 warp 读取同一共享内存表还可能发生 bank 冲突。FLUTE 将三项优化直接融合到矩阵乘法中。

### 1. 离线重构权重矩阵

在量化时离线重排权重以匹配融合内核的访问顺序。普通打包格式在生成每个 token 时需要跨步访问和连续移位；离线一次调整，使运行时顺序读取并直接解包到 GEMM tile，不必重新进行跨步重排。

### 2. 查找表向量化

逐元素标量查询未充分使用 GPU 指令吞吐。FLUTE 使用 SIMD 内建指令，一次处理多个权重元素，减少指令数量并利用执行单元。

### 3. 跨共享内存 bank 复制查找表

多个 warp 同时访问共享内存可能序列化。3-bit、4-bit 查找表仅 8、16 个条目，复制到不同共享内存 bank 只需几百字节 SRAM，使并行读取避免相应冲突。

### 内核融合

上述优化组合为一次完成反量化和矩阵乘法的融合内核。恢复的数值直接在 GEMM tile 中消费，而非在 HBM 中形成中间 FP16 权重张量。

![FLUTE 内核加速与批量关系](https://inference.net/assets/flute-kernel-speedup-vs-batch-BLFnwpOF.png)

*图 1：A100、LLaMA-3.1 权重形状下，FLUTE W4G128 与基线 GEMM 对比，批量 ≤32 时内核加速 2–4 倍。*

三步总结：离线重构权重避免运行时跨步读取，SIMD 向量化减少查询指令，在共享内存 bank 中复制小型 LUT 避免冲突。

## FLUTE 基准：速度、吞吐、量化质量

### 内核和端到端速度

组大小 128、批量不超过 32 时，原文报告 GEMM 内核比基线快 2–4 倍。在 LLaMA-3 的 NFL W4G64 上，端到端吞吐比未量化 BF16 基线提高 1.5–2 倍。

### 量化质量：WikiText-2 困惑度及 LLM Eval

NFL W4G64 在受测架构上保持了较好的准确率：

- LLaMA-3.1 8B：WikiText-2 困惑度较未量化基线低 0.07（6.24 与 6.31）。
- LLaMA-3.1 70B：困惑度增加 0.27（3.09 与 2.82）。
- Gemma-2 27B：困惑度接近 BF16（5.69 与 5.70），LLM Eval 平均准确率相差 1.6 个百分点（74.11 与 75.71）。

[上游模型库](https://github.com/HanGuo97/flute#model-zoo)的 W3 结果显示更大的质量差距：LLaMA-3.1 8B 困惑度增加 0.92、平均准确率下降 4.09 个百分点，70B 分别增加 1.47、下降 2.80 个百分点。应针对自己的任务验证 W3，而非假设接近无损。已发布检查点使用训练数据多于论文中的检查点，不应混用两者成绩。

| 模型 | 量化 | WikiText-2 PPL（越低越好） | C4 PPL | LLM Eval 平均（越高越好） | 相对未量化 PPL 差值 |
| --- | --- | --- | --- | --- | --- |
| LLaMA-3.1 8B | 未量化基线 | 6.31 | 9.60 | 69.75 | 基线 |
| LLaMA-3.1 8B | NFL W4G64 | 6.24 | 10.06 | 69.13 | -0.07 |
| LLaMA-3.1 8B | NFL W3G64 | 7.23 | 11.83 | 65.66 | +0.92 |
| LLaMA-3.1 70B | 未量化基线 | 2.82 | 7.18 | 75.45 | 基线 |
| LLaMA-3.1 70B | NFL W4G64 | 3.09 | 7.53 | 74.84 | +0.27 |
| LLaMA-3.1 70B | NFL W3G64 | 4.29 | 8.91 | 72.65 | +1.47 |
| Gemma-2 27B | 未量化基线 | 5.70 | 8.98 | 75.71 | 基线 |
| Gemma-2 27B | NFL W4G64 | 5.69 | 9.31 | 74.11 | -0.01 |

*上游模型库的数据；没有发布 Gemma-2 27B 的 W3 结果。PPL 为困惑度，LLM Eval 为 PIQA、ARC-E、ARC-C、HellaSwag、WinoGrande 的平均准确率。*

![LLaMA-3.1 端到端吞吐量对比](https://inference.net/assets/flute-throughput-comparison-Cu-mxhkX.png)

*图 2：原文 LLaMA-3.1 在 A100 80GB、批量 1 的吞吐比较，NFL W4G64 相对 BF16 的加速约 1.5–2 倍。图注涉及的硬件配置按原文保留，实际大模型基线须确认显存及部署方式。*

### 与其他方法的关系

- AWQ 报告在 RTX 4090 的 W4A16 上比 FP16 吞吐高 2.7 倍，支持广泛 CUDA GPU。
- GPTQ 报告在 OPT-175B 的 3-bit 上生成速度最高提升 3.25 倍，框架支持较广。

硬件与模型生态支持不同。上方质量表是 FLUTE 检查点与未量化基线的对照，并非匹配 AWQ、GPTQ 的同条件比较，不能得出跨方法质量优势。

## 硬件要求、GPU 支持及限制

CUDA 内核按形状专门优化，安装前须确认 GPU 与配置支持。

### pip 支持的 GPU

| GPU | pip 安装 | 已优化 | 备注 |
| --- | --- | --- | --- |
| NVIDIA A100（40GB/80GB） | 是 | 是 | 主要生产目标，已优化 |
| NVIDIA A6000（48GB） | 是 | 是 | 已优化 |
| NVIDIA RTX 4090（24GB） | 是 | 是 | 避免 W4G256，数值不稳定 |
| NVIDIA H100 | 否 | 否 | 需源码构建，暂无手调 tile |
| 其他 NVIDIA GPU | 实验性 | 实验性 | 源码构建与提前调优（`flute.tune`） |
| AMD / Apple Silicon | 否 | 否 | 不支持 |

H100 需源码构建，除非运行提前调优流程（`TuneTask`、`tune_tasks_legacy`），生成内核代码并重建，否则表现可能落后于经过手调的 A100、RTX 4090。

### 输入数据类型

- `torch.float16`（推荐）：受支持 GPU 吞吐表现最佳。
- `torch.bfloat16`：支持，但相对 float16 较慢，在数值兼容性要求时使用。

### 位宽及组大小

| 配置 | 状态 | 建议 |
| --- | --- | --- |
| W4G64（4-bit，组 64） | 稳定 | 推荐默认，平衡质量与速度 |
| W4G128（4-bit，组 128） | 稳定 | 相比 G64 稍节省内存 |
| W4G32（4-bit，组 32） | 稳定 | 质量较高但内存开销较高 |
| W4G256（4-bit，组 256） | 避免 | A100 数值不稳定，RTX 4090 正确性问题 |
| W3G64（3-bit，组 64） | 稳定 | 更大压缩，按模型规模验证质量 |
| W2（2-bit） | 实验性 | 仅源码构建，不适合生产 |

**避免 W4G256。** 优先 W4G64 或 W4G128。

### 多 GPU 张量并行

| 配置 | 张量并行 | 备注 |
| --- | --- | --- |
| 单 GPU | 1 | 显存允许时可运行对应模型 |
| LLaMA-3.1 70B | 2–4 GPU | 推荐生产配置 |
| LLaMA-3.1 405B | 4–8 GPU | 原文给出的估计配置，须核算显存 |

### 形状专用优化与 CUDA

手调 tile 目标是 LLaMA-3/3.1 和 Gemma-2 矩阵形状。其他隐藏维度需实验性提前调优（`flute.tune`）和验证。预编译 wheel 面向 CUDA 12.1（默认）、11.8 和 12.4，需与 PyTorch CUDA 版本匹配。

## 安装 FLUTE：pip、CUDA 与源码

原文列出的稳定版为 FLUTE v0.4.2（2025-02-18 发布），具体版本以当前上游发布为准。

### pip 安装（推荐）

```bash
#!/bin/bash
# FLUTE v0.4.2 Installation
# Choose the command matching your CUDA version.

# CUDA 12.1 (default, recommended for most A100 and RTX 4090 setups)
pip install flute-kernel

# CUDA 11.8
pip install flute-kernel -i https://flute-ai.github.io/whl/cu118

# CUDA 12.4
pip install flute-kernel -i https://flute-ai.github.io/whl/cu124

# Verify installation
python -c "import flute; print('FLUTE version:', flute.__version__)"
# Expected output: FLUTE version: 0.4.2
```

### H100 或自定义形状的源码构建与提前调优

H100、2-bit 或未列出形状请按上游 [扩展到新模型](https://github.com/HanGuo97/flute#extending-to-new-models-experimental)指南，在 `HanGuo97/flute` 中：

1. 启用 `flute/csrc/` 原始内核模板，从源码构建（`pip install -e . --no-build-isolation`）。
2. 用 `flute.tune` 针对 GPU 的 SM 数及目标形状提前调优：

```python
import torch
from flute.tune import TuneTask, tune_tasks_legacy

tasks = [
    TuneTask(
        M=1,
        N=1024,
        K=4096,
        num_bits=4,
        group_size=64,
        num_sms=132,  # example SM count for H100 SXM
        dtype=torch.float16,
        device=torch.device("cuda:0"),
    ),
]

tune_tasks_legacy(tasks)
```

3. 使用 `flute/data/` 调优产物调用 `bash scripts/codegen_tuned.sh` 生成分发代码，恢复原始模板编辑，并重新构建。

## 如何量化 LLM 并使用 FLUTE 推理

### 方式 1：加载 HuggingFace 预量化模型

官方预量化检查点发布在 HuggingFace Hub 的 `radi-cho` 下。LLaMA-3/3.1 8B、70B 及 Gemma-2 9B、27B 的 `main` 分支为 NFL W4G64；LLaMA-3.1 405B NF 检查点需要 `revision="nf_w4g64"`。

仅对发布 W3 分支的检查点传 `revision="nfl_w3g64"`：LLaMA-3/3.1 8B、70B 与 [Gemma-2 9B](https://huggingface.co/radi-cho/gemma-2-9b-FLUTE/tree/nfl_w3g64)。Gemma-2 27B 只发布 4-bit main（[仓库分支](https://huggingface.co/api/models/radi-cho/gemma-2-27b-FLUTE/refs)），不要传 W3。选择前核查仓库的实际分支。

```python
"""
Load a pre-quantized FLUTE model from HuggingFace Hub.

Official pre-quantized checkpoints (NFL W4G64 on main unless noted):
  - radi-cho/Meta-Llama-3-8B-FLUTE
  - radi-cho/Meta-Llama-3-70B-FLUTE
  - radi-cho/Meta-Llama-3.1-8B-FLUTE
  - radi-cho/Meta-Llama-3.1-70B-FLUTE
  - radi-cho/Meta-Llama-3.1-405B-FLUTE (NF W4G64; requires revision="nf_w4g64")
  - radi-cho/gemma-2-9b-FLUTE
  - radi-cho/gemma-2-27b-FLUTE (W4 only; no nfl_w3g64 branch)
"""

import torch
from transformers import AutoTokenizer
import flute.integrations.huggingface as flute_hf

model_name = "radi-cho/Meta-Llama-3.1-8B-FLUTE"

tokenizer = AutoTokenizer.from_pretrained(model_name)

# Automatically replaces linear layers with FLUTE's fused dequant+GEMM layers
model = flute_hf.from_pretrained(
    model_name,
    device_map="auto",
    torch_dtype=torch.float16,  # float16 recommended; bfloat16 is slower
)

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

### 方式 2：自行量化（简单 NF CLI 与学习型 NFL）

简单正态浮点（NF）量化不学习比例、无需校准语料，直接用 `flute.integrations.base` CLI：

```bash
#!/bin/bash
# Simple Normal Float (NF) quantization via the FLUTE CLI.

# NF W4G64 (recommended default: best quality/speed balance)
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-8B \
    --save_directory ./llama-3.1-8b-flute-nf-w4g64 \
    --num_bits 4 \
    --group_size 64 \
    --example_batch_size 1

# NF W4G128 (slightly more memory savings, minimal quality difference vs G64)
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-8B \
    --save_directory ./llama-3.1-8b-flute-nf-w4g128 \
    --num_bits 4 \
    --group_size 128 \
    --example_batch_size 1

# NF W3G64 (maximum memory savings; validate quality on your eval set first)
python -m flute.integrations.base \
    --pretrained_model_name_or_path meta-llama/Meta-Llama-3.1-70B \
    --save_directory ./llama-3.1-70b-flute-nf-w3g64 \
    --num_bits 3 \
    --group_size 64 \
    --example_batch_size 1

# NOTE: Do NOT use --group_size 256 with --num_bits 4 (W4G256).
```

主要参数：

- `--num_bits 4` 或 `--num_bits 3`：3-bit 进一步减少权重显存，需按规模验证质量。
- `--group_size 64` 或 `--group_size 128`：避免 256。
- `--example_batch_size 1`：FLUTE v0.4.2 打包时传给 `prepare_model_flute` 的必需批大小。
- `--save_directory`：量化模型输出路径。

使用校准数据产生学习型正态浮点（NFL）权重：先调用 `flute.integrations.learnable.learn_scales(...)`，再调用 `flute.integrations.base.prepare_model_flute(...)`：

```python
import flute.integrations.base
import flute.integrations.learnable

# 1. Learn per-group NFL scales on your calibration corpus
flute.integrations.learnable.learn_scales(
    model=model,
    tokenizer=tokenizer,
    num_bits=4,
    group_size=64,
    custom_corpora=list_of_corpora,
    samples=num_samples,
)

# 2. Pack the model into FLUTE's fused runtime layers
flute.integrations.base.prepare_model_flute(
    name="model.model.layers",
    module=model.model.layers,
    num_bits=4,
    group_size=64,
    example_batch_size=1,
    fake=False,
)
```

### 方式 3：通过 vLLM 提供服务

生产 [vLLM 部署](https://inference.net/content/vllm-docker-deployment/)时，通过 `python -m flute.integrations.vllm` 启动 OpenAI 服务，使 FLUTE 在 vLLM 解析 `--quantization flute` 前注册 `QUANTIZATION_METHODS["flute"]`：

```bash
#!/bin/bash
# Serve a FLUTE-quantized model via vLLM with an OpenAI-compatible REST API.

# Single GPU: LLaMA-3.1 8B (NFL W4G64)
python -m flute.integrations.vllm vllm.entrypoints.openai.api_server \
    --model radi-cho/Meta-Llama-3.1-8B-FLUTE \
    --quantization flute \
    --dtype float16 \
    --port 8000

# Multi-GPU tensor parallel: LLaMA-3.1 70B (TP=2 or TP=4)
python -m flute.integrations.vllm vllm.entrypoints.openai.api_server \
    --model radi-cho/Meta-Llama-3.1-70B-FLUTE \
    --quantization flute \
    --dtype float16 \
    --tensor-parallel-size 2 \
    --port 8000

# Multi-GPU tensor parallel: LLaMA-3.1 405B (requires --revision nf_w4g64, TP=4 or TP=8)
python -m flute.integrations.vllm vllm.entrypoints.openai.api_server \
    --model radi-cho/Meta-Llama-3.1-405B-FLUTE \
    --revision nf_w4g64 \
    --quantization flute \
    --dtype float16 \
    --tensor-parallel-size 4 \
    --port 8000

# Test the running server:
curl http://localhost:8000/v1/completions \
    -H "Content-Type: application/json" \
    -d '{
        "model": "radi-cho/Meta-Llama-3.1-8B-FLUTE",
        "prompt": "FLUTE quantization achieves",
        "max_tokens": 50
    }'
```

### 配置速查

| 场景 | 配置 | 备注 |
| --- | --- | --- |
| 质量与速度平衡 | W4G64 NFL | 推荐默认 |
| 最大显存节省 | W3G64 NFL | 质量差距更大，需评估 |
| 70B 以上生产服务 | W4G64 NFL + TP | 张量并行 |
| H100（实验性） | 源码 W4G64 | `TuneTask` / `tune_tasks_legacy` 调优、运行 `codegen_tuned.sh` 后重建 |

## FLUTE、AWQ、GPTQ 如何选择？

三者均进行训练后仅权重量化（权重低位宽、激活 `float16`）；可按位宽、GPU 系列、架构选型。

| 维度 | FLUTE | AWQ | GPTQ |
| --- | --- | --- | --- |
| 量化类型 | LUT 灵活查找表 | 均匀整数 + 激活感知缩放 | 均匀整数 + 二阶误差修正 |
| 位宽 | 4、3、2（2-bit 实验） | 4、3 | 4、3、2 |
| 质量验证 | 参见 NFL W4G64/W3G64 并评估自有任务 | 匹配模型与任务比较 | 匹配模型与任务比较 |
| GPU | A100、A6000、RTX 4090 | 广（AutoAWQ 支持多数 CUDA GPU） | 广（AutoGPTQ 支持多数 CUDA GPU） |
| H100 | 源码构建 + AOT 调优（`flute.tune`） | 是 | 是 |
| 可学习表 | NFL | 否 | 否 |
| vLLM | `python -m flute.integrations.vllm` + `--quantization flute` | `--quantization awq` | `--quantization gptq` |
| HuggingFace | `flute.integrations.huggingface` | AutoAWQ / transformers | AutoGPTQ / transformers |
| TGI | 列出时暂无 | 是 | 是 |
| 多模态 | LLaMA / Gemma 系列 | LLaVA、VILA、CLIP 系 | 广泛架构 |
| 模型覆盖 | LLaMA-3/3.1、Gemma-2 已验证 | 广泛 | 广泛 |
| 最适合 | A100/RTX 4090 上 LLaMA/Gemma 3-bit | 广泛硬件及模型的 4-bit | 多种生态与特殊架构 |

### 选择指南

- 在 A100、A6000 或 RTX 4090 上用 vLLM 跑 LLaMA-3/3.1、Gemma-2，且任务评估接受质量权衡，可选择 FLUTE。
- 需要广泛 CUDA 兼容、多模态架构或 4-bit 预量化目录，考虑 AWQ。
- 需要特殊架构、TGI 或 W4A8 激活量化模式，考虑 GPTQ。

## EMNLP 2024 后的关键版本

- v0.4.2（2025-02-18）：PyTorch 兼容优化，Python 3.9–3.12 预编译 wheel（CUDA 11.8、12.1、12.4）。
- v0.4.1（2025-02-13）：自动调优，为非默认 GPU 和形状剖析并缓存 tile 配置，支持实验性的 H100 和自定义架构。
- v0.3.0（2024-12-12）：集成 C++ 快速 Hadamard 变换，与 HIGGS（NAACL 2025）连接以减小低位宽量化前的分布偏斜。
- v0.2.3（2024-11-18）：添加向量反量化（`vector_size=2`）支持 HIGGS。
- v0.1.0（2024-10-05）：引入学习比例 NFL 和 HuggingFace `from_pretrained()` 集成。

## 常见问题

### FLUTE 是什么？是 Google 产品吗？

FLUTE 是 Flexible Lookup Table Engine，开源研究项目，并非 Google 产品。CUDA 内核加速通过 LUT 反量化的矩阵乘法。

### 何时选 FLUTE 而不是 AWQ、GPTQ？

需要 3-bit 压缩，且检查点与 GPU 匹配支持形状时可测试。使用相同提示词比较端到端延迟、吞吐及准确率再切换。

### 哪些 GPU 可无源码构建使用？

上游列出 A100、A6000、RTX 4090 的预编译 wheel；H100 需要源码构建，尚未优化。

### 从哪个分组大小开始？

W4G64，即 4-bit 权重、组大小 64。避免 W4G256，某些 A100 与 RTX 4090 配置存在数值或正确性问题。

### 通过 API 使用开放权重模型必须部署 FLUTE 吗？

不必。FLUTE 适用于自行运行兼容检查点。托管检查点已满足要求时，可调用 OpenAI 兼容 API，不需构建 CUDA 或校准权重。

## 自托管量化与开放权重无服务器推理

已经拥有 A100、RTX 4090，持续提供 LLaMA-3.1 或 Gemma-2 服务并需要提高单卡吞吐时，自托管 FLUTE 的 3-bit 或 4-bit 压缩有价值。

若不想管理 CUDA 构建、校准数据及 GPU 集群，可通过 [Inference.net 无服务器 API](https://inference.net/models/)调用开放权重模型；符合条件的托管模型默认[零数据保留](https://inference.net/zero-data-retention/)。

| 模型和定价 | API 模型 ID | 上下文 |
| --- | --- | --- |
| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) | `deepseek-v4.1-flash-1017` | 1M |
| [Gemma 3 27B IT](https://inference.net/models/gemma-3-27b-it/) | `gemma-3-27b-it` | 131K |
| [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) | `glm-5.3-flash` | 1M |
| [Llama 3.3 70B Instruct](https://inference.net/models/llama-3-3-70b-instruct/) | `llama-3.3-70b-instruct` | 131K |

在 [Inference.net 基准](https://inference.net/benchmarks/)检查真实延迟、吞吐，或使用 [LLM 价格计算器](https://inference.net/tools/llm-pricing-calculator/)比较 GPU 租金与按 token 花费。

## 参考文献

1. Han Guo, William Brandon, Radostin Cholakov, Jonathan Ragan-Kelley, Eric P. Xing, Yoon Kim. 《FLUTE: Fast Matrix Multiplications for Lookup Table-Quantized LLMs》. *EMNLP 2024 Findings*. arXiv:2407.10960.
2. FLUTE GitHub 仓库（`HanGuo97/flute`）：[https://github.com/HanGuo97/flute](https://github.com/HanGuo97/flute)
3. FLUTE GitHub Releases（v0.1.0–v0.4.2）：[https://github.com/HanGuo97/flute/releases](https://github.com/HanGuo97/flute/releases)
4. Tim Dettmers, Artidoro Pagnoni, Ari Holtzman, Luke Zettlemoyer. 《QLoRA: Efficient Finetuning of Quantized LLMs》. *NeurIPS 2023*（NormalFloat4）。
5. Ji Lin, Jiaming Tang, Haotian Tang, Shang Yang, Wei-Ming Chen, Wei-Chen Wang, Guangxuan Xiao, Xingyu Dang, Chuang Gan, Song Han. 《AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration》. arXiv:2306.00978.
6. Elias Frantar, Saleh Ashkboos, Torsten Hoefler, Dan Alistarh. 《GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers》. *ICLR 2023*.

## 延伸阅读

- [LLM 量化指南](https://inference.net/content/llm-quantization/)
- [LLM 推理优化：延迟、吞吐与成本](https://inference.net/content/llm-inference-optimization/)
- [LLM 服务指南](https://inference.net/content/llm-serving-guide/)
- [vLLM Docker 部署指南](https://inference.net/content/vllm-docker-deployment/)
- [实时 LLM 速度与 TTFT 基准](https://inference.net/benchmarks/)
