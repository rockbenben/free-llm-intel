---
vendor: anthropic
title: 通过 AWS AI Factories 在本地运行 Claude
original_title: Run Claude on premises via AWS AI Factories
url: https://claude.com/resources/articles/run-claude-on-premises-via-AWS-AI-factories
date: 2026-12-02
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 3e3044ec66d7
---

在自己的数据中心，使用 AWS 构建并运营的基础设施，访问 Claude 系列模型。

Claude via AWS AI Factories 现已可用，企业可以在自己的数据中心运行 Claude，采用由 AWS 构建并运营的专属部署。* 借助 AWS AI Factories，客户提供数据中心空间、电力和冷却，AWS 则使该部署达到与任何 AWS Region 相同的安全与运营标准。Claude 通过 AWS AI Factory 内的 Amazon Bedrock 提供服务，推理完全在客户自己数据中心的 AI 基础设施上运行，因此输入和输出都留在本地。

## 为受监管与主权工作负载而构建

各行各业的客户都希望在自己的数据中心运行最强大的 AI 模型。有些客户需要专属算力，另一些则身处高度受监管的行业，或受严格的数据主权法律约束，要求把数据留在本地。保护敏感 IP 的芯片制造商、运行专有策略的交易公司，以及需要主权基础设施进行网络防御的国家机构，都能从在关键工作负载上运行 Claude 中受益。但搭建所需的 AI 基础设施需要专业知识、多年投入，还会带来持续的运营复杂性。

Claude via AWS AI Factories 消除了这些障碍，因此你可以：

- **访问 Claude 的最新模型：**使用 Claude Opus、Claude Sonnet 和 Claude Haiku 模型构建 agent 和应用。Claude Fable 模型的可用性将因地区而异。新模型在 AWS Regions 发布时，也会出现在你的 AI Factory 中，并具备相同的 Bedrock 能力与 API。
- **将敏感数据留在本地：**推理完全在你数据中心的基础设施上运行，提示词和输出都留在你自己的环境中。Anthropic 的 [Enterprise Frontier Safeguards](https://claude.com/resources/articles/zero-data-retention-with-enterprise-frontier-safeguards)（公测中）将可供使用。
- **让 AWS 负责基础设施：**AWS 部署并运营你的 AI 基础设施，你和 AWS 共同商定运维人员的国籍与安全许可。上线后，你的 AI Factory 会连接到你已经在使用的 AWS 服务、工具和数据管道。

![Akbank](https://assets.claude.com/59fbee8236ec66953257838db809f0162f179da0.svg)

> “在 Akbank，我们认为在自有数据中心通过 AWS 运行 Claude 具有巨大潜力，可以帮助我们的团队更快响应客户请求、更好地管理风险，从而为整个业务创造价值。与土耳其的其他银行一样，Akbank 在系统和数据必须存放于何处方面受到严格的本地监管。我们将 AWS AI Factories 视为一个重要机会，可以在土耳其构建所需的主权基础设施，助力塑造本地区 AI 驱动银行的未来。”

Gökhan Gökçay，执行副总裁

![Forlex](https://assets.claude.com/355ec9d3bae4fa9e3ac11118ada827e6f5557ca6.svg)

> “巴西的律师事务所面临严格的职业保密义务和数据保护规则，因此许多律所需要将敏感的客户数据留在自己的数据中心内。在 Forlex，我们为法律行业构建 AI，而客户最机密的信息必须处于严格管控之下。AWS 在部署和运营 AI Factories 方面的专业能力，使其成为我们合作中顺理成章的下一步，让我们能够放心扩展，将 Claude 这样的前沿 AI 引入高风险的法律工作，同时不牺牲数据主权。”

Daniel Bichuetti，联合 CEO 兼 CTO

## 开始使用

Claude via AWS AI Factories 已在获批的地理区域提供。如果你的工作负载因监管、安全或数据主权规则要求数据留在你的数据中心，请联系你的 Anthropic 客户团队，了解如何通过 [AWS AI Factories](https://aws.amazon.com/about-aws/global-infrastructure/ai-factories/) 使用 Claude。

*\* Amazon 是 Anthropic 的投资方。*
