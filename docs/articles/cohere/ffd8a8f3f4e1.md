---
vendor: cohere
title: AI 与未来工作的证据缺口
original_title: AI Future of Work Evidence Gap
url: https://cohere.com/blog/the-future-of-work-debate-has-an-evidence-problem
date: 2026-06-10
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 70cca6630307
---

![AI 与劳动市场研究主题配图](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/f2cf39c5b9c2e64938e89eb3e9e3c05342f688d5-3840x2160.png?auto=format&fit=max&q=80&w=1130)

## 核心要点

- 2023 年一篇估计 80% 的美国劳动者至少有 10% 的职业任务可能受大语言模型影响的论文，已被 IMF、欧洲议会引用，并出现在美国参议院的提案中。三年过去，这篇论文的原始结论与它被应用的地方之间的错配，正在给政策决策带来后果。
- 这些评分的局限并非彼此独立：针对某一个模型计算、使用美国分类体系、把工作分解为离散任务——这些约束是相互叠加放大的，而不只是简单累积。
- 更具动态性、更有代表性、更可操作的数据测量工具已经存在，但向政策制定者传递的速度，跟不上政策讨论所需的速度。
- 政策制定者和研究者都应在弥合"我们拥有的证据"与"我们需要做的决策"之间的差距中承担责任，而且双方都需要开始把劳动者当作这一过程中的伙伴，而非分析对象。

