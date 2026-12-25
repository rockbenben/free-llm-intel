---
vendor: inference_net
title: Benchmarking DeepSeek V4.1 Flash & Kimi K3: Live Speed & Open Harness | Inference.net
original_title:
url: https://inference.net/blog/benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference
date: 2026-12-04
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 8dfd798f9dcf
---

Inference.net Team

Most LLM provider speed claims come from a single-user curl loop run against an idle GPU ten minutes before a blog post goes live. Those numbers tell you very little about what happens when a real coding agent sends 40,000-token multi-turn prompts at concurrency 50.

On Inference.net, we publish live speed and latency from rolling 15-minute windows of real API traffic at [inference.net/benchmarks/](https://inference.net/benchmarks/) (also available as machine-readable Markdown at `https://inference.net/benchmarks.md`). Use the zero-dependency, MIT-licensed [Python benchmark harness](https://inference.net/benchmarks/inference-bench.py) to measure TTFT, inter-token output throughput, tail latency, and HTTP 429/5xx rates against `https://api.inference.net/v1` or any other OpenAI-compatible endpoint.

## Live production telemetry snapshot

The table below records the speeds and prices displayed on [inference.net/benchmarks/](https://inference.net/benchmarks/) (`https://inference.net/benchmarks.md`) on **December 4, 2026 at 21:44 UTC**. Speed and TTFT are 15-minute medians (p50) across live production traffic on `api.inference.net`. Prices are historical, so check the linked model pages for current rates.

Because production medians move with real request mix, prompt lengths, and concurrency throughout the day, check the [live leaderboard](https://inference.net/benchmarks/) for the current 15-minute window.

| Model | API Model ID | p50 Output tok/s | p50 TTFT | Input / 1M | Output / 1M | Blended (3:1) / 1M | Context |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) | `deepseek-v4-flash-0731` | **391 tok/s** | 1.6 s | $0.53 | $1.58 | $0.793 | 1M |
| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) | `deepseek-v4.1-flash-1017` | **166 tok/s** | **159 ms** | $0.08 | $0.635 | $0.219 | 1M |
| [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) | `deepseek-v4.1-flash` | **149 tok/s** | **138 ms** | $0.103 | $0.60 | $0.227 | 1M |
| [Kimi K3](https://inference.net/models/kimi-k3/) | `moonshotai/kimi-k3` | **149 tok/s** | **467 ms** | $0.245 | $15.00 | $3.93 | 1M |
| [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)² | `deepseek-v4.1-flash-1017-cyber` | N/A¹ | N/A¹ | $0.30 | $1.00 | $0.475 | 1M |
| [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) | `glm-5.3-flash` | N/A¹ | N/A¹ | $0.10 | $0.35 | $0.162 | 1M |
| [MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/) | `minimax-m3.1-flash` | N/A¹ | N/A¹ | $0.10 | $0.50 | $0.200 | 1M |
| [GLM-5.3](https://inference.net/models/glm-5-3/) | `glm-5.3` | N/A¹ | N/A¹ | $0.084 | $3.00 | $0.813 | 1M |
| [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) | `moonshotai/kimi-k3.1-pro` | N/A¹ | N/A¹ | $1.80 | $9.00 | $3.60 | 1M |

¹ *A live reading is unavailable when too few requests complete within the current 15-minute window.* ² *Open self-serve access with any active API key; requests to cybersecurity models undergo automated safety and abuse screening under our acceptable use policy.*

A few points stand out in this snapshot:

- **Sub-200 ms median TTFT on 1M-context reasoning models.** [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) recorded 138 ms p50 TTFT at 149 tok/s. [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) recorded 159 ms p50 TTFT at 166 tok/s.
- **High decode throughput on frontier MoE models.** [DeepSeek V4 Flash (0731)](https://inference.net/models/deepseek-v4-flash-0731/) sustained 391 tok/s p50 decode throughput, and [Kimi K3](https://inference.net/models/kimi-k3/) (Artificial Analysis Intelligence Index: 57) sustained 149 tok/s p50 with 467 ms p50 TTFT.
- **Full-catalog cost modeling.** You can plug your own input/output ratio and prompt-cache hit rate into the [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/) to estimate real workload spend across these models.

## Why live 15-minute production telemetry matters

Synthetic benchmarks are useful for controlled A/B comparisons, which is why we also ship a local harness below. On their own, however, single-request synthetic runs hide four failure modes that dominate real agentic workloads:

1. **Queueing under burst concurrency.** Even a fast single request tells you little about how long users wait during a burst of concurrent requests.
2. **Long-context latency.** Compare short interactive turns and long prompts separately so an aggregate median does not mask slow requests.
3. **Cold vs. warm prompts.** Coding agents often resend parts of a conversation. Benchmark repeated prefixes as well as fresh prompts to see how each affects time to first token.
4. **Silent throughput throttling via HTTP 429s.** Reporting decode speed only for requests that got through hides rate-limit rejections and retries that degrade end-to-end user latency.

The leaderboard reports recent production medians when enough data is available. Use the harness below to measure tail latency and error rates on a workload you control. For a closer look at preprocessing, see [We made vLLM tokenization 120x faster with Elixir](https://inference.net/blog/vllm-tokenization-120x-faster-with-elixir/).

New teams start with [Zero Data Retention](https://inference.net/zero-data-retention/) enabled. Check the policy for model eligibility and third-party routes. The default leaderboard excludes promotional ad-supported aliases.

## Verify it yourself in 60 seconds

We published a standalone Python 3 script that uses only the standard library at [`https://inference.net/benchmarks/inference-bench.py`](https://inference.net/benchmarks/inference-bench.py).

It streams `POST /v1/chat/completions` with `stream: true` and `stream_options: {"include_usage": true}` and measures:

- **TTFT (p50 / p90 / p99 ms):** wall-clock time from request dispatch to the first non-empty streamed token delta (handling both `content` and `reasoning_content` / `reasoning` deltas on reasoning models).
- **Inter-token output throughput (p50 / p90 / p99 tok/s):** `(completion_tokens - 1) / (t_last_token - t_first_token)`, cleanly excluding TTFT so prefill latency does not distort decode speed.
- **End-to-end latency (p50 / p99):** full request completion time.
- **Aggregate throughput (tok/s):** total completed output tokens divided by stage wall time across concurrent workers.
- **Error & rate-limit accounting:** explicit counts and percentages for HTTP `429`, HTTP `5xx`, and network/stream errors.

### Quick start (single-stream and concurrent sweep)

*Editor’s note: inspect the downloaded script before executing it; benchmarks make API requests and may incur charges.*

```bash
export INFERENCE_API_KEY="your_inference_api_key"

# 1-command single-stream + 10-way concurrency check on DeepSeek V4.1 Flash 1017
curl -sSL https://inference.net/benchmarks/inference-bench.py | python3 - \
  --model deepseek-v4.1-flash-1017 \
  --concurrency 1,10 \
  --requests 10
```

Want to stress-test higher concurrency on `deepseek-v4.1-flash` or `moonshotai/kimi-k3` and capture machine-readable JSON?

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

### Apples-to-apples comparisons across providers

Because the script only speaks standard OpenAI-compatible SSE, you can point `--base-url` at any provider from the same machine (for example, a VM in `us-central1` to hold client network RTT constant) and compare identical prompts, `max_tokens`, and concurrency levels side by side:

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

### A note to independent evaluators

You can run independent benchmarks with a standard API key from [inference.net/register/](https://inference.net/register/?funding=payg&cta_src=content&cta_campaign=benchmarking-deepseek-v4-1-flash-kimi-k3-serverless-inference) and compare your results with the [live benchmarks leaderboard](https://inference.net/benchmarks/).

## Explore further

- Check current 15-minute medians on [Live LLM Benchmarks](https://inference.net/benchmarks/).
- Download or inspect the harness source at [`inference-bench.py`](https://inference.net/benchmarks/inference-bench.py).
- Model pages: [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/), [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/), [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/), [Kimi K3](https://inference.net/models/kimi-k3/), [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/), [GLM-5.3](https://inference.net/models/glm-5-3/), [MiniMax M3.1 Flash](https://inference.net/models/minimax-m3-1-flash/).
- Estimate monthly spend and prompt-cache savings with the [LLM pricing calculator](https://inference.net/tools/llm-pricing-calculator/).

## Frequently Asked Questions

### How do I benchmark DeepSeek V4.1 Flash or Kimi K3 against my own workload?

Run the standalone Python benchmark with your API key, model ID, prompt, output budget, and concurrency. Keep those inputs and your client location fixed when comparing endpoints.

### What is the difference between TTFT and output tokens per second?

Time to first token measures how long you wait for the first streamed token. Output tokens per second measures how fast the remaining response arrives. Track both because a quick start does not guarantee a quick finish.

### How should I compare DeepSeek V4.1 Flash 1017 and Kimi K3 for a coding agent?

Replay the same coding tasks and compare task success, time to first token, end-to-end latency, and cost per completed task. Include tool calls and multi-turn sessions from your own workload.

### Why does a model sometimes have no live speed reading?

The leaderboard leaves out live speed readings when a model has too few completed requests in the current 15-minute window. A missing reading does not mean the model is offline.

### Which benchmark metrics show whether an inference API holds up under concurrency?

Compare p90 or p99 latency alongside aggregate output throughput and the share of requests that receive a 429 or 5xx response. The median alone can hide slow or failed requests.
