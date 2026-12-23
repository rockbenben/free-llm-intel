---
vendor: deepinfra
title: MiMo-V2.6-Pro：模型文档与集成指南
original_title: MiMo-V2.6-Pro: Model Documentation & Integration Guide
url: https://deepinfra.com/blog/mimo-v2-6-pro-model-documentation-integration-guide
date: 2026-11-04
lang: zh
captured: 2026-11-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 93566976c308
---

![MiMo-V2.6-Pro：模型文档与集成指南](https://deepinfrabldev.wpenginepowered.com/wp-content/uploads/2026/10/MiMo-V2.6-Pro-Integration-Guide.png)

*原文于 2026 年 11 月更新。*

[MiMo-V2.6-Pro](https://deepinfra.com/XiaomiMiMo/MiMo-V2.6-Pro) 是一款为全模态智能与自主 智能体工作流打造的旗舰稀疏 混合专家（MoE）模型。它的总参数为 1.02 万亿，推理时激活 420 亿参数，原生即为在单一、统一的架构内处理文本、图像、视频和音频而构建。

MiMo-V2.6-Pro 有 1,048,576 token（1M）的上下文窗口，并通过大规模混合强化学习做了优化，为高要求的技术任务而设计，包括长时编码、复杂的多工具交互，以及企业级的网络安全分析。

## 关键创新与近期更新

小米 把 MiMo-V2.6-Pro 定位为 V2.6 系列的旗舰，并引入了几项面向 AI 自我改进与多模态推理的方法。

### 混合强化学习：「You Only RL Once」

MiMo-V2.6-Pro 的核心是 小米 称为「You Only RL Once」的训练思路。它不是为不同领域分别跑一遍强化学习（RL），而是在编码、通用 智能体任务、视觉处理与网络安全上，用一次混合的 RL 训练完成。这让各项能力彼此加强，目标是把策略迁移到训练中没有直接覆盖的场景里去。

与之配套的是一套 小米 称为 Groupwise Agentic Grading 的自我改进回路，它使用完全异步的 Group Relative Policy Optimization（GRPO）。这套系统评估并排序模型自己的 执行轨迹，把它引向更高效的解题路径，同时在对齐上施加对抗性筛查。

### 全模态能力

MiMo-V2.6-Pro 内置一个专门的 6.81 亿参数 MiMo Vision Transformer（ViT）以及独立的音频编码器，因而可以同时分析多种数据类型。配上 1M token 的上下文窗口，模型可处理整个代码仓库、超长的工具轨迹和多会话的 智能体运行而不丢上下文。

### 生态集成

权重在 Hugging Face 与 ModelScope 上可得。模型已集成进 小米 自家的 AI Studio 和 MiMo Code，并支持通过 SGLang 与 vLLM 服务框架部署。

## 性能基准

下表反映的是 小米 自己发布的、针对 Claude Opus 5 与 GPT-5.6 Sol 的 基准对比；这些是厂商自报的数字，而不是第三方独立复现的结果，阅读时应当据此判断。

| **Benchmark（类别）** | **MiMo-V2.6-Pro** | **Claude Opus 5** | **GPT-5.6 Sol** |
| --- | --- | --- | --- |
| DeepSWE v1.1（编码） | 71.9 | 74.0 | 73.0 |
| AutomationBench v1.0.6（通用智能体） | 53.1 | 50.3 | 45.8 |
| OSWorld-Verified（通用智能体） | 82.0 | 83.4 | 83.0 |
| GDPVal 2.1 — AA（推理，Elo） | 1673 | 1708 | 1588 |
| Terminal Bench 2.1（终端/操作系统） | 89.9 | 89.1 | 88.8 |
| MiMo Visual Coding（视觉智能体） | 72.3 | 70.0 | 73.4 |

### 专门的强项

以下同样都是 小米 自报的数字：

- 网络安全：在 CyberGym 上 94.0，在 MiMo Cyber Bench 上 80.2，面向漏洞利用验证与自主威胁消解。
- 科学研究：在「co-scientist」类用例中，小米 报告该模型被用来协助设计面向环境吸附的金属有机框架，工作包括文献综述与假设生成。
- 创意工程：原生支持 MIDI 生成、管弦乐编曲与端到端的视频创作，包括按节拍对齐的剪辑。

## 技术架构

为了在这么大尺度上仍保持推理速度，MiMo-V2.6-Pro 用了几项架构上的优化：

- 稀疏 MoE：共 70 层（60 层滑动窗口注意力 / 10 层全局注意力），在效率与长程依赖建模之间取得平衡。
- Multi-Token Prediction（MTP）：一个 5 层的推测解码器每次前向传播最多预测 7 个 token，用以提升吞吐。
- 推测解码：采用 EAGLE 风格的算法并行校验多个 token，以降低延迟。

## MiMo-V2.6-Flash：更轻量的选择

[MiMo-V2.6-Flash](https://deepinfra.com/XiaomiMiMo/MiMo-V2.6-Flash) 是同一 V2.6 系列中更注重效率的模型。它采用稀疏 MoE 架构，总参数 3,090 亿，激活参数 150 亿；使用同样的混合强化学习方法训练，保留 1,048,576 token 上下文窗口及文本、图像、视频和音频输入能力。发布时 DeepInfra 的价格为每百万输入 token 0.14 美元、每百万输出 token 0.28 美元，比 Pro 约低 64%，与小米自营 API 相同。

据小米自报，大部分编码和智能体基准中 Flash 与 Pro 的差距在几分以内：

| 基准（类别） | MiMo-V2.6-Pro | MiMo-V2.6-Flash |
| --- | --- | --- |
| DeepSWE v1.1（编码） | 71.9 | 67.9 |
| AutomationBench v1.0.6（通用智能体） | 53.1 | 52.3 |
| Terminal Bench 2.1（终端/操作系统） | 89.9 | 87.6 |
| CyberGym（网络安全） | 94.0 | 95.1 |
| ExploitBench（网络安全） | 47.9 | 25.3 |

两款模型在 ExploitBench 等网络安全评测上的差距最为明显。原文建议将 Pro 用于复杂、长时间任务，Flash 用于成本敏感的大量智能体步骤。独立评测机构 [Artificial Analysis](https://artificialanalysis.ai/models/mimo-v2-6-flash/providers) 的智能指数中，Flash 为 27、Pro 为 30，并在 DeepInfra 的 Flash 端点上测得 0.0% 错误率。要切换模型，可将下面示例的模型标识改为 `XiaomiMiMo/MiMo-V2.6-Flash`。

## 开始使用 API

MiMo-V2.6-Pro 的 API 使用标准的 [OpenAI 兼容 HTTP POST 端点](https://docs.deepinfra.com/quickstart)，因此能轻松接入现有工作流。

### 身份验证

请求需要通过标准 HTTP Authorization 请求头传入一个 API 密钥。

`Authorization: Bearer <YOUR_API_KEY>`

`Content-Type: application/json`

### API 端点

- 托管（DeepInfra）：https://api.deepinfra.com/v1/openai/chat/completions
- 自托管（SGLang/vLLM）：`http://<host>:<port>/v1/chat/completions`
- 模型标识符：XiaomiMiMo/MiMo-V2.6-Pro 或 XiaomiMiMo/MiMo-V2.6-Pro-RL，与其余所有托管模型一同列在 [DeepInfra 模型目录](https://docs.deepinfra.com/models) 中

### 实现示例（Python）

```
import os
import requests

api_key = os.environ.get("DEEPINFRA_API_KEY")
url = "https://api.deepinfra.com/v1/openai/chat/completions"

payload = {
    "model": "XiaomiMiMo/MiMo-V2.6-Pro",
    "messages": [{"role": "user", "content": "Explain the role of sparse MoE in LLMs."}],
    "temperature": 1.0,
    "top_p": 0.95
}

response = requests.post(url, headers={"Authorization": f"Bearer {api_key}"}, json=payload)
print(response.json())
```

### 常用参数

| **参数** | **类型** | **说明** |
| --- | --- | --- |
| messages | array | 必填。支持文本、图像、视频和音频输入。 |
| temperature | float | 推荐：1.0。 |
| tools | array | 供 智能体工作流调用的函数列表 — 见 DeepInfra 的 [函数调用指南](https://deepinfra.com/blog/deepinfra-function-calling-guide)。 |
| max_tokens | integer | 1M 上下文窗口内的最大 token 数。 |

## 定价与用量（原文更新时）

价格随消耗递增并按每 100 万 token 计费，[缓存输入 token 还有大幅折扣](https://docs.deepinfra.com/chat/prompt-caching)。MiMo-V2.6-Pro 以及其余所有托管模型的完整当前费率都在 [DeepInfra 定价页](https://deepinfra.com/pricing) 上。其他托管商和平台可参考[MiMo-V2.6-Pro API 提供商比较](https://deepinfra.com/blog/best-mimo-v2-6-pro-api-providers)。

| **模型变体** | **输入（缓存未命中）** | **输入（缓存命中）** | **输出** |
| --- | --- | --- | --- |
| MiMo-V2.6-Pro | $0.387 / 1M tokens（$0.43 的九折） | $0.0032 / 1M tokens | $0.783 / 1M tokens（$0.87 的九折） |
| MiMo-V2.6-Flash | $0.14 / 1M tokens | $0.0028 / 1M tokens | $0.28 / 1M tokens |

- 按用量计费：价格与消耗直接挂钩，按每 100 万 token 计费。
- UltraSpeed 模式：小米通过 MiMo Desktop 及自营 API 提供更快的 Pro-UltraSpeed 服务，单独计价；DeepInfra 不提供此模式。

## 结论

MiMo-V2.6-Pro 把万亿参数级的 MoE 架构、原生全模态支持与 1M token 的上下文窗口结合在了一起，为开发者提供了构建长时 智能体应用与安全工具的基础构件。无论工作负载是复杂软件工程还是前沿科学研究，MiMo-V2.6-Pro 都是为生产规模下的推理深度与吞吐而打造的。

想看它与其他近期发布在成本与 基准测试上的对比，可参考我们关于 [DeepSeek V4 Pro 定价与提供商](https://deepinfra.com/blog/deepseek-v4-pro-pricing-guide-2026-providers-cost-analysis) 的报道。需要更多技术细节，请查阅 MiMo-V2.6 技术报告，或 Discord 与 Telegram 上的开发者社区。
