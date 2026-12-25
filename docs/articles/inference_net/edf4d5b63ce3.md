---
vendor: inference_net
title: DeepSeek API 定价：实时费率、缓存计算与模型
original_title: DeepSeek API Pricing: Live Rates, Caching Math, and Models
url: https://inference.net/guides/deepseek-api-pricing
date: 2026-12-05
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 4529298803e8
---

## Inference.net 上的 DeepSeek API 实时价格

**DeepSeek V4.1 Flash 1017（`deepseek-v4.1-flash-1017`）每百万输入 token 费用 `$0.08`、缓存读取 `$0.007`（降低 91.3%）、输出 `$0.635`**。提供 1,040,000 token 上下文窗口、视觉和工具调用、美国专属路由（`https://us.api.inference.net/v1`）以及默认的[零数据保留](https://inference.net/zero-data-retention/)。标准 DeepSeek 路由均可通过同一个 API 密钥访问 OpenAI `/v1/chat/completions`、`/v1/responses` 和原生 Anthropic `/v1/messages`，按量计费，无加价。

将现有 OpenAI SDK 应用改用 DeepSeek V4.1 Flash，只需更换客户端地址和模型配置：

```python
import os
from openai import OpenAI

client = OpenAI(base_url="https://us.api.inference.net/v1", api_key=os.environ["INFERENCE_API_KEY"])
resp = client.chat.completions.create(model="deepseek-v4.1-flash-1017", messages=[{"role": "user", "content": "Hello"}])
```

据原文记载，下表模型 ID、上下文上限及每百万 token 费率，于 **2026-12-09** 直接通过 `GET https://api.inference.net/v1/models` 核实：

| 模型 ID | 上下文窗口 | 最大输出 | 输入（$/百万 token） | 输出（$/百万 token） | 缓存读取（$/百万 token） | 工具与模态 | 模型页面 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 | 943,718 | `$0.08` | `$0.635` | `$0.007` | 工具、文本 + 图像 | [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 | 943,718 | `$0.103` | `$0.60` | `$0.007` | 工具、文本 + 图像 | [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) |
| `deepseek-v4.1-flash-1017-cyber` | 1,040,000 | 393,216 | `$0.30` | `$1.00` | `$0.007` | 工具、文本 + 图像（开放访问） | [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/) |
| `deepseek-v4-flash` | 1,000,000 | 384,000 | `$0.23` | `$0.62` | `$0.0028` | 工具、文本 | [DeepSeek V4 Flash](https://inference.net/models/deepseek-v4-flash/) |
| `deepseek-v4-flash-0731` | 1,048,575 | 1,048,575 | `$0.53` | `$1.58` | `$0.017` | 工具、文本 | [DeepSeek V4 Flash 0731](https://inference.net/models/deepseek-v4-flash-0731/) |
| `deepseek-v4-pro-0813` | 1,048,576 | 131,072 | `$1.32` | `$3.96` | `$0.044` | 工具、文本 | [DeepSeek V4 Pro 0813](https://inference.net/models/deepseek-v4-pro-0813/) |
| `deepseek-v4-pro` | 1,048,576 | 384,000 | `$2.10` | `$4.20` | `$0.003625` | 工具、文本 | [DeepSeek V4 Pro](https://inference.net/models/deepseek-v4-pro/) |
| `deepseek-v3.2` | 163,840 | 65,536 | `$0.70` | `$2.00` | `$0.35` | 仅文本（`supports_tools: false`） | [DeepSeek V3.2](https://inference.net/models/deepseek-v3-2/) |

*说明：你随时可以通过 `curl -s https://api.inference.net/v1/models` 以编程方式获取实时价格，无需身份验证。API 返回的是每 token 价格，乘以 `1,000,000` 即可得到每百万 token 费率。如需与 DeepSeek 官方直接提供的 API 对比，请参阅 [Inference.net 与 DeepSeek API 对比](https://inference.net/compare/inference-net-vs-deepseek-api/)。*

## 应该选择哪款 DeepSeek 模型？

- **coding agent、RAG 和通用自动化的默认选择：** [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/)（输入 `$0.08` / 输出 `$0.635` / 缓存读取 `$0.007`）。它的未缓存输入成本在 DeepSeek 产品线中最低，提供 104 万 token 上下文、图像输入和完整的推理强度控制（`none`、`low`、`high`、`max`），默认采用 [Zero Data Retention](https://inference.net/zero-data-retention/)，并可通过 `https://us.api.inference.net/v1` 将路由固定在美国。
- **输出量占主要部分时使用通用 Flash 别名：** [`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/)（输入 `$0.103` / 输出 `$0.60` / 缓存读取 `$0.007`）的输出价格略低，每百万 token 为 `$0.60`，而非 `$0.635`。`deepseek-v4.1-flash` 与 `deepseek-v4.1-flash-1017` 均由 Inference.net 在美国托管，默认采用 ZDR，支持仅美国主机 `us.api.inference.net`。
- **经授权的 AppSec、渗透测试和 SOC 分诊：** [`deepseek-v4.1-flash-1017-cyber`](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)（输入 `$0.30` / 输出 `$1.00` / 缓存读取 `$0.007`）。该模型针对经授权的安全工作流进行了 abliteration 处理，避免误拒绝；它托管在美国 ZDR 基础设施上，并开放自助 API 访问，限于合法授权的安全任务。
- **使用 DeepSeek V4 Pro 承担更重的推理任务：** [`deepseek-v4-pro-0813`](https://inference.net/models/deepseek-v4-pro-0813/)（输入 `$1.32` / 输出 `$3.96` / 缓存读取 `$0.044`）支持显式选择 `low`、`high` 和 `max` 推理强度；[`deepseek-v4-pro`](https://inference.net/models/deepseek-v4-pro/)（输入 `$2.10` / 输出 `$4.20` / 缓存读取 `$0.003625`）则提供更高的 384K 最大输出上限，以及适合反复使用长上下文的超低缓存读取费率。
- **仅用于兼容旧版：** [`deepseek-v3.2`](https://inference.net/models/deepseek-v3-2/)（`$0.70` / `$2.00`）比 `deepseek-v4.1-flash-1017` 更贵，上下文窗口更小，只有 163K，而且不支持工具调用（`supports_tools: false`）。请将旧版 V3.2 工作负载迁移到 `deepseek-v4.1-flash-1017`。

## 实际工作负载的成本计算

单看标出的每百万 token 费率，往往无法了解全貌，因为 prompt caching 会让输入费用相差一个数量级。下面按上述实时费率，计算三种具体工程工作负载的费用。

### 1. prompt 缓存比例为 90% 的 coding agent 会话

一次 30 轮编程会话（使用 Claude Code、OpenCode 或 Cline），共消耗 5,000,000 个 prompt token（50 万未缓存 + 450 万缓存读取），以及 10 万输出 token：

| 模型 | 未缓存输入（50 万） | 缓存读取（450 万） | 输出（10 万） | 会话总费用 |
| --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0400` | `$0.0315` | `$0.0635` | **`$0.135`** |
| `deepseek-v4.1-flash` | `$0.0515` | `$0.0315` | `$0.0600` | **`$0.143`** |
| `deepseek-v4-pro-0813` | `$0.6600` | `$0.1980` | `$0.3960` | **`$1.254`** |

不使用 prompt caching 时，`deepseek-v4.1-flash-1017` 处理同样 500 万输入 token 的费用为 `$0.40`，而非 `$0.0715`；整个会话的费用会变为 3.4 倍（`$0.4635`，对比 `$0.135`）。

### 2. 批量结构化提取（10,000 份文档）

从 10,000 份文档中提取带类型的 JSON。每个请求包含共享的 1,500 token system prompt 和 JSON schema（整批任务共 1,500 万缓存读取 token），再加上 2,500 个新的文档 token（共 2,500 万未缓存输入 token），并生成 400 个输出 token（共 400 万输出 token）：

| 模型 | 未缓存输入（2,500 万） | 缓存读取（1,500 万） | 输出（400 万） | 10,000 份文档总费用 | 每 1,000 份文档费用 |
| --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$2.00` | `$0.105` | `$2.54` | **`$4.65`** (`$4.645`) | `$0.46` |
| `deepseek-v4.1-flash` | `$2.575` | `$0.105` | `$2.40` | **`$5.08`** | `$0.51` |
| `deepseek-v4-pro-0813` | `$33.00` | `$0.66` | `$15.84` | **`$49.50`** | `$4.95` |

### 3. 经授权的 AppSec 代码仓库扫描（25 万 token 代码库，20 项检查）

使用 `deepseek-v4.1-flash-1017-cyber`（输入 `$0.30` / 输出 `$1.00` / 缓存读取 `$0.007`），对一份固定不变、包含 250,000 token 的服务快照执行 20 项定向安全检查（authz、SSRF、SQLi、secrets、IAM）；每项检查额外加入 2,000 个新 prompt token，并生成 1,500 个输出 token：

- **冷启动检查（第 1 项）：** `252K` 未缓存输入 token = `$0.0756`
- **缓存预热后的检查（第 2–20 项）：** `4.75M` 缓存 token（`$0.03325`）+ `38K` 新增检查 token（`$0.0114`）= `$0.04465`
- **输出（全部 20 项检查）：** `30K` 输出 token = `$0.0300`
- **20 项代码仓库审计的总费用：** **`$0.15`**（`$0.15025`），不使用前缀缓存则为 `$1.54`，成本降低 90.3%。

可在 [LLM 价格计算器](https://inference.net/tools/llm-pricing-calculator/)或 [Prompt Cache 计算器](https://inference.net/tools/prompt-cache-calculator/)中填入自己的 token 数量和缓存命中率。

## 如何尽可能提高 DeepSeek 的自动 prompt 缓存命中率

Inference.net 上的 DeepSeek V4.1 Flash（`deepseek-v4.1-flash-1017`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017-cyber`）和 DeepSeek V4 Pro（`deepseek-v4-pro`、`deepseek-v4-pro-0813`）路由，使用**自动（隐式）前缀缓存**：

1. **使用 DeepSeek V4.1 Flash 和 V4 Pro 路由时，不要传入 `prompt_cache_key`。** 这些模型会自动匹配逐字节相同的 token 前缀，因此应让 `prompt_cache_key` 保持未设置。早期 DeepSeek 快照的缓存用法，请查阅各模型的 `/models/*` 页面。
2. **分界点之前的所有内容必须逐字节一致。** 将系统指令、工具 schema（JSON 键的顺序应保持确定）和静态文档或仓库文件放在前面。不要向 system prompt 中插入时间戳、UUID 或随请求变化的计数器。
3. **将可变输入放在末尾。** 将会变化的用户消息、diff 或文档放入最后一条消息，并检查每次响应中的 `usage.prompt_tokens_details.cached_tokens`。
4. **按需控制思考模式。** `deepseek-v4.1-flash-1017` 默认会思考。若分类或 JSON 提取要求严格的 `temperature: 0` 确定性，请传入 `reasoning_effort: "none"`（参阅[推理文档](https://inference.net/docs/api/reasoning/)）。

## 可直接复制使用的 API 示例（cURL 和 Python）

### 使用流式 cURL，并统计用量和缓存 token

在 [API keys](https://inference.net/dashboard/api-keys/) 页面创建 API key（或先[注册](https://inference.net/register/?funding=payg&cta_src=content&cta_campaign=deepseek-api-pricing)），然后运行：

```bash
export INFERENCE_API_KEY="inf_sk_..."

curl -N https://us.api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash-1017",
    "stream": true,
    "stream_options": {"include_usage": true},
    "messages": [
      {
        "role": "system",
        "content": "You are a concise backend engineer. Answer with runnable code."
      },
      {
        "role": "user",
        "content": "Write a TypeScript exponential backoff helper with jitter."
      }
    ]
  }'
```

### Python OpenAI SDK（统计缓存 token 和费用）

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url="https://us.api.inference.net/v1",
    api_key=os.environ["INFERENCE_API_KEY"],
)

MODEL = "deepseek-v4.1-flash-1017"
RATES_PER_1M = {"input": 0.08, "cached": 0.007, "output": 0.635}


def call_deepseek(static_context: str, task: str, deterministic: bool = False) -> None:
    kwargs: dict[str, object] = {}
    if deterministic:
        kwargs["reasoning_effort"] = "none"
        kwargs["temperature"] = 0

    stream = client.chat.completions.create(
        model=MODEL,
        stream=True,
        stream_options={"include_usage": True},
        messages=[
            {"role": "system", "content": "Extract concrete findings strictly from the provided context."},
            # Keep this prefix byte-identical across calls to hit $0.007/1M cached reads
            {"role": "user", "content": f"Reference context:\n{static_context}"},
            {"role": "user", "content": f"Task:\n{task}"},
        ],
        **kwargs,
    )

    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            print(chunk.choices[0].delta.content, end="", flush=True)
        if chunk.usage:
            prompt_tokens = chunk.usage.prompt_tokens
            cached_tokens = getattr(chunk.usage.prompt_tokens_details, "cached_tokens", 0) or 0
            uncached_tokens = max(0, prompt_tokens - cached_tokens)
            output_tokens = chunk.usage.completion_tokens
            cost_usd = (
                (uncached_tokens * RATES_PER_1M["input"])
                + (cached_tokens * RATES_PER_1M["cached"])
                + (output_tokens * RATES_PER_1M["output"])
            ) / 1_000_000
            print(
                f"\n[usage] uncached={uncached_tokens} cached={cached_tokens} "
                f"output={output_tokens} est_cost=${cost_usd:.6f}"
            )
```

## 速率限制、隐私与实时基准测试

- **速率限制：** 新团队的初始限额为Free 限速档位 `500 RPM`、Paid 档位 `1,000 RPM`（限速档位不等同于免费推理额度）；高调用量工作负载可申请团队级自定义限额。请求体和非流式响应的大小上限为 `32 MiB`，因此输出较大时应保持 `stream: true`（参阅[速率限制](https://inference.net/docs/rate-limits/)）。
- **Zero Data Retention 与美国数据驻留：** Inference.net 直接提供的 DeepSeek 路由（`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`deepseek-v4.1-flash-1017-cyber`）在 SOC 2 Type II 控制措施下默认启用 [Zero Data Retention](https://inference.net/zero-data-retention/)，标准 Flash 路由也支持仅限美国的主机 `https://us.api.inference.net/v1`；Cyber 路由应使用 `https://api.inference.net/v1`。
- **实时速度遥测：** 在[实时基准测试](https://inference.net/benchmarks/)中查看 DeepSeek 和同类开放权重模型的滚动 15 分钟 TTFT 与 decode 吞吐量。

## 常见问题

### Inference.net 上的 DeepSeek API 每百万 token 多少钱？

`deepseek-v4.1-flash-1017` 的每百万输入、缓存读取及输出分别为 `$0.08`、`$0.007`、`$0.635`，上下文窗口 1,040,000 token。`deepseek-v4.1-flash` 每百万输入 `$0.103`、输出 `$0.60`，`deepseek-v4-pro-0813` 每百万输入 `$1.32`、输出 `$3.96`。

### 编程智能体优先采用哪款 DeepSeek 模型？

默认使用 `deepseek-v4.1-flash-1017`。30 轮编程会话使用 500 万提示词 token（90% 缓存命中率）及 10 万输出 token 时，费用为 `$0.135`；`deepseek-v4.1-flash` 为 `$0.143`，`deepseek-v4-pro-0813` 为 `$1.254`。

### 如何取得 DeepSeek 模型的缓存输入费率？

DeepSeek V4.1 Flash 与 V4 Pro 路由使用自动前缀缓存。省略 `prompt_cache_key`，保持消息开头的系统指令、工具结构定义和静态文档逐字节一致，并检查每次响应的 `usage.prompt_tokens_details.cached_tokens`。无缓存时上述 30 轮会话费用约为原来的 3.4 倍（`$0.4635` 对 `$0.135`）。

### 如何从 DeepSeek 官方 API 迁移到 Inference.net？

将 `base_url` 设为 `https://api.inference.net/v1`，改用 Inference.net API 密钥，将 `model` 设为 `deepseek-v4.1-flash-1017`。[供应商迁移工具](https://inference.net/tools/provider-migration/?from=deepseek)可生成 SDK 配置差异，并对照 DeepSeek API 费率估算月度费用变化。

### Inference.net 上的 DeepSeek 路由支持隐私保护和美国托管吗？

`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017` 和 `deepseek-v4.1-flash-1017-cyber` 在 SOC 2 Type II 控制措施下默认启用零数据保留。普通 Flash 路由支持美国专属接口 `https://us.api.inference.net/v1`；Cyber 路由使用 `https://api.inference.net/v1`。

## 相关 DeepSeek 模型与指南

- **DeepSeek 模型实时规格：** [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/) · [DeepSeek V4 Flash](https://inference.net/models/deepseek-v4-flash/) · [DeepSeek V4 Flash 0731](https://inference.net/models/deepseek-v4-flash-0731/) · [DeepSeek V4 Pro](https://inference.net/models/deepseek-v4-pro/) · [DeepSeek V4 Pro 0813](https://inference.net/models/deepseek-v4-pro-0813/) · [DeepSeek V3.2](https://inference.net/models/deepseek-v3-2/)
- **对比与计算器：** [Inference.net 与 DeepSeek API 对比](https://inference.net/compare/inference-net-vs-deepseek-api/) · [DeepSeek V4.1 Flash 与 GLM-5.3 Flash 对比](https://inference.net/compare/deepseek-v4-1-flash-vs-glm-5-3-flash/) · [LLM 价格计算器](https://inference.net/tools/llm-pricing-calculator/) · [Prompt Cache 计算器](https://inference.net/tools/prompt-cache-calculator/)
- **工作流指南：** [Claude Code 替代方案](https://inference.net/guides/claude-code-alternatives/) · [OpenRouter 替代方案](https://inference.net/guides/openrouter-alternatives/) · [DeepSeek V4.1 Flash Cyber API 指南](https://inference.net/guides/deepseek-v4-1-flash-cyber-api-guide/)
