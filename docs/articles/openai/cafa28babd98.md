---
vendor: openai
title: Qodo 的代码审查速度提升 1.5 倍，token 用量减少 50%
original_title: Qodo reviews code 1.5x as fast with 50% fewer tokens
url: https://openai.com/business/customer-stories/qodo
date: 2026-12-18
lang: zh
captured: 2026-12-19
extractor: readability-v1
translator: agent
status: translated
body_sha: dd1ba981149d
---

2026年12月18日

初创公司

# Qodo 的代码审查速度提升 1.5 倍，token 用量减少 50%

与 GPT-5.5 相比，GPT‑5.6 加快了审查速度并减少了 token 用量；而 GPT‑6 则使所发现的 bug 中得到用户处理的比例提高了 20%。

[开始构建](https://openai.com/startups)

公司规模：初创公司

地区：北美

行业：技术

产品：API、Codex

20%

与 GPT-5.6 相比，所发现的 bug 中得到用户处理的比例提高（相对增幅）

50%

在 Qodo 的基准测试中，与 GPT-5.5 相比，GPT‑5.6 每次审查使用的 token 减少

1.5x

在 Qodo 的审查基准测试中，GPT‑5.6 的速度是 GPT-5.5 的 1.5 倍

450K

据 Qodo 称，一家大型零售客户每年节省的工时

AI 正在改变软件开发，代码生成越来越快，传统审查流程已经跟不上。企业尤其如此：每项变更都要适应复杂的系统、遵循内部标准，还要考虑组织多年来积累的经验。

[Qodo](https://www.qodo.ai/) 的创立旨在弥合这一差距。Qodo 的首款产品 PR-Agent 是市场上最早的 AI 代码审查agent之一。四年后，Qodo 已发展成为一个治理平台，帮助企业放心地采用 AI 驱动的开发方式。

Qodo 通过 Qodo for [Codex⁠](https://openai.com/codex/) 插件，为开发者提供组织背景信息、代码库标准和独立审查。它还使用包括 [GPT‑6 系列⁠](https://openai.com/index/gpt-6-for-everyone/) 在内的 OpenAI 模型调查代码问题。在测试中，GPT‑6 Sol 在发现 bug 和规则违规方面的召回率最高，而 GPT‑6 Luna 的精确率最高、成本最低。

> “从 GPT-5.6 Sol 切换到 GPT-6 Sol 后，我们发现所发现的 bug 中得到用户处理的比例提高了约 20%。”

— Dedy Kredo，Qodo 联合创始人兼首席产品官

## 以更低成本实现更快、更精准的审查

对 Qodo 的客户而言，最重要的结果是审查准确性，以精确率和召回率衡量。精确率高，意味着标出的问题与变更相关，也确实值得处理；召回率高，意味着有更多实际问题能在上线前被发现。

为同时实现这两点，Qodo 持续使用包含已验证 bug 和规则违规的贴近实际的 pull request 对新模型进行基准测试。评估会检查发现结果是否同时指出问题及其位置，并记录每次审查的延迟和成本。

其中一项评估对比了 GPT‑5.6 和 GPT‑5.5。Qodo 联合创始人兼 CEO Itamar Friedman 表示：“在我们的基准测试中，OpenAI 的 GPT‑5.6 将每次审查的 token 用量减少了约一半，审查速度达到 GPT‑5.5 的 1.5 倍，同时提高了精确率。”

Qodo 还使用 GPT‑6 Astra、GPT‑6 Sol 和 GPT‑6 Luna，在代码审查期间发现 bug 并识别工程规则违规。GPT‑6 Sol 和 GPT‑6 Luna 是其生产环境中使用最广泛的模型，会根据快速、深入和平衡等审查级别搭配使用。

对于企业代码审查，OpenAI 除了提供直连 API，还通过 Azure 提供服务，这有助于 Qodo 服务已有 Microsoft 合作承诺且有区域要求的客户。Qodo 还表示，OpenAI 的零数据保留条款有助于其满足对企业客户作出的数据处理保障承诺。扩展提示缓存则帮助 Qodo 控制反复发送大量代码库背景信息所产生的审查成本。

## 节省时间，在问题进入生产环境前将其发现

Qodo 每月审查数百万个 pull request。为了了解这些审查的实用程度，它会追踪开发者是否根据审查结果采取行动。从 GPT‑5.6 切换到 GPT‑6 后，所发现的 bug 中得到开发者或审查者处理的比例相对提高了 20%。

使用 Qodo 的企业正在节省工程时间，并在问题进入生产环境前将其发现。Qodo 报告称，全球最大零售商之一使用其平台每年节省 450,000 小时；一家全球金融软件公司使用 Qodo 每年节省超过 100,000 小时。一家领先的工作管理软件公司借助 Qodo，每月在上线前发现 800 多个潜在问题。

## 为 OpenAI 模型提供审查代码所需的背景信息

审查一项变更时，Qodo 会结合变更代码、周边系统和工程历史进行检查。它会检查变更是否满足要求、是否遵循团队架构、是否重复已有功能，以及是否影响依赖该变更的其他代码。

Qodo 将 GPT‑5.6 和 GPT‑6 模型与其多agent架构及 Context Engine 相结合。Itamar 表示：“OpenAI 提供推理能力，而 Qodo 提供协调、背景信息、工具、验证、标准和评估，以便在整个企业中可靠地应用这些推理能力。”

每项变更都会经过范围和风险评估，然后分配给专门的agent，分别负责收集背景信息、检测问题、安全分析、验证需求和检查标准合规性。Qodo 会调整模型及推理投入，让小型变更保持快速处理，而风险较高的变更则接受更深入的审查。冗余机制和备用方案可确保在服务提供商发生故障或负载激增时，审查仍能继续运行。

Qodo Context Engine 通过受控的只读工具，让agent能够访问代码、依赖项、测试、pull request 历史、规格说明、工单和工程决策。agent会独立调查，评判层则验证其发现，并过滤重复、置信度低或价值低的评论。在将发现结果交给开发者之前，Qodo 会验证文件路径、行号和佐证，帮助开发者信任并采纳这些反馈。

## 将 Qodo 的背景信息和审查功能引入 Codex

Qodo 还通过 Qodo for Codex 插件，将审查能力引入编码工作流。该插件将 Codex 连接到 Qodo 的 Agentic Toolbox，提供组织背景信息、代码库标准和独立审查工具，让开发者能够在编写代码的同一会话中使用这些功能。

编写代码之前，Codex 可以检索与任务相关的规则，并利用代码库及 pull request 历史了解变更如何融入更大的系统。Qodo 还可以审查 Codex 提出的计划，让开发者有机会在 Codex 编写任何代码之前调整方向。

实现完成后，Qodo 可以审查本地变更，并在同一会话中返回可直接着手处理的问题。Qodo 的 PR Resolver 还可以将 pull request 中的发现结果引入 Codex，由agent调查问题、实施修复并运行相关测试。

## 随 AI 开发同步扩展代码质量保障

Qodo 预计，软件开发将越来越多地由专门的agent参与，它们负责编写、测试、审查、保护和部署代码。Qodo 旨在为这些agent与生产环境之间提供独立审查和治理层，并通过共享背景信息、工程标准和质量控制，决定哪些工作可以自主推进，哪些需要人工审查。

“我认为，开发者本质上正在成为agent的管理者和协调者，”Qodo 联合创始人兼首席产品官 Dedy Kredo 表示。随着agent生成更多代码，他认为开发者将专注于架构决策、潜在风险，以及需要人工判断的权衡取舍。

Qodo 旨在帮助企业在推进 AI 开发的同时扩展审查与治理能力，从而在不牺牲质量、安全或控制力的前提下加快进度。

## OpenAI <3 初创公司

[加入社区](https://openai.com/leads/startup/)[开始构建](https://openai.com/startups)

## 获取 OpenAI for Business 最新动态

产品更新、实用指南、即将举行的活动等。

## 继续阅读


![CodeRabbit — Indigo texture art card](https://images.ctfassets.net/kftzwdyauwt9/1YFM9mFKP6ZzABichElFUi/9a6569f02f982f80d80941019f522a99/coderabbit-art-card-1080x1080.png?w=3840&q=90&fm=webp)

CodeRabbit 扩展agent式软件开发规模，交付量达到原来的 20 倍

初创公司 2026年11月9日

![Momentic — Quiet repeat](https://images.ctfassets.net/kftzwdyauwt9/5Iyi9OkFyMFbaBotaPGNin/831aeaf6475ec50c2143d46768411a5e/momentic-quiet-repeat-card.png?w=3840&q=90&fm=webp)

Momentic 构建能够随产品变化而自适应的软件测试

初创公司 2026年12月2日

![Cogent Security — cover (sienna)](https://images.ctfassets.net/kftzwdyauwt9/1b77wWqxMlNBg59VRDTuuQ/46601ae75270e4d037359127eb09a76c/cogent-security-cover-sienna.png?w=3840&q=90&fm=webp)

Cogent 与 OpenAI 为企业构建网络防御工厂

初创公司 2026年11月10日
