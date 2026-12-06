---
vendor: inference_net
title: DeepSeek API 定价：实时费率、缓存计算与模型
original_title: 
url: https://inference.net/guides/deepseek-api-pricing
date: 2026-12-05
lang: zh
captured: 2026-12-06
extractor: readability-v1
translator: mt
status: translated
body_sha: d1351c193de4
---

## Inference.net 上的实时 DeepSeek API 定价

在 Inference.net 上，对于 `deepseek-v4.1-flash-1017`（1,040,000 个令牌上下文窗口，启用视觉和工具调用），DeepSeek API 定价起价为 **`$0.08` 每 1M 输入令牌**、**`$0.635` 每 1M 输出令牌**以及 **`$0.007` 每 1M 缓存输入读取**。所有标准 DeepSeek 路线均在一个 API 密钥后面公开 OpenAI `/v1/chat/completions`、`/v1/responses` 和本机 Anthropic `/v1/messages`，并提供 0% 标记即用即付计费。

下表中的每个模型 ID、上下文限制和每 1M 代币费率均于 **2026-12-05** 直接从 `GET https://api.inference.net/v1/models` 进行验证：

|型号 ID |上下文窗口 |最大输出|输入（$/1M）|产出（$/1M）|缓存读取 ($/1M) |工具和方式|型号页面|
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 | 393,216 | 393,216 `$0.08` | `$0.635` | `$0.007` |工具，文字+图像| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 | 393,216 | 393,216 `$0.103` | `$0.60` | `$0.007` |工具，文字+图像| [DeepSeek V4.1 闪存](https://inference.net/models/deepseek-v4-1-flash/) |
| `deepseek-v4.1-flash-1017-cyber` | 1,040,000 | 393,216 | 393,216 `$0.30` | `$1.00` | `$0.007` |工具、文本+图像（特权访问）| [DeepSeek V4.1 Flash 1017 Cyber​​](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/) |
| `deepseek-v4-flash` | 1,000,000 | 384,000 | `$0.23` | `$0.62` | `$0.0028` |工具、文本| [DeepSeek V4 闪存](https://inference.net/models/deepseek-v4-flash/) |
| `deepseek-v4-flash-0731` | 1,048,575 | 1,048,575 1,048,575 | 1,048,575 `$0.53` | `$1.58` | `$0.017` |工具、文本| [DeepSeek V4 闪存 0731](https://inference.net/models/deepseek-v4-flash-0731/) |
| `deepseek-v4-pro-0813` | 1,048,576 | 1,048,576 131,072 | `$1.32` | `$3.96` | `$0.044` |工具、文本| [DeepSeek V4 Pro 0813](https://inference.net/models/deepseek-v4-pro-0813/) |
| `deepseek-v4-pro` | 1,048,576 | 1,048,576 384,000 | `$2.10` | `$4.20` | `$0.003625` |工具、文本| [DeepSeek V4 Pro](https://inference.net/models/deepseek-v4-pro/) |
| `deepseek-v3.2` | 163,840 | 163,840 65,536 | 65,536 `$0.70` | `$2.00` | `$0.35` |仅文本 (`supports_tools: false`) | [DeepSeek V3.2](https://inference.net/models/deepseek-v3-2/) |

*注意：您可以随时以编程方式获取实时定价，无需使用 `curl -s https://api.inference.net/v1/models` 进行身份验证（API 价格按代币返回；乘以 `1,000,000` 即可得出每 100 万代币的费率）。有关提供程序与 DeepSeek 直接第一方 API 的比较，请参阅 [Inference.net 与 DeepSeek API](https://inference.net/compare/inference-net-vs-deepseek-api/)。*

## 您应该选择哪种 DeepSeek 模型？

- **编码代理、RAG 和一般自动化的默认值：** [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/)（`$0.08` / `$0.635` / `$0.007` 已缓存）。 DeepSeek 系列中最低的未缓存输入成本、104 万上下文、图像输入、完整推理工作控制（`none`、`low`、`high`、`max`）、默认[零数据保留](https://inference.net/zero-data-retention/) 以及通过 `https://us.api.inference.net/v1` 的 US 固定路由。
- **输出量占主导地位时的通用 Flash 别名：** [`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/)（`$0.103` / `$0.60` / `$0.007` 缓存）的输出价格略低（`$0.60` 与 `$0.635` 每 1M）。请注意，标准 `deepseek-v4.1-flash` 通过第三方提供商进行路由，因此当您需要 Inference.net 的默认 ZDR 和仅限美国的主机 (`us.api.inference.net`) 时，请使用 `deepseek-v4.1-flash-1017`。
- **授权的 AppSec、渗透测试和 SOC 分类：** [`deepseek-v4.1-flash-1017-cyber`](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/)（`$0.30` / `$1.00` / `$0.007` 已缓存）。废除授权安全工作流程以避免误报拒绝，托管在美国 ZDR 基础设施上，并由团队范围的[特权模型访问](https://inference.net/privileged-access/) 进行控制。
- **DeepSeek V4 Pro 上的更重推理：** [`deepseek-v4-pro-0813`](https://inference.net/models/deepseek-v4-pro-0813/)（`$1.32` / `$3.96` / `$0.044` 缓存）支持显式 `low`、`high` 和 `max` 推理工作，同时[`deepseek-v4-pro`](https://inference.net/models/deepseek-v4-pro/)（`$2.10` / `$4.20` / `$0.003625` 缓存）为长时间重复的上下文提供更大的 384K 最大输出上限和超低缓存读取率。
- **仅旧版兼容性：** [`deepseek-v3.2`](https://inference.net/models/deepseek-v3-2/) (`$0.70` / `$2.00`) 价格高于 `deepseek-v4.1-flash-1017`，具有较小的 163K 上下文窗口，并且不支持工具调用 (`supports_tools: false`)。将旧版 V3.2 工作负载迁移到 `deepseek-v4.1-flash-1017`。

## 实际工作负载成本计算

标题中的每 1M 速率很少能说明全部情况，因为即时缓存会按数量级改变输入费用。以下是使用上述确切实时费率定价的三个具体工程工作负载。

### 1. 具有 90% 提示缓存的编码代理会话

30 轮编码会话（Claude Code、OpenCode 或 Cline），总提示令牌为 5,000,000 个（500K 未缓存 + 450 万缓存读取）和 100K 输出令牌：

|型号|未缓存的输入 (0.5M) |缓存读取（4.5M）|输出（0.1M）|总会话成本|
| --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0400` | `$0.0315` | `$0.0635` | **`$0.135`** |
| `deepseek-v4.1-flash` | `$0.0515` | `$0.0315` | `$0.0600` | **`$0.143`** |
| `deepseek-v4-pro-0813` | `$0.6600` | `$0.1980` | `$0.3960` | **`$1.254`** |

如果没有即时缓存，`deepseek-v4.1-flash-1017` 上相同的 5M 输入令牌将花费 `$0.40` 而不是 `$0.0715`，从而使会话成本增加 3.4 倍（`$0.4635` 与 `$0.135`）。

### 2.批量结构化提取（10000个文档）

从 10,000 个文档中提取类型化 JSON，其中每个请求将共享的 1,500 个令牌系统提示和 JSON 模式（运行期间的 15M 缓存读取）与 2,500 个新文档令牌（25M 未缓存输入）和 400 个输出令牌（4M 输出）配对：

|型号|未缓存的输入（25M）|缓存读取（15M）|输出（4M）|总共 10,000 个文档 |每 1,000 个文档的成本 |
| --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$2.00` | `$0.105` | `$2.54` | **`$4.65`** (`$4.645`) | `$0.46` |
| `deepseek-v4.1-flash` | `$2.575` | `$0.105` | `$2.40` | **`$5.08`** | `$0.51` |
| `deepseek-v4-pro-0813` | `$33.00` | `$0.66` | `$15.84` | **`$49.50`** | `$4.95` |

### 3. 授权 AppSec 存储库清理（250K 令牌代码库，20 次检查）

针对 `deepseek-v4.1-flash-1017-cyber`（`$0.30` / `$1.00` / `$0.007` 缓存）上的一个冻结的 250,000 个令牌服务快照运行 20 次有针对性的安全检查（authz、SSRF、SQLi、秘密、IAM），每次检查有 2,000 个新提示令牌和 1,500 个输出令牌：

- **冷传递（检查 1）：** `252K` 未缓存的输入令牌 = `$0.0756`
- **热通行证（检查 2-20）：** `4.75M` 缓存令牌 (`$0.03325`) + `38K` 新鲜检查令牌 (`$0.0114`) = `$0.04465`
- **输出（所有 20 个检查）：** `30K` 输出令牌 = `$0.0300`
- **总共 20 次检查存储库审核：** **`$0.15`** (`$0.15025`)，与没有前缀缓存的 `$1.54` 相比（成本降低了 90.3%）。

将您自己的令牌计数和缓存命中率插入[LLM定价计算器](https://inference.net/tools/llm-pricing-calculator/)或[提示缓存计算器](https://inference.net/tools/prompt-cache-calculator/)。

## 如何最大化 DeepSeek 上的自动提示缓存命中率

DeepSeek V4.1 Flash（`deepseek-v4.1-flash-1017`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017-cyber`）和 DeepSeek V4 Pro（`deepseek-v4-pro`、`deepseek-v4-pro-0813`）在 Inference.net 上的路由使用**自动（隐式）前缀缓存**：

- **在 DeepSeek V4.1 Flash 和 V4 Pro 路由上省略 `prompt_cache_key`。** 前缀匹配在这些模型中的字节相同令牌前缀上自动进行，因此请不要设置 `prompt_cache_key`。检查每个模型的 `/models/*` 页面，了解有关早期 DeepSeek 快照的缓存指南。
- **保持分割点之前的所有内容字节相同。** 首先放置您的系统指令、工具架构（具有确定性 JSON 键排序）以及静态文档或存储库文件。切勿将时间戳、UUID 或每个请求计数器注入系统提示符中。
- **在末尾附加变量输入。** 将更改的用户消息、差异或文档放入最终消息中，并在每个响应中验证 `usage.prompt_tokens_details.cached_tokens`。
- **需要时控制思维模式。** `deepseek-v4.1-flash-1017` 默认思考。如果您需要严格的 `temperature: 0` 确定性来进行分类或 JSON 提取，请传递 `reasoning_effort: "none"` （请参阅 [推理文档](https://inference.net/docs/api/reasoning/)）。

## 复制粘贴 API 示例（cURL 和 Python）

### 流式传输 cURL 以及使用情况和缓存令牌统计

在 [API 密钥](https://inference.net/dashboard/api-keys/)（或 [注册](https://inference.net/register/)）上创建 API 密钥，然后运行：

巴什

```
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

### Python OpenAI SDK（测量缓存的令牌和成本）

蟒蛇

```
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

## 速率限制、隐私和实时基准

- **速率限制：** 新团队在免费层上从 `500 RPM` 开始，在付费层上从 `1,000 RPM` 开始，每个团队的自定义覆盖可用于大容量工作负载。请求正文和非流式响应上限为 `32 MiB`，因此请在大型输出上保持启用 `stream: true`（请参阅[速率限制](https://inference.net/docs/rate-limits/)）。
- **零数据保留和美国居住：** Direct Inference.net DeepSeek 路由（`deepseek-v4.1-flash-1017`、`deepseek-v4.1-flash-1017-cyber`）在 SOC 2 Type II 控制下默认启用的 [零数据保留](https://inference.net/zero-data-retention/) 运行，并支持仅限美国的主机 `https://us.api.inference.net/v1`。
- **实时速度遥测：** 在 [实时基准](https://inference.net/benchmarks/) 上检查 DeepSeek 和同行开放权重模型的滚动 15 分钟 TTFT 和解码吞吐量。

## 相关 DeepSeek 模型和指南

- **实时 DeepSeek 型号规格：** [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017 Cyber](https://inference.net/models/deepseek-v4-1-flash-1017-cyber/) · [DeepSeek V4 Flash](https://inference.net/models/deepseek-v4-flash/) · [DeepSeek V4 Flash 0731](https://inference.net/models/deepseek-v4-flash-0731/) · [DeepSeek V4 Pro](https://inference.net/models/deepseek-v4-pro/) · [DeepSeek V4 Pro 0813](https://inference.net/models/deepseek-v4-pro-0813/) · [DeepSeek V3.2](https://inference.net/models/deepseek-v3-2/)
- **比较和计算器：** [Inference.net vs DeepSeek API](https://inference.net/compare/inference-net-vs-deepseek-api/) · [DeepSeek V4.1 Flash vs GLM-5.3 Flash](https://inference.net/compare/deepseek-v4-1-flash-vs-glm-5-3-flash/) · [LLM 定价计算器](https://inference.net/tools/llm-pricing-calculator/) · [提示缓存计算器](https://inference.net/tools/prompt-cache-calculator/)
- **工作流程指南：** [Claude 代码替代方案](https://inference.net/guides/claude-code-alternatives/) · [OpenRouter 替代方案](https://inference.net/guides/openrouter-alternatives/) · [DeepSeek V4.1 Flash Cyber API 指南](https://inference.net/guides/deepseek-v4-1-flash-cyber-api-guide/)

## 相关阅读和模型

返回所有指南

文章2026 年 2 月 21 日

2026 年 LLM API 定价比较：实时费率

比较 DeepSeek V4.1 Flash（0.103 美元/0.60 美元）、Kimi K3.1 Pro、GLM-5.3、GPT 和 Claude 的 2026 年 LLM API 定价，以及 0.007 美元/1M 即时缓存节省。

指南2026 年 12 月 4 日

DeepSeek V4.1 Flash Cyber API 指南：AppSec 和安全代理

使用 DeepSeek V4.1 Flash 1017 废除的 API (deepseek cyber) 进行授权的 AppSec、渗透测试和具有 1M 上下文、ZDR 和缓存的安全代理。

博客2026 年 12 月 4 日

DeepSeek V4.1 Flash 和 Kimi K3 基准测试：实时速度和开放式线束

Inference.net 上实时显示 DeepSeek V4.1 Flash 和 Kimi K3 的 15 分钟生产速度、TTFT 和定价，以及零依赖 Python 基准脚本。

博客2026 年 10 月 23 日

MiniMax M3.1 Flash 在推理：第 0 天上线

第 0 天在 Inference.net 上运行 MiniMax M3.1 Flash — 428B MoE 模型，用于在我们的无服务器 API 上进行编码和代理，价格为每百万代币 0.10 美元/0.50 美元。

探索无服务器模型

比较开放权重模型和前沿模型、上下文窗口和每个代币的定价。

推理通行证计划

编码代理和大容量 OpenAI 兼容 API 工作负载的可预测每月访问量。
