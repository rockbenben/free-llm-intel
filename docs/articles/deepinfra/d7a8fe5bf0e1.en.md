---
vendor: deepinfra
title: DeepSeek V4.1 Flash 1017 API Benchmarks: Speed, Latency & Cost
original_title: DeepSeek V4.1 Flash 1017 API Benchmarks: Speed, Latency & Cost
url: https://deepinfra.com/blog/deepseek-v4-1-flash-api-benchmarks
date: 2026-09-30
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: 9bee5c0e580e
---

![DeepSeek V4.1 Flash 1017 API Benchmarks: Speed, Latency & Cost](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/11/deepseek-v4-1-flash-api-benchmarks-1017-header.png)

*Updated November 2026 for DeepSeek-V4.1-Flash-1017.*

## DeepSeek V4.1 Flash 1017 (Reasoning, Max Effort) API Review Summary

| Metric | Value | Context |
| --- | --- | --- |
| Price on DeepInfra | $0.098 input / $0.294 output / $0.003 cached per 1M (51% promo; list $0.20 / $0.60 / $0.006) | Lowest input, output and blended price on Artificial Analysis at current promotional pricing |
| Blended price on DeepInfra (7:2:1) | $0.05 per 1M | Next lowest: Wafer $0.08 |
| Cost per Intelligence Index task | $0.19 on DeepInfra | Lowest on Artificial Analysis; $0.60 on DeepSeek’s own API |
| Error rate on DeepInfra | 0.0% | Over Artificial Analysis’s measurement window |
| Intelligence | 33 (Artificial Analysis Intelligence Index v5.0.1) | #2 of 29 open-weights models of similar size; class median 23 |
| Output speed | 87.4–877.2 t/s across endpoints | 122.4 t/s on DeepInfra |
| Time to first answer token | 7.92–91.49 s across endpoints | 60.00 s on DeepInfra |
| Verbosity | 174M output tokens to run the Intelligence Index | Class median 104M |
| Context window | 1,048,576 tokens | About 1,500 A4 pages; up to 393,216 output tokens on DeepInfra |
| Modalities | Text + image input; text output |  |
| Open weights / license | MIT | Commercial use allowed |
| Model size | 552B MoE backbone; 8B active in prefill, 16B in decode | Unchanged from the September release |
| Release | October 17, 2026 (1017 update) | Original V4.1 Flash: September 10, 2026 |
| API providers benchmarked | 23 endpoints from 19 providers | Artificial Analysis, pulled 2026-11-17 |

*Pricing as of 2026-11-17. Artificial Analysis data pulled 2026-11-17 for “DeepSeek V4.1 Flash 1017 (Max)”.*

DeepSeek-V4.1-Flash-1017 is DeepSeek’s October update to V4.1 Flash. DeepSeek calls it “a minor update … delivering substantial improvements across reasoning, coding, agentic tasks, and visual benchmarks”, with shorter task execution and output, and describes it as “a Pareto improvement in performance and cost”. The architecture and weight layout are unchanged; the gains come from training. DeepSeek’s own API now serves 1017 under the `deepseek-flash` model name, and its legacy V4-Flash names route to it as well.

DeepInfra is now serving the 1017 release. This guide covers what changed, how the model scores on independent benchmarks, and how the 23 benchmarked API endpoints compare on price, cost per task, speed and latency.

## Model Summary

[DeepSeek-V4.1-Flash-1017](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017) is a multimodal Mixture-of-Experts model with a 552B-parameter backbone and a 1M-token context window. It reads text and images and writes text.

It uses DeepSeek’s Causal Encoder-Decoder design: a 20-layer causal encoder followed by a 20-layer decoder, which lets the model activate 8B parameters while processing input and 16B while generating output.

### Highlights

- **Lowest price on Artificial Analysis at current promotional pricing:** $0.098 input and $0.294 output per 1M tokens on DeepInfra, and the lowest cost per Intelligence Index task ($0.19).
- **Below DeepSeek’s own off-peak rate:** DeepInfra’s promotional input and output prices are under DeepSeek’s off-peak prices ($0.15 / $0.60) at every hour of the day.
- **Strong independent score:** 33 on the Artificial Analysis Intelligence Index v5.0.1, #2 of 29 open-weights models of its size.
- **1M-token context** with up to 393,216 output tokens on DeepInfra.
- **Native multimodal input** through DeepSeek’s ViT vision encoder.
- **Efficient memory use:** sparse CSA2 attention with an FP4 KV cache takes the global KV cache to about 890 bytes per token, roughly a quarter of DeepSeek V4 Flash’s.
- **MIT-licensed open weights.**

## What Changed in 1017

DeepSeek’s 1017 model card compares the update with the September release and with other frontier models. All figures are vendor-reported, run at maximum reasoning effort.

