---
vendor: inference_net
title: DeepSeek V4.1 Flash 与 Kimi K3 实测：实时速度与开放 harness
original_title: Benchmarking DeepSeek V4.1 Flash & Kimi K3: Live Speed & Open Harness
url: https://inference.net/blog/benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference
date: 2026-12-04
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 60a651eefc32
---

Inference.net 团队

大多数 LLM 提供商关于速度的说法，都来自一篇博客文章上线前十分钟、对着一台空闲 GPU 跑的单用户 curl 循环。当真实的 coding agent 以并发 50 发出 40,000 token 的多轮 prompt 时究竟会发生什么，这些数字几乎说明不了什么。

Inference.net 在 [inference.net/benchmarks/](https://inference.net/benchmarks/) 发布真实 API 流量过去 15 分钟的实时速度与延迟（机器可读 Markdown 位于 `https://inference.net/benchmarks.md`）。使用零依赖、MIT 许可的 [Python 基准测试工具](https://inference.net/benchmarks/inference-bench.py)，可测量 `https://api.inference.net/v1` 或其他 OpenAI 兼容端点的首 token 延迟（TTFT）、输出吞吐、尾部延迟及 HTTP 429/5xx 错误率。

## 实时生产遥测快照

下表记录了 [inference.net/benchmarks/](https://inference.net/benchmarks/)（`https://inference.net/benchmarks.md`）在 **2026 年 12 月 4 日 21:44 UTC** 展示的速度与价格。速度和 TTFT 是 `api.inference.net` 实时生产流量 15 分钟的中位数（p50）。价格为历史快照，现行费率请查链接中的模型页面。

由于生产环境的中位数会随一天中真实的请求构成、prompt 长度与并发情况而波动，若要查看当前 15 分钟窗口，请以[实时排行榜](https://inference.net/benchmarks/)为准。

| 模型 | API 模型 ID | p50 输出 tok/s | p50 TTFT | 输入 / 1M | 输出 / 1M | 混合（3:1）/ 1M | 上下文 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) | `deepseek-v4-flash-0731` | **391 tok/s** | 1.6 s | $0.53 | $1.58 | $0.793 | 1M |
| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) | `deepseek-v4.1-flash-1017` | **166 tok/s** | **159 ms** | $0.08 | $0.635 | $0.219 | 1M |
| [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) | `deepseek-v4.1-flash` | **149 tok/s** | **138 ms** | $0.103 | $0.60 | $0.227 | 1M |
| [Kimi K3](https://inference.net/models/kimi-k3/) | `moonshotai/kimi-k3` | **149 tok/s** | **467 ms** | $0.245 | $15.00 | $3.93 | 1M |
| [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)² | `deepseek-v4.1-flash-1017-cyber` | 暂无¹ | 暂无¹ | $0.30 | $1.00 | $0.475 | 1M |
| [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) | `glm-5.3-flash` | 暂无¹ | 暂无¹ | $0.10 | $0.35 | $0.162 | 1M |
| [MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/) | `minimax-m3.1-flash` | 暂无¹ | 暂无¹ | $0.10 | $0.50 | $0.200 | 1M |
| [GLM-5.3](https://inference.net/models/glm-5-3/) | `glm-5.3` | 暂无¹ | 暂无¹ | $0.084 | $3.00 | $0.813 | 1M |
| [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) | `moonshotai/kimi-k3.1-pro` | 暂无¹ | 暂无¹ | $1.80 | $9.00 | $3.60 | 1M |

¹ *在当前 15 分钟窗口完成的请求数不足时，不提供实时读数。* ² *使用有效 API 密钥即可自助访问；网络安全模型请求按可接受使用政策接受自动安全与滥用筛查。*

这份快照中有几点值得注意：

- **1M 上下文推理模型的中位 TTFT 低于 200 ms。** [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)（p50 TTFT 138 ms，149 tok/s）与 [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)（p50 TTFT 159 ms，166 tok/s）是该时间窗口记录的中位数。
- **前沿 MoE 模型上的高解码吞吐。** [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) 的 p50 解码吞吐稳定在 391 tok/s，[Kimi K3](https://inference.net/models/kimi-k3/)（Artificial Analysis Intelligence Index：57）则稳定在 149 tok/s 的 p50 解码吞吐与 467 ms 的 p50 TTFT。
- **覆盖全部模型的成本建模。** 你可以把自己的输入/输出比例与 prompt 缓存命中率代入 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/)，估算这些模型上真实工作负载的花费。

## 为什么实时的 15 分钟生产遥测很重要

合成基准测试对受控的 A/B 对比很有用，这也是我们同时在下方提供一个本地 harness 的原因。但单请求的合成测试本身，会掩盖四种在真实 agent 工作负载中占主导的故障模式：

1. **突发并发下的排队。** 单次请求很快，不代表并发突然增大时用户也无需等待。
2. **长上下文延迟。** 分别比较短交互轮次和长提示，避免总体中位数掩盖慢请求。
3. **冷提示与热提示。** 编码 agent 经常重发部分对话；分别测量重复前缀和新提示如何影响首 token 延迟。
4. **被 HTTP 429 掩盖的吞吐限流。** 只报告成功请求的解码速度，会遗漏限流拒绝和重试造成的端到端延迟。

排行榜在数据充分时报告近期生产中位数。可使用下方测试工具在自己可控的工作负载上测量尾部延迟和错误率。预处理方面的更多细节见[用 Elixir 让 vLLM 分词快了 120 倍](https://inference.net/blog/vllm-tokenization-120x-faster-with-elixir/)。

新团队默认启用[零数据保留](https://inference.net/zero-data-retention/)，具体模型适用条件与第三方路由需参阅相关策略。默认排行榜排除广告支持的促销别名。

## 花 60 秒自己验证

我们发布了只使用标准库的独立 Python 3 脚本，地址为 [`https://inference.net/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py)。

它以 `stream: true` 与 `stream_options: {"include_usage": true}` 流式请求 `POST /v1/chat/completions`，并测量：

- **TTFT（p50 / p90 / p99，单位 ms）：** 从请求发出到第一个非空流式 token 增量的实际耗时（在推理模型上同时处理 `content` 与 `reasoning_content` / `reasoning` 增量）。
- **token 间输出吞吐（p50 / p90 / p99，单位 tok/s）：** `(completion_tokens - 1) / (t_last_token - t_first_token)`，干净地排除 TTFT，使 prefill 延迟不会扭曲解码速度。
- **端到端延迟（p50 / p99）：** 请求完成的总耗时。
- **聚合吞吐（tok/s）：** 所有并发 worker 完成的输出 token 总数，除以该阶段的墙钟时间。
- **错误与限流统计：** 对 HTTP `429`、HTTP `5xx` 以及网络/流式错误的明确计数与百分比。

### 快速开始（单流与并发扫描）

*编注：执行前应先查看下载的脚本内容；基准测试会发出 API 请求，可能产生费用。*

```bash
export INFERENCE_API_KEY="your_inference_api_key"

# 1-command single-stream + 10-way concurrency check on DeepSeek V4.1 Flash 1017
curl -sSL https://inference.net/benchmarks/inference-bench.py | python3 - \
  --model deepseek-v4.1-flash-1017 \
  --concurrency 1,10 \
  --requests 10
```

想在 `deepseek-v4.1-flash` 或 `moonshotai/kimi-k3` 上压测更高并发，并抓取机器可读的 JSON？

```curl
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

```bash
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

可使用从 [inference.net/register/](https://inference.net/register/?funding=payg&cta_src=content&cta_campaign=benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference) 获取的标准 API 密钥，独立测试并与[实时基准排行榜](https://inference.net/benchmarks/)对比。

## 进一步探索

- 在 [Live LLM Benchmarks](https://inference.net/benchmarks/) 上查看当前 15 分钟中位数。
- 在 [`inference-bench.py`](https://inference.net/benchmarks/inference-bench.py) 下载或查看 harness 源码。
- 模型页面：[DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/)、[DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/)、[DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)、[Kimi K3](https://inference.net/models/kimi-k3/)、[Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/)、[GLM-5.3](https://inference.net/models/glm-5-3/)、[MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/)。
- 用 [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/) 估算月度开销与 prompt 缓存节省。

## 常见问题

### 如何用自己的工作负载测试 DeepSeek V4.1 Flash 或 Kimi K3？

运行独立 Python 基准测试，设置 API 密钥、模型 ID、提示、输出预算及并发数。比较不同端点时，保持这些输入和客户端所在位置一致。

### 首 token 延迟（TTFT）和每秒输出 token 数有什么区别？

首 token 延迟衡量等待第一个流式 token 的时间；每秒输出 token 数衡量随后内容的返回速度。两者都要跟踪，因为开始得快不代表结束得也快。

### 编码 agent 应如何比较 DeepSeek V4.1 Flash 1017 与 Kimi K3？

重复运行同样的编码任务，比较任务成功率、首 token 延迟、端到端延迟和每个完成任务的成本。将自身工作负载中的工具调用、多轮会话纳入测试。

### 为什么模型有时没有实时速度数据？

当某模型在当前 15 分钟窗口内完成请求过少，排行榜会省略其实时速度读数。缺少读数不等于模型下线。

### 哪些指标能反映推理 API 的高并发表现？

将 p90 或 p99 延迟与总体输出吞吐量、收到 429 或 5xx 响应的请求比例一起比较。单看中位数可能掩盖慢请求或失败请求。
