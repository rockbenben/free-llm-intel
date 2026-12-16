---
vendor: deepinfra
title: Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)
original_title: 
url: https://deepinfra.com/blog/hy4-model-overview
date: 2026-12-14
lang: zh
captured: 2026-12-16
extractor: readability-v1
translator: mt
status: translated
body_sha: a96de5c04e6c
---

# 腾讯 Hy4：模型概述和 API 指南（Hy4 和 Hy4 Flash）

DeepInfra 发布于 2026.12.14

![腾讯Hy4：型号概述及API指南（Hy4和Hy4 Flash）](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/12/hy4-model-overview-header.png)

Hy4是腾讯Hy团队的旗舰机型家族，DeepInfra为其两个成员提供服务。 [Hy4](https://deepinfra.com/tencent/Hy4) 是一个 770B 参数的专家混合模型，每个代币有 49B 个活跃参数，专为长期代理工作、编码、计算机使用和金融而构建。 [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) 是低成本层：总共 220B 参数，大约 12B 活动参数，针对日常生产力任务进行调整。两者都以文本和图像作为输入，返回文本，并支持 1,048,576 个令牌上下文窗口，在 DeepInfra 上最多支持 131,072 个输出令牌。

DeepInfra 通过 OpenAI 兼容的 API 以零数据保留的方式为 fp8 的两种模型提供服务。本指南涵盖了两种模型的架构、推理控制、采样和集成。有关发布公告、价格和基准表，请参阅 DeepInfra 上的 Hy4 和 Hy4 Flash。

型号字符串：**`tencent/Hy4`** 和 **`tencent/Hy4-flash`**

## Hy4 预览版有何变化

Hy4 预览版于 2026 年 8 月作为相同尺寸的纯文本模型发布。腾讯于 2026 年 11 月初发布了 Hy4，称其“大幅提升了训练前和训练后的规模”，并于 11 月 17 日发布了 Hy4 Flash。以下所有数据均为腾讯自己的数据。

- **视觉和计算机使用。** Hy4 增加了图像理解（细粒度细节、复杂图表）和跨命令行和图形界面的计算机使用工作流程，并提供 Blender 和 CAD 等软件培训。
- **代理和长情境工作。** 腾讯报告“在指令遵循、长情境理解、长视野任务和深入研究方面取得了重大进展”。
- **搜索准确率。** 时间敏感检索的幻觉率从 15.76% 下降到 5.45%，推测错误从 23.1% 下降到 5.6%。
- **新的低成本层。** Hy4 Flash 在腾讯内部日常任务 WorkIndex 基准上得分为 42.1，略高于 Hy4 预览版的 39.7（Hy4：51.4），是预览版每项任务平均成本的 1/13。
- **许可证。** Hy4 预览版在 Apache 2.0 下发布。 Hy4和Hy4 Flash使用[腾讯Hy许可证1.0](https://huggingface.co/tencent/Hy4/blob/main/LICENSE)，该许可证源自Apache 2.0，并为大型模型即服务业务添加了商业条款。在开始使用权重之前，请阅读许可文本；我们的[开放权重模型许可证](https://deepinfra.com/blog/open-weight-model-licenses) 指南解释了要寻找的内容。

## 技术架构

|  | Hy4 | Hy4 闪存 |
| --- | --- | --- |
|参数|总共 770B，49B 活动（加上视觉编码器中的 1.23B 活动）|总共 220B 个，包括 63.5B 个 Engram n-gram 嵌入； 11.3B 文字 + 0.43B 视觉主动 |
|层 | 78：1 密 + 77 MoE | 42: 1 密集 + 41 MoE |
|隐藏尺寸 | 6,144 | 6,144 3,072 | 3,072
|专家 | 256 个路由 + 1 个共享；活跃度前 8 名 | 512 路由 (LatentMoE) + 1 共享； 16 活跃 |
|注意|带 IndexCache 的门控 DeepSeek 稀疏注意力，采用多头潜在注意力形式 |稀疏注意力（IndexPool）和滑动窗口注意力交错 1:3 |
|关注详情| 64头；查询和KV压缩2048和512；索引器 32 个头 × 128 个暗淡，顶部 2,048 个令牌 | — |
|剩余路径|身份超连接，4 个剩余流 |身份超连接 |
|推测解码 |内置DFly2绘图仪（5层，3.3B）|内置 DFly2 绘图仪 (0.85B) |
|愿景 | 40 层 ViT，16 × 16 块，动态分辨率 |通过 MLP 投影仪改编自 SigLIP2-So400m 的编码器 |
|词汇| 120,832 | — |
|背景 | 1,048,576 个代币 | 1,048,576 个代币 |

*来源：腾讯的[Hy4](https://huggingface.co/tencent/Hy4)和[Hy4 Flash](https://huggingface.co/tencent/Hy4-flash)模型卡。*

**Hy4 的稀疏注意力。** Hy4 借用 DeepSeek 稀疏注意力：索引器对过去的标记进行评分，每个查询关注前 2,048 个。 IndexCache 跨层重用这些稀疏索引，因此索引器不会在每一层中重新计算它们。与潜在（压缩）注意力相结合，这可以控制长上下文记忆和计算。

**Flash 如何削减成本。** Flash 进行了三项架构更改：混合注意力（每个稀疏层有三个滑动窗口层）、LatentMoE（在低维潜在空间中运行的路由专家）和 Engram，它通过通过哈希查找检索到的学习二元组和三元组表示来增强主干网络。腾讯表示，他们将 KV 缓存合并到 Hy4 的 1/6。强化学习还将 Flash 的平均端到端输出令牌减少了 50%。

**DFly2.** 两个模型都附带一个并行推测解码起草器，它重用主模型的 KV 缓存和稀疏索引，这使得在长上下文中起草成本低廉。

## 基准和定价一览

**基准测试。** 在[人工分析智能指数 v5.0.1](https://artificialanalysis.ai/models/tencent-hy4) 上，Hy4 得分为 35，在 150B 参数以上的 37 个开放权重模型中排名第三。 [Hy4 Flash](https://artificialanalysis.ai/models/tencent-hy4-flash) 得分 24，Artificial Analysis 形容其“价格合理”且“高度简洁”。在腾讯自己对金融专业人士评分的 579 项真实金融任务进行的评估中，Hy4 得分为 3.04（满分 4），领先于 DeepSeek-V4.1-Flash-1017、Kimi K3.1 Pro 和 GLM-5.3。腾讯还指出，在研究级数学、长视野编码和高级视觉问答方面，与顶级专有模型存在“显着差距”。发布帖子有完整的表格。

**定价。** 在 DeepInfra 上，Hy4 每百万输入代币的成本为 0.834 美元，每百万输出代币的成本为 2.501 美元，Hy4 Flash 的成本为 0.07 美元和 0.281 美元（截至 2026 年 12 月 14 日的定价）。缓存输入为 $0.042 和 $0.003。 Flash 在输入方面比 Hy4 便宜约 92%，在输出方面便宜 89%。

## 开始使用

两种模型都使用 DeepInfra 的 OpenAI 兼容 API：

- **基本网址：** `https://api.deepinfra.com/v1/openai`
- **端点：** `POST /chat/completions`
- **授权标头：** `Authorization: Bearer $DEEPINFRA_API_KEY`

[Hy4](https://deepinfra.com/tencent/Hy4/api) 和 [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash/api) 的 API 页面列出了完整架构。

＃＃＃ 参数

|参数|类型 |默认 |笔记|
| --- | --- | --- | --- |
| `model` |字符串| — | `tencent/Hy4` 或 `tencent/Hy4-flash` |
| `messages` |数组| — |文本，加上 **每个请求一张图像** 作为 `image_url` 部分 |
| `reasoning_effort` |字符串|思考| `none`直接给出答案，无需推理； `low`、`medium`、`high` 和 `xhigh` 继续推理 |
| `max_tokens` |整数 | — |高达 131,072 |
| `temperature` |浮动| 1 |腾讯推荐0.9 |
| `top_p` |浮动| 1 |腾讯推荐1.0 |
| `top_k` |整数 | 0（关闭）|通过OpenAI SDK中的`extra_body`传递 |
| `presence_penalty` / `frequency_penalty` |浮动| 0 | −2 到 2 |
| `stream` |布尔 |假 |服务器发送的事件 |
| `stop` |字符串/数组| — |停止序列|
| `n` |整数 | 1 | 1-4 次完成 |
| `response_format` |对象|文字| `json_object` 或 `json_schema` |
| `tools` / `tool_choice` |数组/字符串| — | `auto`、`required` 或 `none` |
| `prompt_cache_key` |字符串| — |将重复的前缀路由到同一缓存 |
| `seed` |整数 |随机|无法保证确定性 |

### 推理控制和采样

这两种模型都默认进行思考，对数学、编码和复杂任务都有深刻的思考链。将`reasoning_effort`设置为`none`即可直接响应，无需推理；任何其他值（`low`、`medium`、`high`、`xhigh`）继续推理。腾讯自己的自托管模板使用`no_think`和`high`用于同一台交换机；在 DeepInfra 上，使用上面的 OpenAI 样式值。

腾讯推荐这两种型号为`temperature=0.9`和`top_p=1.0`。 DeepInfra 的默认值是 1 和 1，因此需要明确设置温度。

何时关闭推理：大量提取、分类和格式化步骤，其中推理会添加输出标记而不增加质量。保持开启以进行多步骤编码、分析和代理规划。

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

每个请求发送一张图像；对于多个图表，将它们拆分为多个请求或将它们组合成一张图像。

### Python：Hy4 Flash，带推理功能的结构化提取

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

两个模型之间的切换是对 `model` 的一行更改，这使得可以轻松测试 Flash 对于给定步骤是否足够好。

### 上下文和输出限制

这些模型没有 16,384 个代币的输出上限。两者在 DeepInfra 上接受最多 **131,072 个输出令牌**，在输入和输出共享的 1,048,576 个令牌上下文窗口内。

两种模型默认都会进行推理，因此请在考虑推理的情况下设置 `max_tokens`，并检查 `finish_reason` 中的 `"length"` 以捕获截断的答案。对于重新发送系统提示和工具列表的长时间代理会话，`prompt_cache_key` 在同一缓存上保留重复的前缀； [提示缓存保留](https://deepinfra.com/blog/prompt-cache-retention) 解释了条目保持温暖的时间。

## 结论

Hy4 是腾讯迄今为止最强的开放权重模型：在 Artificial Analysis 指数的大型开放权重模型中排名第三，具有稀疏的注意力、内置的投机起草者、愿景和 1M 代币背景。 Hy4 Flash 通过混合注意力、LatentMoE 和 Engram 将同一系列的活动参数降低到约 12B，而腾讯自己的测试使其在日常工作中略高于 Hy4 预览版，而成本仅为 Hy4 的一小部分。

在 DeepInfra 上，两者都以 fp8 运行，数据保留为零，输出令牌高达 131,072 个，通过推理，您可以根据请求关闭。许可证是主要检查的内容：均从 Apache 2.0 迁移到腾讯 Hy License 1.0。

**后续步骤**

- **尝试这两个模型。** 打开 [Hy4](https://deepinfra.com/tencent/Hy4) 和 [Hy4 Flash](https://deepinfra.com/tencent/Hy4-flash) 模型页面，创建 API 密钥，然后运行上面的示例。
- **按难度进行路由。** 使用关闭推理的 Flash 进行提取和格式化，使用开启推理的 Hy4 进行长视野编码和分析。
- **比较精度选项。** 两者都在 DeepInfra 上以 FP8 运行；请参阅我们的指南中的提供商与 [FP8 和专用推理端点](https://deepinfra.com/blog/fp8-dedicated-inference-endpoints) 的比较。
- **有关 Hy4 的更多信息：** [DeepInfra 上的 Hy4 和 Hy4 Flash](https://deepinfra.com/blog/hy4-deepinfra)

相关文章

[![OpenClaw 的最佳模型：代理工作负载的首选](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/best-models.png)](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)[OpenClaw 的最佳模型：代理工作负载的首选](https://deepinfra.com/blog/best-models-openclaw-agentic-workloads)<p> 第一次配置 OpenClaw 时，模型选择器看起来像是一个次要的配置详细信息。事实并非如此。您连接的模型决定您的代理是否可靠地完成任务，还是在多步骤工作流程中中途崩溃。它设置了您为每个完成的工作支付的费用，而不仅仅是每个代币。它决定了您的 [...]</p>

[![GLM-4.7-Flash API 基准：延迟、吞吐量和成本](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/04/API-performance-benchmarking-in-action_resized.webp)](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)[GLM-4.7-Flash API 基准：延迟、吞吐量和成本](https://deepinfra.com/blog/glm-4-7-flash-api-benchmarks)<p>关于 GLM-4.7-Flash GLM-4.7-Flash 是 Z.AI 于 2019 年发布的开放权重推理模型2026 年 1 月。它建立在混合专家 (MoE) Transformer 架构之上，具有 300 亿个总参数，每次推理仅约 30 亿个活跃参数，使其在其能力类别中异常高效。该模型被设计为 Z.AI 旗舰产品 GLM-4.7 的轻量级、经济高效的替代品，经过优化 […]</p>

[![使用 DeepInfra 和 LangChain 构建 RAG 应用程序](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/07/rag-app.png)](https://deepinfra.com/blog/building-a-rag-application)[使用 DeepInfra 和 LangChain 构建 RAG 应用程序](https://deepinfra.com/blog/building-a-rag-application)<p> 向基本语言模型询问您公司的退款政策，它会自信、流畅地回答，并且不知道您的政策实际内容是什么。这些事实存在于您的 PDF、内部 wiki 和票证历史记录中，而模型在训练期间从未见过这些内容。检索增强生成通过获取 […]</p> 缩小了这一差距

[查看全部](https://deepinfra.com/blog)
