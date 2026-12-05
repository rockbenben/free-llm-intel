---
vendor: openai
title: Sierra 在 2 天内完成了 Codex 3 个月的工作
original_title: 
url: https://openai.com/business/customer-stories/sierra-internal-ai-codex
date: 2026-12-04
lang: zh
captured: 2026-12-05
extractor: readability-v1
translator: mt
status: translated
body_sha: c43df081453c
---

2026 年 12 月 4 日

启动

# Sierra 在 2 天内完成了 Codex 3 个月的工作

Sierra 使用 Codex 构建和扩展内部 AI 平台，帮助员工找到答案、准备会议、发布代码等。

[开始使用 OpenAI 构建](https://openai.com/startups/)

公司规模：初创公司

行业：科技

产品：Codex

结果

1周

获得与 Codex 一起运行的端到端云代理

结果

90%

在发布后 3 个月内使用 Pinecone 的团队中

结果

2天

建立基于角色的访问控制与没有 Codex 的情况下估计需要 3 个月的时间

[Sierra](https://sierra.ai/) 构建 AI 代理，帮助 DIRECTV 和 Rocket Mortgage 等公司提供更好的客户体验并发展业务。为了将相同的技术应用到内部，Sierra 构建了一个名为 Pinecone 的人工智能平台，以帮助改变员工的日常工作。

Sierra 人工智能加速团队的工程师 Allen Chen 和他的同事使用 [Codex⁠](https://openai.com/codex/) 来构建 Pinecone 并处理员工在其中的任务。 Pinecone 内部发布三个月后，超过 90% 的 Sierra 正在使用它。

> “Codex 一直陪伴着我们。”

— Allen Chen，Sierra 人工智能加速工程师

## 使用 Codex 在一周内运行云代理

Sierra 知道构建代理工具需要做多少工作，这是一种围绕模型管理工具使用方式和执行任务的软件，因为该公司早年一直在为客户开发一款代理工具。

艾伦说，构建一个代理工具可能需要整个团队花费数月的时间。他的团队希望通过使用现有的线束来加快行动速度，从而释放针对 Sierra 特定功能的工程能力。其中包括将内部数据和客户数据分开的方法以及用于测试和评估代理的定制工具。

该团队通过 Codex 应用服务器将 Pinecone 连接到 Codex 的代理工具。 Pinecone 依靠应用程序服务器来管理工具、MCP 连接和技能、启动和停止线程、创建副线程以及引导正在进行的工作。

> “我们知道，我们不想投入大部分资源来构建开源中已经存在的东西，而 Codex 已经对这些东西进行了优化，并将其作为一个伟大的产品提供给我们。”

— Allen Chen，Sierra 人工智能加速工程师

该团队在几天内制定了大部分沙箱基础设施和产品。使用 Codex 应用服务器，它在短短一周内就运行了一个端到端云代理。然后，该团队使用 Pinecone 来加速进一步的开发。

## 让代理参与 Sierra 的日常工作

Sierra 的团队现在都依赖 Pinecone，包括市场推广、人力资源、财务和代理开发。除了支持公开注册和回答内部产品和数据问题外，Pinecone 还可以生成会议记录和议程，帮助团队做好准备并保持在正轨上。它还可以帮助员工掌握代码审查和 Slack 消息。

随着采用率的增长，对功能和可靠性改进的要求也随之而来。 Pinecone 对于日常运营变得至关重要，其权限也需要跟上步伐。 “我们整个公司现在都依赖它，”艾伦说。

## 两天内发布主要平台升级

为 Pinecone 构建基于角色的访问控制至关重要，但需要对整个平台进行重大更改。艾伦需要定义角色和权限，将它们应用到每个相关点，为员工提供请求访问权限的方法，并让管理员管理用户。

他估计，如果没有Codex，这项工作至少需要四分之一的时间。在考虑代码更改之前，重构整个产品并手动检查是否遗漏任何内容可能需要数周时间。

但艾伦表示，对于 Codex，他在两天内完成了基于角色的访问控制改革。 Pinecone 和 Codex 帮助他绘制了架构图并列出了数百个步骤。一旦他批准了该计划，Codex 将工作委托给并行生成拉取请求的子代理。

随后，Allen 要求 Codex 协调器在 Sierra 开发环境中使用浏览器工具验证每个拉取请求。它返回了一份带有测试矩阵的报告，显示了它已检查的场景。 Allen 通过规划、实施和验证来指导工作流程。

为期两天的大修涵盖了 80 个权限、主要代码更改、访问请求和管理工具、测试以及在 Sierra 上的部署。

> “通过 Codex，我能够在短短两天内输出一百多个拉取请求和 50,000 行代码，并通过浏览器使用进行代理验证。”

— Allen Chen，Sierra 人工智能加速工程师

Codex 帮助 Sierra 使 Pinecone 快速运行，然后帮助 Allen 随着采用率的增长提供所需的更改。 “Pinecone 和 Codex 彻底改变了 Sierra 每个人的工作方式，”艾伦说。 “所以很难想象在特工出现之前工作是什么样的。”

## OpenAI <3 家初创公司

[加入社区](https://openai.com/leads/startup/)[开始构建](https://openai.com/startups)

## 获取 OpenAI for Business 更新

产品更新、实用指南、即将举办的活动等等。

## 继续阅读

![智囊团客户故事艺术卡 1x1](https://images.ctfassets.net/kftzwdyauwt9/7hFHaiuRbzcpJRR9SP9ojI/7ea7e178330cd87d5cd1b00891151ed5/oai_braintrust_1x1.png?w=3840&q=90&fm=webp)

Braintrust 如何通过 Codex 将客户请求转化为代码

2026 年 5 月 29 日

![贡多拉 — 艺术卡和英雄](https://images.ctfassets.net/kftzwdyauwt9/5B8tYqcVtztQ9PNAvMLPLO/8f2fc1472cb497b2d2b8ff82c0c1eeba/Gondola-Option-A-Art-Card-1080x1080.png?w=3840&q=90&fm=webp)

Gondola 团队利用 Codex 打造更多产品，收入翻倍

2026 年 11 月 12 日

![隔壁客户故事 > oai 1x1](https://images.ctfassets.net/kftzwdyauwt9/2VQiKydNUVAutnHRuCIV4S/3262cc8deff3fe49c6b512f854e14dcf/oai_Nextdoor_1x1.png?w=3840&q=90&fm=webp)

Nextdoor 的工程师如何使用 Codex 进行无限制的构建

2026 年 6 月 9 日
