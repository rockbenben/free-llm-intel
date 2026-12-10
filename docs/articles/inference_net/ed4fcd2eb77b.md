---
vendor: inference_net
title: MiniMax M3.1 Flash API 定价
original_title: MiniMax API Pricing for M3.1 Flash
url: https://inference.net/guides/minimax-api-pricing
date: 2026-12-09
lang: zh
captured: 2026-12-10
extractor: readability-v1
translator: agent
status: translated
body_sha: b43c5f922b36
---

MiniMax M3.1 Flash 在 Inference.net 上每百万 token 的价格是**新输入 $0.10、缓存输入 $0.005、输出 $0.50**。用 [`minimax-m3.1-flash`](https://inference.net/models/minimax-m3-1-flash/) 调用它，上下文窗口为 1,000,000 token，通过 OpenAI 兼容的 Chat Completions API。

## 比较 MiniMax、DeepSeek 和 GLM Flash 的价格

价格以美元计，每 1M token，来自 2026 年 12 月 9 日的[公开模型目录](https://api.inference.net/v1/models)。

| API 模型 ID | 上下文 | 新输入 | 缓存输入 | 输出 |
| --- | --- | --- | --- | --- |
| [`minimax-m3.1-flash`](https://inference.net/models/minimax-m3-1-flash/) | 1,000,000 | $0.10 | $0.005 | $0.50 |
| [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/) | 1,040,000 | $0.08 | $0.007 | $0.635 |
| [`glm-5.3-flash`](https://inference.net/models/glm-5-3-flash/) | 1,048,576 | $0.10 | $0.029 | $0.35 |

按这些价格，DeepSeek 的新输入更便宜，MiniMax 的缓存输入更便宜，GLM Flash 的输出更便宜。在一组固定任务上比较这些模型，并衡量每个成功结果的成本。

## prompt 缓存能省多少？

缓存命中把 MiniMax 的输入价格降低 95%，但降的不是整个请求的价格。如果 1M 输入 token 中有 800,000 个命中缓存，模型产出 100,000 个输出 token，总成本为 **$0.074**：新输入 $0.020、缓存输入 $0.004、输出 $0.050。若完全没有缓存命中，同样数量的 token 需花费 $0.15。

把重复的指令、工具 schema 和参考资料放在 prompt 开头，把新消息追加在它们之后，并测量实际命中的缓存 token，而不是假设一定命中。

## 调用 MiniMax API

首先[创建一个 API key](https://inference.net/dashboard/api-keys/)，并在终端里设置 `INFERENCE_API_KEY`。对 SDK 客户端请使用包含 `/v1` 的 URL。

bash

```
export INFERENCE_API_KEY="your-inference-api-key"
```

### Python

用 `python -m pip install openai` 安装 SDK，然后运行这个脚本。

python

```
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

用 `bun add openai` 安装 SDK，保存为 `minimax.ts`，然后运行 `bun run minimax.ts`。

typescript

```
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

curl

```
curl -fsS https://api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"minimax-m3.1-flash","messages":[{"role":"user","content":"Explain prompt caching in one sentence."}]}'
```

实时定价见 [MiniMax 模型家族](https://inference.net/models/minimax/)，或在 [Kilo Code 中配置 MiniMax](https://inference.net/guides/kilo-code-deepseek-kimi-setup/)。

deepseek-v4.1-flash-1017

Input $0.08/1MOutput $0.635/1MCached $0.007/1M1M context

1M 上下文，低成本编码与高吞吐自动化

```
curl https://api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash-1017",
    "messages": [
      { "role": "user", "content": "Write a concise TypeScript helper that retries a failed fetch with backoff." }
    ]
  }'
```

| 模型 | 输入 / 1M | 缓存 / 1M | 输出 / 1M |
| --- | --- | --- | --- |
| **DeepSeek V4.1 Flash**1M 上下文 | $0.08 | $0.007 | $0.635 |
| **GLM-5.3**1M 上下文 | $0.32 | $0.064 | $3.00 |
| **Kimi K3.1 Pro**1M 上下文 | $1.80 | $0.198 | $9.00 |

`deepseek-v4.1-flash-1017`输入 $0.08 / 输出 $0.635 / 缓存 $0.007

```
curl https://api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" -H "Content-Type: application/json" \
  -d '{"messages":[{"content":"Hello","role":"user"}],"model":"deepseek-v4.1-flash-1017"}'
```

## 相关阅读与模型

返回全部指南

指南 2026 年 12 月 6 日

GLM-5 定价：GLM-5.3、Flash 与 GLM-5 的 API 价格

Inference.net 上 GLM-5.3、GLM-5.3 Flash 和 GLM-5 的实时 API 价格（每 1M token），含 prompt_cache_key 规则、40 轮会话的计算和 SDK 配置。


指南 2026 年 12 月 6 日

Kimi K3 定价：K3.1 Pro、K3、Fast 与 K2.6 的 API 价格

Inference.net 上 Kimi K3 和 Kimi K3.1 Pro 的实时 API 价格（每 1M token），含 1M 上下文规格、40 轮 prompt 缓存的计算和 SDK 快速上手。


指南 2026 年 12 月 6 日

Qwen API 定价：Qwen 3 30B A3B 与 Qwen 3 14B 的价格

Inference.net 上 Qwen 3 30B A3B 和 Qwen 3 14B 的实时 API 价格（每 1M token），含 cURL 与 Python 配置、Qwen 3.7 迁移说明和常见问题。


指南 2026 年 12 月 4 日

DeepSeek V4.1 Flash Cyber API 指南：配置、定价与 agent

调用 deepseek-v4.1-flash-1017-cyber（每 1M $0.30/$1.00，缓存 $0.007），用于经授权的 AppSec、渗透测试和安全 agent，具备 1.04M 上下文和 ZDR。


探索 serverless 模型

比较开放权重与前沿模型、上下文窗口和每 token 价格。

Inference Pass 套餐

为编码 agent 和高吞吐的 OpenAI 兼容 API 工作负载提供可预期的月度访问。

价格与配置工具

估算月度 LLM 花费、prompt 缓存节省，并生成可复制的 agent 或 SDK 配置。

实时速度基准

查看滚动的 15 分钟 p50 TTFT 和 decode tok/s，以及实时的每 token 价格。
