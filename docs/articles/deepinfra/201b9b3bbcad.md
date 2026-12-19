---
vendor: deepinfra
title: Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)
original_title: Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)
url: https://deepinfra.com/blog/hy4-model-overview
date: 2026-12-14
lang: zh
captured: 2026-12-16
extractor: readability-v1
translator: agent
status: translated
body_sha: cc9ddf1cc6a7
---

# Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)

DeepInfra 发布于 2026.12.14

![腾讯 Hy4：模型概览与 API 指南（Hy4 与 Hy4 Flash）](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/12/hy4-model-overview-header.png)

Hy4 是腾讯 Hy 团队的旗舰模型系列，DeepInfra 同时提供其两个成员。[Hy4](https://deepinfra.com/tencent/Hy4) 是一个 770B 参数的混合专家（Mixture-of-Experts）模型，每个 token 激活 49B 参数，专为长周期 agentic 工作、编码、计算机操作和金融任务打造。[Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) 是低成本档位：总参数 220B，激活参数约 12B，针对日常生产力任务进行了调优。两者都以文本和图像为输入、返回文本，并支持 1,048,576 token 的上下文窗口，在 DeepInfra 上最多可输出 131,072 token。

DeepInfra 通过 OpenAI 兼容的 API，以 fp8 精度和零数据保留的方式提供这两个模型。本指南介绍两个模型的架构、推理控制、采样和集成。关于发布公告、价格和基准测试表，请参阅 DeepInfra 上的 Hy4 和 Hy4 Flash。

模型字符串：**`tencent/Hy4`** 和 **`tencent/Hy4-flash`**

## 相比 Hy4 预览版的变化

Hy4 预览版于 2026 年 8 月发布，是一个同等规模的纯文本模型。腾讯于 2026 年 11 月初发布 Hy4，称其“大幅扩大了预训练和后训练的规模”，随后于 11 月 17 日推出 Hy4 Flash。以下所有数据均来自腾讯自身。

- **视觉与计算机操作。** Hy4 增加了图像理解（细粒度细节、复杂图表）以及跨命令行和图形界面的计算机操作工作流，并在 Blender 和 CAD 等软件上进行了训练。
- **agentic 与长上下文工作。** 腾讯报告称“在指令遵循、长上下文理解、长周期任务和深度研究方面取得重大提升”。
- **搜索准确性。** 时效性检索上的幻觉率从 15.76% 降至 5.45%，推测性错误从 23.1% 降至 5.6%。
- **新的低成本档位。** Hy4 Flash 在腾讯内部的日常任务基准 WorkIndex 上得分 42.1，略高于 Hy4 预览版的 39.7（Hy4 为 51.4），而每个任务的平均成本仅为预览版的 1/13。
- **许可证。** Hy4 预览版以 Apache 2.0 发布。Hy4 和 Hy4 Flash 使用 [Tencent Hy License 1.0](https://huggingface.co/tencent/Hy4/blob/main/LICENSE)，该许可证源自 Apache 2.0，并为大型 Model-as-a-Service 业务增加了商业条款。在基于权重构建之前，请阅读许可证文本；我们的[开放权重模型许可证指南](https://deepinfra.com/blog/open-weight-model-licenses)介绍了需要注意的内容。

## 技术架构

|  | Hy4 | Hy4 Flash |
| --- | --- | --- |
| 参数 | 总计 770B，激活 49B（视觉编码器另有 1.23B 激活） | 总计 220B，包括 63.5B 的 Engram n-gram 嵌入；文本 11.3B + 视觉 0.43B 激活 |
| 层数 | 78：1 个稠密层 + 77 个 MoE 层 | 42：1 个稠密层 + 41 个 MoE 层 |
| 隐藏层大小 | 6,144 | 3,072 |
| 专家 | 256 个路由 + 1 个共享；激活 top 8 | 512 个路由（LatentMoE）+ 1 个共享；激活 16 个 |
| 注意力 | 带 IndexCache 的门控 DeepSeek Sparse Attention，采用多头潜在注意力形式 | 稀疏注意力（IndexPool）与滑动窗口注意力以 1:3 交错 |
| 注意力细节 | 64 个头；查询和 KV 压缩维度为 2,048 和 512；索引器 32 头 × 128 维，选取前 2,048 个 token | — |
| 残差路径 | Identity Hyper-Connections，4 条残差流 | Identity Hyper-Connections |
| 投机解码 | 内置 DFly2 草稿模型（5 层，3.3B） | 内置 DFly2 草稿模型（0.85B） |
| 视觉 | 40 层 ViT，16 × 16 图像块，动态分辨率 | 由 SigLIP2-So400m 改造的编码器，通过 MLP 投影器连接 |
| 词表 | 120,832 | — |
| 上下文 | 1,048,576 token | 1,048,576 token |

*来源：腾讯的 [Hy4](https://huggingface.co/tencent/Hy4) 和 [Hy4 Flash](https://huggingface.co/tencent/Hy4-flash) 模型卡。*

**Hy4 的稀疏注意力。** Hy4 借用了 DeepSeek Sparse Attention：索引器对过去的 token 打分，每个查询只关注前 2,048 个。IndexCache 在各层之间复用这些稀疏索引，因此索引器无需在每一层重新计算。结合潜在（压缩）注意力，这使长上下文的显存和计算保持在可控范围内。

**Flash 如何降低成本。** Flash 做了三项架构改动：混合注意力（每三个滑动窗口层搭配一个稀疏层）、LatentMoE（在更低维的潜在空间中运行的路由专家）以及 Engram——它通过哈希查找检索学到的二元组和三元组表示，以此增强主干网络。腾讯表示，这些改动结合起来把 KV 缓存缩小到 Hy4 的 1/6。强化学习还将 Flash 的平均端到端输出 token 减少了 50%。

**DFly2。** 两个模型都内置一个并行的投机解码草稿模型，它复用主模型的 KV 缓存和稀疏索引，因此长上下文下的草稿生成依然廉价。

## 基准测试与定价一览

**基准测试。** 在 [Artificial Analysis 的 Intelligence Index v5.0.1](https://artificialanalysis.ai/models/tencent-hy4) 上，Hy4 得分为 35，在 37 个参数量超过 150B 的开放权重模型中排名第三。[Hy4 Flash](https://artificialanalysis.ai/models/tencent-hy4-flash) 得分为 24，Artificial Analysis 称其“价格实惠”且“高度简洁”。在腾讯自己对 579 个真实金融任务的评估中（由金融专业人士评分），Hy4 获得 3.04 分（满分 4 分），领先于 DeepSeek-V4.1-Flash-1017、Kimi K3.1 Pro 和 GLM-5.3。腾讯还指出，在研究级数学、长周期编码和高级视觉问答方面，与顶级专有模型之间存在“明显差距”。发布帖中包含完整表格。

**定价。** 在 DeepInfra 上，Hy4 每百万输入 token 收费 $0.834，每百万输出 token 收费 $2.501；Hy4 Flash 分别为 $0.07 和 $0.281（价格为 2026-12-14 时点）。缓存输入分别为 $0.042 和 $0.003。Flash 的输入价格比 Hy4 便宜约 92%，输出价格便宜 89%。

## 入门

两个模型都使用 DeepInfra 的 OpenAI 兼容 API：

- **基础 URL：** `https://api.deepinfra.com/v1/openai`
- **端点：** `POST /chat/completions`
- **认证头：** `Authorization: Bearer $DEEPINFRA_API_KEY`

[Hy4](https://deepinfra.com/tencent/Hy4/api) 和 [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash/api) 的 API 页面列出了完整的 schema。

### 参数

| 参数 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `model` | string | — | `tencent/Hy4` 或 `tencent/Hy4-flash` |
| `messages` | array | — | 文本，另可包含**每次请求一张图片**，以 `image_url` 部分传入 |
| `reasoning_effort` | string | 开启思考 | `none` 给出不经过推理的直接回答；`low`、`medium`、`high` 和 `xhigh` 保持推理开启 |
| `max_tokens` | integer | — | 最高 131,072 |
| `temperature` | float | 1 | 腾讯推荐 0.9 |
| `top_p` | float | 1 | 腾讯推荐 1.0 |
| `top_k` | integer | 0（关闭） | 在 OpenAI SDK 中通过 `extra_body` 传入 |
| `presence_penalty` / `frequency_penalty` | float | 0 | −2 到 2 |
| `stream` | boolean | false | 服务器发送事件 |
| `stop` | string / array | — | 停止序列 |
| `n` | integer | 1 | 1–4 个补全 |
| `response_format` | object | text | `json_object` 或 `json_schema` |
| `tools` / `tool_choice` | array / string | — | `auto`、`required` 或 `none` |
| `prompt_cache_key` | string | — | 将重复前缀路由到同一缓存 |
| `seed` | integer | random | 不保证确定性 |

### 推理控制与采样

两个模型默认都会思考，针对数学、编码和复杂任务进行深入的链式思考。将 `reasoning_effort` 设为 `none` 可获得不经推理的直接回答；任何其他值（`low`、`medium`、`high`、`xhigh`）都会保持推理开启。腾讯自己的自托管模板用 `no_think` 和 `high` 实现同一开关；在 DeepInfra 上，请使用上面的 OpenAI 风格取值。

腾讯为两个模型推荐 `temperature=0.9` 和 `top_p=1.0`。DeepInfra 的默认值都是 1，因此请显式设置 temperature。

何时关闭推理：大批量抽取、分类和格式化步骤，在这些场景中推理只会增加输出 token 而不会提升质量。多步编码、分析和 agent 规划则应保持开启。

### Python：使用 Hy4 调用工具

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

### Python：使用 Hy4 输入图像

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

每次请求发送一张图片；如果有多个图表，请拆分到多次请求中，或合并成一张图片。

### Python：Hy4 Flash，关闭推理进行结构化抽取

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

在两个模型之间切换只需修改一行 `model`，这让你很容易测试 Flash 对某个步骤是否足够好。

### 上下文与输出限制

这些模型没有 16,384 token 的输出上限。在 DeepInfra 上，两者都支持最多 **131,072 个输出 token**，位于输入和输出共享的 1,048,576 token 上下文窗口内。

两个模型默认都会推理，因此设置 `max_tokens` 时要考虑推理消耗，并检查 `finish_reason` 是否为 `"length"`，以发现被截断的回答。对于会反复发送系统提示词和工具列表的长 agent 会话，`prompt_cache_key` 会让重复前缀命中同一缓存；[提示缓存保留](https://deepinfra.com/blog/prompt-cache-retention)说明了缓存条目能保持多久的热度。

## 结论

Hy4 是腾讯迄今为止最强的开放权重模型：在 Artificial Analysis 指数上位列大型开放权重模型第三，具备稀疏注意力、内置投机解码草稿模型、视觉能力和 100 万 token 上下文。Hy4 Flash 用混合注意力、LatentMoE 和 Engram 将同一系列缩小到约 12B 激活参数，腾讯自己的测试显示它在日常工作上略优于 Hy4 预览版，而成本只有其一小部分。

在 DeepInfra 上，两者均以 fp8 运行，零数据保留，最多可输出 131,072 个 token，并且可以按请求关闭推理。最需要检查的是许可证：两者都从 Apache 2.0 改为了 Tencent Hy License 1.0。

**后续步骤**

- **试用两个模型。** 打开 [Hy4](https://deepinfra.com/tencent/Hy4) 和 [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) 模型页面，创建 API 密钥，并运行上面的示例。
- **按难度路由。** 抽取和格式化使用关闭推理的 Flash，长周期编码与分析使用开启推理的 Hy4。
- **比较精度选项。** 两者在 DeepInfra 上都以 FP8 运行；在我们的 [FP8 与专用推理端点](https://deepinfra.com/blog/fp8-dedicated-inference-endpoints)指南中了解各服务商如何比较。
- **更多关于 Hy4：** [DeepInfra 上的 Hy4 和 Hy4 Flash](https://deepinfra.com/blog/hy4-deepinfra)

相关文章

[![OpenClaw 最佳模型：agentic 工作负载的优选](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/best-models.png)](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)[OpenClaw 最佳模型：agentic 工作负载的优选](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)<p>第一次配置 OpenClaw 时，模型选择器看起来像是一个不起眼的配置细节。其实不然。你接入的模型决定了你的 agent 是能可靠地完成任务，还是会在多步工作流进行到一半时崩溃。它还决定了你为每个完成的任务支付多少费用，而不仅仅是为每个 token 支付多少。而且它还决定了你的 [&hellip;]</p>

[![GLM-4.7-Flash API 基准测试：延迟、吞吐量与成本](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/API-performance-benchmarking-in-action_resized.webp)](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)[GLM-4.7-Flash API 基准测试：延迟、吞吐量与成本](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)<p>关于 GLM-4.7-Flash GLM-4.7-Flash 是 Z.AI 于 2026 年 1 月发布的开放权重推理模型。它基于混合专家（MoE）Transformer 架构，总参数 300 亿，而每次推理仅激活约 30 亿——使其在所属能力级别中异常高效。该模型被设计为 Z.AI 旗舰 GLM-4.7 的轻量、高性价比替代方案，经过优化 [&hellip;]</p>

[![用 DeepInfra 和 LangChain 构建 RAG 应用](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/07/rag-app.png)](https://deepinfra.com/blog/building-a-rag-application)[用 DeepInfra 和 LangChain 构建 RAG 应用](https://deepinfra.com/blog/building-a-rag-application)<p>向一个基础语言模型询问你公司的退款政策，它会自信、流畅地回答，却完全不知道你的政策到底写了什么。事实存在于你的 PDF、内部 wiki 和工单历史中，而模型在训练时从未见过这些内容。检索增强生成通过获取 [&hellip;] 来填补这一空白</p>

[查看全部](https://deepinfra.com/blog)
