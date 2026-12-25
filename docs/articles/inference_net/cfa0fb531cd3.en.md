---
vendor: inference_net
title: Google FLUTE: Fast LUT Quantization, Benchmarks & vLLM Setup
original_title: Google FLUTE: Fast LUT Quantization, Benchmarks & vLLM Setup
url: https://inference.net/content/google-flute-fast-quantization-llm-inference
date: 2026-03-27
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 978cc3a84437
---

**FLUTE (Flexible Lookup Table Engine)**, often searched as "Google FLUTE", is an open-source CUDA kernel library from MIT, CMU, and MIT CSAIL researchers (published at EMNLP 2024) that accelerates lookup-table (LUT) quantized LLMs. At autoregressive decoding batch sizes of 32 or fewer, FLUTE delivers **2-4x faster GEMM kernels** and **1.5-2x higher end-to-end throughput** on LLaMA-3 with a measurable quality tradeoff for its 3-bit checkpoints. This guide covers how FLUTE's CUDA kernels work, full LLaMA-3.1 and Gemma-2 benchmarks, supported GPUs, vLLM deployment flags, and when calling a serverless open-weight API beats maintaining custom quantized kernels.

## The Memory Bandwidth Bottleneck Slowing Your LLM Inference

During autoregressive decoding (the token-by-token generation loop that every LLM uses), the GPU is rarely compute-bound. It is memory-bandwidth-bound. Each generated token requires loading the full weight matrix from HBM (high-bandwidth memory) into the compute units, processing a single row of the KV cache, and writing the result back. At small batch sizes (under 32), arithmetic intensity is too low to saturate the tensor cores, so you pay the bandwidth tax on every forward pass.

This is why weight quantization matters so much for production LLM serving. Compressing weights from 16-bit to 4-bit cuts the data moved by 4x, sharply reducing memory bandwidth demand. Not all quantization methods exploit that compression equally well at the kernel level.

Instead of compressing weights into rigid uniform integer grids, FLUTE decodes weights through arbitrary lookup tables inside a fused dequant+GEMM kernel. In this guide you will learn:

- How LUT quantization differs from uniform integer quantization, and why the gap is largest at 3-bit
- The three CUDA kernel optimizations behind FLUTE's 2-4x speed advantage
- Benchmark numbers for quality (WikiText-2 perplexity, LLM Eval) and throughput across LLaMA-3.1 and Gemma-2
- Hardware compatibility, group-size warnings (including why to avoid `W4G256`), and vLLM setup commands

