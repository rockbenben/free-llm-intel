---
vendor: inference_net
title: MiniMax API Pricing for M3.1 Flash
original_title: MiniMax API Pricing for M3.1 Flash
url: https://inference.net/guides/minimax-api-pricing
date: 2026-12-09
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 68f411567fea
---

MiniMax M3.1 Flash costs **$0.10 for fresh input, $0.005 for cached input, and $0.50 for output** per million tokens on Inference.net. Call it as [`minimax-m3.1-flash`](https://inference.net/models/minimax-m3-1-flash/) with a 1,000,000-token context window through the OpenAI-compatible Chat Completions API.

## Compare MiniMax, DeepSeek, and GLM Flash rates

Rates are in USD per 1M tokens, from the [public model catalog](https://api.inference.net/v1/models) on December 9, 2026.

| API model ID | Context | Fresh input | Cached input | Output |
| --- | --- | --- | --- | --- |
| [`minimax-m3.1-flash`](https://inference.net/models/minimax-m3-1-flash/) | 1,000,000 | $0.10 | $0.005 | $0.50 |
| [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/) | 1,040,000 | $0.08 | $0.007 | $0.635 |
| [`glm-5.3-flash`](https://inference.net/models/glm-5-3-flash/) | 1,048,576 | $0.10 | $0.029 | $0.35 |

At these rates, DeepSeek costs less for fresh input, MiniMax costs less for cached input, and GLM Flash costs less for output. Compare the models on a fixed set of tasks and measure cost per successful result.

## How much does prompt caching save?

A cache hit cuts MiniMax's input rate by 95%, not the entire request price. If 800,000 of 1M input tokens are cached and the model produces 100,000 output tokens, total cost is **$0.074**: $0.020 fresh input, $0.004 cached input, and $0.050 output. With no cache hits, the same token counts cost $0.15.

Keep repeated instructions, tool schemas, and reference material at the start of the prompt. Append new messages after them and measure actual cached tokens rather than assuming a hit.

## Call the MiniMax API

First [create an API key](https://inference.net/dashboard/api-keys/) and set `INFERENCE_API_KEY` in your terminal. Use the URL including `/v1` for SDK clients.

```bash
export INFERENCE_API_KEY="your-inference-api-key"
```

### Python

Install the SDK with `python -m pip install openai`, then run this script.

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="https://api.inference.net/v1",
    api_key=os.environ["INFERENCE_API_KEY"],
)
response = client.chat.completions.create(
    model="minimax-m3.1-flash",
    messages=[{"role": "user", "content": "Explain prompt caching in one sentence."}],
)
print(response.choices[0].message.content)
```

### TypeScript

Install the SDK with `bun add openai`, save this as `minimax.ts`, then run `bun run minimax.ts`.

```typescript
import OpenAI from "openai";

const client = new OpenAI({
  baseURL: "https://api.inference.net/v1",
  apiKey: process.env.INFERENCE_API_KEY,
});
const response = await client.chat.completions.create({
  model: "minimax-m3.1-flash",
  messages: [{ role: "user", content: "Explain prompt caching in one sentence." }],
});
console.log(response.choices[0]?.message.content);
```

### curl

```curl
curl -fsS https://api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"minimax-m3.1-flash","messages":[{"role":"user","content":"Explain prompt caching in one sentence."}]}'
```

See the [MiniMax model family](https://inference.net/models/minimax/) for live pricing or [set up MiniMax in Kilo Code](https://inference.net/guides/kilo-code-deepseek-kimi-setup/).