| Benchmark | V4.1 Flash 1017 | V4.1 Flash (Sept) | Kimi K3 | GLM-5.3 | GPT-5.6 Sol | Opus 5 |
| --- | --- | --- | --- | --- | --- | --- |
| HLE (no tools) | 42.6 | 36.8 | 43.5 | 42.0† | 44.5 | 56.3 |
| Terminal-Bench 4.0 | 42.3 | 31.2 | 12.6 | 37.9 | 39.9 | 51.8 |
| DeepSWE v1.1 | **77.0** | 74.2 | 67.5 | 66.9 | 73.0 | 74.0 |
| ProgramBench | 29.1 | 20.3 | 17.5 | 19.0 | 23.0 | 37.0 |
| NL2Repo-Bench | 68.2 | 65.4 | 58.0 | 58.0 | 56.8 | 75.3 |
| Automation-Bench v1.0.6 | **60.5** | 54.8 | 46.7 | 48.8 | 45.8 | 50.3 |
| Agents’ Last Exam | **35.4** | 31.8 | 27.6 | 28.5 | 26.7 | 28.6 |
| Apex Bench v1.1 | **72.1** | 64.6 | 47.8 | 56.6 | 54.3 | 65.8 |
| Chartography (with tools) | 83.0 | 78.9 | 68.1 | — | 79.9 | 84.0 |
| BabyVision (with tools) | 92.5 | 89.6 | 85.7 | — | 88.9 | 94.1 |
| ZeroBench-main (with tools) | 51.0 | 49.0 | 41.0 | — | 53.0 | 52.0 |

*† text-only HLE subset. Source: [DeepSeek-V4.1-Flash-1017 model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017).*

1017 improves on the September release on every row. The biggest gain is Terminal-Bench 4.0 (+11.1 points, 31.2 → 42.3), followed by ProgramBench (+8.8) and Apex Bench (+7.5); the smallest is ZeroBench (+2.0). It has the top score in the table on DeepSWE, Automation-Bench, Agents’ Last Exam and Apex Bench. Opus 5 leads on HLE, Terminal-Bench 4.0, ProgramBench, NL2Repo, Chartography and BabyVision, and GPT-5.6 Sol leads on ZeroBench.

## Reasoning Capabilities

### Reasoning Effort

DeepSeek’s native control is a continuous reasoning effort from 1 to 100, and its published results use the maximum. On DeepInfra, `reasoning_effort` is a string: `none`, `minimal`, `low`, `medium`, `high`, `xhigh` or `max`. `"none"` turns thinking off. Artificial Analysis benchmarks the model at max effort.

### Intelligence

DeepSeek V4.1 Flash 1017 (Max) scores 33 on the [Artificial Analysis Intelligence Index v5.0.1](https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017), #2 of 29 open-weights models of similar size (class median 23). Only Kimi K3.1 Pro (46) scores higher in that group. Scores from earlier index versions use a different scale and aren’t comparable.

On LiveBench 2.0 (November 6, 2026 table), 1017 scores 80.4 on coding and 38.8 on long-horizon agentic tasks, with 89.1 on reasoning and 79.5 on data analysis.

## Performance Metrics

### Speed

Output speed ranges from 87.4 to 877.2 tokens per second across the 23 endpoints. The fastest are premium tiers: Baseten (FAST) at 877.2 t/s and LithosAI (ULTRA CHAT) at 855.4 t/s. At the common $0.30 / $1.20 price, DigitalOcean (271.2 t/s) and Parasail (232.4 t/s) lead; at a budget price, Bitdeer AI reaches 352.8 t/s at $0.144 / $0.576.

### Latency

Because the model reasons before it answers, time to first answer token matters more than time to first token. Time to first token ranges from 0.40 to 2.54 seconds across endpoints, while time to first answer token ranges from 7.92 seconds (LithosAI ULTRA CHAT) to 91.49 seconds.

### Token Use

The model is verbose: Artificial Analysis counted 174M output tokens to run its Intelligence Index, against a class median of 104M. DeepSeek says 1017 shortens output relative to the September release but doesn’t quantify it. Reasoning tokens bill as output, so the output price drives most of the cost.

## Cost

### Pricing on DeepInfra

