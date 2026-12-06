---
vendor: inference_net
title: DeepSeek V4.1 Flash 与 Kimi K3 实测：实时速度与开放 harness
original_title: Benchmarking DeepSeek V4.1 Flash & Kimi K3: Live Speed & Open Harness
url: https://inference.net/blog/benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference
date: 2026-12-04
lang: zh
captured: 2026-12-06
extractor: readability-v1
translator: agent
status: translated
body_sha: 7032e181bdef
---

# DeepSeek V4.1 Flash 与 Kimi K3 实测：实时速度与开放 harness

大多数 LLM 提供商关于速度的说法，都来自一篇博客文章上线前十分钟、对着一台空闲 GPU 跑的单用户 curl 循环。当真实的 coding agent 以并发 50 发出 40,000 token 的多轮 prompt 时究竟会发生什么，这些数字几乎说明不了什么。

在 Inference.net，我们持续公开发布实时的生产速度与延迟数据，地址是 [inference.net/benchmarks/](https://inference.net/benchmarks/)（同时以机器可读的 Markdown 形式发布于 `https://inference.net/benchmarks.md`），数据来自对真实 API 流量的滚动 15 分钟 ClickHouse 遥测。今天，我们为这份实时遥测配上一个零依赖、MIT 许可的 Python 基准测试 harness，位于 [`/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py)，这样任何工程师——或独立评估者——都能在 60 秒内针对 `https://api.inference.net/v1` 或任何其他 OpenAI 兼容 endpoint 复现 TTFT、token 间输出吞吐、尾延迟以及 HTTP 429/5xx 行为。

## 实时生产遥测快照

下表是 [inference.net/benchmarks/](https://inference.net/benchmarks/)（`https://inference.net/benchmarks.md`）在 **2026 年 12 月 4 日 21:44 UTC** 捕获的逐字快照。每一项速度与 TTFT 数字，都是 `api.inference.net` 在标准 [Zero Data Retention](https://inference.net/zero-data-retention/) 服务下，对实时生产流量统计的滚动 15 分钟中位数（p50）。

由于生产环境的中位数会随一天中真实的请求构成、prompt 长度与并发情况而波动，若要查看当前 15 分钟窗口，请以[实时排行榜](https://inference.net/benchmarks/)为准。

| 模型 | API 模型 ID | p50 输出 tok/s | p50 TTFT | 输入 / 1M | 输出 / 1M | 混合（3:1）/ 1M | 上下文 |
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

¹ *在给定的 15 分钟 ClickHouse 窗口内，低于最小已完成请求阈值的模型会在 `/benchmarks/` 上显示 `—`，而不是展示过时的历史峰值或合成探测值。只要活跃流量跨过阈值，实时读数就会自动出现。* ² *特权模型，需先取得审批通过的 Team 访问权限，API 请求才能成功；参见 [Privileged Model Access](https://inference.net/docs/api/privileged-model-access/)。*

这份快照中有几点值得注意：

- **1M 上下文推理模型的中位 TTFT 低于 200 ms。** [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)（p50 TTFT 138 ms，149 tok/s）与 [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)（p50 TTFT 159 ms，166 tok/s）在真实的多轮生产 prompt 上都能稳定维持交互级的首 token 延迟——每 1M 混合 token 的价格为 $0.219–$0.227（输入与输出比 3:1）。
- **前沿 MoE 模型上的高解码吞吐。** [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) 的 p50 解码吞吐稳定在 391 tok/s，[Kimi K3](https://inference.net/models/kimi-k3/)（Artificial Analysis Intelligence Index：57）则稳定在 149 tok/s 的 p50 解码吞吐与 467 ms 的 p50 TTFT。
- **覆盖全部模型的成本建模。** 你可以把自己的输入/输出比例与 prompt 缓存命中率代入 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/)，估算这些模型上真实工作负载的花费。

## 为什么实时的 15 分钟生产遥测很重要

合成基准测试对受控的 A/B 对比很有用，这也是我们同时在下方提供一个本地 harness 的原因。但单请求的合成测试本身，会掩盖四种在真实 agent 工作负载中占主导的故障模式：

- **突发并发下的排队。** 一个单请求在途时能跑到 200 tok/s 的集群，如果调度或 KV cache 淘汰策略配置不当，在 40 个并发请求下可能掉到数秒级的 TTFT。
- **长上下文导致的队头阻塞。** 一个 200K token 的 prefill 与一个 2K token 的交互轮次落在同一个 worker 上时，除非路由层把两者分开，否则每一个排队调用方的 TTFT 都会飙升。
- **缓存冷热之间的现实差距。** 真实的 coding agent 在每一轮都会重发 80–99% 完全相同的对话前缀。测量生产流量，才能看清前缀路由在真实环境中究竟多好地保住了 KV cache。
- **被 HTTP 429 掩盖的静默吞吐限流。** 只报告成功通过的请求的解码速度，会把限流拒绝与重试隐藏起来，而它们会拖垮端到端的用户延迟。

正因如此，`/benchmarks/` 只聚合过去 15 分钟 ClickHouse 窗口内已完成的生产请求（结果缓存 30 秒），并略去未达到活跃窗口样本阈值的冷清模型，而不是用历史峰值数字给它们回填。只有在上游遥测中继本身暂时不可用时，`/benchmarks/` 才会提供一份持久化的 last-known-good 快照（最长 24 小时，通过 `x-perf-status: stale` 标记），以保持韧性又不掩盖数据陈旧。

## 我们如何在生产环境中做到低于 200 ms 的 TTFT 与高解码吞吐

在 DeepSeek V4.1 系列、Kimi K3、GLM-5.3 与 MiniMax M3.1 Flash 这类大型混合专家（MoE）模型上稳定交付速度，是一个横跨硬件、引擎运行时与请求路由的系统性问题——而不是某个编译器开关能解决的事。

### 1. Blackwell 与 Hopper 高带宽 GPU 集群

自回归 LLM 解码主要受内存带宽限制：每生成一个 token，都要从 HBM 中流出活跃的模型权重与 KV cache。在现代 NVIDIA Blackwell 与 Hopper 集群上运行旗舰级开放权重模型，能为我们提供所需的 HBM 带宽与高速 NVLink 互联，从而在 continuous batching 下批大小不断增长时，依然让张量并行的 MoE 解码保持高速。

### 2. 保留原生精度的 SGLang 与 vLLM 引擎

我们基于调优过的 SGLang 与 vLLM 构建来服务开放权重模型，启用了 continuous batching、CUDA graph capture 与 radix-tree KV cache 管理。与原始 tok/s 同样重要的是**精度保真**：我们提供官方 FP8 与原生模型权重，而不是悄悄施加激进的后训练量化，用牺牲 coding 与工具调用准确率来抬高速度曲线。

### 3. 在 GPU worker 之前用 Elixir 与 Rust 完成预分词

在第一个输出 token 出现之前，每个请求都要经过分词、路由、prefill 与解码。正如我们在[用 Elixir 让 vLLM 分词快了 120 倍](https://inference.net/blog/vllm-tokenization-120x-faster-with-elixir/)一文中所详述的，开源引擎的前端在 Python 里、受 GIL 约束地做请求预处理，这会拖慢大体积 agent prompt 与内联 base64 图片的 TTFT。

我们的 Elixir/BEAM 路由器在 dirty CPU scheduler 上运行 `ChatTokenizer`（基于 `toks` 构建的 Rust/C NIF），在路由层一次性产出与引擎完全一致的 token ID——把预处理开销降低 53–181 倍，让 GPU worker 把周期花在 prefill 与解码上，而不是 JSON 解析与 Jinja 模板渲染上。

### 4. 前缀感知的粘性路由与负载感知的调度

把一段 100K token 的 coding 会话的第 12 轮发到冷 worker 上，会迫使它完整重算 prompt，给 TTFT 增加好几秒。我们的路由器跟踪对话前缀，把匹配的请求路由回 radix KV cache 命中率高的热 worker，同时平衡实时的在途槽位利用率与预测的 prefill 等待时间，让过载实例在延迟长尾恶化之前就先卸掉新流量。

我们还通过池路由把短的交互式 prompt 与长上下文工作负载分开，这样一次超大上下文的 prefill 不会拖住那些低于 200 ms 的交互式请求。

### 5. 默认启用 Zero Data Retention

`api.inference.net` 上所有纳入基准测试的 endpoint 都默认启用 [Zero Data Retention](https://inference.net/zero-data-retention/)——prompt 与 completion 在内存中处理，绝不写入磁盘，也不用于训练。促销性的、由广告支持的别名被排除在默认的 `/benchmarks/` 排行榜之外，因此每一项指标反映的都是标准 ZDR 生产流量。

## 花 60 秒自己验证

不要盲目相信我们的遥测表格。我们发布了一个独立的、零依赖的 Python 3 脚本（只用标准库——无需 `pip install`，也没有 SDK 封装），地址是 [`https://inference.net/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py)。

它以 `stream: true` 与 `stream_options: {"include_usage": true}` 流式请求 `POST /v1/chat/completions`，并测量：

- **TTFT（p50 / p90 / p99，单位 ms）：** 从请求发出到第一个非空流式 token 增量的实际耗时（在推理模型上同时处理 `content` 与 `reasoning_content` / `reasoning` 增量）。
- **token 间输出吞吐（p50 / p90 / p99，单位 tok/s）：** `(completion_tokens - 1) / (t_last_token - t_first_token)`，干净地排除 TTFT，使 prefill 延迟不会扭曲解码速度。
- **端到端延迟（p50 / p99）：** 请求完成的总耗时。
- **聚合吞吐（tok/s）：** 所有并发 worker 完成的输出 token 总数，除以该阶段的墙钟时间。
- **错误与限流统计：** 对 HTTP `429`、HTTP `5xx` 以及网络/流式错误的明确计数与百分比。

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

想在 `deepseek-v4.1-flash` 或 `moonshotai/kimi-k3` 上压测更高并发，并抓取机器可读的 JSON？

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

### 跨提供商的同口径对比

由于该脚本只说标准的 OpenAI 兼容 SSE，你可以从同一台机器把 `--base-url` 指向任意提供商（例如用 `us-central1` 里的 VM，让客户端网络 RTT 保持恒定），并排比较相同的 prompt、`max_tokens` 与并发级别：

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

### 致独立评估者

我们欢迎独立测试与神秘顾客评估——包括像 Artificial Analysis 这样从 `us-central1` 或任何其他区域、用标准自助账户运行的持续基准测试套件。`api.inference.net` 上没有任何针对基准测试的白名单或特殊快车道：从 [inference.net/register/](https://inference.net/register/) 新创建的 key，命中的路由层、GPU 池与 ZDR 路径，与我们在[实时基准排行榜](https://inference.net/benchmarks/)上为所有标准自助服务模型测量到的完全相同（诸如 `deepseek-v4.1-flash-1017-cyber` 这类特权模型需要审批通过的 Team 访问权限；参见 [Privileged Model Access](https://inference.net/docs/api/privileged-model-access/)）。

## 进一步探索

- 在 [Live LLM Benchmarks](https://inference.net/benchmarks/) 上查看实时的 15 分钟 ClickHouse 遥测。
- 在 [`inference-bench.py`](https://inference.net/benchmarks/inference-bench.py) 下载或查看 harness 源码。
- 模型页面：[DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)、[DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)、[DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)、[Kimi K3](https://inference.net/models/kimi-k3/)、[Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/)、[GLM-5.3](https://inference.net/models/glm-5-3/)、[MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/)。
- 用 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/) 估算月度开销与 prompt 缓存节省。