If you are evaluating quantization methods for an [LLM deployment pipeline](https://inference.net/content/llm-quantization/), FLUTE's LUT-based approach is a strong alternative to AWQ and GPTQ, especially at 3-bit and on A100 or RTX 4090 hardware.

## What Makes FLUTE Different: Lookup Table Quantization Explained

**FLUTE (Flexible Lookup Table Engine)** is an open-source CUDA kernel library for accelerating inference on lookup-table-quantized LLMs. Rather than decoding weights with a linear integer scale, FLUTE maps compressed weights through arbitrary lookup tables, enabling 2-4x faster GEMM operations at typical inference batch sizes while matching non-uniform neural weight distributions more accurately than uniform integer grids.

Most quantization methods (GPTQ, AWQ, bitsandbytes) use **uniform integer quantization**: weights map to evenly spaced integer grids and decode at runtime using a linear formula:

```text
W ≈ float(Q) · scale + zero_point
```

The integer grid is simple and hardware-friendly, but it is rigid. At 4-bit, you get 16 evenly spaced levels; at 3-bit, only 8. Because neural network weight distributions are concentrated near zero rather than uniform, equal-step grids waste levels in sparse tails while crowding the high-density center.

**Lookup-table (LUT) quantization** removes that constraint. Each compressed index maps to an arbitrary value stored in a small table:

```text
W ≈ table[Q] · scale
```

The table can encode *any* distribution: normal float (`nf4`), standard floating-point, integer, or learned calibration values. This generalizes the insight behind QLoRA's NF4 format (which places more quantization levels in the dense Gaussian center of the weight distribution) to arbitrary distributions and learned tables.

**Why the level placement matters at 3-bit:** Three-bit quantization has only 8 levels, versus 16 at 4-bit. A lookup table allows non-uniform level placement, but that flexibility alone does not establish task accuracy or superiority over another method; benchmark the resulting checkpoint.

**FLUTE's supported quantization formats** span the full LUT space:

- **Integer:** `int2`, `int3`, `int4`
- **Floating-point:** `fp2`, `fp3`, `fp4`
- **Normal-float:** `nf2`, `nf3`, `nf4`
- **Fully custom (learned) tables**

The flagship format is **NFL (Learned Normal Float)**: it initializes the lookup table from normal-float quantization levels, then learns per-group scales via straight-through gradient estimation on calibration data. The published W4 (4-bit) and W3 (3-bit) checkpoints have different quality tradeoffs; compare the sourced measurements below and evaluate your target tasks.

## Inside FLUTE's CUDA Kernel: Three Optimizations That Deliver 2-4x Speed

Naive LUT-based dequantization is *slower* than uniform decoding. Every table lookup adds a memory indirection, bit-unpacking adds instruction overhead, and warps reading the same shared-memory table trigger bank conflicts that serialize execution.

FLUTE eliminates those overheads with three CUDA kernel optimizations fused directly into the matrix multiply.

### 1. Offline Weight Matrix Restructuring

Before inference begins, FLUTE restructures the quantized weight matrix **offline** (once, at quantization time) to match the exact memory access pattern of the fused dequant+GEMM kernel. Standard packed formats force strided accesses and bit-shift chains on every generated token. Paying the layout transformation once offline lets the runtime kernel read sequentially and unpack directly into GEMM tiles with zero strided reordering.

### 2. Lookup Table Vectorization

Scalar table lookups (one weight element at a time) leave GPU instruction throughput underutilized. FLUTE vectorizes lookups with SIMD intrinsics to process multiple weight elements per instruction, cutting instruction count proportionally and keeping execution units saturated.

### 3. Lookup Table Duplication Across Shared Memory Banks

When multiple warps read the same shared-memory address simultaneously, GPU shared-memory bank conflicts serialize access and stall warps. Because a 3-bit or 4-bit lookup table contains only 8 or 16 entries, FLUTE duplicates the tiny table across shared-memory banks (costing only a few hundred bytes of SRAM) so every warp reads in parallel with zero bank conflicts.

### Kernel Fusion: The Force Multiplier

These three optimizations feed a **fused dequant+GEMM kernel** that performs dequantization and matrix multiplication in a single pass. Decompressed values are consumed directly inside the GEMM tile without ever materializing an intermediate FP16 weight tensor in HBM.

![FLUTE Kernel Speedup vs. Batch Size](https://inference.net/assets/flute-kernel-speedup-vs-batch-BLFnwpOF.png)

*Figure 1: FLUTE Kernel Speedup vs. Batch Size (FLUTE W4G128 vs. baseline GEMM on A100, LLaMA-3.1 weight shapes), showing 2-4x speedup in the batch ≤ 32 regime that dominates autoregressive decoding.*

**How FLUTE achieves 2-4x faster kernel speed in three steps:**

1. **Offline restructuring:** Reorder quantized weight tensors once at quantization time for stride-free runtime reads.
2. **LUT vectorization:** Process multiple weight elements per SIMD instruction to reduce instruction overhead.
3. **LUT duplication:** Replicate the 8- or 16-entry table across shared memory banks to eliminate warp bank conflicts.

## FLUTE Benchmark Results: Speed, Throughput, and Quantization Quality

### Kernel-Level and End-to-End Speed

At the GEMM kernel level, FLUTE achieves **2-4x speedup over baseline** at batch sizes ≤ 32 with group size 128. End-to-end on LLaMA-3 with NFL W4G64 quantization, benchmarks show **1.5-2x throughput improvement** over unquantized BF16 baselines.

### Quantization Quality: WikiText-2 Perplexity and LLM Eval

NFL W4G64 (FLUTE's recommended configuration) preserves strong accuracy across tested architectures:

- **LLaMA-3.1 8B:** NFL W4G64 reduces WikiText-2 perplexity by **0.07 points** relative to the unquantized baseline (6.24 vs. 6.31).
- **LLaMA-3.1 70B:** NFL W4G64 adds **0.27 WikiText-2 perplexity points** (3.09 vs. 2.82).
- **Gemma-2 27B:** NFL W4G64 matches BF16 on WikiText-2 perplexity (5.69 vs. 5.70) with a 1.6-point difference in LLM Eval average accuracy (74.11 vs. 75.71).

The [upstream model zoo](https://github.com/HanGuo97/flute#model-zoo) reports larger quality deltas for W3: LLaMA-3.1 8B increases WikiText-2 perplexity by 0.92 points and loses 4.09 percentage points of LLM Eval average accuracy; 70B increases perplexity by 1.47 points and loses 2.80 percentage points. Validate W3 against your task-specific test suite at either size rather than assuming it is near-lossless. These released checkpoints use more training data than the paper's checkpoints, so their results should not be mixed.

| Model | Quantization | WikiText-2 PPL (lower is better) | C4 PPL | LLM Eval Avg (higher is better) | vs. Unquantized PPL Delta |
| --- | --- | --- | --- | --- | --- |
| LLaMA-3.1 8B | Unquantized (baseline) | 6.31 | 9.60 | 69.75 | Baseline |
| LLaMA-3.1 8B | NFL W4G64 | 6.24 | 10.06 | 69.13 | -0.07 |
| LLaMA-3.1 8B | NFL W3G64 | 7.23 | 11.83 | 65.66 | +0.92 |
| LLaMA-3.1 70B | Unquantized (baseline) | 2.82 | 7.18 | 75.45 | Baseline |
| LLaMA-3.1 70B | NFL W4G64 | 3.09 | 7.53 | 74.84 | +0.27 |
| LLaMA-3.1 70B | NFL W3G64 | 4.29 | 8.91 | 72.65 | +1.47 |
| Gemma-2 27B | Unquantized (baseline) | 5.70 | 8.98 | 75.71 | Baseline |
| Gemma-2 27B | NFL W4G64 | 5.69 | 9.31 | 74.11 | -0.01 |

*Values are from the upstream model zoo; no Gemma-2 27B W3 result is published there. PPL = perplexity (lower is better). LLM Eval Avg = average accuracy across PIQA, ARC-E, ARC-C, HellaSwag, and WinoGrande (higher is better).*

![LLaMA-3.1 End-to-End Throughput Comparison](https://inference.net/assets/flute-throughput-comparison-Cu-mxhkX.png)

*Figure 2: LLaMA-3.1 End-to-End Throughput Comparison (tokens/second on a single A100 80GB, batch size 1). FLUTE NFL W4G64 delivers 1.5-2x throughput improvement over unquantized BF16 across both 8B and 70B sizes.*

### Competitive Context

- **AWQ** reports 2.7x throughput vs. FP16 at W4A16 on RTX 4090 with broad CUDA GPU support.
- **GPTQ** reports up to 3.25x generation speedup at 3-bit on OPT-175B and has broad framework support.

GPU and model ecosystem support differ across these methods. The quality table above compares FLUTE checkpoints with unquantized baselines, not matched AWQ or GPTQ runs; it does not establish a cross-method quality advantage at either bit width.

## FLUTE Hardware Requirements, GPU Support, and Known Limitations

Because FLUTE's CUDA kernels are shape-specialized, confirm GPU and configuration support before installing.

### Supported GPUs (via pip)

| GPU | pip Install | Optimized | Notes |
| --- | --- | --- | --- |
| NVIDIA A100 (40GB / 80GB) | Yes | Yes | Fully optimized; primary production target |
| NVIDIA A6000 (48GB) | Yes | Yes | Fully optimized; production-ready |
| NVIDIA RTX 4090 (24GB) | Yes | Yes | Avoid W4G256 (numerical instability) |
| NVIDIA H100 | No | No | Source build required; no hand-tuned tile sizes yet |
| Other NVIDIA GPUs | Experimental | Experimental | Requires source build + ahead-of-time tuning (`flute.tune`) |
| AMD / Apple Silicon | No | No | Not supported |

H100 GPUs require building from source. Even after compiling, performance trails the hand-tuned A100 and RTX 4090 wheels unless you run FLUTE's ahead-of-time kernel tuning workflow (`TuneTask` and `tune_tasks_legacy`) followed by kernel code generation and a rebuild.

### Input Data Types

- **`torch.float16` (Recommended):** Best throughput across all supported GPUs.
- **`torch.bfloat16`:** Supported, but measurably slower than `float16`. Use only when required for numerical compatibility.

### Bit Widths and Group Sizes

| Configuration | Status | Recommendation |
| --- | --- | --- |
| W4G64 (4-bit, group 64) | Stable | **Recommended default:** best quality/speed balance |
| W4G128 (4-bit, group 128) | Stable | Slightly more memory savings vs. G64 |
| W4G32 (4-bit, group 32) | Stable | Highest quality; highest memory overhead |
| W4G256 (4-bit, group 256) | **Avoid** | Documented numerical instability on A100; correctness issues on RTX 4090 |
| W3G64 (3-bit, group 64) | Stable | Maximum practical compression; validate quality at every model size |
| W2 (2-bit) | Experimental | Source build only; not production-ready |

**Do not use W4G256.** It has documented numerical instability on A100 and correctness issues on RTX 4090. Stick with **W4G64** (default) or **W4G128**.

### Multi-GPU Tensor Parallelism

| Configuration | Tensor Parallel | Notes |
| --- | --- | --- |
| Single GPU | 1 | All model sizes (memory permitting) |
| LLaMA-3.1 70B | 2-4 GPUs | Recommended for production |
| LLaMA-3.1 405B | 4-8 GPUs | Required at this model size |

### Shape Specialization and CUDA Versions

FLUTE's hand-tuned tile sizes target the matrix shapes of LLaMA-3/3.1 and Gemma-2. Other transformer hidden dimensions require FLUTE's experimental ahead-of-time tuning workflow (`flute.tune`) and careful validation. Pre-built wheels target **CUDA 12.1** (default), **CUDA 11.8**, and **CUDA 12.4**; ensure your PyTorch CUDA version matches the FLUTE wheel.

## Installing FLUTE: pip, CUDA Versions, and Source Build

FLUTE v0.4.2 (released February 18, 2025) is the current stable release.

### pip Install (Recommended)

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

### Source Build and Ahead-of-Time Tuning (H100 or Custom Shapes)

For H100 GPUs, 2-bit quantization, or unlisted matrix shapes, follow upstream's [Extending to New Models](https://github.com/HanGuo97/flute#extending-to-new-models-experimental) workflow in `HanGuo97/flute`:

1. Enable the raw kernel templates in `flute/csrc/` and build from source (`pip install -e . --no-build-isolation`).
2. Run ahead-of-time tuning for your GPU's SM count and target matrix shapes using `flute.tune`:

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

3. Generate dispatch code from the saved tuning artifacts in `flute/data/` with `bash scripts/codegen_tuned.sh`, reset the raw template edits, and rebuild (`pip install -e . --no-build-isolation`).

## How to Quantize LLMs with FLUTE and Run Inference

### Path 1: Load a Pre-Quantized Model from HuggingFace (Fastest Start)

Official pre-quantized checkpoints are published under `radi-cho` on HuggingFace Hub. LLaMA-3/3.1 8B and 70B and Gemma-2 9B and 27B use NFL W4G64 on `main`; the LLaMA-3.1 405B NF checkpoint requires `revision="nf_w4g64"`.

Pass `revision="nfl_w3g64"` only for checkpoints that publish that branch: LLaMA-3/3.1 8B and 70B, plus [Gemma-2 9B](https://huggingface.co/radi-cho/gemma-2-9b-FLUTE/tree/nfl_w3g64). Gemma-2 27B publishes only the 4-bit `main` branch ([repository refs](https://huggingface.co/api/models/radi-cho/gemma-2-27b-FLUTE/refs)); do not pass the W3 revision for that checkpoint. Check each repository's branches before selecting a revision:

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

### Path 2: Quantize Your Own Model (Simple NF CLI vs. Learned NFL)

For **Simple Normal Float (NF) quantization** (unlearned normal-float scales, no calibration corpus required), run the `flute.integrations.base` CLI directly:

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

Key flags:

- `--num_bits 4` or `--num_bits 3`: 3-bit reduces weight memory further; validate task quality at every model size.
- `--group_size 64` or `--group_size 128`: avoid `256`.
- `--example_batch_size 1`: required batch size passed to `prepare_model_flute` when packing weights in FLUTE v0.4.2.
- `--save_directory`: output path for the quantized checkpoint.

To produce **Learned Normal Float (NFL)** weights with calibration data, run `flute.integrations.learnable.learn_scales(...)` before calling `flute.integrations.base.prepare_model_flute(...)`:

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

### Path 3: Serve at Scale with vLLM

For production [vLLM deployment](https://inference.net/content/vllm-docker-deployment/), launch the OpenAI server through `python -m flute.integrations.vllm` so FLUTE registers `QUANTIZATION_METHODS["flute"]` before vLLM parses `--quantization flute`:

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

### Configuration Quick Reference

| Use Case | Config | Notes |
| --- | --- | --- |
| Best quality/speed balance | W4G64 NFL | Recommended default for all model sizes |
| Maximum memory savings | W3G64 NFL | Larger quality gap; validate on your eval set |
| 70B+ production serving | W4G64 NFL + TP | Enable tensor parallelism for throughput |
| H100 (experimental) | W4G64 from source | Tune with `TuneTask` / `tune_tasks_legacy`, run `codegen_tuned.sh`, rebuild |

## FLUTE vs. AWQ vs. GPTQ: Which Quantization Method Should You Use?

All three methods perform post-training weight-only quantization (weights compressed to lower bit widths, activations kept in `float16`). Choose based on bit width, GPU family, and model architecture:

| Dimension | FLUTE | AWQ | GPTQ |
| --- | --- | --- | --- |
| **Quantization type** | LUT-based (flexible lookup tables) | Uniform integer + activation-aware scaling | Uniform integer + second-order error correction |
| **Bit widths** | 4, 3, 2 (2-bit experimental) | 4, 3 | 4, 3, 2 |
| **Quality validation** | See sourced NFL W4G64/W3G64 results above; evaluate your tasks | Evaluate matched model and task benchmarks | Evaluate matched model and task benchmarks |
| **Supported GPUs** | A100, A6000, RTX 4090 (stable) | Broad (most CUDA GPUs via AutoAWQ) | Broad (most CUDA GPUs via AutoGPTQ) |
| **H100 support** | Source build + AOT tuning (`flute.tune`) | Yes | Yes |
| **Learnable tables** | Yes (NFL format) | No | No |
| **vLLM integration** | `python -m flute.integrations.vllm` + `--quantization flute` | `--quantization awq` | `--quantization gptq` |
| **HuggingFace integration** | `flute.integrations.huggingface` | AutoAWQ / transformers | AutoGPTQ / transformers |
| **TGI support** | Not yet | Yes | Yes |
| **Multi-modal support** | LLaMA / Gemma families only | LLaVA, VILA, CLIP-based | Broad architecture support |
| **Model coverage** | LLaMA-3/3.1, Gemma-2 (validated) | Very broad | Extremely broad |
| **Best use case** | 3-bit inference on A100/RTX 4090 with LLaMA/Gemma | Broad hardware/model coverage at 4-bit | Widest ecosystem and unusual architectures |

### Decision Guide

- **Choose FLUTE** when you want LUT-based 3-bit or 4-bit quantization on A100, A6000, or RTX 4090 hardware running LLaMA-3/3.1 or Gemma-2 inside vLLM, and your task evaluations accept the checkpoint's quality tradeoff.
- **Choose AWQ** when you need broad CUDA GPU compatibility, multi-modal architectures, or the largest pre-quantized 4-bit catalog.
- **Choose GPTQ** when you run unusual model architectures, need TGI support, or require W4A8 activation quantization modes.

## FLUTE Changelog: Key Updates Since EMNLP 2024

- **v0.4.2 (February 18, 2025, current stable):** PyTorch compatibility update and pre-built Python 3.9-3.12 wheels across CUDA 11.8, 12.1, and 12.4.
- **v0.4.1 (February 13, 2025):** Added **auto-tune**, profiling and caching tile configurations for GPUs and shapes outside the hand-tuned defaults (enabling experimental H100 and custom architecture support).
- **v0.3.0 (December 12, 2024):** Integrated the C++ fast Hadamard transform connecting FLUTE to the **HIGGS** framework (NAACL 2025) to reduce weight distribution skewness before low-bit quantization.
- **v0.2.3 (November 18, 2024):** Added vector dequantization (`vector_size=2`) supporting HIGGS integration.
- **v0.1.0 (October 5, 2024):** Introduced learnable scales (NFL format) and HuggingFace `from_pretrained()` integration.

## Frequently Asked Questions

### What is FLUTE quantization and is it a Google product?

FLUTE stands for Flexible Lookup Table Engine. It is an open-source research project, not a Google product. Its CUDA kernels accelerate matrix multiplication for models whose compressed weights decode through lookup tables.

### When should I choose FLUTE over AWQ or GPTQ?

Test FLUTE if you need 3-bit weight compression and your checkpoint and GPU match its supported shapes. Compare end-to-end latency, throughput, and accuracy against AWQ or GPTQ on the same prompts before switching.

### Which GPUs can run FLUTE without building from source?

The project lists prebuilt wheel support for NVIDIA A100, A6000, and RTX 4090. H100 support requires a source build and is listed as unoptimized.

### Which FLUTE group size should I start with?

Start with W4G64, which uses 4-bit weights and groups of 64. Avoid W4G256 because the project documents numerical instability or correctness issues for some A100 and RTX 4090 configurations.

### Do I need to run FLUTE to use open-weight models through an API?

No. FLUTE is for running compatible checkpoints yourself. If a hosted checkpoint meets your requirements, you can call it through the Inference.net OpenAI-compatible API without building CUDA kernels or calibrating weights.

## Self-Hosted Quantization vs. Serverless Open-Weight Inference

Self-hosting FLUTE on your own A100 or RTX 4090 nodes makes sense when you already own GPU capacity, serve LLaMA-3.1 or Gemma-2 continuously, and want maximum throughput per card via 3-bit or 4-bit compression.

If you would rather skip custom CUDA builds, calibration datasets, and GPU fleet management, you can call open-weight models directly through [Inference.net's serverless API](https://inference.net/models/) with [Zero Data Retention](https://inference.net/zero-data-retention/) enabled by default:

| Model and pricing | API Model ID | Context |
| --- | --- | --- |
| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) | `deepseek-v4.1-flash-1017` | 1M |
| [Gemma 3 27B IT](https://inference.net/models/gemma-3-27b-it/) | `gemma-3-27b-it` | 131K |
| [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) | `glm-5.3-flash` | 1M |
| [Llama 3.3 70B Instruct](https://inference.net/models/llama-3-3-70b-instruct/) | `llama-3.3-70b-instruct` | 131K |

Check live production latency and throughput at [Inference.net Benchmarks](https://inference.net/benchmarks/) or compare self-hosted GPU rental against per-token API spend using the [LLM Pricing Calculator](https://inference.net/tools/llm-pricing-calculator/).

## References

1. Han Guo, William Brandon, Radostin Cholakov, Jonathan Ragan-Kelley, Eric P. Xing, Yoon Kim. "FLUTE: Fast Matrix Multiplications for Lookup Table-Quantized LLMs." *EMNLP 2024 Findings.* arXiv:2407.10960.
2. FLUTE GitHub Repository (`HanGuo97/flute`): [https://github.com/HanGuo97/flute](https://github.com/HanGuo97/flute)
3. FLUTE GitHub Releases (v0.1.0 through v0.4.2): [https://github.com/HanGuo97/flute/releases](https://github.com/HanGuo97/flute/releases)
4. Tim Dettmers, Artidoro Pagnoni, Ari Holtzman, Luke Zettlemoyer. "QLoRA: Efficient Finetuning of Quantized LLMs." *NeurIPS 2023.* (NormalFloat4 reference.)
5. Ji Lin, Jiaming Tang, Haotian Tang, Shang Yang, Wei-Ming Chen, Wei-Chen Wang, Guangxuan Xiao, Xingyu Dang, Chuang Gan, Song Han. "AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration." arXiv:2306.00978.
6. Elias Frantar, Saleh Ashkboos, Torsten Hoefler, Dan Alistarh. "GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers." *ICLR 2023.*

## Related Reading

- [LLM Quantization Guide](https://inference.net/content/llm-quantization/)
- [LLM Inference Optimization: Latency, Throughput & Cost Guide](https://inference.net/content/llm-inference-optimization/)
- [LLM Serving Guide](https://inference.net/content/llm-serving-guide/)
- [vLLM Docker Deployment Guide](https://inference.net/content/vllm-docker-deployment/)
- [Live LLM Speed and TTFT Benchmarks](https://inference.net/benchmarks/)
