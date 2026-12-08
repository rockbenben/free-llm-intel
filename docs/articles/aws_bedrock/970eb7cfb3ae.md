---
vendor: aws_bedrock
title: Carbon Arc 如何使用 Amazon Bedrock AgentCore 在数小时内构建数据管道
original_title: How Carbon Arc builds data pipelines in hours with Amazon Bedrock AgentCore
url: https://aws.amazon.com/blogs/machine-learning/how-carbon-arc-builds-data-pipelines-in-hours-with-amazon-bedrock-agentcore
date: 2026-12-07
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: mt
status: translated
body_sha: 6ba8c308b6b5
---

# Carbon Arc 如何使用 Amazon Bedrock AgentCore 在数小时内构建数据管道

*这篇文章是与 Carbon Arc 的 Connor Moore 和 Shashank Ramachandran 共同撰写的。*

[Carbon Arc](https://carbonarc.ai)为AI经济构建数据基础设施。我们获取第三方数据资产，例如交易、应用程序使用情况、点击流和监管文件。我们将每条记录映射到品牌、公司、公共角色人员（例如公司高管和唱片艺术家）和地点的专有本体。每项数据资产只有在通过我们的法律和合规性调查并构建到经过测试的管道中后才能到达客户，以对其进行清理、映射和发布。构建的速度决定了我们业务的节奏。直到 2026 年，工程师都是手工构建每条管道，新数据资产平均需要 59 天才能到达客户手中。为了加快速度，我们在 [Amazon Bedrock AgentCore](https://aws.amazon.com/bedrock/agentcore/) 上构建了代理，这是一个可以使用任何框架或模型大规模构建、连接和优化代理的平台。

如今，这些代理在大约两个半小时内编写和测试管道代码，模型成本约为 23 美元，我们的工程师会审核并批准结果。通过针对这一速度构建的审核流程，我们在短短四天内向客户交付了新的数据资产。在我们最近的两个数据资产上，人们编写的合并代码不到 2%。

在这篇文章中，我们分享了我们面临的挑战、我们如何使用 Amazon Bedrock AgentCore、迄今为止的结果以及您可以应用于自己的代理工作负载的经验教训。

## 挑战

我们的规划目标是每周两到三个新数据资产。通过手动构建每个管道，到 2026 年第一季度，我们每季度交付 1-3 个管道，这限制了新数据到达客户的速度。在 19 个数据资产中，我们的工程师每个都手工编写了大约 2,050 行 Apache Spark 代码。

构建很难加速，因为它取决于判断。每个数据资产都会经历几个阶段，从原始供应商文件到为客户发布的表格，尽管每个阶段都遵循规则，但没有两个数据资产是相同的。当供应商发送两次记录时，工程师决定哪一条记录获胜，哪一列是业务键，以及哪个日期字段设置报告期间。经验丰富的工程师根据早期数据资产的记忆来回答，而新工程师则需要猜测。一些工程师还为部分工作构建了自己的代理，但这些代理不共享部署、观察或管理它们的基础设施，而且每次运行都是从零开始。

## 我们如何使用 AgentCore

我们建立了一个名为 MACARON 的代理平台，我们的相关工作流程都通过该平台运行。 Slack 消息、计划的 Apache Airflow 任务、命令行调用或 GitHub 工作流程都会在 AgentCore 运行时（Amazon Bedrock AgentCore 的一项功能）上启动相同的入口点。该入口点加载一项技能，一种配置，声明代理可以做什么、可以使用哪些工具、可以花费多少以及必须返回的结果。我们的代理将 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) 与 [Amazon Bedrock](https://aws.amazon.com/bedrock/) 中的 Anthropic Claude 模型结合使用。 AgentCore 可与流行的代理框架配合使用，因此您可以将相同的模式应用于 Strands Agents、LangGraph 或 CrewAI 等框架。

我们选择 AgentCore 作为我们不想构建或运营的代理平台部分：

- [AgentCore](https://aws.amazon.com/bedrock/agentcore/) 运行时在其自己的隔离 microVM 中运行每个会话长达八小时，因此两个管道构建不会共享文件或进程，并且长时间构建不需要自定义基础设施。
- [AgentCore Gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html) 是 Amazon Bedrock AgentCore 的一项功能，为我们的代理提供了一个用于其使用的工具的受管端点、用于代码的 GitHub 和用于票据的 Linear。
- [AgentCore Identity](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/identity.html) 是 Amazon Bedrock AgentCore 的一项功能，它将这些工具的凭证保存在令牌库中，AgentCore Gateway 将它们添加到每个工具调用中，因此代理看不到它们。
- [AgentCore 可观测性](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-get-started.html) 是 Amazon Bedrock AgentCore 的一项功能，可将跟踪和日志发送到我们的运营团队已查看的 [Amazon CloudWatch](https://aws.amazon.com/cloudwatch/)，并记录每次运行的成本和持续时间。

下图显示了该架构。入口点调用 AgentCore 运行时上的平台。技能在 Amazon Bedrock 中调用 Claude，这些工具可访问 [Amazon Simple Storage Service (Amazon S3)](https://aws.amazon.com/s3/) 和 [Amazon EMR](https://aws.amazon.com/emr/) 上的数据，以及适用于 GitHub 和 Linear 的 AgentCore Gateway。

![MACARON 架构：AgentCore 运行时的入口点、Amazon Bedrock 中的 Claude 以及通过 AgentCore Gateway 的数据工具](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-1.png)

图 1：Amazon Bedrock AgentCore 上的 MACARON 架构

### ETL 工厂

我们的主要工作负载是提取、转换和加载（ETL）工厂。它的输入是数据规范，是分析师提供的一份简短文档，描述了每个表、如何解决重复项以及向客户发送的内容。它的输出是管道代码，作为拉取请求交付以供人员审查。代码（而不是代理）控制工作顺序以及对 GitHub 的每次写入，代理处理每个步骤内的判断调用。工厂不会合并代码或写入生产数据，因此需要一个人审查并合并每个拉取请求。

每个拉取请求在人们看到之前都会经过自动检查、人工智能审查和对真实数据样本的测试。故障将返回给维修代理。从 2026 年 9 月 4 日到 10 月 8 日，这些检查在人工审核之前发现了 1,006 个问题，其中大多数是修复代理修复的代理生成代码中的错误。在工厂处理新供应商之前，我们通过仅根据其规格重建现有生产数据资产并将结果与​​已知良好的管道进行比较来对其进行测试。

人们所做的每一次纠正也会记录在长期记忆图中，因此下一次运行将从早期数据资产的经验教训开始，而不是从头开始。我们计划将 Slack 和数据探索工作流程的短期对话上下文移至 [AgentCore 内存](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html)，这是 Amazon Bedrock AgentCore 的一项功能。

## 结果

我们的代理平台于2026年8月21日上线。下表是手工构建的流程与平台构建的管道的比较。这些指标反映了我们的实施和数据，而且该平台还很年轻，因此您的结果可能会有所不同。

| **测量** | **手工打造** | **拥有代理平台** |
| --- | --- | --- |
|努力构建管道代码| 3 名工程师，6 天的工作时间分散在数周内 |一次自动运行，中位数为 152 分钟 |
|每个数据资产手写代码 |约 2,050 行 |低于 2% 的合并行（两个最新数据资产）|
|每条管道的模型成本|不适用 |中位数 23 美元 |
|发货后90天内跟进修复 |中位数 13 次提交 |中位数 2 次提交（早期信号）|
|首先承诺客户交付 |中位数 59 天 |中位数 36 天（自上线以来有 8 个数据资产）|
|最好的情况，向客户交付数据规范|不适用 | 4 天 |

更快的代码生成将限制转移到了人工审核，这就是为什么端到端交付仍然需要平均 36 天的时间。当我们优先审查 2,240 列证券备案数据资产时，该数据在其数据规范最终确定后四天就到达了客户手中。图 2 显示了时间的去向。

![证券备案数据资产从数据规范到客户交付的时间线、构建与审核时间](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-2.png)

图 2：第一个客户交付的端到端时间，以及证券备案数据资产的时间去向

> “从战略上讲，在紧密的循环中协调业务和工程目标非常重要。通过使用该系统，我们允许分析师和工程师根据权衡而不是实施做出决策。”
> — Connor Moore，Carbon Arc 平台工程主管

我们的工程师现在将时间花在数据规范、审查拉取请求以及平台解放他们的工作上，例如新的数据合作伙伴关系。

AgentCore 本身只占成本的一小部分，到 2026 年 9 月，AgentCore 的费用约为每月 117 美元。[AgentCore 运行时](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html) 每秒计费，因此等待 Apache Spark 作业的会话成本很低，并且提示缓存可以在数十美元的模型支出中保持多个小时的运行。

## 经验教训

以下经验教训适用于大多数将代理投入生产的团队。

- **计划审查将成为瓶颈 –** 更快的生成将约束转移到人身上。调整审阅者的拉取请求并将审阅能力视为设计的一部分。
- **让代码计数并让代理推理 –** 使用确定性代码进行可计数或检查的工作，并使用代理进行判断调用。每当代理拥有编排时，我们就失去了解释为什么运行会这样做的能力。
- **将每次人工更正转化为可重用的知识 –** 仅记录人工确认的修复使内存更加可靠，并且每个新数据资产都受益于之前的数据资产。

## 结论

Carbon Arc 使用 AgentCore 将管道启动从数周的手写代码转变为一次约两个半小时的自动运行，模型成本约为 23 美元。这个过程使我们能够在短短四天内向客户提供新数据。代码生成不再是限制我们的因素，缩短审核周期是我们实现每周 2-3 个新数据资产目标的下一步。 AgentCore 为我们提供了我们不想构建或操作的平台部分，包括隔离的、长时间运行的运行时、受管控的工具访问、凭证保险库以及 Amazon CloudWatch 中的遥测，每月费用约为 117 美元。

要构建您自己的代理工作流程，请从 [Amazon Bedrock AgentCore 开发人员指南](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) 和 [Amazon Bedrock AgentCore 示例](https://github.com/awslabs/amazon-bedrock-agentcore-samples) GitHub 存储库开始，然后阅读 [在 Amazon Bedrock AgentCore 上构建 Agentic AI 平台](https://aws.amazon.com/blogs/machine-learning/building-an-agentic-ai-platform-on-amazon-bedrock-agentcore/)。

本文中的任何内容均不保证任何结果或成果。 Carbon Arc 没有义务使用未来引用的任何特定方法。本文中的内容和观点属于第三方作者，AWS 不对本文的内容或准确性负责。

## 关于作者
