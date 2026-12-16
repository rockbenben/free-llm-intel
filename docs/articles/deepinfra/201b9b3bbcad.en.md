---
vendor: deepinfra
title: Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)
original_title: 
url: https://deepinfra.com/blog/hy4-model-overview
date: 2026-12-14
lang: en
captured: 2026-12-16
extractor: readability-v1
status: ok
body_sha: 9dcf954a923f
---

# Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)

Published on 2026.12.14 by DeepInfra

![Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/12/hy4-model-overview-header.png)

Hy4 is the flagship model family from Tencent’s Hy team, and DeepInfra serves both of its members. [Hy4](https://deepinfra.com/tencent/Hy4) is a 770B-parameter Mixture-of-Experts model with 49B parameters active per token, built for long-horizon agentic work, coding, computer use and finance. [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) is the low-cost tier: 220B parameters in total with about 12B active, tuned for everyday productivity tasks. Both take text and images as input, return text, and support a 1,048,576-token context window with up to 131,072 output tokens on DeepInfra.

DeepInfra serves both models at fp8 with zero data retention, through an OpenAI-compatible API. This guide covers the architecture, reasoning control, sampling and integration of both models. For the launch announcement, prices and benchmark tables, see Hy4 and Hy4 Flash on DeepInfra.

Model strings: **`tencent/Hy4`** and **`tencent/Hy4-flash`**

## What changed from Hy4 preview

Hy4 preview shipped in August 2026 as a text-only model of the same size. Tencent released Hy4 in early November 2026, saying it “substantially scales up both pre-training and post-training”, and followed with Hy4 Flash on November 17. All figures below are Tencent’s own.

- **Vision and computer use.** Hy4 adds image understanding (fine-grained details, complex charts) and computer-use workflows across command-line and graphical interfaces, with training on software such as Blender and CAD.
- **Agentic and long-context work.** Tencent reports “major gains in instruction following, long-context understanding, long-horizon tasks, and deep research”.
- **Search accuracy.** The hallucination rate on time-sensitive retrieval falls from 15.76% to 5.45%, and speculative errors from 23.1% to 5.6%.
- **A new low-cost tier.** Hy4 Flash scores 42.1 on Tencent’s internal WorkIndex benchmark of everyday tasks, slightly above Hy4 preview’s 39.7 (Hy4: 51.4), at 1/13 of the preview’s average cost per task.
- **License.** Hy4 preview was released under Apache 2.0. Hy4 and Hy4 Flash use the [Tencent Hy License 1.0](https://huggingface.co/tencent/Hy4/blob/main/LICENSE), which is derived from Apache 2.0 and adds commercial terms for large Model-as-a-Service businesses. Read the license text before you build on the weights; our guide to [open-weight model licenses](https://deepinfra.com/blog/open-weight-model-licenses) explains what to look for.

## Technical architecture

|  | Hy4 | Hy4 Flash |
| --- | --- | --- |
| Parameters | 770B total, 49B active (plus 1.23B active in the vision encoder) | 220B total, including 63.5B Engram n-gram embeddings; 11.3B text + 0.43B vision active |
| Layers | 78: 1 dense + 77 MoE | 42: 1 dense + 41 MoE |
| Hidden size | 6,144 | 3,072 |
| Experts | 256 routed + 1 shared; top 8 active | 512 routed (LatentMoE) + 1 shared; 16 active |
| Attention | Gated DeepSeek Sparse Attention with IndexCache, in multi-head latent attention form | Sparse attention (IndexPool) and sliding-window attention interleaved 1:3 |
| Attention details | 64 heads; query and KV compression 2,048 and 512; indexer 32 heads × 128 dim, top 2,048 tokens | — |
| Residual path | Identity Hyper-Connections, 4 residual streams | Identity Hyper-Connections |
| Speculative decoding | Built-in DFly2 drafter (5 layers, 3.3B) | Built-in DFly2 drafter (0.85B) |
| Vision | 40-layer ViT, 16 × 16 patches, dynamic resolution | Encoder adapted from SigLIP2-So400m, via an MLP projector |
| Vocabulary | 120,832 | — |
| Context | 1,048,576 tokens | 1,048,576 tokens |

*Sources: Tencent’s model cards for [Hy4](https://huggingface.co/tencent/Hy4) and [Hy4 Flash](https://huggingface.co/tencent/Hy4-flash).*

**Hy4’s sparse attention.** Hy4 borrows DeepSeek Sparse Attention: an indexer scores past tokens and each query attends to the top 2,048. IndexCache reuses those sparse indices across layers, so the indexer doesn’t recompute them in every layer. Combined with latent (compressed) attention, this keeps long-context memory and compute in check.

**How Flash cuts cost.** Flash makes three architectural changes: hybrid attention (three sliding-window layers for every sparse one), LatentMoE (routed experts that operate in a lower-dimensional latent space) and Engram, which augments the backbone with learned bigram and trigram representations retrieved through hash lookups. Combined, Tencent says, they shrink the KV cache to 1/6 of Hy4’s. Reinforcement learning also cut Flash’s average end-to-end output tokens by 50%.

**DFly2.** Both models ship a parallel speculative-decoding drafter that reuses the main model’s KV cache and sparse indices, which keeps drafting cheap at long context.

## Benchmarks and pricing at a glance

**Benchmarks.** On [Artificial Analysis’s Intelligence Index v5.0.1](https://artificialanalysis.ai/models/tencent-hy4), Hy4 scores 35 and ranks third of 37 open-weight models above 150B parameters. [Hy4 Flash](https://artificialanalysis.ai/models/tencent-hy4-flash) scores 24, which Artificial Analysis describes as “well priced” and “highly concise”. In Tencent’s own evaluation of 579 real financial tasks graded by finance professionals, Hy4 scored 3.04 out of 4, ahead of DeepSeek-V4.1-Flash-1017, Kimi K3.1 Pro and GLM-5.3. Tencent also notes “a notable gap” to top proprietary models on research-level math, long-horizon coding and advanced visual question answering. The launch post has the full tables.

**Pricing.** On DeepInfra, Hy4 costs $0.834 per million input tokens and $2.501 per million output tokens, and Hy4 Flash costs $0.07 and $0.281 (pricing as of 2026-12-14). Cached input is $0.042 and $0.003. Flash is about 92% cheaper than Hy4 on input and 89% cheaper on output.

## Getting started

Both models use DeepInfra’s OpenAI-compatible API:

- **Base URL:** `https://api.deepinfra.com/v1/openai`
- **Endpoint:** `POST /chat/completions`
- **Auth header:** `Authorization: Bearer $DEEPINFRA_API_KEY`

The API pages for [Hy4](https://deepinfra.com/tencent/Hy4/api) and [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash/api) list the full schema.

### Parameters

| Parameter | Type | Default | Notes |
| --- | --- | --- | --- |
| `model` | string | — | `tencent/Hy4` or `tencent/Hy4-flash` |
| `messages` | array | — | Text, plus **one image per request** as an `image_url` part |
| `reasoning_effort` | string | thinking on | `none` gives direct answers without reasoning; `low`, `medium`, `high` and `xhigh` keep reasoning on |
| `max_tokens` | integer | — | Up to 131,072 |
| `temperature` | float | 1 | Tencent recommends 0.9 |
| `top_p` | float | 1 | Tencent recommends 1.0 |
| `top_k` | integer | 0 (off) | Pass via `extra_body` in the OpenAI SDK |
| `presence_penalty` / `frequency_penalty` | float | 0 | −2 to 2 |
| `stream` | boolean | false | Server-sent events |
| `stop` | string / array | — | Stop sequences |
| `n` | integer | 1 | 1–4 completions |
| `response_format` | object | text | `json_object` or `json_schema` |
| `tools` / `tool_choice` | array / string | — | `auto`, `required` or `none` |
| `prompt_cache_key` | string | — | Routes repeated prefixes to the same cache |
| `seed` | integer | random | Determinism not guaranteed |

### Reasoning control and sampling

Both models think by default, with deep chain-of-thought for math, coding and complex tasks. Set `reasoning_effort` to `none` for direct responses without reasoning; any other value (`low`, `medium`, `high`, `xhigh`) keeps reasoning on. Tencent’s own self-hosting template uses `no_think` and `high` for the same switch; on DeepInfra, use the OpenAI-style values above.

Tencent recommends `temperature=0.9` and `top_p=1.0` for both models. DeepInfra’s defaults are 1 and 1, so set temperature explicitly.

When to turn reasoning off: high-volume extraction, classification and formatting steps, where reasoning adds output tokens without adding quality. Keep it on for multi-step coding, analysis and agent planning.

### Python: tool calling with Hy4

```
import json
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["DEEPINFRA_API_KEY"],
    base_url="https://api.deepinfra.com/v1/openai",
)

tools = [{
    "type": "function",
    "function": {
        "name": "get_fund_holdings",
        "description": "Return the top holdings of a fund by ticker",
        "parameters": {
            "type": "object",
            "properties": {"ticker": {"type": "string"}},
            "required": ["ticker"],
        },
    },
}]

response = client.chat.completions.create(
    model="tencent/Hy4",
    messages=[{"role": "user", "content": "Compare the sector exposure of funds VTSAX and QQQ."}],
    tools=tools,
    tool_choice="auto",
    reasoning_effort="high",
    temperature=0.9,
    top_p=1.0,
    max_tokens=16384,
    prompt_cache_key="fund-research-v1",
)

for call in response.choices[0].message.tool_calls or []:
    print(call.function.name, json.loads(call.function.arguments))  # run the tool, then send back a "tool" messagecopy
```

### Python: image input with Hy4

```
chart = client.chat.completions.create(
    model="tencent/Hy4",
    messages=[{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": "https://example.com/quarterly-revenue.png"}},
            {"type": "text", "text": "What changed between Q2 and Q3, and what likely drove it?"},
        ],
    }],
    reasoning_effort="high",
    temperature=0.9,
    top_p=1.0,
    max_tokens=8192,
)

print(chart.choices[0].message.content)copy
```

Send one image per request; for several charts, split them across requests or combine them into one image.

### Python: Hy4 Flash, structured extraction with reasoning off

```
extraction = client.chat.completions.create(
    model="tencent/Hy4-flash",
    messages=[{"role": "user", "content": "Extract the vendor, date and total from: 'Invoice 2291, Northwind Ltd, 2026-11-30, EUR 4,180.00'."}],
    reasoning_effort="none",
    response_format={"type": "json_object"},
    temperature=0.9,
    top_p=1.0,
    max_tokens=1024,
)

print(extraction.choices[0].message.content)
print(extraction.usage)copy
```

Switching between the two models is a one-line change to `model`, which makes it easy to test whether Flash is good enough for a given step.

### Context and output limits

There is no 16,384-token output cap on these models. Both accept up to **131,072 output tokens** on DeepInfra, within a 1,048,576-token context window shared by input and output.

Both models reason by default, so set `max_tokens` with reasoning in mind, and check `finish_reason` for `"length"` to catch truncated answers. For long agent sessions that resend a system prompt and tool list, `prompt_cache_key` keeps repeated prefixes on the same cache; [prompt cache retention](https://deepinfra.com/blog/prompt-cache-retention) explains how long entries stay warm.

## Conclusion

Hy4 is Tencent’s strongest open-weight model so far: third among large open-weight models on Artificial Analysis’s index, with sparse attention, a built-in speculative drafter, vision and a 1M-token context. Hy4 Flash takes the same family down to about 12B active parameters with hybrid attention, LatentMoE and Engram, and Tencent’s own tests put it slightly above Hy4 preview on everyday work at a fraction of the cost.

On DeepInfra both run at fp8 with zero data retention and up to 131,072 output tokens, with reasoning you can switch off per request. The license is the main thing to check: both moved from Apache 2.0 to the Tencent Hy License 1.0.

**Next steps**

- **Try both models.** Open the [Hy4](https://deepinfra.com/tencent/Hy4) and [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) model pages, create an API key, and run the examples above.
- **Route by difficulty.** Use Flash with reasoning off for extraction and formatting, and Hy4 with reasoning on for long-horizon coding and analysis.
- **Compare precision options.** Both run at FP8 on DeepInfra; see how providers compare in our guide to [FP8 and dedicated inference endpoints](https://deepinfra.com/blog/fp8-dedicated-inference-endpoints).
- **More on Hy4:** [Hy4 and Hy4 Flash on DeepInfra](https://deepinfra.com/blog/hy4-deepinfra)

Related articles

[![Best Models for OpenClaw: Top Picks for Agentic Workloads](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/best-models.png)](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)[Best Models for OpenClaw: Top Picks for Agentic Workloads](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)<p>When you configure OpenClaw for the first time, the model picker looks like a minor config detail. It isn&#8217;t. The model you connect decides whether your agents complete tasks reliably or fall apart halfway through a multi-step workflow. It sets what you pay per completed job, not just per token. And it determines whether your [&hellip;]</p>

[![GLM-4.7-Flash API Benchmarks: Latency, Throughput & Cost](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/API-performance-benchmarking-in-action_resized.webp)](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)[GLM-4.7-Flash API Benchmarks: Latency, Throughput & Cost](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)<p>About GLM-4.7-Flash GLM-4.7-Flash is Z.AI&#8217;s open-weights reasoning model released in January 2026. Built on a Mixture-of-Experts (MoE) Transformer architecture, it features 30 billion total parameters with only ~3 billion active per inference — making it exceptionally efficient for its capability class. The model is designed as a lightweight, cost-effective alternative to Z.AI&#8217;s flagship GLM-4.7, optimized [&hellip;]</p>

[![Build a RAG App With DeepInfra and LangChain](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/07/rag-app.png)](https://deepinfra.com/blog/building-a-rag-application)[Build a RAG App With DeepInfra and LangChain](https://deepinfra.com/blog/building-a-rag-application)<p>Ask a base language model about your company&#8217;s refund policy and it will answer with confidence, fluency, and no idea what your policy actually says. The facts live in your PDFs, your internal wiki, and your ticket history, none of which the model has ever seen during training. Retrieval-augmented generation closes that gap by fetching [&hellip;]</p>

[View all](https://deepinfra.com/blog)
