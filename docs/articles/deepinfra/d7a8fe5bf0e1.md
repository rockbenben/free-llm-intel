---
vendor: deepinfra
title: DeepSeek V4.1 Flash 1017 API 基准测试：速度、延迟与成本
original_title: DeepSeek V4.1 Flash 1017 API Benchmarks: Speed, Latency & Cost
url: https://deepinfra.com/blog/deepseek-v4-1-flash-api-benchmarks
date: 2026-09-30
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 8c7253524461
---

![DeepSeek V4.1 Flash 1017 API 基准测试：速度、延迟与成本](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/11/deepseek-v4-1-flash-api-benchmarks-1017-header.png)

*2026 年 11 月更新，适用于 DeepSeek-V4.1-Flash-1017。*

## DeepSeek V4.1 Flash 1017（推理，最高强度）API 评测摘要

| 指标 | 数值 | 说明 |
| --- | --- | --- |
| DeepInfra 价格 | $0.098 输入 / $0.294 输出 / $0.003 缓存输入，每百万 token (优惠 51%；标价 $0.20 / $0.60 / $0.006) | 当时促销价下，Artificial Analysis 实测最低的输入、输出及混合价格 |
| DeepInfra 混合价格 (7:2:1) | $0.05 每百万 token | 次低: Wafer $0.08 |
| 每个 Intelligence Index 任务成本 | $0.19（DeepInfra） | Artificial Analysis 实测最低；DeepSeek 官方 API 为 $0.60 |
| 错误率（DeepInfra） | 0.0% | Artificial Analysis 测量窗口内 |
| 智能水平 | 33 (Artificial Analysis Intelligence Index v5.0.1) | 同规模 29 个开放权重模型中第 2；同类中位数 23 |
| 输出速度 | 87.4–877.2 t/s 各端点 | 122.4 t/s（DeepInfra） |
| 首个答案 token 耗时 | 7.92–91.49 s 各端点 | 60.00 s（DeepInfra） |
| 输出长度 | 完整运行 Intelligence Index 使用 1.74 亿输出 token | 同类中位数 1.04 亿 |
| 上下文窗口 | 1,048,576 tokens | 约 1500 页 A4；DeepInfra 最大输出 393,216 token |
| 模态 | 文本和图像输入；文本输出 |  |
| 开放权重 / 许可证 | MIT | 允许商业使用 |
| 模型规模 | 5520 亿参数 MoE 主干；预填充激活 80 亿，解码激活 160 亿 | 与 9 月版相同 |
| 发布时间 | 2026 年 10 月 17 日（1017 更新） | 原 V4.1 Flash：2026 年 9 月 10 日 |
| 测试的 API 提供商 | 19 家提供商的 23 个端点 | Artificial Analysis, 采集于 2026-11-17 |

*价格截至 2026-11-17。Artificial Analysis 的 DeepSeek V4.1 Flash 1017（Max）数据采集于 2026-11-17。*

DeepSeek-V4.1-Flash-1017 是 DeepSeek 在 10 月对 V4.1 Flash 的更新。DeepSeek 称这是一次小版本更新，在推理、编程、智能体任务和视觉基准方面带来显著改善，同时缩短任务执行时间和输出长度，是性能与成本的帕累托改进。架构及权重布局没有改变，提升来自训练。DeepSeek 自身的 API 已用 `deepseek-flash` 模型名提供 1017，旧的 V4-Flash 名称也会路由至该版本。

DeepInfra 已提供 1017 版本。本指南介绍此次改动、模型的独立基准分数，以及 23 个受测端点在价格、单任务成本、速度与延迟上的差异。

## 模型概览

[DeepSeek-V4.1-Flash-1017](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017) 是多模态混合专家模型，拥有 5520 亿参数主干和 100 万 token 上下文窗口。支持文本与图像输入，输出文本。

它采用 DeepSeek 的因果编码器-解码器设计：20 层因果编码器后接 20 层解码器，处理输入时激活 80 亿参数，生成输出时激活 160 亿参数。

### 主要特点

- **当时促销价下，Artificial Analysis 实测最低价格：** DeepInfra 每百万 token 输入 $0.098、输出 $0.294；每个 Intelligence Index 任务成本最低（$0.19）。
- **低于 DeepSeek 自身的非高峰价：** DeepInfra 的促销输入及输出价格全天低于 DeepSeek 非高峰价（$0.15 / $0.60）。
- **较高的独立评测得分：** Artificial Analysis Intelligence Index v5.0.1 上得分 33，同规模 29 个开放权重模型中排名第二。
- **100 万 token 上下文，** DeepInfra 上最大输出 393,216 token。
- **原生多模态输入：** 通过 DeepSeek 的 ViT 视觉编码器实现。
- **高效的内存使用：** 稀疏 CSA2 注意力结合 FP4 KV 缓存，将全局 KV 缓存降至每 token 约 890 字节，约为 DeepSeek V4 Flash 的四分之一。
- **开放权重采用 MIT 许可证。**

