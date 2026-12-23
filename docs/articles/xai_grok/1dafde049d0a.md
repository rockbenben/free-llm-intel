---
vendor: xai_grok
title: 介绍 Voice Agent Builder
original_title: Introducing the Voice Agent Builder
url: https://x.ai/news/grok-voice-agent-builder
date: 2026-07-01
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: a48116808d30
---

无需编写任何代码，即可在两分钟内创建个性化语音智能体。

今天，我们发布 Voice Agent Builder 测试版。这是一个无代码平台，用于在 [Grok Voice](https://x.ai/news/grok-voice-think-fast-1) 上配置面向实际业务的语音智能体。

它面向需要大规模部署语音智能体，但不希望从头搭建周边技术栈的运营者和开发者。平台集中提供电话接入、知识检索、工具、安全限制、MCP 和可观测性。使用者也可以保留独立的现有基础设施，通过 SIP 接入已有号码，连接自己的 API 和 MCP 服务器，或使用 WebSocket 接入自有客户端。

多数语音系统由语音转文字、语言模型及文本转语音三个 API 串联组成，常常由不同供应商托管。每一次中转都会增加成本、延迟和潜在故障。Voice Agent Builder 则为 Grok Voice 的端到端语音系统提供统一界面，与模型紧密集成，而非将三个组件拼接在一起。

[完整语音智能体创建演示](https://data.x.ai/releases/voice/agent-builder/builder-demo.mp4)

## [使用高难度真实通话训练](https://grok.com/news/grok-voice-agent-builder#trained-on-the-hardest-calls-we-could-find)

真实电话会遇到低质量通话音频、背景噪音、浓重口音、打断及中途改变主意的来电者。相关工作流程可能包含不明确的请求、几十个工具以及 25 种以上语言中的任意一种。

我们基于这些通话训练 [Grok Voice](https://x.ai/news/grok-voice-think-fast-1)。τ-voice Bench 在相同条件下评估智能体。

| 模型 | τ-voice Bench 全领域得分 |
| --- | ---: |
| Grok Voice 1.0 | 67.3% |
| Gemini 3.1 Flash Live | 43.8% |
| GPT Realtime 1.5 | 35.3% |

## [两分钟创建智能体](https://grok.com/news/grok-voice-agent-builder#two-minutes-to-an-agent)

配置十分简单：用自然语言描述通话流程，附加业务文档、工具及安全限制，约两分钟便可创建可运行的智能体。

### [学习你的业务知识](https://grok.com/news/grok-voice-agent-builder#teach-it-your-business)

首先为智能体编写描述通话流程的提示词。模型可以实时推理，因此能够遵循较长指令并处理含糊的请求。

智能体所需的知识来自**知识库**。用户可以上传纯文本、Markdown、Word、PowerPoint、Excel、HTML、JSON 等常见格式的文档，智能体会在通话中检索相关内容。文档通过集合（Collections）组织，可以在多个智能体间共享，避免将业务政策、产品规格及操作手册重复写入每条提示词。

### [执行实际操作](https://grok.com/news/grok-voice-agent-builder#take-action)

理解业务只完成了客服或销售通话的一半，智能体还需要执行操作，例如查询信息、修改记录、转接电话或在通话后跟进。

借助**工具和连接器**，预约智能体可以在 Google Calendar 或 Outlook Calendar 中预约，并通过邮件服务商发送确认；客服智能体可以通过 API 查询订单状态或在业务系统内申请退款。如果答案不在文档中，还可以搜索网页或 X 获取最新公开信息。工单可以在 Linear 或 Notion 中管理，文件可来自 Google Drive 或 OneDrive。

如果来电者需要人工帮助，智能体可将电话转接至团队。任务完成后可以自然结束通话。通话期间，还会实时发出通知，让团队了解操作并在需要时介入。

官方展示的工具示例包括 `search_help_center`（查找帮助中心）和 `transfer_to_human`（转接人工）。

### [设置音色和电话号码](https://grok.com/news/grok-voice-agent-builder#give-it-a-voice-and-a-number)

智能体可以使用任意内置音色，或通过约两分钟的授权录音克隆品牌声音。每个账户包含一个免费电话号码，可用于首次测试及实际业务接入；直接 SIP 支持从主流电话服务商接入已有号码。也可以不使用电话，直接在浏览器中测试修改。

### [查看通话记录](https://grok.com/news/grok-voice-agent-builder#review-the-calls)

每通电话都会录音及转录，用户可以回放音频、阅读转录文本，并查看智能体调用了哪些工具。安全限制可禁止特定行为，例如复述支付卡号码或讨论提示词设定之外的话题。

## [费用](https://grok.com/news/grok-voice-agent-builder#what-it-costs)

xAI 主张定价简单透明。智能体按照 API 费率计费（公告发布时为[每分钟音频 0.08 美元](https://docs.grok.com/developers/pricing#voice-api-pricing)），已包含语音音色且不收取单独平台费。使用免费分配的电话号码通话，另收每分钟 0.01 美元。

其他语音技术栈通常为识别、推理、合成及平台分别计费，每个组件拥有独立计量和价格。该平台旨在将计量方式简化，直接按通话量计算。

## [立即体验](https://grok.com/news/grok-voice-agent-builder#try-it)

与其看基准分数，语音智能体更适合通过实际听感判断。可以创建一个智能体，为其配置复杂工作流程，然后拨打电话体验。

[免费试用](https://console.x.ai/team/default/voice/agents?campaign=agent-builder-blog&builder=1&utm_source=website&utm_medium=referral&utm_campaign=agent-builder-blog) · [了解语音智能体](https://grok.com/product/voice)
