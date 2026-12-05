---
vendor: inference_net
title: Benchmarking DeepSeek V4.1 Flash & Kimi K3: Live Speed & Open Harness
original_title: 
url: https://inference.net/blog/benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference
date: 2026-12-04
lang: zh
captured: 2026-12-05
extractor: readability-v1
translator: llm
status: translated
body_sha: f5b0ff7224de
---

大多数 LLM 提供商的速度声明，来自博客文章发布前十分钟、针对空闲 GPU 运行的单用户 curl 循环。这些数字几乎无法说明，当真实编码智能体以并发 50 发送 40,000 token 的多轮提示词时会发生什么。

在 Inference.net 上，我们持续在 [inference.net/benchmarks/](https://inference.net/benchmarks/) 发布实时生产速度与延迟（并以机器可读的 Markdown 形式发布于 `https://inference.net/benchmarks.md`），数据来自对真实 API 流量的滚动 15 分钟 ClickHouse 遥测。今天，我们将这份实时遥测与一个零依赖、MIT 许可的 Python 基准测试工具配对，该工具位于 [`/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py)，因此任何工程师——或独立评估者——都能在 60 秒内针对 `https://api.inference.net/v1` 或任何其他 OpenAI 兼容 endpoint 复现 TTFT、token 间输出吞吐、尾延迟以及 HTTP 429/5xx 行为。

## 实时生产遥测快照

下表是 [inference.net/benchmarks/](https://inference.net/benchmarks/)（`https://inference.net/benchmarks.md`）于 **2026 年 12 月 4 日 21:44 UTC** 捕获的逐字快照。每个速度与 TTFT 数字都是 `api.inference.net` 上标准 [Zero Data Retention](https://inference.net/zero-data-retention/) 服务下，实时生产流量的滚动 15 分钟中位数（p50）。

由于生产环境中位数会随一天中的真实请求组合、提示词长度和并发变化，请查看[实时排行榜](https://inference.net/benchmarks/)以获取当前 15 分钟窗口的数据。

| 模型 | API 模型 ID | p50 输出 tok/s | p50 TTFT | 输入 / 1M | 输出 / 1M | 混合（3:1）/1M | 上下文 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) | `deepseek-v4-flash-0731` | **391 tok/s** | 1.6 s | $0.53 | $1.58 | $0.793 | 1M |
| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) | `deepseek-v4.1-flash-1017` | **166 tok/s** | **159 ms** | $0.08 | $0.635 | $0.219 | 1M |
| [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) | `deepseek-v4.1-flash` | **149 tok/s** | **138 ms** | $0.103 | $0.60 | $0.227 | 1M |
| [Kimi K3](https://inference.net/models/kimi-k3/) | `moonshotai/kimi-k3` | **149 tok/s** | **467 ms** | $0.245 | $15.00 | $3.93 | 1M |
| [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)² | `deepseek-v4.1-flash-1017-cyber` | —¹ | —¹ | $0.30 | $1.00 | $0.475 | 1M |
| [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) | `glm-5.3-flash` | —¹ | —¹ | $0.10 | $0.35 | $0.162 | 1M |
| [MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/) | `minimax-m3.1-flash` | —¹ | —¹ | $0.10 | $0.50 | $0.200 | 1M |
| [GLM-5.3](https://inference.net/models/glm-5-3/) | `glm-5.3` | —¹ | —¹ | $0.084 | $3.00 | $0.813 | 1M |
| [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) | `moonshotai/kimi-k3.1-pro` | —¹ | —¹ | $1.80 | $9.00 | $3.60 | 1M |

¹ *在给定的 15 分钟 ClickHouse 窗口内，低于最小已完成请求阈值的模型会在 `/benchmarks/` 上显示 `—`，而不是过时的历史峰值或合成探针。只要活跃流量跨过阈值，实时读数就会自动出现。* ² *特权模型，需要获得批准的 Team 访问权限后 API 请求才会成功；请参阅 [Privileged Model Access](https://inference.net/docs/api/privileged-model-access/)。*

这份快照中有几点值得注意：

- **1M 上下文推理模型的中位 TTFT 低于 200 ms。** [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)（138 ms p50 TTFT，149 tok/s）和 [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)（159 ms p50 TTFT，166 tok/s）都在真实多轮生产提示词中维持交互式首 token 延迟——价格为每 1M 混合 token $0.219–$0.227（输入与输出比 3:1）。
- **前沿 MoE 模型上的高解码吞吐。** [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) 维持了 391 tok/s 的 p50 解码吞吐，[Kimi K3](https://inference.net/models/kimi-k3/)（Artificial Analysis Intelligence Index：57）维持了 149 tok/s 的 p50，并具有 467 ms p50 TTFT。
- **全目录成本建模。** 你可以将自己的输入/输出比例和提示词缓存命中率代入 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/)，估算这些模型上真实工作负载的花费。

## 为什么实时 15 分钟生产遥测很重要

合成基准测试对于受控的 A/B 对比很有用，这也是我们还在下文提供一个本地测试工具的原因。然而，单请求合成运行本身会掩盖四种在真实智能体工作负载中占主导的故障模式：

- **突发并发下的排队。** 如果一个集群在单请求在途时能以 200 tok/s 运行，那么当调度或 KV-cache 驱逐配置不当时，在 40 个并发请求下可能恶化到多秒级 TTFT。
- **长上下文队头阻塞。** 当单个 200K token 的 prefill 与一个 2K token 的交互轮次到达同一 worker 时，除非路由器将它们分开，否则会让每个排队调用方的 TTFT 飙升。
- **缓存冷启动与缓存热启动的现实。** 真实编码智能体每一轮都会重发 80–99% 相同的对话前缀。衡量生产流量可以捕捉前缀路由在真实环境中实际保留 KV cache 的效果。
- **通过 HTTP 429 进行的静默吞吐限流。** 只报告通过请求的解码速度，会掩盖限流拒绝和重试，而这些会降低端到端用户延迟。

这就是 `/benchmarks/` 会在滚动 15 分钟 ClickHouse 窗口（缓存 30 秒）内聚合已完成生产请求，并省略未达到活跃窗口样本阈值的冷清模型、而不是用历史峰值数字回填它们的原因。只有当上游遥测中继本身暂时不可用时，`/benchmarks/` 才会提供持久化的最后已知良好快照（最多 24 小时，通过 `x-perf-status: stale` 标记），以保持韧性而不隐藏数据陈旧。

## 我们如何在生产中实现低于 200 ms 的 TTFT 和高解码吞吐

在 DeepSeek V4.1 系列、Kimi K3、GLM-5.3 和 MiniMax M3.1 Flash 等大型 Mixture-of-Experts（MoE）模型上提供一致速度，是一个横跨硬件、引擎运行时和请求路由的系统性问题——而不是单个编译器标志。

### 1. 高带宽 Blackwell 和 Hopper GPU 集群

自回归 LLM 解码主要受内存带宽约束：每个生成的 token 都要从 HBM 中流出活跃模型权重和 KV cache。在现代 NVIDIA Blackwell 和 Hopper 集群上运行旗舰开放权重模型，为我们提供了所需的 HBM 带宽和高速 NVLink 互连，使张量并行 MoE 解码在连续批处理下批大小增长时仍能保持快速。

### 2. 具备原生精度完整性的 SGLang 和 vLLM 引擎

我们在经过调优的 SGLang 和 vLLM 构建上服务开放权重模型，支持连续批处理、CUDA graph 捕获和基数树 KV cache 管理。与原始 tok/s 同样重要的是**精度保真度**：我们提供官方 FP8 和原生模型权重，而不是悄悄应用激进的训练后量化，以牺牲编码和工具调用准确性为代价来抬高速度图表。

### 3. 在到达 GPU worker 之前用 Elixir 和 Rust 预分词

每个请求在第一个输出 token 出现之前，都要经过分词、路由、prefill 和解码。如我们在 [We made vLLM tokenization 120x faster with Elixir](https://inference.net/blog/vllm-tokenization-120x-faster-with-elixir/) 中详述的那样，开源引擎前端在 GIL 下用 Python 运行请求预处理，这会拖慢大型智能体提示词和内联 base64 图像的 TTFT。

我们的 Elixir/BEAM 路由器在 dirty CPU 调度器上运行 `ChatTokenizer`（基于 `toks` 构建的 Rust/C NIF），在路由层一次性生成与引擎完全一致的 token ID——将预处理开销削减 53–181 倍，并让 GPU worker 将周期花在 prefill 和解码上，而不是 JSON 解析和 Jinja 模板渲染。

### 4. 前缀感知的粘性路由与负载感知调度

将 100K token 编码会话的第 12 轮发送到冷 worker，会强制完整重新计算提示词，并给 TTFT 增加数秒。我们的路由器跟踪对话前缀，并将匹配请求路由回具有高基数树 KV-cache 命中率的热 worker，同时平衡实时在途槽位利用率和预测的 prefill 等待时间，以便过载实例在延迟尾部恶化之前卸掉新流量。

我们还使用池路由将短交互式提示词与长上下文工作负载分开，这样大规模上下文 prefill 就不会拖慢低于 200 ms 的交互式请求。

### 5. 默认 Zero Data Retention

`api.inference.net` 上所有参与基准测试的 endpoint 默认启用 [Zero Data Retention](https://inference.net/zero-data-retention/)——提示词和补全在内存中处理，绝不会记录到磁盘或用于训练。促销性的广告支持别名被排除在默认 `/benchmarks/` 排行榜之外，因此每个指标都反映标准 ZDR 生产流量。

## 60 秒内自行验证

不要盲目相信我们的遥测表。我们发布了一个独立的、零依赖的 Python 3 脚本（仅使用标准库——无需 `pip install`，无 SDK 封装），位于 [`https://inference.net/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py)。

它会以 `stream: true` 和 `stream_options: {"include_usage": true}` 流式请求 `POST /v1/chat/completions`，并测量：

- **TTFT（p50 / p90 / p99 ms）：** 从请求发出到第一个非空流式 token delta 的墙钟时间（在推理模型上同时处理 `content` 和 `reasoning_content` / `reasoning` delta）。
- **token 间输出吞吐（p50 / p90 / p99 tok/s）：** `(completion_tokens - 1) / (t_last_token - t_first_token)`，干净地排除 TTFT，使 prefill 延迟不会扭曲解码速度。
- **端到端延迟（p50 / p99）：** 完整请求完成时间。
- **聚合吞吐（tok/s）：** 并发 worker 中已完成输出 token 总数除以阶段墙钟时间。
- **错误与限流统计：** 明确统计并给出 HTTP `429`、HTTP `5xx` 以及网络/流错误的计数和百分比。

### 快速开始（单流与并发扫描）

bash

```
export INFERENCE_API_KEY="your_inference_api_key"

# 1-command single-stream + 10-way concurrency check on DeepSeek V4.1 Flash 1017
curl -sSL https://inference.net/benchmarks/inference-bench.py | python3 - \
  --model deepseek-v4.1-flash-1017 \
  --concurrency 1,10 \
  --requests 10
```

想在 `deepseek-v4.1-flash` 或 `moonshotai/kimi-k3` 上对更高并发进行压力测试，并捕获机器可读的 JSON？

curl

```
curl -sSLO https://inference.net/benchmarks/inference-bench.py

python3 inference-bench.py \
  --model deepseek-v4.1-flash \
  --concurrency 1,10,50 \
  --requests 20 \
  --max-tokens 256 \
  --json > deepseek-v4-1-flash-bench.json

python3 inference-bench.py \
  --model moonshotai/kimi-k3 \
  --concurrency 1,10 \
  --requests 10 \
  --max-tokens 256
```

### 跨提供商的同类对比

由于该脚本只使用标准 OpenAI 兼容 SSE，你可以从同一台机器将 `--base-url` 指向任何提供商（例如，使用 `us-central1` 中的 VM 以保持客户端网络 RTT 恒定），并并排比较相同的提示词、`max_tokens` 和并发级别：

bash

```
# Run A: Inference.net
python3 inference-bench.py \
  --base-url https://api.inference.net/v1 \
  --api-key "$INFERENCE_API_KEY" \
  --model deepseek-v4.1-flash-1017 \
  --concurrency 1,10 \
  --requests 15 \
  --json > inference-net.json

# Run B: Any other OpenAI-compatible endpoint
python3 inference-bench.py \
  --base-url https://api.other-provider.example/v1 \
  --api-key "$OTHER_API_KEY" \
  --model deepseek-v4.1-flash-1017 \
  --concurrency 1,10 \
  --requests 15 \
  --json > other-provider.json
```

### 致独立评估者的一点说明

我们欢迎独立测试和神秘顾客评估——包括像 Artificial Analysis 这样的持续基准测试套件，从 `us-central1` 或任何其他区域使用标准自助账户运行。`api.inference.net` 上没有针对基准测试的允许列表或特殊快速通道：从 [inference.net/register/](https://inference.net/register/) 新创建的密钥，会命中与我们在 [live benchmarks leaderboard](https://inference.net/benchmarks/) 上为所有标准自助模型测量的完全相同的路由层、GPU 池和 ZDR 路径（诸如 `deepseek-v4.1-flash-1017-cyber` 之类的特权模型需要获得批准的 Team 访问权限；请参阅 [Privileged Model Access](https://inference.net/docs/api/privileged-model-access/)。）

## 进一步探索

- 在 [Live LLM Benchmarks](https://inference.net/benchmarks/) 上查看实时 15 分钟 ClickHouse 遥测。
- 在 [`inference-bench.py`](https://inference.net/benchmarks/inference-bench.py) 下载或查看测试工具源码。
- 模型页面：[DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)、[DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)、[DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)、[Kimi K3](https://inference.net/models/kimi-k3/)、[Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/)、[GLM-5.3](https://inference.net/models/glm-5-3/)、[MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/)。
- 使用 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/) 估算月度花费和提示词缓存节省。

## 相关阅读与模型


博客2026 年 10 月 23 日

MiniMax M3.1 Flash 已在 Inference 上线：Day 0

在 Day 0 于 Inference.net 上运行 MiniMax M3.1 Flash——一个 428B MoE 模型，用于编码和智能体，在我们的无服务器 API 上价格为每百万 token $0.10 / $0.50。

文章2025 年 03 月 05 日

提升模型推理，以获得更好的速度、准确性与可扩展性

模型推理是利用机器学习进行预测。了解 AI 推理如何工作及其在机器学习系统中的作用。

博客2025 年 02 月 19 日

推出 Inference.net

Inference.net 运行一个分布式计算网络，为顶级开源 AI 模型大规模提供快速、经济实惠的无服务器推理。

博客2026 年 04 月 14 日

推出 Inference Platform：自我改进的 AI 模型

使用 Inference platform 从生产数据构建自我改进的 AI 系统：捕获 trace、评估模型、微调并部署。

探索无服务器模型

比较开放权重和前沿模型、上下文窗口以及每 token 定价。

Inference Pass 套餐

为编码智能体和高流量 OpenAI 兼容 API 工作负载提供可预测的月度访问。
