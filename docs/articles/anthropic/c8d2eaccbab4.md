---
vendor: anthropic
title: 如何评估新模型：来自六个团队的四项最佳实践
original_title: How to evaluate new models: four best practices from six teams
url: https://claude.com/resources/articles/how-teams-evaluate-new-models
date: 2026-12-17
lang: zh
captured: 2026-12-19
extractor: readability-v1
translator: llm
status: translated
body_sha: 1e283a9930b8
---

Public 基准是了解模型能力的一个有用起点。但正如我们在介绍 [Claude Opus 5.5](https://www.anthropic.com/claude-opus-5-5)时所指出的，按照当今的能力水平，仅凭基准测试的差距并不能说明全部情况。先进模型在许多基准测试中的表现已开始趋于饱和。例如，在 SWE-bench Pro 的一个子集中，[Claude Opus 5.5 解决了 89.9% 的任务，Claude Fable 5.2 解决了 93%。](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf) 有时，这些微小差距源于[基础设施噪声](https://www.anthropic.com/engineering/infrastructure-noise)，而非性能差异。

我们关于 [AI agent 评估](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)的指南介绍了评分器、试验和通过率的运作机制。但要了解评估在实际中是什么样的，我们考察了六个团队（一家交易公司、一家对冲基金、一家咨询公司和三家软件公司）如何针对实际工作测试新模型。

这些团队以真实工作为基础构建评估，测试每个 effort 设置，在准确性之外还评估速度、成本和一致性，并持续检查评估本身。下面是他们的做法，以及你可以借鉴的经验。

## 1. 根据真实工作构建评估

要了解模型在你的工作中的表现，应使用真实任务构建评估，并按照你要求员工达到的标准进行评分。Rogo 和 Walleye Capital 采用这种方式，由真正从事相关工作的领域专家设计任务、参考答案和评分标准。

### Rogo：以分析师所遵循的同一标准衡量模型

Rogo 为投资银行、私募股权公司及其他金融机构提供 AI 平台。

公共金融基准通常测试某项子技能或最终数字，并将来源文本提供给模型。Rogo 的 Applied AI 团队成员 Alex Wang 表示：“金融行业对从业人员的要求更高。金融分析中的判断甚至在核心分析开始前就已开始，包括确定适当的信息来源——无论是申报文件、文字记录还是市场数据——以及梳理每家公司或每笔交易特有的细微差异。”

为了复现金融工作，Rogo 构建了 BigFinance Bench，其中包含由金融专业人士编写的 928 项开放式研究任务。这些任务涵盖估值、可比公司分析、并购、盈利质量和筛选。在 Rogo 的评估中，模型可以像金融从业者一样开卷使用工具。

在整个基准中，Rogo 制定了 15,656 条独立评分标准，由 52 位金融专业人士编写，并由 12 位资深审核人员独立审查。每项任务平均有 17 条加权标准，用于评估底层研究的质量、金融概念的应用，以及分析的严谨性，而不是只看最终答案是否准确。通过为每个步骤评分，Rogo 得以更清晰地了解模型的实际表现。

Wang 表示：“推导过程清晰的错误答案，一分钟内就能纠正；而没有推导过程的正确答案无法令人信任，因此也无法使用。”

### Walleye Capital：在工作实际发生的地方进行测试

对冲基金 Walleye Capital 根据研究人员实际处理的同类任务构建评估，并在他们使用的同一环境中进行测试。Walleye Capital 的 Central Equity Quant Research Engineering 负责人 Frank Corrao 表示：“公共基准在这里说明不了太多，因为它们没有使用我们的数据、代码或规范进行测试。”

任务范围从常规数据分析到 alpha 建模和投资组合优化。Agent 在 Walleye 代码的真实工作副本中运行，并可访问真实市场数据。

这些评估帮助 Walleye 的团队了解在工作流程中的哪些环节可以依赖模型，哪些环节仍需要人员更密切地参与。它们也帮助 Walleye 判断模型周围的指令、工具和执行框架应如何改进。

## 2. 新模型推出时，重新测试每个 effort 级别

新模型推出时，你需要重新审视 effort 设置。这些设置决定模型在回答前进行多少推理、检查和探索。更高 effort 通常意味着消耗更多 token，因此，为你的工作找到合适的默认设置，是平衡质量与成本的关键。

Optiver、Deloitte 和 Factory 都发现，新模型在较低 effort 设置下，表现可以媲美甚至超过旧模型在较高 effort 设置下的表现。（我们详细介绍过如何[选择模型和 effort 设置](https://claude.com/resources/articles/claude-model-and-effort-level-in-claude-code)。）

### Optiver：推理预算减半，准确性不变

全球交易公司 Optiver 会通过交易实习生的考试来测试新模型，这只是其多项评估之一。考试包含 88 道题，涉及市场机制、衍生品定价、风险和对冲。Optiver 在每个 effort 级别（从低到超高）下，让每个模型完整作答五次，不使用工具。

| Effort | Claude Opus 5.5 | Claude Opus 5 |
| --- | --- | --- |
| Low | 74.3% | 68.4% |
| Medium | 75.7% | 72.0% |
| High | 75.9% | 73.4% |
| Extra-high | 76.8% | 75.0% |

Optiver 对 Opus 模型进行内部测试的结果，September 2026

对比 Opus 模型时，Optiver 发现 Opus 5.5 在 medium effort 下得分为 75.7%，高于 Opus 5 在 extra-high effort 下的 75.0%，而 Opus 5.5 使用的输出 token 少了 53%。新模型以较低的 effort 设置达到旧模型在 extra-high 下的成绩，推理预算约为其一半。

在 Optiver 的 agentic 编码测试套件中，测试结果在不同运行之间的波动更大，但 Opus 5.5 在相同设置下也以更少的资源完成了更多工作。两个模型都以 high effort 运行，Opus 5.5 在评审质量与 Opus 5 相当的情况下，agent 轮次减少了 31%，输出 token 减少了 21%。

### Deloitte：找到能够稳定达标的最低设置

Deloitte 使用 Opus 5.5 测试顾问经常从事的两类工作：一类是检查代码中的 bug，另一类是分析业务问题并提出建议。对于每项任务，Deloitte 都会设定质量标准，并找出能够持续达标的最低 effort 设置。Deloitte Consulting LLP 的 CIO Carl Bennett 表示：“我们会看平均表现，也会看模型错在哪里。漏掉一个 bug 或算错一个数字，都可能造成影响。”

在代码审查中，Opus 5.5 在最低 effort 设置下发现了 72% 的已知 bug，而 Opus 5 在 high effort 下发现了 56%。在业务分析方面，Deloitte 会提出三个问题：

- 计算是否正确？
- 是否清楚说明了证据显示的内容，以及模型作出的假设？
- 分析是否支持所提出的建议？

在 Deloitte 测试的许多任务中，Opus 5.5 在 low effort 下达到了这一标准。Deloitte 会针对每种新的工作类型重新进行评估。

Deloitte 还会计算人员审查和修正工作所花费的时间。Bennett 表示：“如果我们为答案付的钱少了，但不得不重新运行，或者花更多时间修正，工作成本仍可能更高。”

### Factory：收获是新的默认设置

Factory 为企业构建 AI 编码 agent，effort 设置会影响客户的费用和等待时间。Factory 的技术团队成员 Zimu Li 表示：“我们会将最能平衡成本与效果的推理级别设为默认值。”

Factory 过去通常采用 high effort 设置，但其发现，在内部评估中，Opus 5.5 的 medium 表现与 Opus 5 的 high 相当，同时输出 token 减少了 20% 到 25%。因此，它成为 Factory 首个会默认采用 medium effort 的 Anthropic 模型。

## 3. 评分不应只有通过或未通过

选择合适的 effort 级别，就是在质量与成本之间找到恰当的平衡，因此评分不能只看简单的通过率或未通过率。Box 和 Deloitte 会衡量模型所需时间、工作成本、结果的可重复性，以及过程中出现的问题等因素。

### Box：重复运行揭示一致性

在模型评估中，智能内容管理平台 Box 使用专家构建的测试用例，对 AI agent 生成的交付成果进行评分，而不是使用真实客户内容。

专家会为每项任务编写一套加权评分标准，其中包括一些陷阱：如果模型自信地声称文档并不支持的内容，就会被扣分。在同一次运行中，Box 还会跟踪 token 数、成本、完成时间和调用的工具。Box 也会衡量多次运行之间的一致性，因为客户通常会对每份合同或发票执行同一项任务。

Box 的 AI 产品副总裁 Yashodha Bhavnani 表示：“单次运行告诉你模型能做什么，重复运行则告诉你它会做什么。不一致带来的损失不仅是交付成果有误，还会让你无法信任那些正确的成果。”

在 Box 的评估中，Opus 5.5 使用的 token 数只有 Opus 5 的三分之一，质量却达到了同一水平。

### Deloitte：同时统计漏报和误报

在评估代码审查时，Deloitte 会构建包含已知缺陷的案例，从而了解模型发现了哪些 bug、漏掉了哪些 bug，以及它多频繁地标记实际并不存在的问题。

Bennett 表示：“如果只统计发现的 bug，模型可能会因为提出所有可能的问题而得到奖励。如果只统计误报，那么一个几乎不说话的模型可能看起来表现不错，却漏掉了重要缺陷。”

Deloitte 发现，Opus 5.5 发现了更多已知 bug，同时也减少了审查人员需要处理的噪声。

## 4. 检查评估本身，而不只是模型

评估和其他工具一样，需要持续维护。阅读模型如何处理最棘手的任务，可以看出评估是否仍在衡量你最初希望它衡量的内容，以及何时该提高标准。

### Optiver：此前没有模型发现的陷阱

Optiver 的市场数据评估会向模型提供来自多个数据源的交易消息，并要求模型判断哪些消息值得合并。这些消息带有纳秒级时间戳，分析时必须避免精度损失。无论是人还是模型，都经常会把这些时间戳转换为标准浮点数据类型；转换会对其进行舍入，导致后续分析被一种并不存在的时间模式扭曲。

Opus 5.5 注意到，第一次计算得出的模式异常规律。它检查了原始时间戳，发现了舍入问题，并以完整精度重新进行了比较。它得到了可用分数的 96.3%，而 Opus 5 为 93.2%；同时，它使用的输出 token 少了 39%，在 Optiver 测试的八个模型中排名第一。

Optiver 的高级 AI 工程师 Rohan Mirchandani 表示：“我们知道，这是一个具体问题，此前没有任何模型在任何评估中发现过，所以看到模型发现并正确处理它，既令人感兴趣，也令人兴奋。”

这个陷阱是模型在分析类评估中最后一批仍无法稳定解决的问题之一，因此该基准现在已接近饱和。Optiver 计划在同一领域构建更难的评估。

### Rogo：淘汰所有模型都能通过的任务

Rogo 也采用同样的做法，添加能够验证产品每项新能力的任务，并淘汰如今所有模型都能通过的任务。Wang 表示：“要把评估当作产品，而不是一次性的报告。”

## 下一次模型评估清单

纵观这些团队，可以反复看到同样的最佳实践：

- **从真实工作的输入和标准出发。**
- **测试每个 effort 级别，设定默认值，并在每个新模型推出时重新审视。**
- **评分不应只看任务通过率，还要包括延迟、成本和方差。**
- **随着评估接近饱和，淘汰旧任务并构建更难的新任务。**

Rogo 的 Alex Wang 表示：“对于任何开发 AI 的公司来说，评估都应该是一种执念。”

要构建你的第一套评估流程，可以观看我们的点播分享：[AI agent 评估](https://claude.com/resources/webinars/evals-for-ai-agents-how-product-builders-get-the-most-out-of-every-new-model)。

文章

Dec 18, 2026

### 安全团队现在就可以启动的七个项目

Anthropic 网络安全负责人 Michael Moore 分享了七个长期项目，安全团队现在就可以启动，以持续加强防御，应对 AI 助力的攻击。

Claude Enterprise

文章

2026年12月17日

### 通往 AI 原生 SDLC 的路径：从何处以及如何开始

开始之前的准备工作和三个步骤：商定目标、找到最大的瓶颈，并与一个团队一起解决它。

Claude Code

文章

2026年12月16日

### Claude Code 团队如何使用 Artifacts

有些 artifacts 只在短时间内发挥作用，另一些则会成为团队反复使用的长期工具。以下是 Claude Code 团队区分两者并确保长期工具保持最新的方法。

文章

2026年12月16日

### 重新思考 Claude Code 最佳实践

我们的最佳实践重点已从提示词转向了配置。以下是如何设置长时间运行的会话，让它们更安全、专注于任务，并最终生成能通过检查的代码。

Claude Code



文章

2026年12月14日

### 别让基础设施拖慢你的智能体开发

企业智能体项目很少是因为智能体太难构建而延误。更多时候，它们受阻于数据、访问权限和基础设施。

Claude Platform

文章

2026年12月11日

### 在 AI 转型中让防御者占据优势

Anthropic 网络安全负责人 Michael Moore 分享了安全团队现在可以采取哪些措施来防御 AI 驱动的攻击，以及他为何认为从长远来看 AI 将有利于防御者。

Claude Enterprise

## 用 Claude 变革组织的运营方式

[查看价格](https://claude.com/pricing#api)[联系销售](https://claude.com/contact-sales)

### 获取开发者通讯

产品更新、操作指南、社区亮点等内容。每月发送到你的收件箱。

如果你希望接收我们的每月开发者通讯，请提供你的电子邮件地址。提交即表示你确认 Anthropic [隐私政策](https://www.anthropic.com/legal/privacy)，并且可以随时取消订阅。
