---
vendor: openai
title: Sierra 借助 Codex 在 2 天内完成 3 个月的工作
original_title: Sierra completes 3 months of work in 2 days with Codex
url: https://openai.com/business/customer-stories/sierra-internal-ai-codex
date: 2026-12-04
lang: zh
captured: 2026-12-06
extractor: readability-v1
translator: agent
status: translated
body_sha: 962266b418d9
---

2026 年 12 月 4 日

初创公司

# Sierra 借助 Codex 在 2 天内完成 3 个月的工作

Sierra 使用 Codex 构建并扩展内部 AI 平台，帮助员工查找答案、准备会议、交付代码等。

[开始使用 OpenAI 构建](https://openai.com/startups/)

公司规模：初创公司

行业：科技

产品：Codex

成效

1 周

借助 Codex 让端到端 cloud agent 运行起来所需的时间

成效

90%

Pinecone 上线 3 个月内，团队中使用它的人员占比

成效

2 天

构建基于角色的访问控制所需的时间；不使用 Codex 则预计需要 3 个月

[Sierra](https://sierra.ai/) 构建 AI agent，帮助 DIRECTV、Rocket Mortgage 等公司改善客户体验并发展业务。为了在内部应用同样的技术，Sierra 构建了一个名为 Pinecone 的 AI 平台，帮助员工改变日常工作方式。

Sierra 的 AI Acceleration 团队工程师 Allen Chen 与同事们既用 [Codex⁠](https://openai.com/codex/) 构建 Pinecone，也用它处理员工在平台中的任务。Pinecone 在内部上线 3 个月后，Sierra 已有超过 90% 的员工在使用它。

> “Codex 全程都在为我们提供支持。”

— Allen Chen，Sierra AI Acceleration 团队工程师

## 借助 Codex 在一周内让 cloud agent 运行起来

Sierra 清楚构建 agent harness 需要投入多少工作。agent harness 是模型周围负责管理工具使用和任务执行的软件，而公司早期就曾为客户开发这样的软件。

Allen 表示，构建 agent harness 可能需要整个团队投入数月时间。他的团队希望通过使用现成的 harness 加快进度，腾出工程资源来开发 Sierra 特有的功能，包括隔离内部数据与客户数据的机制，以及用于测试和评估 agent 的定制工具。

团队通过 Codex app server 将 Pinecone 连接到 Codex 的 agent harness。Pinecone 依靠 app server 管理工具、MCP 连接和 skills，启动和停止 thread、创建 side thread，并引导正在进行的工作。

> “我们很清楚，不想把大部分资源投入到重复构建已有的开源软件上；Codex 已经对它进行了优化，并作为一款出色的产品提供给了我们。”

— Allen Chen，Sierra AI Acceleration 团队工程师

团队用两天左右梳理了大部分 sandbox 基础设施和产品方案。借助 Codex app server，他们仅用一周就让端到端 cloud agent 运行了起来。随后，团队又用 Pinecone 加速后续开发。

## 将 agent 融入 Sierra 的日常工作

如今，Sierra 的各个团队都在依赖 Pinecone，包括市场拓展、HR、财务和 agent 开发团队。除了支持员工福利集中投保、回答内部产品和数据问题之外，Pinecone 还会生成会议记录和议程，帮助团队做好准备并按计划推进。它也帮助员工跟进 code review 和 Slack 消息。

随着使用人数增加，对功能和可靠性改进的需求也随之而来。Pinecone 逐渐成为日常运营中不可或缺的一部分，其权限机制也需要跟上。“现在整个公司都依赖它，”Allen 说。

## 两天内交付重大平台升级

为 Pinecone 构建基于角色的访问控制至关重要，但这需要对整个平台做出重大改动。Allen 需要定义角色和权限，在所有相关位置应用它们，为员工提供申请访问权限的方式，并让管理员能够管理用户。

他估计，没有 Codex，这项工作至少需要一个季度。即使不算代码改动，仅重构整个产品并人工检查有无遗漏，就可能需要数周时间。

但 Allen 表示，借助 Codex，他在两天内就完成了基于角色的访问控制改造。Pinecone 和 Codex 帮助他绘制架构图，列出数百个步骤。他批准计划后，Codex 将工作分派给 sub-agent，并行生成 pull request。

随后，Allen 让 Codex orchestrator 在 Sierra 的开发环境中使用浏览器工具验证每个 pull request。它返回了一份报告，其中的测试矩阵列出了已检查的场景。Allen 引导着整个流程，依次完成规划、实施和验证。

这次为期两天的改造涵盖 80 项权限、重大代码改动、访问申请与管理工具、测试，以及在 Sierra 全公司范围内的部署。

> “借助 Codex，我仅用两天就生成了一百多个 pull request 和 50,000 行代码，还让 agent 使用浏览器完成了验证。”

— Allen Chen，Sierra AI Acceleration 团队工程师

Codex 帮助 Sierra 迅速让 Pinecone 运行起来，随后又帮助 Allen 随着使用范围扩大交付必要的改动。“Pinecone 和 Codex 彻底改变了 Sierra 每个人的工作方式，”Allen 说，“所以很难想象在有 agent 之前，工作是什么样的。”

## OpenAI <3 初创公司

[加入社区](https://openai.com/leads/startup/)[开始构建](https://openai.com/startups)

## 获取 OpenAI for Business 更新

产品更新、实用指南、即将举办的活动等。

## 继续阅读

![Braintrust 客户案例配图卡片 1x1](https://images.ctfassets.net/kftzwdyauwt9/7hFHaiuRbzcpJRR9SP9ojI/7ea7e178330cd87d5cd1b00891151ed5/oai_braintrust_1x1.png?w=3840&q=90&fm=webp)

Braintrust 如何借助 Codex 将客户需求转化为代码

2026 年 5 月 29 日

![Gondola — 配图卡片与头图](https://images.ctfassets.net/kftzwdyauwt9/5B8tYqcVtztQ9PNAvMLPLO/8f2fc1472cb497b2d2b8ff82c0c1eeba/Gondola-Option-A-Art-Card-1080x1080.png?w=3840&q=90&fm=webp)

Gondola 团队借助 Codex 构建更多产品，收入翻倍

2026 年 11 月 12 日

![Nextdoor 客户案例 > oai 1x1](https://images.ctfassets.net/kftzwdyauwt9/2VQiKydNUVAutnHRuCIV4S/3262cc8deff3fe49c6b512f854e14dcf/oai_Nextdoor_1x1.png?w=3840&q=90&fm=webp)

Nextdoor 的工程师如何借助 Codex 不受限制地构建

2026 年 6 月 9 日