## 1017 有哪些改进

DeepSeek 的 1017 模型卡将其与 9 月版和其他前沿模型比较。下表数据均由厂商报告，并使用最高推理强度。

| 基准测试 | V4.1 Flash 1017 | V4.1 Flash（9 月版） | Kimi K3 | GLM-5.3 | GPT-5.6 Sol | Opus 5 |
| --- | --- | --- | --- | --- | --- | --- |
| HLE （无工具） | 42.6 | 36.8 | 43.5 | 42.0† | 44.5 | 56.3 |
| Terminal-Bench 4.0 | 42.3 | 31.2 | 12.6 | 37.9 | 39.9 | 51.8 |
| DeepSWE v1.1 | **77.0** | 74.2 | 67.5 | 66.9 | 73.0 | 74.0 |
| ProgramBench | 29.1 | 20.3 | 17.5 | 19.0 | 23.0 | 37.0 |
| NL2Repo-Bench | 68.2 | 65.4 | 58.0 | 58.0 | 56.8 | 75.3 |
| Automation-Bench v1.0.6 | **60.5** | 54.8 | 46.7 | 48.8 | 45.8 | 50.3 |
| Agents’ Last Exam | **35.4** | 31.8 | 27.6 | 28.5 | 26.7 | 28.6 |
| Apex Bench v1.1 | **72.1** | 64.6 | 47.8 | 56.6 | 54.3 | 65.8 |
| Chartography （有工具） | 83.0 | 78.9 | 68.1 | — | 79.9 | 84.0 |
| BabyVision （有工具） | 92.5 | 89.6 | 85.7 | — | 88.9 | 94.1 |
| ZeroBench-main （有工具） | 51.0 | 49.0 | 41.0 | — | 53.0 | 52.0 |

*† HLE 仅文本子集。来源：[DeepSeek-V4.1-Flash-1017 模型卡](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017)。*

1017 在每一项指标上均高于 9 月版。最大提升来自 Terminal-Bench 4.0（+11.1，31.2 → 42.3），其次是 ProgramBench（+8.8）和 Apex Bench（+7.5）；最小提升为 ZeroBench（+2.0）。它在 DeepSWE、Automation-Bench、Agents’ Last Exam 和 Apex Bench 上取得表中最高分。Opus 5 在 HLE、Terminal-Bench 4.0、ProgramBench、NL2Repo、Chartography 和 BabyVision 领先，GPT-5.6 Sol 则在 ZeroBench 领先。

## 推理能力

### 推理强度

DeepSeek 原生提供 1 至 100 的连续推理强度，公布的结果使用最高强度。DeepInfra 的 `reasoning_effort` 是字符串：`none`、`minimal`、`low`、`medium`、`high`、`xhigh` 或 `max`；`"none"` 关闭推理。Artificial Analysis 在最高强度下测试该模型。

### 智能水平

DeepSeek V4.1 Flash 1017（Max）在 [Artificial Analysis Intelligence Index v5.0.1](https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017) 上得分 33，在同规模 29 个开放权重模型中排名第二（同类中位数 23），仅 Kimi K3.1 Pro（46）领先。早期指数版本采用不同量表，其分数不能直接比较。

在 LiveBench 2.0（2026 年 11 月 6 日的榜单）上，1017 在编程得分 80.4，长周期智能体任务 38.8，推理能力 89.1，数据分析 79.5。

## 性能指标

### 速度

23 个端点的输出速度为每秒 87.4 至 877.2 token。最快的是高级档：Baseten（FAST）为 877.2 t/s，LithosAI（ULTRA CHAT）为 855.4 t/s。常见 $0.30 / $1.20 价位中，DigitalOcean（271.2 t/s）及 Parasail（232.4 t/s）领先；在较低价位，Bitdeer AI 以 $0.144 / $0.576 达到 352.8 t/s。

### 延迟

由于模型在回答前先推理，首个答案 token 耗时比首 token 耗时更重要。各端点的首 token 耗时范围为 0.40 至 2.54 秒，而首个答案 token 耗时为 7.92 秒（LithosAI ULTRA CHAT）至 91.49 秒。