| Tier | Input / 1M | Output / 1M | Cached input / 1M |
| --- | --- | --- | --- |
| Standard, promotional (51% off) | **$0.098** | **$0.294** | **$0.003** |
| Standard, list | $0.20 | $0.60 | $0.006 |
| [Flex](https://deepinfra.com/blog/flex-service-tier) (0.8×, on promo) | $0.0784 | $0.2352 | $0.0024 |
| Priority (1.5×, on promo) | $0.147 | $0.441 | $0.0044 |

*Pricing as of 2026-11-17. The promotion has no published end date; budget against list price if you plan far ahead.*

Flex is opt-in with `"service_tier": "flex"`: a request waits up to 10 minutes for capacity, then returns HTTP 429, and a rejected request isn’t charged. At Artificial Analysis’s 7:2:1 weighting, Flex works out to about $0.04 per 1M blended (our calculation).

### DeepSeek’s Own API

DeepSeek prices `deepseek-flash` (now 1017) by time of day:

|  | DeepInfra (promo) | DeepSeek peak | DeepSeek off-peak |
| --- | --- | --- | --- |
| Input | **$0.098** | $0.30 | $0.15 |
| Cached input | $0.003 | $0.006 | $0.003 |
| Output | **$0.294** | $1.20 | $0.60 |

Peak hours are 01:00–04:00 and 06:00–10:00 UTC, Monday through Friday, excluding Chinese public holidays ([DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing)). DeepInfra’s promotional output price is 51% below DeepSeek’s off-peak rate and 75.5% below its peak rate. For 100M output tokens, that is $29.40 on DeepInfra, $60 off-peak and $120 at peak on DeepSeek.

### Cache Economics

Cached input costs $0.003 per 1M on DeepInfra, 97% below the input rate. A system prompt or tool schema reused across agent steps costs a small fraction of a fresh prompt of the same length, which is why Artificial Analysis’s cache-heavy agentic workload produces such low per-task costs on this model.

### Cost per Task

On Artificial Analysis’s Intelligence Index workload, DeepInfra costs **$0.19 per task**, the lowest of the 23 endpoints. The next lowest are GMI ($0.30), Wafer ($0.38) and LithosAI ($0.39); DeepSeek’s own API costs $0.60.

## Openness

DeepSeek released V4.1 Flash on September 10, 2026 and the 1017 update on October 17, 2026, both under the MIT license. The weights are on [Hugging Face](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017), with no restrictions on commercial use, modification or redistribution.

## API Providers

### Available Providers

Artificial Analysis benchmarks the 1017 release on 23 endpoints from 19 providers. OpenRouter lists it from more than 35 providers.

### API Provider Benchmarks

Prices are per 1M tokens. Blended price uses Artificial Analysis’s 7:2:1 weighting of cache-hit, input and output tokens.

| Provider (endpoint) | Input | Output | Blended (7:2:1) | Cost per Index task | Error rate | Output speed (t/s) | Time to first answer token (s) |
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
| DeepSeek (first-party, peak) | $0.30 | $1.20 | $0.18 | $0.60 | 0.0% | 178.1 | 40.43 |
| CoreWeave | $0.30 | $1.20 | $0.18 | $2.37 | 2.0% | 253.1 | 30.26 |
| Baseten | $0.30 | $1.20 | $0.18 | $1.98 | 1.0% | 168.0 | 40.85 |
| Nebius | $0.30 | $1.20 | $0.18 | $3.27 | 0.0% | 113.9 | 67.75 |
| LithosAI (ULTRA CHAT) | $0.35 | $1.40 | $0.21 | $0.90 | 0.0% | 855.4 | 7.92 |
| LithosAI (ULTRA) | $0.35 | $1.40 | $0.21 | $0.90 | 0.0% | 345.8 | 22.29 |
| Inco (FAST) | $0.60 | $2.40 | $0.37 | $6.36 | 0.0% | 489.4 | 17.19 |
| Baseten (FAST) | $0.60 | $2.40 | $0.37 | $2.32 | 0.0% | 877.2 | 8.12 |
| Scaleway | $0.70 | $2.09 | $0.45 | $14.54 | 3.7% | 215.5 | 47.08 |

*Source: [Artificial Analysis providers page](https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017/providers), DeepSeek V4.1 Flash 1017 (Max), pulled 2026-11-17. Artificial Analysis’s “Performance v3” method averages single-request and multi-turn agentic workloads; cost per task reflects each endpoint’s measured cache hit rate as well as its prices. DeepInfra’s figures use its current promotional price. Figures change over time.*

At current promotional pricing, DeepInfra has the lowest input, output and blended price and the lowest cost per task of the 23 endpoints, with a 0% error rate. If response speed is your product, test DigitalOcean or Parasail at the common $0.30 / $1.20 price, or Bitdeer AI at $0.144 / $0.576; for batch, agents and cost-sensitive work, DeepInfra’s per-token gap compounds.

### Provider Comparison Table

| Feature | DeepInfra | DeepSeek (first-party) | DigitalOcean | Parasail | Bitdeer AI |
| --- | --- | --- | --- | --- | --- |
| Input / output (per 1M) | $0.098 / $0.294 (promo) | $0.30 / $1.20 peak; $0.15 / $0.60 off-peak | $0.30 / $1.20 | $0.30 / $1.20 | $0.144 / $0.576 |
| Cached input (per 1M) | $0.003 | $0.006 peak; $0.003 off-peak | $0.006 | $0.006 | $0.003 |
| Cost per Index task | $0.19 | $0.60 | $0.45 | $0.52 | $1.03 |
| Error rate | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Output speed | 122.4 t/s | 178.1 t/s | 271.2 t/s | 232.4 t/s | 352.8 t/s |
| Time to first token | 0.97 s | 1.27 s | 0.67 s | 0.90 s | 1.17 s |
| Time to first answer token | 60.00 s | 40.43 s | 31.26 s | 34.48 s | 22.55 s |

DeepInfra serves the model in fp8 with the full 1,048,576-token context and up to 393,216 output tokens; if `max_tokens` is unset, it defaults to the smaller of the remaining context and 65,536. DeepSeek recommends a generation budget of at least 256K tokens for hard tasks, so set `max_tokens` explicitly. JSON mode, structured output, tool calling, image input and zero data retention are supported, and the API is OpenAI-compatible:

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

The endpoint is `https://api.deepinfra.com/v1/openai/chat/completions` with `Authorization: Bearer $DEEPINFRA_API_KEY`. Full parameters are on the [API page](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017/api).

## Self-Hosting Requirements

The 1017 checkpoint on Hugging Face holds about 763B parameters, including the 196B-parameter Engram memory. At 8 bits per parameter, the weights alone come to roughly 760 GB before KV cache and activations (our estimate), so self-hosting means a multi-GPU server.

## Overall Recommendation

DeepSeek V4.1 Flash 1017 pairs a #2-in-class Intelligence Index score with very low per-token prices. On DeepInfra it is the lowest-cost way to run it among the providers Artificial Analysis benchmarks, at current promotional pricing.

Best for:

- Long-context agent and coding workloads
- Batch jobs and evaluations, especially on Flex
- RAG pipelines that reuse large cached prompts
- Multimodal applications that mix images and text
- Cost-sensitive deployments with high output volumes

Consider alternatives if:

- Time to first answer drives your product experience (see the speed options above)
- You need the shortest possible outputs: the model is verbose at max effort; lower `reasoning_effort` where you can
- You need benchmark-to-production parity: run your own prompt mix before committing

## Conclusion

DeepSeek-V4.1-Flash-1017 improves on the September release across DeepSeek’s benchmark table without changing the architecture, and it ranks #2 among similar-size open-weights models on Artificial Analysis’s index. On DeepInfra, at $0.098 input and $0.294 output, it has the lowest price and the lowest cost per task among the 23 endpoints Artificial Analysis benchmarks, below even DeepSeek’s off-peak rate.

For more on the model, see the [DeepSeek V4.1 Flash model overview](https://deepinfra.com/blog/deepseek-v4-1-flash-model-overview-integration), the [pricing guide](https://deepinfra.com/blog/deepseek-v4-1-flash-pricing-guide) for cost scenarios, and the [best API providers](https://deepinfra.com/blog/best-deepseek-v4-1-flash-api-providers) roundup. Our [best open-source models for coding](https://deepinfra.com/blog/best-open-source-models-for-coding) puts it next to its open-weights peers. To start, [call DeepSeek V4.1 Flash 1017 on DeepInfra](https://deepinfra.com/deepseek-ai/DeepSeek-V4.1-Flash-1017).

## Frequently Asked Questions

### What changed in DeepSeek-V4.1-Flash-1017?

Training, not architecture. DeepSeek reports gains on every benchmark in its table, led by Terminal-Bench 4.0 (31.2 → 42.3), with shorter task execution and output. All of those figures are vendor-reported.

### What is the cheapest DeepSeek V4.1 Flash 1017 API?

Among the 23 endpoints Artificial Analysis benchmarks, DeepInfra has the lowest input ($0.098), output ($0.294) and blended ($0.05) price and the lowest cost per task ($0.19), at current promotional pricing. Flex lowers that to $0.0784 / $0.2352.

### Can I run DeepSeek V4.1 Flash 1017 on consumer hardware?

No. The checkpoint holds about 763B parameters, so it needs a multi-GPU server.

### Does it support image inputs?

Yes. It takes text and images as input and returns text.

### Is it free for commercial use?

Yes. The weights are MIT licensed.

### How does the reasoning effort setting work on DeepInfra?

Pass `reasoning_effort` as one of `none`, `minimal`, `low`, `medium`, `high`, `xhigh` or `max`. `"none"` turns thinking off. DeepSeek’s own API uses a 1–100 integer scale instead.

### Why is the model so verbose?

At max effort it reasons at length before answering: 174M output tokens on Artificial Analysis’s index against a 104M class median. Lower the reasoning effort for simpler tasks, and compare providers on output price.
