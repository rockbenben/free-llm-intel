---
vendor: aws_bedrock
title: Carbon Arc 如何借助 Amazon Bedrock AgentCore 在数小时内构建数据管道
original_title: How Carbon Arc builds data pipelines in hours with Amazon Bedrock AgentCore
url: https://aws.amazon.com/blogs/machine-learning/how-carbon-arc-builds-data-pipelines-in-hours-with-amazon-bedrock-agentcore
date: 2026-12-07
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 6161492ff8bc
---

# Carbon Arc 如何借助 Amazon Bedrock AgentCore 在数小时内构建数据管道

*本文与 Carbon Arc 的 Connor Moore 和 Shashank Ramachandran 合写。*

[Carbon Arc](https://carbonarc.ai) 为 AI 经济构建数据基础设施。我们接收第三方数据资产，例如交易、应用使用、点击流和监管申报文件。我们把每条记录映射到一套专有的本体上，覆盖品牌、公司、担任公共角色的人（例如公司高管和唱片艺人）以及地点。每份数据资产只有通过我们的法律与合规尽调，并被构建成一条经过测试、能清洗、映射和发布的管道之后，才会交付给客户。这条构建管道的速度决定了我们业务的节奏。直到 2026 年，所有管道都由工程师手工搭建，一份新数据资产从开工到交付客户的中位时间是 59 天。为了提速，我们把 agent 建在 [Amazon Bedrock AgentCore](https://aws.amazon.com/bedrock/agentcore/) 上——这是一个可搭配任意框架或模型、用于大规模构建、连接和优化 agent 的平台。

如今，这些 agent 大约两个半小时就能写完并测试好管道代码，模型成本约 $23，再由我们的工程师评审并批准结果。配合为这个节奏设计的评审流程，我们最快四天就把一份新数据资产交付给客户。在最近两份数据资产上，人工编写的代码不到合并代码的 2%。

本文分享我们遇到的挑战、我们如何使用 Amazon Bedrock AgentCore、目前的成果，以及你可以用在自己 agent 工作负载上的经验。

## 挑战

我们的规划目标是每周新增两到三份数据资产。靠手工搭建每条管道，到 2026 年第一季度我们每季度只能交付 1–3 份，这限制了新数据触达客户的速度。在 19 份数据资产上，我们的工程师平均每人手写约 2,050 行 Apache Spark 代码。

这种构建很难提速，因为它依赖判断。每份数据资产都要经过若干阶段，从厂商原始文件到面向客户发布的表，尽管每个阶段都遵循规则，却没有两份数据资产是完全一样的。当厂商把同一条记录发了两遍，由工程师决定哪条胜出；哪一列是业务键；哪个日期字段决定报告期。资深工程师靠对过去数据资产的记忆来回答，新工程师只能猜。也有几位工程师为部分工作搭了自己的 agent，但这些 agent 没有共享的部署、观测或治理基础设施，而且每次运行都从零开始。

## 我们如何使用 AgentCore

我们建了一个 agent 平台，叫 MACARON，我们相关的各类工作流都走它。一条 Slack 消息、一个定时的 Apache Airflow 任务、一次命令行调用，或一个 GitHub workflow，启动的都是 AgentCore runtime（Amazon Bedrock AgentCore 的一项能力）上的同一个入口。该入口加载一个 skill，即一份配置，声明 agent 能做什么、能用哪些工具、能花多少钱，以及必须返回什么结果。我们的 agent 使用 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)，配合 [Amazon Bedrock](https://aws.amazon.com/bedrock/) 中的 Anthropic Claude 模型。AgentCore 可与主流 agent 框架配合使用，因此你也可以用 Strands Agents、LangGraph 或 CrewAI 这类框架套用同样的模式。

我们选择 AgentCore，是为了那些我们不想自建或自运维的 agent 平台组件：

- [AgentCore](https://aws.amazon.com/bedrock/agentcore/) runtime 让每个会话在自己的隔离 microVM 中运行，最长可达八小时，因此两次管道构建不会共享文件或进程，长时间的构建也无需专门的基础设施。
- [AgentCore Gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html)（Amazon Bedrock AgentCore 的一项能力）为我们的 agent 提供一个统一的、受治理的 endpoint，用来访问代码所在的 GitHub 和工单所在的 Linear。
- [AgentCore Identity](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/identity.html)（Amazon Bedrock AgentCore 的一项能力）把这些工具的凭证保存在 token vault 中，AgentCore Gateway 会在每次工具调用时注入它们，因此 agent 看不到这些凭证。
- [AgentCore Observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-get-started.html)（Amazon Bedrock AgentCore 的一项能力）把 trace 和日志发送到 [Amazon CloudWatch](https://aws.amazon.com/cloudwatch/)，我们的运维团队本来就在那里查看，并记录每次运行的成本与时长。

下图展示了这套架构。各入口调用 AgentCore runtime 上的平台。skill 调用 Amazon Bedrock 中的 Claude，工具访问 [Amazon Simple Storage Service (Amazon S3)](https://aws.amazon.com/s3/) 和 [Amazon EMR](https://aws.amazon.com/emr/) 上的数据，并通过 AgentCore Gateway 访问 GitHub 和 Linear。

[![MACARON 架构：从入口到 AgentCore runtime、Amazon Bedrock 中的 Claude，以及经由 AgentCore Gateway 的数据工具](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-1.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-1.png)

图 1：Amazon Bedrock AgentCore 上的 MACARON 架构

### ETL 工厂

我们的主要工作负载是 ETL（抽取、转换、加载）工厂。它的输入是一份数据规格，即分析师撰写的一份简短文档，描述每张表、重复记录如何消解，以及最终向客户交付什么。它的输出是管道代码，以 pull request 的形式交给人工评审。控制工作顺序和对 GitHub 的每次写入的是代码，而不是 agent；agent 负责每个步骤内部的判断。工厂不合并代码，也不写生产数据，因此每个 pull request 都由人评审并合并。

每个 pull request 在被人看到之前，都要通过自动化检查、一次 AI 评审，以及在真实数据样本上的测试。失败会回到 repair agent。2026 年 9 月 4 日到 10 月 8 日期间，这些检查在人工评审之前捕到了 1,006 个问题，其中多数是 agent 生成代码里的错误，由 repair agent 修复。在工厂接手一个新厂商之前，我们只凭数据规格重建已有的生产数据资产，把结果与已知良好的管道比对，以此对它做测试。

人做的每一处修正也会被记录进一张长期记忆图，因此下一次运行一开始就带着过去数据资产的经验，而不是从零开始。我们计划把 Slack 与数据探索工作流的短期对话上下文迁到 [AgentCore memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html)（Amazon Bedrock AgentCore 的一项能力）。

## 成果

我们的 agent 平台于 2026 年 8 月 21 日上线。下表把手工搭建的流程与平台构建的管道做了对比。这些指标反映的是我们的实现和我们的数据，而且平台还很年轻，你的结果可能不同。

| **指标** | **手工搭建** | **使用 agent 平台** |
| --- | --- | --- |
| 构建管道代码的投入 | 3 名工程师，6 天工作量分散在数周里 | 一次自动运行，中位 152 分钟 |
| 每份数据资产的手写代码量 | 约 2,050 行 | 不到合并代码的 2%（最近两份数据资产） |
| 每条管道的模型成本 | 不适用 | 中位 $23 |
| 交付后 90 天内的后续修复 | 中位 13 个 commit | 中位 2 个 commit（早期信号） |
| 从首次 commit 到交付客户 | 中位 59 天 | 中位 36 天（上线以来 8 份数据资产） |
| 最佳情况：从数据规格到交付客户 | 不适用 | 4 天 |

代码生成变快之后，瓶颈转移到了人工评审，这也是端到端交付的中位时间仍有 36 天的原因。当我们为一份 2,240 列的证券申报数据资产优先安排评审时，它在数据规格定稿后四天就交付给了客户。图 2 展示了时间花在了哪里。

[![证券申报数据资产从数据规格到交付客户的时间线，对比构建与评审耗时](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-2.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/02/ML-22368-2.png)

图 2：首次交付客户的端到端耗时，以及证券申报数据资产的时间去向

> “从战略上看，把业务目标和工程目标放在一个紧凑的闭环里对齐很重要。借助这套系统，我们让分析师和工程师去就权衡取舍做决策，而不是去做实现。”
>         — Connor Moore，Carbon Arc 平台工程负责人

我们的工程师现在把时间花在数据规格、评审 pull request，以及平台为他们释放出来的工作上，例如新的数据合作。

AgentCore 本身只占成本的一小部分，2026 年 9 月的 AgentCore 费用约为每月 $117。[AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html) 按秒计费，因此一个在等待 Apache Spark 任务的会话花不了多少；prompt caching 则让一次持续数小时的运行把模型花费控制在数十美元。

## 经验总结

以下经验适用于大多数要把 agent 投入生产的团队。

- **要预判评审会成为瓶颈 —— ** 生成变快会把约束转移到人身上。按评审者的能力来控制 pull request 的大小，并把评审产能当作设计的一部分。
- **让代码去计数，让 agent 去做判断 —— ** 对可以计数或校验的工作，用确定性代码；对需要判断的地方，用 agent。每当让 agent 掌管编排，我们就失去了解释一次运行为何如此的能力。
- **把每一次人工修正都变成可复用的知识 —— ** 只记录人确认过的修复，记忆会更可靠，而每一份新数据资产都能从之前的资产中获益。

## 结论

Carbon Arc 用 AgentCore 把管道上线从数周的手写代码变成一次约两个半小时的自动运行，模型成本约 $23。这个过程让我们最快四天就能把新数据交付给客户。代码生成不再限制我们，缩短评审周期是我们迈向每周新增 2–3 份数据资产这一目标的下一步。AgentCore 补齐了我们不想自建或自运维的平台组件，包括隔离的长时运行 runtime、受治理的工具访问、凭证 vault，以及 Amazon CloudWatch 中的遥测，而这一切每月约 $117。

要构建你自己的 agentic 工作流，可以从 [Amazon Bedrock AgentCore Developer Guide](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html) 和 [Amazon Bedrock AgentCore samples](https://github.com/awslabs/amazon-bedrock-agentcore-samples) GitHub 仓库入手，并阅读 [Building an Agentic AI Platform on Amazon Bedrock AgentCore](https://aws.amazon.com/blogs/machine-learning/building-an-agentic-ai-platform-on-amazon-bedrock-agentcore/)。

本文不构成对任何结果或成果的保证。Carbon Arc 没有义务在未来采用文中提到的任何特定方法。本文内容与观点属于第三方作者，AWS 不对本文内容或准确性负责。

## 关于作者

- Connor Moore
- Shashank Ramachandran
- David Roberts