### Token 用量

模型的输出较长：Artificial Analysis 完整运行 Intelligence Index 共使用 1.74 亿输出 token，同类中位数为 1.04 亿。DeepSeek 称 1017 相比 9 月版缩短了输出，但未给出具体幅度。推理 token 按输出计费，因此输出价格决定了大部分成本。

## 成本

### DeepInfra 定价

| 档位 | 输入 / 百万 token | 输出 / 百万 token | 缓存输入 / 百万 token |
| --- | --- | --- | --- |
| 标准档，促销价（优惠 51%） | **$0.098** | **$0.294** | **$0.003** |
| 标准档，标价 | $0.20 | $0.60 | $0.006 |
| [Flex](https://deepinfra.com/blog/flex-service-tier) (0.8×, 基于促销价) | $0.0784 | $0.2352 | $0.0024 |
| Priority (1.5×, 基于促销价) | $0.147 | $0.441 | $0.0044 |

*价格截至 2026-11-17。促销未公布结束日；长期预算请按标价计算。*

Flex 需要通过 `"service_tier": "flex"` 主动选择：请求最多等待容量 10 分钟，之后返回 HTTP 429，被拒绝的请求不计费。按 Artificial Analysis 7:2:1 的权重计算，Flex 混合价约每百万 token $0.04（作者计算）。

### DeepSeek 官方 API

DeepSeek 的 `deepseek-flash`（已升级至 1017）按时段定价：

|  | DeepInfra（促销价） | DeepSeek 高峰价 | DeepSeek 非高峰价 |
| --- | --- | --- | --- |
| 输入 | **$0.098** | $0.30 | $0.15 |
| 缓存输入 | $0.003 | $0.006 | $0.003 |
| 输出 | **$0.294** | $1.20 | $0.60 |

高峰时段为周一至周五 UTC 01:00–04:00、06:00–10:00，中国公共节假日除外（[DeepSeek 定价](https://api-docs.deepseek.com/quick_start/pricing)）。DeepInfra 当时的促销输出单价比 DeepSeek 非高峰价低 51%，比高峰价低 75.5%。生成 1 亿输出 token，在 DeepInfra 上需 $29.40，在 DeepSeek 非高峰需 $60、高峰需 $120。

### 缓存成本

DeepInfra 每百万缓存输入 token 收费 $0.003，比输入单价低 97%。跨智能体步骤复用系统提示词或工具定义，费用仅为等长度全新提示词的一小部分，这也是 Artificial Analysis 缓存密集型智能体负载的单任务成本较低的原因。

### 单任务成本

Artificial Analysis 的 Intelligence Index 工作负载上，DeepInfra **每任务 $0.19**，为 23 个端点中最低。其后是 GMI（$0.30）、Wafer（$0.38）及 LithosAI（$0.39）；DeepSeek 官方 API 为 $0.60。

## 开放性

DeepSeek 于 2026 年 9 月 10 日发布 V4.1 Flash，10 月 17 日发布 1017 更新，两者均采用 MIT 许可证。权重已发布至 [Hugging Face](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017)，允许商业使用、修改和再分发（适用许可证条款）。

## API 提供商

### 可用的提供商

Artificial Analysis 对 19 家提供商的 23 个端点进行 1017 基准测试。OpenRouter 列出超过 35 家提供商。

### API 提供商基准测试

价格按每百万 token 计。混合价格采用 Artificial Analysis 缓存命中、输入及输出的 7:2:1 权重。

| 提供商（端点） | 输入 | 输出 | 混合价（7:2:1） | 每个 Index 任务成本 | 错误率 | 输出速度（t/s） | 首个答案 token 耗时（秒） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **DeepInfra** | **$0.098** | **$0.294** | **$0.05** | **$0.19** | **0.0%** | 122.4 | 60.00 |
| Wafer | $0.13 | $0.50 | $0.08 | $0.38 | 4.1% | 167.7 | 44.21 |
| Bitdeer AI | $0.144 | $0.576 | $0.09 | $1.03 | 0.0% | 352.8 | 22.55 |
| LithosAI | $0.15 | $0.60 | $0.09 | $0.39 | 0.0% | 205.5 | 32.47 |
| SiliconFlow | $0.15 | $0.60 | $0.09 | $0.83 | 0.0% | 87.4 | 91.49 |
| GMI | $0.18 | $0.72 | $0.11 | $0.30 | 17.6% | 197.4 | 31.73 |
| PrimaLabs | $0.24 | $0.96 | $0.15 | $0.56 | 4.5% | 207.2 | 36.09 |
| Makora | $0.15 | $1.20 | $0.15 | $1.24 | 0.0% | 258.7 | 33.08 |
| LithosAI (FAST) | $0.25 | $1.00 | $0.15 | $0.65 | 0.0% | 303.0 | 21.91 |
| Modal | $0.25 | $1.00 | $0.15 | $0.57 | 0.0% | 185.1 | 41.75 |
| Modular | $0.17 | $1.20 | $0.17 | $0.84 | 0.0% | 305.6 | 22.86 |
| DigitalOcean | $0.30 | $1.20 | $0.18 | $0.45 | 0.0% | 271.2 | 31.26 |
| Parasail | $0.30 | $1.20 | $0.18 | $0.52 | 0.0% | 232.4 | 34.48 |
| Novita | $0.30 | $1.20 | $0.18 | $0.52 | 0.0% | 146.8 | 51.63 |
| DeepSeek (第一方，高峰价) | $0.30 | $1.20 | $0.18 | $0.60 | 0.0% | 178.1 | 40.43 |
| CoreWeave | $0.30 | $1.20 | $0.18 | $2.37 | 2.0% | 253.1 | 30.26 |
| Baseten | $0.30 | $1.20 | $0.18 | $1.98 | 1.0% | 168.0 | 40.85 |
| Nebius | $0.30 | $1.20 | $0.18 | $3.27 | 0.0% | 113.9 | 67.75 |
| LithosAI (ULTRA CHAT) | $0.35 | $1.40 | $0.21 | $0.90 | 0.0% | 855.4 | 7.92 |
| LithosAI (ULTRA) | $0.35 | $1.40 | $0.21 | $0.90 | 0.0% | 345.8 | 22.29 |
| Inco (FAST) | $0.60 | $2.40 | $0.37 | $6.36 | 0.0% | 489.4 | 17.19 |
| Baseten (FAST) | $0.60 | $2.40 | $0.37 | $2.32 | 0.0% | 877.2 | 8.12 |
| Scaleway | $0.70 | $2.09 | $0.45 | $14.54 | 3.7% | 215.5 | 47.08 |

*来源：[Artificial Analysis 提供商页面](https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017/providers)，DeepSeek V4.1 Flash 1017（Max），采集于 2026-11-17。Artificial Analysis 的 Performance v3 方法对单请求及多轮智能体工作负载取平均；单任务成本反映各端点实测缓存命中率及价格。DeepInfra 的数字采用当时促销价，数字会随时间变化。*

在当时促销价下，DeepInfra 的输入、输出及混合价格为 23 个端点中最低，单任务成本最低，实测错误率 0%。若产品重视响应速度，可测试常见 $0.30 / $1.20 价位的 DigitalOcean 或 Parasail，或 $0.144 / $0.576 的 Bitdeer AI；批处理、智能体及对成本敏感的任务会受益于 DeepInfra 更低的 token 单价。

### 提供商对照表

| 特性 | DeepInfra | DeepSeek (第一方) | DigitalOcean | Parasail | Bitdeer AI |
| --- | --- | --- | --- | --- | --- |
| 输入 / 输出（每百万 token） | $0.098 / $0.294 （促销价） | $0.30 / $1.20 高峰价; $0.15 / $0.60 非高峰价 | $0.30 / $1.20 | $0.30 / $1.20 | $0.144 / $0.576 |
| 缓存输入（每百万 token） | $0.003 | $0.006 高峰价; $0.003 非高峰价 | $0.006 | $0.006 | $0.003 |
| 每个 Index 任务成本 | $0.19 | $0.60 | $0.45 | $0.52 | $1.03 |
| 错误率 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| 输出速度 | 122.4 t/s | 178.1 t/s | 271.2 t/s | 232.4 t/s | 352.8 t/s |
| 首 token 耗时 | 0.97 s | 1.27 s | 0.67 s | 0.90 s | 1.17 s |
| 首个答案 token 耗时 | 60.00 s | 40.43 s | 31.26 s | 34.48 s | 22.55 s |

DeepInfra 以 FP8 精度提供模型，支持完整的 1,048,576 token 上下文及最大 393,216 token 输出；若未设置 `max_tokens`，默认值为剩余上下文与 65,536 中的较小值。DeepSeek 建议困难任务的生成预算至少为 256K token，因此应显式设置 `max_tokens`。DeepInfra 支持 JSON 模式、结构化输出、工具调用、图像输入及零数据保留，接口兼容 OpenAI：

```
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DEEPINFRA_API_KEY"],
    base_url="https://api.deepinfra.com/v1/openai",
)

response = client.chat.completions.create(
    model="deepseek-ai/DeepSeek-V4.1-Flash-1017",
    messages=[{"role": "user", "content": "Refactor this function and explain the change."}],
    temperature=1.0,
    top_p=0.95,
    max_tokens=65536,
    extra_body={
        "reasoning_effort": "high",
        "service_tier": "flex",  # remove for standard tier
    },
)
print(response.choices[0].message.content)
```

端点为 `https://api.deepinfra.com/v1/openai/chat/completions`，认证头为 `Authorization: Bearer $DEEPINFRA_API_KEY`。完整参数见 [API 页面](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017/api)。

## 自托管要求

Hugging Face 上的 1017 检查点约有 7630 亿参数，包括 1960 亿参数的 Engram 记忆。每参数按 8 位估算，仅权重就需要约 760 GB，尚未计入 KV 缓存及激活值（作者估算），因此自托管需要多 GPU 服务器。

## 综合建议

DeepSeek V4.1 Flash 1017 的 Intelligence Index 同类排名第二，同时 token 单价较低。按当时促销价格，DeepInfra 是 Artificial Analysis 所测提供商中运行该模型成本最低的方式。

适合：

- 长上下文智能体和编程工作负载
- 批处理及评测，特别是 Flex 档
- 复用大量缓存提示词的 RAG 流程
- 混合图像与文本的多模态应用
- 对成本敏感且输出量大的部署

以下情况可考虑其他方案：

- 首个答案的等待时间决定产品体验（见上述速度选项）。
- 需要尽可能短的输出：模型在最高强度下输出较长，可以适当降低 `reasoning_effort`。
- 希望基准表现与生产表现一致：采用前，应使用自己的真实提示词组合实测。

## 结论

DeepSeek-V4.1-Flash-1017 在架构不变的前提下改善了 DeepSeek 基准表中的每一项指标，并在 Artificial Analysis 同规模开放权重模型中排名第二。DeepInfra 当时输入 $0.098、输出 $0.294，为 Artificial Analysis 测试的 23 个端点中最低价格和最低单任务成本，甚至低于 DeepSeek 官方非高峰价。

更多模型信息见 [DeepSeek V4.1 Flash 模型概览](https://deepinfra.com/blog/deepseek-v4-1-flash-model-overview-integration)，成本场景见[定价指南](https://deepinfra.com/blog/deepseek-v4-1-flash-pricing-guide)，还可查阅[最佳 API 提供商](https://deepinfra.com/blog/best-deepseek-v4-1-flash-api-providers)汇总。作者的[最佳开源编程模型](https://deepinfra.com/blog/best-open-source-models-for-coding)盘点将其与其他开放权重模型对照。开始使用可前往 [DeepInfra 的 DeepSeek V4.1 Flash 1017 页面](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017)。

## 常见问题

### DeepSeek-V4.1-Flash-1017 有哪些改动？

变化来自训练而非架构。DeepSeek 报告其基准表每项指标均有提升，其中 Terminal-Bench 4.0 提升最明显（31.2 → 42.3），同时任务执行时间及输出长度减少。这些均为厂商报告的数据。

### 哪个 DeepSeek V4.1 Flash 1017 API 最便宜？

Artificial Analysis 所测 23 个端点中，DeepInfra 当时的促销输入（$0.098）、输出（$0.294）、混合价（$0.05）及单任务成本（$0.19）最低；Flex 可进一步降低至 $0.0784 / $0.2352。

### 消费级硬件可以运行 DeepSeek V4.1 Flash 1017 吗？

完整检查点包含约 7630 亿参数，需要多 GPU 服务器。

### 支持图像输入吗？

支持。可输入文本和图像，返回文本。

### 可以免费商用吗？

模型权重采用 MIT 许可证，允许商业使用；托管 API 与计算成本另计。

### DeepInfra 的推理强度如何设置？

将 `reasoning_effort` 设为 `none`、`minimal`、`low`、`medium`、`high`、`xhigh` 或 `max` 之一。`"none"` 关闭推理。DeepSeek 自身的 API 则使用 1–100 的整数档位。

### 为什么这个模型输出较长？

最高强度下模型会在回答前进行较长时间的推理：Artificial Analysis 的指数测试共生成 1.74 亿输出 token，同类中位数为 1.04 亿。较简单的任务可降低推理强度，并按输出价格比较各提供商。