[阅读完整报告](https://arxiv.org/abs/2606.23633)

你大概听说过 AI 盯着你的饭碗。现实比任何一个单一数字所暗示的都复杂。

研究者讨论 AI 对劳动力市场的影响时，被谈论最多的概念之一是"暴露度"。一个职业的暴露度评分估计的是：其核心工作任务中有多大比例可以被 AI 系统*可能*完成——更快、更便宜，或同样好。想法很直接：取一份职业清单，列出每份职业涉及的任务，然后问 AI *可以*处理其中多少项。

暴露度评分之所以存在，是因为[关于 AI 对劳动力市场实际影响的实证证据尚无定论](https://www.piie.com/blogs/realtime-economics/2026/research-ai-and-labor-market-still-first-inning)。AI 的采用速度超过了现行劳动统计系统的捕捉能力——历史上，新技术的影响需要数年才能在就业和工资数据中清晰显现。在此期间，研究者转向理论测量：基于 AI 可能做到的事，估计哪些工作最可能受影响。在缺乏更充分的实证证据时，暴露度评分是产生一个可用信号的一种方式。

被引用最广的这一估计来自 2023 年 Eloundou 等人的论文[*GPTs are GPTs*](https://arxiv.org/pdf/2303.10130)。其核心结论：80% 的美国劳动力至少有 10% 的职业任务暴露于大语言模型，19% 的人则有 50% 以上。这些数字流传甚广——被 [IMF](https://www.imf.org/en/publications/wp/issues/2023/10/04/labor-market-exposure-to-ai-cross-country-differences-and-distributional-implications-539656)、[OECD](https://www.oecd.org/en/publications/macroeconomic-productivity-gains-from-artificial-intelligence-in-g7-economies_a5319ab5-en.html) 引用，出现在[美国参议院提案](https://www.sanders.senate.gov/wp-content/uploads/10.6.2025-The-Big-Tech-Oligarchs-War-Against-Workers.pdf)中，并被多国研究机构用于进一步研究。下图显示该指标如何被后续 AI 劳动力市场研究引用：

![2023 年 GPTs are GPTs 暴露度指标在后续 14 项研究中的传播图](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/b3280342b9d22c3be3523384a2373d5930e78ea8-1402x955.svg)

与所有实证工具一样，*GPTs are GPTs* 的评分是有适用边界的测量工具，它们被设计来回答的问题与如今被要求支撑的决策之间的距离，值得警惕。

### 这些评分衡量的是什么？

GPTs are GPTs 评分衡量的是一个 GPT-4 时代的模型的技术可行性：以美国劳工部的职业分类体系为对照，针对有可验证输出、可以在 AI 辅助下更快完成的任务。这是一个具体且可回答的问题，论文也谨慎地处理了它。

但这种特殊性之所以重要，主要有三个原因：

- 评分反映的是 2023 年初的模型。此后前沿 AI 能力大幅提升，[一项指数](https://epoch.ai/eci?view=graph&tab=release-date&subset-view=graph&subset-tab=Software+engineering)估计，*GPTs are GPTs* 评分所代表的模型与当前 AI 能力之间约有 26 个百分点的差距。
- 评分建立在一份美国的职业分类体系上，即便翻译，它也难以直接迁移到其他劳动力市场。
- 评分把工作建模为一组独立、可评分的任务，这能捕捉可以逐项列出的部分，却捕捉不到判断、关系与语境——而它们往往构成一份工作中最重要的部分。

![2023 至 2026 年前沿 AI 能力指数与原始暴露度模型能力的差距](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/b5b57b2808c28b2f070150f7d8e85c652f2b9eda-1080x600.svg)

这些都是原作者承认过的局限，[近期工作也开始将其形式化](https://www.nber.org/papers/w35110)。但当评分越过这些边界流传时会发生什么？

### 当这些评分驱动政策时会怎样？

政策制定者承受着行动的压力。他们需要知道哪些工人将需要支持、哪些行业有风险、哪种干预合理、何时出台。*GPTs are GPTs* 评分已成为这些讨论的主要输入，出现在[政府报告](https://www.stlouisfed.org/on-the-economy/2025/aug/is-ai-contributing-unemployment-evidence-occupational-variation)、[智库政策简报](https://britishprogress.org/reports/ai-and-the-uk-labour-market-the-evidence-so-far)和[美国参议院提案](https://www.sanders.senate.gov/wp-content/uploads/10.6.2025-The-Big-Tech-Oligarchs-War-Against-Workers.pdf)中。

但政策制定者问的问题，需要比静态暴露度评分单独所能提供的更多信息。**用 2023 年的模型、按美国分类体系、把工作当作离散任务包计算出的评分，正被用来为 2026 年及以后的劳动者、为美国以外的劳动力市场、为远不止可罗列任务的工作提供决策依据。这些局限不会因为评分越过那些边界而消失。它们会叠加放大。**

驱动"工作未来"之争的这些评分揭示的是哪些工作*看起来*可被自动化。但这只是在一组假设下对可能未来的描述。当从不同角度看待工作时，[会浮现出不同的暴露度定义](https://budgetlab.yale.edu/research/labor-market-ai-exposure-what-do-we-know)。

这也应当促使我们追问：*缺了什么？*哪些工人、哪些地区、哪些工作未来没有被这些数字代表？值得注意的是，该数据集没有为[数据劳动者](https://www.youtube.com/watch?v=aooiDA-AsNo)设任何离散类别——而他们的劳动是 AI 系统运作的重要基础。这些工人的劳动结构性地嵌在每一个 LLM 之中——而那些 LLM 的能力正是 O*NET 任务被评估所对照的对象——他们却始终置身这些评分所支撑的政策讨论之外。

国际劳工组织（ILO）近期一项对 AI 暴露度研究的[综述](https://www.ilo.org/publications/workers%E2%80%99-exposure-ai-what-indicators-tell-us-%E2%80%93-and-what-they-don%E2%80%99t)给出了直白的结论：使用最广的指标能告诉我们一些有意义的东西，但不能告诉我们关于谁处于风险中、为什么的全部必要信息。

### 研究界正在回应

研究者并没有原地踏步。一批直接针对静态暴露度评分缺口的工作正在涌现。

- **动态指数**评估 AI 今天的能力而非 2023 年的能力，并将这些评估与真实劳动力市场数据连接。[一项近期研究](https://arxiv.org/pdf/2507.08244)发现，职业层面的暴露度每上升 10 分，伴随就业下降 5.6 至 8.5 个百分点——这是最早证明动态评估的暴露度能预测实际劳动力市场结果（而不仅是理论上的受影响可能性）的实证证据之一。
- **集成评价方法**组合多个暴露度框架，并加权突出每个评分中信息量最大的元素。[由此产生的估计](https://academic.oup.com/pnasnexus/article/4/4/pgaf107/8104152)比任何单一框架单独能提供的都更可靠。不同方法论、不同机构给出的单个评分，相互之间的相关性弱甚至为负——意味着它们捕捉的是暴露度的不同维度。
- **任务框架扩展**不仅考察哪些任务被暴露，还考察[它们如何组合在一份工作内](https://www.nber.org/papers/w34859)。AI 暴露任务之间的次序与相邻关系，其重要程度与原始占比相当——这一发现改变了哪些职业显得风险最大。
- **以工人为中心的度量**补上了上述一切所缺的：劳动者的需求，以及他们为应对变化的准备程度。[一项研究](https://arxiv.org/pdf/2506.06576)发现有一大类任务 AI 可以执行、但工人并不希望被自动化。[另一项研究](https://www.brookings.edu/articles/measuring-us-workers-capacity-to-adapt-to-ai-driven-job-displacement/)在测量暴露度的同时评估劳动者的适应能力，发现暴露度本身不能直接反映劳动者的脆弱程度。
- **采用与使用数据**提供 AI 实际如何被使用的洞察，而非理论化的潜力。前沿实验室已开始分析其技术在职场中的使用，包括关于 [Claude](https://www.anthropic.com/research/labor-market-impacts)、[Copilot](https://arxiv.org/abs/2507.07935) 和 [ChatGPT](https://cdn.openai.com/pdf/the-ai-jobs-transition-framework_report.pdf) 的报告。

这些方法共同指向一个更丰富的证据基础——把原始评分当起点而非最终答案。

### 我们的呼吁

关于工作未来的讨论在问三个不同的[问题](https://www.nber.org/papers/w35046)：

- AI 能力是否会取得显著进步，
- 这对经济结果意味着什么，
- 最优的政策回应是什么。

这些问题相关但不等同。我们对第一个问题（AI 能做什么）拥有最多证据。而当强大的 AI 遇见一个运转中的经济体会发生什么、我们决定如何应对，仍是悬而未决的问题。有两类群体尤其可以推动这场讨论拓展；

**政策制定者**应把暴露度评分当作若干信号之一。最稳健的政策干预，是[其价值不依赖任何单一预测是否正确](https://knightcolumbia.org/content/ai-as-normal-technology)的干预：加强劳动者保护、投资再培训基础设施、建设在影响显现时能够响应的制度能力。工人应当作为伙伴参与这一过程。他们最直接地知道自己的工作正在如何变化，以及他们希望工作的未来是什么样子。

**研究者**应优先构建政策决策真正需要的证据基础。这意味着：随 AI 能力同步更新的测量工具、超越美国劳动力市场的覆盖，以及与政策制定者试图回答的问题直接连接。这也意味着在整个研究过程中[让劳动者作为知识贡献者参与研究](https://data-workers.org/wp-content/uploads/2025/08/DWI_Method_AIES-6.pdf)，而不只是数据来源。目标是缩小"我们能测量的"与"政策制定者能行动的"之间距离的研究。

![政策制定者与研究人员加强劳动市场研究的合作框架](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/23720bf28fbcce61e0d39738fc2a3943a55709c9-1080x459.svg)

那个 80% 的暴露度数字描述的是一组特定假设下、特定时刻的技术可行性。它既不是未来预测，也不是政策指令。工作的未来将由研究者、政策制定者和工人共同做出的决策塑造。而这些决策赖以立足的证据基础，应足以支持这些决策。

*完整分析与建议见上方报告。*

[你的职业就在这份数据里](https://cohere.com/labormap)。美国劳工部维护着 O*NET——一个把美国所有职业编目为任务清单的公开数据库，而同样的任务清单支撑着多数 AI 暴露度估计，包括 *GPTs are GPTs*。看看自 GPT-4 以来 O*NET 的任务如何被重评、删减或改写，并告诉我们其中是否有哪一条反映了你工作的真实变化。
