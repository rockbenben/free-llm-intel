---
vendor: openai
title: 重磅发布 GPT‑5.5
original_title: 
url: https://openai.com/index/introducing-gpt-5-5
date: 2026-04-23
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: native
status: translated
body_sha: d6a10166e3e5
---

2026年4月23日

[产品](https://openai.com/news/product-releases/)

[发布](https://openai.com/research/index/release/)

# 重磅发布 GPT‑5.5

专为实际工作打造的新一代智能

## This post introduced GPT-5.5.

Learn about OpenAI’s latest model:

[Read the latest model announcement](https://openai.com/index/introducing-gpt-6-3-astra/)

[Compare models（在新窗口中打开）](https://developers.openai.com/api/docs/models)

我们正式发布 GPT‑5.5。作为我们迄今最智能、交互体验最直观的模型，它标志着人类迈向全新计算机办公模式的关键一步。

GPT‑5.5 能够更快速地洞察用户意向，并独立承担更多实质性工作。无论是编写与调试代码、开展在线调研、分析复杂数据，还是撰写文档、制作表格，乃至跨软件操作，它都能游刃有余地衔接各个工具，直至任务圆满完成。以往你需要步步为营地引导 AI，而现在，你只需将一个繁杂的多阶段任务交给 GPT‑5.5。它具备极强的自主性，能够自行制定计划、调用工具、核查结果并在模糊的边界中寻找最优路径，始终保持高效推进。

在智能体编程、计算机使用、知识型工作以及前沿科学研究等领域，GPT‑5.5 的提升尤为显著。这些领域往往要求模型具备跨语境推理及长周期的行动能力。令人惊叹的是，GPT‑5.5 在实现智能跃迁的同时，并未牺牲响应速度。通常情况下，模型体量越大速度越慢，但 GPT‑5.5 在真实应用环境中的单 Token 延迟与 GPT‑5.4 持平，智能水平却大幅领先。此外，在处理相同的 Codex 任务时，其消耗的 Token 显著减少，真正实现了更高能、更经济。

伴随 GPT‑5.5 一同发布的，还有我们迄今为止最完善的安全防护方案。这套体系旨在打击滥用行为，同时确保合法、有益的工作流程不受干扰。在正式发布前，我们不仅通过了全套安全与准备框架评估，还联合内外红队专家，针对高级网络安全和生物技术领域进行了专项测试。此外，我们还从近 200 家值得信赖的合作伙伴处收集了大量真实应用场景的反馈，确保模型在复杂实战中的安全性与可靠性。

即日起，GPT‑5.5 将陆续面向 ChatGPT 及 Codex 的 Plus、Pro、Business 和 Enterprise 用户开放。同时，GPT‑5.5 Pro 也将同步推送给 Pro、Business 和 Enterprise 的订阅用户。由于 API 部署涉及不同的防护策略，我们正与合作伙伴及客户紧密协作，确保在大规模服务下的安全性。GPT‑5.5 与 GPT‑5.5 Pro 的 API 服务将于近期正式上线。

|  | **GPT‑5.5** | **GPT‑5.4 ** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| Terminal-Bench 2.0 | **82.7%** | 75.1% | - | - | 69.4% | 68.5% |
| Expert-SWE (Internal) | **73.1%** | 68.5% | - | - | - | - |
| GDPval（胜出或平局） | **84.9%** | 83.0% | 82.3% | 82.0% | 80.3% | 67.3% |
| OSWorld-Verified | **78.7%** | 75.0% | - | - | 78.0% | - |
| Toolathlon | **55.6%** | 54.6% | - | - | - | 48.8% |
| BrowseComp | 84.4% | 82.7% | **90.1%** | 89.3% | 79.3% | 85.9% |
| FrontierMath Tier 1–3 | 51.7% | 47.6% | **52.4%** | 50.0% | 43.8% | 36.9% |
| FrontierMath Tier 4 | 35.4% | 27.1% | **39.6%** | 38.0% | 22.9% | 16.7% |
| CyberGym | **81.8%** | 79.0% | - | - | 73.1% | - |

## 模型能力

OpenAI 正在致力于打造全球性的智能体 AI 基础设施，旨在让全球用户与企业都能真正通过 AI 交付工作成果。在过去的一年里，我们见证了 AI 对软件工程效率的巨大拉动；而随着 GPT‑5.5 接入 Codex 与 ChatGPT，这种变革正进一步延伸至科学研究及更广泛的计算机办公领域。

在这些领域中，GPT‑5.5 的进化不仅体现在更深层次的智能，更在于其解决问题的高效性。它通常能以更少的 Token 消耗和更低的重试频率，交付更高质量的产出。在 Artificial Analysis 的 Coding Agent Index 中，GPT‑5.5 以竞品前沿编程模型一半的成本，实现了行业领先的智能表现。

#### Artificial Analysis Intelligence Index

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-2c4KcXydXVEThEBpWc9uv6)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | model_full | company | intelligence_index | output_tokens_total |
| --- | --- | --- | --- | --- |
| GPT-5.5 | GPT-5.5 (xhigh) | OpenAI | 60.2 | 75187902 |
| GPT-5.5 | GPT-5.5 (high) | OpenAI | 58.9 | 44506781 |
| Claude Opus 4.7 | Claude Opus 4.7 (Max Effort, adaptive reasoning) | Anthropic | 57.3 | 111936386 |
| Gemini 3.1 Pro Preview | Gemini 3.1 Pro Preview | Google | 57.2 | 57292121 |
| GPT-5.4 | GPT-5.4 (xhigh) | OpenAI | 56.8 | 120579080 |
| GPT-5.5 | GPT-5.5 (medium) | OpenAI | 56.7 | 22458733 |
| Claude Opus 4.6 | Claude Opus 4.6 (Max Effort, adaptive reasoning) | Anthropic | 53 | 156962674 |
| Claude Opus 4.7 | Claude Opus 4.7 (Non-reasoning, High Effort) | Anthropic | 51.8 | 11555162 |
| GPT-5.5 | GPT-5.5 (low) | OpenAI | 50.8 | 7008990 |
| GPT-5.4 | GPT-5.4 (low) | OpenAI | 47.9 | 8032580 |
| Claude Opus 4.6 | Claude Opus 4.6 (Non-reasoning, High Effort) | Anthropic | 46.5 | 10895113 |
| GPT-5.5 | GPT-5.5 (Non-reasoning) | OpenAI | 40.9 | 2833914 |
| GPT-5.4 | GPT-5.4 (Non-reasoning) | OpenAI | 35.4 | 3918205 |

[Artificial Analysis Intelligence Index⁠（在新窗口中打开）](https://artificialanalysis.ai/methodology/intelligence-benchmarking) 是由第三方机构测评的加权平均得分，涵盖了以下 10 项权威评估：AA-LCR、AA-Omniscience、CritPt、GDPval-AA、GPQA Diamond、Humanity’s Last Exam、IFBench、SciCode、Terminal-Bench Hard 以及 τ²-Bench Telecom。

### 智能体编程

GPT‑5.5 是我们迄今最强大的智能体编程模型。在 **Terminal-Bench 2.0** 测试中，面对需要缜密规划、反复迭代及多工具协作的复杂命令行工作流，GPT‑5.5 取得了 82.7% 的顶尖准确率。在衡量解决真实 GitHub 议题能力的 **SWE-Bench Pro** 评估中，其得分达到 58.6%，相比以往模型，它能在单次尝试中端到端地解决更多任务。而在针对长周期编程任务（人类中位完成时间约为 20 小时）的内部前沿评估 **Expert-SWE** 中，GPT‑5.5 的表现同样超越了 GPT‑5.4。

在上述三项评估中，GPT‑5.5 不仅全面刷新了 GPT‑5.4 的成绩，且 Token 使用量更少。

#### Terminal-Bench 2.0

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-20LzaNYcG4x42EFLc7b8yU)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| config | config_order | execution_time | execution_time_row | model | output_tokens | output_tokens_row | score | score_row | tool_calls | tool_calls_row | x_row |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 0 | 172.068339 | 108 | GPT-5.5 | 2165.477647 | 107 | 0.391011235955 | 106 | — | — | 107 |
| low | 1 | 233.100555 | 105 | GPT-5.5 | 3437.211236 | 104 | 0.606741573034 | 103 | — | — | 104 |
| medium | 2 | 311.698396 | 102 | GPT-5.5 | 7021.08764 | 101 | 0.752808988764 | 100 | — | — | 101 |
| high | 3 | 328.933567 | 99 | GPT-5.5 | 11039.213483 | 98 | 0.791011235955 | 97 | — | — | 98 |
| xhigh | 4 | 395.256048 | 96 | GPT-5.5 | 15309.267416 | 95 | 0.826966292135 | 94 | — | — | 95 |
| none | 0 | 245.754742 | 108 | GPT-5.4 | 4951.377528 | 107 | 0.3416 | 106 | — | — | 107 |
| low | 1 | 298.931966 | 105 | GPT-5.4 | 6343.575281 | 104 | 0.6225 | 103 | — | — | 104 |
| medium | 2 | 367.297827 | 102 | GPT-5.4 | 9128.55079 | 101 | 0.6629 | 100 | — | — | 101 |
| high | 3 | 459.823302 | 99 | GPT-5.4 | 13588.01124 | 98 | 0.7348 | 97 | — | — | 98 |
| xhigh | 4 | 552.18264 | 96 | GPT-5.4 | 18484.00676 | 95 | 0.751 | 94 | — | — | 95 |

#### Expert-SWE (Internal)

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-10lg8P0AMcGHSjYeFEtWtK)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score | config | config_order | output_tokens |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 0.4776489476650779 | none | 0 | 3325.543893129771 |
| GPT-5.5 | 0.5427413339381242 | low | 1 | 4760.412213740458 |
| GPT-5.5 | 0.6848341162720765 | medium | 2 | 15060.230916030534 |
| GPT-5.5 | 0.7059817674615811 | high | 3 | 29092.606870229007 |
| GPT-5.5 | 0.7306847882684262 | xhigh | 4 | 56224.013358778626 |
| GPT-5.4 | 0.4664811883581983 | none | 0 | 6465.402671755725 |
| GPT-5.4 | 0.5767250910930554 | low | 1 | 9834.02290076336 |
| GPT-5.4 | 0.6513076379174504 | medium | 2 | 22231.77099236641 |
| GPT-5.4 | 0.6820264490814291 | high | 3 | 35100.0820610687 |
| GPT-5.4 | 0.6849917028821169 | xhigh | 4 | 65629.63167938932 |

GPT‑5.5 的编程能力优势在 Codex 中得到明显体现。从代码实现、重构到调试、测试及验证，它都能全方位接管工程任务。早期测试表明，GPT‑5.5 更加契合真实工程环境下的行为模式：它能精准把握大型系统的上下文，在面对含义模糊的报错时进行深入推理，并主动通过工具验证假设，确保修改后的代码能适配整个库的既有逻辑。

#### 太空任务应用

[观看原文视频](https://player.vimeo.com/video/1185606271?h=9d10b1c9c7)

渲染轨迹采用了 NASA/JPL Horizons 提供的猎户座 (Orion)、月球及太阳的矢量数据；为了提升可视化效果的可读性，我们对显示比例进行了相应缩放。

**Prompt: **[attached image] Implement this as a new app using webgl and vite using real data from the artemis II mission. Make sure to test the app thoroughly until it is fully functional and looks like the app in the picture. Pay close attention to the rendering of the planets and fly paths. I want to be able to interact with the 3D rendering. Ensure it has realistic orbital mechanics.

#### 地震追踪器

[观看原文视频](https://player.vimeo.com/video/1185765962?h=6b1ebdac58)

#### 地牢游戏

[观看原文视频](https://player.vimeo.com/video/1185767332?h=5570459c36)

一个由 Codex 和 GPT 模型构建的可运行 3D 地牢竞技场原型。Codex 负责处理游戏架构、TypeScript/Three.js 实现、战斗系统、敌人遭遇、HUD 反馈以及由 GPT 生成的环境纹理。角色模型、角色纹理和动画则是由第三方资源生成工具创建的，并使用 OpenAI API 生成了角色对话。

#### 3D 游戏

[观看原文视频](https://player.vimeo.com/video/1185331899?h=a78b9bb4eb)

游戏由 MagicPath 的 CEO Pietro Schirano 创建

**Prompt: **Create a 3D game using three.js. It should be a UFO shooter where I control a tank and shoot down UFOs flying overhead.
- Think step by step, take a deep breath. Repeat the question back before answering.
- Imagine you're writing an instruction message for a junior developer who's going to go build this. Can you write something extremely clear and specific for them, including which files they should look at for the change and which ones need to be fixed?
-Then write all the code. Make the game low-poly but beautiful.
- Remember, you are an agent: please keep going until the user's query is completely resolved before ending your turn and yielding back to the user. Decompose the user's query into all required sub-requests and confirm that each one is completed. Do not stop after completing only part of the request. Only terminate your turn when you are sure the problem is solved. You must be prepared to answer multiple queries and only finish the call once the user has confirmed they're done.
- You must plan extensively in accordance with the workflow steps before making subsequent function calls, and reflect extensively on the outcomes of each function call, ensuring the user's query and related sub-requests are completely resolved.

除了基准测试表现优异，早期测试者还反映 GPT‑5.5 对系统架构的整体把握能力更强：它能洞察故障的底层逻辑，锁定精准的修复位置，并预判代码变更可能引发的连锁反应。

![备选](https://images.ctfassets.net/kftzwdyauwt9/5A8f5mO7aKrwLH5ClDV0si/e49a0a3c56f63d9998dd338ce16d0dd6/Blog1.png?w=3840&q=90&fm=webp)

“这是我用过的第一个在概念理解上具有极高清晰度的编程模型。”

![备选](https://images.ctfassets.net/kftzwdyauwt9/6T4xNx8jzQOmohTbNFpbt3/e85b69bdc6d86366e17d48739be4232e/Blog1.png?w=3840&q=90&fm=webp)

“这是我用过的第一个在概念理解上具有极高清晰度的编程模型。”

Every 创始人兼 CEO Dan Shipper 将 GPT‑5.5 评价为：“这是我用过的第一个在概念理解上具有极高清晰度的编程模型。”

在应用上线后，他曾花费数天时间调试一个线上故障，最后不得不抽调一名最顶尖的工程师重写了部分系统。为了测试 GPT‑5.5，他实际上采用了“倒流时间”的方法：面对当时那个受损的状态，模型是否能够像工程师最终决定的那样，给出相同类型的重写方案？GPT‑5.4 没能做到。GPT‑5.5 成功了。

![备选](https://images.ctfassets.net/kftzwdyauwt9/1eFs7ss7lMxUlZlbCCd6mC/d62c48414621c37d251564b6880dccc0/Blog2.png?w=3840&q=90&fm=webp)

“它真的让我感觉是在与更高阶的智能协同工作，甚至产生了一种由衷的敬畏感。”

![备选](https://images.ctfassets.net/kftzwdyauwt9/72r6bw8GUc0qCr8fXs4Fnu/8fd4014193a371af2db5b30026ddc540/Blog2.png?w=3840&q=90&fm=webp)

“它真的让我感觉是在与更高阶的智能协同工作，甚至产生了一种由衷的敬畏感。”

MagicPath 首席执行官 Pietro Schirano 也见证了类似的质变：GPT‑5.5 将一个包含数百项前端修改和重构的分支，成功合并到了一个同样发生巨变的主分支中。它仅用约 20 分钟便一次性完成了所有冲突解决与代码整合。

资深工程师在对比测试后指出，GPT‑5.5 在推理能力和自主性上明显优于 GPT‑5.4 和 Claude Opus 4.7。它能提前发现潜在隐患，甚至在无需显式指令的情况下，预判测试与评审需求。在一次实测案例中，一位工程师要求其重构协作式 Markdown 编辑器的评论系统，结果它交出的 12 个 Diff 堆栈几乎已经可以直接发布。许多用户表示，相比 GPT‑5.4，他们对 GPT‑5.5 制定的方案更有信心，且极少需要对具体实现进行人工修正。

一位提前试用该模型的 NVIDIA 工程师感叹道：“失去对 GPT‑5.5 的访问权限，感觉就像被截肢了一样。”

#### Cursor

> “相比 GPT-5.4，GPT-5.5 在智能程度和执行韧性上有显著提升，拥有更强大的编程表现以及更可靠的工具调用能力。它在处理任务时能保持更长时间的专注，而不会过早中断，这对于我们的用户交付给 Cursor 的那些复杂且长周期的工作任务至关重要。”

— Michael Truell，Cursor 联合创始人兼 CEO

#### Lovable

> “开发者追求的是持续的进展，而非无休止的迭代。在处理身份验证流程和实时同步等复杂任务时，GPT-5.5 能够以更少的对话轮次突破人们通常会遇到的瓶颈。当工作进入深水区时，该模型的优势尤为突出，能以极少的反复沟通处理极其棘手的任务。”

— Fabian Hedin，Lovable 首席技术官兼联合创始人

#### Cognition

> “GPT-5.5 为 Devin 的能力上限树立了全新的标杆。它运行的持续性和自主性超过了我们测试过的任何 GPT 模型。它不仅能挖掘出其他模型无法察觉的漏洞，还能端到端地排查并修复生产环境中的问题。”

— Scott Wu，Cognition 联合创始人兼 CEO

#### Windsurf

> “与之前的 GPT 模型相比，GPT-5.5 在处理歧义方面实现了巨大的飞跃。随着 Windsurf 2.0 更加侧重于并行智能体，该模型已成为处理长周期任务的关键。它在洞察意向、破解复杂逻辑以及高效执行方面表现卓越，能够以极少的来回沟通交付成果。”

— Jeff Wang，Windsurf 首席执行官

#### GitHub

> “在我们的测评中，该模型在处理复杂的多步编程任务时表现出了显著的能力提升。在 SWE-Bench 测试中，其任务解决率提升了 6 个百分点以上；而在更复杂的工作流中，它提供方案所需的步骤大幅精简（通常能减少 50% 到 60%），且端到端的完成时间也得到了进一步优化。对于开发者而言，这意味着更短的等待、更少的人工干预，以及更坚定的信心。他们可以确信系统能够独立攻克难题，直至产出最终方案。”

— Joe Binder，GitHub 产品副总裁

#### JetBrains

> “在我们的环境中，最突出的表现是效率。测量结果显示，在处理简单任务时，新模型的速度提升了 3 倍，同时保持了强大的前端能力和指令遵循水平。此外，它能根据任务需求动态调整推理规模，从而将更长时间的思考预留给真正需要它的复杂任务。”

— Denis Shiryaev，JetBrains AI 生态系统负责人

#### Sonar

> “Sonar 的测评发现，与顶尖的编程模型相比，GPT-5.5 每千行代码产生的 Bug 和漏洞最少。对于利用 AI 进行开发的团队而言，GPT-5.5 树立了新的标杆：它生成的代码不仅具备功能性，而且在投入生产前所需的调试和修复工作量也显著减少。”

— Joe Tyler，Sonar AI 研究负责人

### 知识型工作

这些让 GPT‑5.5 在编程领域大放异彩的优势，同样使其成为日常办公的强大助力。由于模型能更敏锐地捕捉用户意向，它在处理知识型工作时显得更加自然流畅：从搜集资料、提炼核心价值，到调用工具、核查产出，并最终将零散的素材转化为实用成果，整个链路一气呵成。

在 Codex 环境下，GPT‑5.5 制作文档、表格及演示文稿的能力较 GPT‑5.4 有了显著提升。Alpha 测试者反馈，在运筹研究、电子表格建模以及将凌乱的业务需求转化为执行计划等任务中，它的表现远超以往模型。结合 Codex 的计算机使用 (computer use) 能力，GPT‑5.5 带来了前所未有的“人机协作感”：它能实时理解屏幕内容，精准进行点击、录入和界面导航，并熟练地在不同工具间跨越操作。

目前，OpenAI 内部团队已率先将这些优势应用到真实的业务流中。如今，公司内超过 85% 的员工每周都会使用 Codex，涵盖软件工程、财务、传播、市场营销、数据科学和产品管理等多个职能领域。公关团队利用 Codex 中的 GPT‑5.5 分析了过去六个月的演讲请求数据，建立了一套评分与风险预警框架，并以此验证了一款自动化 Slack 智能体。该智能体能够自动处理低风险请求，而将高风险项转交人工审核。财务团队借助 Codex 处理了 24,771 份 K-1 税务报表，共计 71,637 页。通过这一脱敏处理的工作流，团队比去年提前两周完成了任务。市场拓展团队的一名员工实现了周报生成的自动化，每周节省了 5 到 10 小时。

#### 金融建模

[观看原文视频](https://player.vimeo.com/video/1185616826?h=f4682569a2)

#### 测试引导流程

[观看原文视频](https://player.vimeo.com/video/1185911561?h=e8953977fe)

在 ChatGPT 中，**GPT‑5.5 Thinking** 让攻克难题变得更为高效，通过更智能、更简洁的回答，协助用户理清复杂工作的头绪。它在编程、调研、信息综合分析以及处理文档密集型任务方面表现卓越，配合插件使用时效果尤为显著。

**GPT‑5.5 Pro** 的表现同样出色：早期测试者发现 ChatGPT 承接任务的难度上限和交付质量都有了跨越式提升，延迟表现的改善也使其在处理高强度任务时更具实用性。相比 GPT‑5.4 Pro，测试者认为 GPT‑5.5 Pro 的回答在全面性、结构化、准确度、相关性及实用价值上均有显著突破，尤其在商业、法律、教育和数据科学领域表现强劲。

多项衡量实战能力的基准测试结果也印证了这一点：**GDPval** （衡量 44 种职业中具有经济价值的真实知识型工作）：GPT‑5.5 得分为 84.9%。**OSWorld-Verified** （衡量模型自主操作真实计算机环境的能力）：得分达到 78.7%。**Tau2-bench Telecom**（测试复杂客服工作流）：在无需提示词微调的情况下，准确率高达 98.0%。

此外，GPT‑5.5 在结构化知识型工作方面同样表现不俗：在 **FinanceAgent** 测试中取得 60.0% 的成绩；在**内部投资银行建模任务** 中达到 88.5%；而在 **OfficeQA Pro**（要求模型结合文件、工具和上下文进行实操而非死记硬背）测试中，得分为 54.1%。

#### GDPval

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-2j4WEPXx4XkqjhrtccbEET)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | modelOrder | segmentKey | segmentOrder | score |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 1 | wins | 0 | 0.682 |
| GPT-5.5 | 1 | ties | 1 | 0.167 |
| GPT-5.4 | 2 | wins | 0 | 0.708 |
| GPT-5.4 | 2 | ties | 1 | 0.122 |
| GPT-5.4 Pro | 3 | wins | 0 | 0.692 |
| GPT-5.4 Pro | 3 | ties | 1 | 0.128 |
| Claude Opus 4.7 | 5 | wins | 0 | 0.626 |
| Claude Opus 4.7 | 5 | ties | 1 | 0.177 |
| Gemini 3.1 Pro | 6 | wins | 0 | 0.468 |
| Gemini 3.1 Pro | 6 | ties | 1 | 0.205 |

#### OSWorld-Verified

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-6BhToULAdMQcu9vettOWOt)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score | config | tool_calls | config_order |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 0.5291 | none | 6.31 | 0 |
| GPT-5.5 | 0.7096 | low | 8.59 | 1 |
| GPT-5.5 | 0.7641 | medium | 10.88 | 2 |
| GPT-5.5 | 0.7753 | high | 11.78 | 3 |
| GPT-5.5 | 0.7868 | xhigh | 12.27 | 4 |
| GPT-5.4 | 0.3977 | none | 9.51 | 0 |
| GPT-5.4 | 0.6936 | low | 12.39 | 1 |
| GPT-5.4 | 0.7177 | medium | 13.87 | 2 |
| GPT-5.4 | 0.7371 | high | 14.39 | 3 |
| GPT-5.4 | 0.7503 | xhigh | 15.34 | 4 |

#### Tau2-bench Telecom

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-53HG9yxpc6aFlWAywFJw4Z)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | effort | accuracy | effort_order | output_tokens |
| --- | --- | --- | --- | --- |
| GPT-5.5 | none | 0.5987 | 0 | 1039.33 |
| GPT-5.5 | low | 0.8224 | 1 | 1427.58 |
| GPT-5.5 | medium | 0.923 | 2 | 2109.57 |
| GPT-5.5 | high | 0.967 | 3 | 3267.7 |
| GPT-5.5 | xhigh | 0.9803 | 4 | 4885.12 |
| GPT-5.4 | none | 0.557 | 0 | 894.29 |
| GPT-5.4 | low | 0.6886 | 1 | 1975.65 |
| GPT-5.4 | medium | 0.8311 | 2 | 3641.6 |
| GPT-5.4 | high | 0.8794 | 3 | 5915 |
| GPT-5.4 | xhigh | 0.9211 | 4 | 14212.14 |

Tau2-bench Telecom 测试是在未进行提示词微调（且以 GPT‑4.1 作为用户模型）的情况下运行的。与前代模型相比，GPT‑5.5 能够更精准地理解任务意向，且 Token 利用效率更高。

#### NVIDIA

> “GPT-5.5 展现出了支撑重度执行类任务所需的持续性能。得益于在 NVIDIA GB200 NVL72 系统上的构建与部署，该模型让我们的团队仅凭自然语言提示词就能交付端到端的功能，将调试周期从几天缩短至数小时，并将复杂代码库中原本需要数周的实验进度压缩至一夜之间。这不仅仅是编程速度的提升，更是一种全新的工作模式，帮助人们以一种完全不同的效率开展工作。”

— Justin Boitano，NVIDIA 企业级 AI 副总裁

#### Cisco

> “在思科 (Cisco)，我们正采用前沿模型来推动关键工程挑战的自动化处理。GPT-5.5 表现得更具韧性，所需的引导更少，并能以高信号的输出穿透复杂性。在处理大规模代码库时，它能发掘出极具实战价值的洞察 — 从深层内存优化到主动式安全加固 — 帮助工程师在几天而非几个月内就取得成果。”

— Vinod Peris，Cisco 网络产品工程高级副总裁

#### Abridge

> “GPT-5.5 为我们的临床工作流带来了质的飞跃。在短短几天内，它使临床质量要素的覆盖率相对提升了 25%，回答精简度提高了 30%，并在对抗性测试中展现出更强的安全性。它能熟练调用我们的临床证据工具，并对复杂的多步案例进行推理，这种进步与以往模型相比有着本质的区别。在医疗保健行业，这种可靠性正是赢得临床专业人士和患者信任的基石。”

— Chaitanya Asawa，Abridge 生成式 AI 工程负责人

#### Databricks

> “在 OfficeQA Pro（我们用于评估企业文档落地推理能力的基准测试）中，GPT-5.5 刷新了行业顶尖水平 (SOTA)，其错误率较 GPT-5.4 降低了 46%。这一提升得益于更精准的来源落地、对复杂 PDF 文档更可靠的解析能力，以及在 Codex 智能体框架 (harness) 下更具 Token 效率的端到端工作流。即日起，客户可以通过 Databricks Unity AI Gateway 接入 GPT-5.5 和 Codex，并享受 Unity Catalog 提供的内置治理、安全护栏及全方位审计功能。”

— Hanlin Tang，Databricks 神经网络首席技术官

#### Harvey

> “GPT-5.5 在 BigLaw Bench 测试中给出了迄今为止最强劲的表现之一，得分高达 91.7%。该模型在复杂法律工作流（如多事项 SEC 监管分析）方面展现了显著进步，而这类任务在以往一直是前沿模型的挑战点。此外，它在开放式研究咨询中表现尤为突出，能够优先提炼核心结论，并根据问题的复杂度动态调整细节。”

— Niko Grupen，Harvey 应用研究负责人

#### Box

> “GPT-5.5 在 Box 的企业工作评估集上给出了我们见过的最出色结果之一。它在我们测试的每个类别中都展现了广泛的提升，包括金融服务、医疗保健、公共部门、数据分析和尽职调查，在这些领域，更强的推理能力、更好的执行连贯性以及更可靠的执行效果至关重要。整体准确率较 GPT-5.4 提高了 10 个百分点，从 67% 跃升至 77%。”

— Ben Kus，Box 首席技术官

#### Lowe’s

> “在 Lowe's 的三个不同应用场景中（即植物图像识别、智能体工具路由，以及对话式 AI 质量），GPT-5.5 较前代模型均实现了显著提升。这包括植物识别准确率提高了 25%、更精准的产品匹配，以及更可靠的智能体工作流（涉及 20 种工具）。这些进步直接转化为了员工、主管和客户更出色的体验，包括园艺中心更准确的植物鉴定，以及更值得信赖的产品推荐。”

— Rajesh Tella，Lowe's AI 平台 AI 工程总监

#### Glean

> “在对 GPT-5.5 的测评中，我们重点关注了推理能力与执行效率并重的企业级工作流。GPT-5.5 在这两个维度上均交出了优异答卷：它在处理复杂任务时展现出了更出色的指令遵循能力，同时得益于进阶的自适应推理技术，依然保持了低延迟和高 Token 效率。这使其能够完美胜任客户最苛刻的智能体业务需求。”

— Nilesh Dalvi，Glean 工程负责人

#### Palo Alto Networks

> “GPT-5.5 最令我印象深刻的是其分析的深度与广度。在处理开放式问题时，它能从更多维度进行审视，在任务推进过程中始终保持对前期上下文的精准把握，并能多线调用工具而不脱离主轴。对我们而言，提升最显著的场景是报告生成：其初稿产出结构严整且内容详尽，最终凭借极高的 Token 利用率显著加快了整个工作流程。”

— Gunjan Patel，Palo Alto Networks AI 工程高级总监

#### Ramp

> “GPT-5.5 让我能够从对智能体的微观管理中抽身，并信任模型能够更加可靠地进行自主迭代：再也不会陷入工具调用的‘死亡循环’了！”

— Kedar Thakkar，Ramp 应用 AI 工程师

#### Perplexity

> “由于 GPT-5.5 对模糊及多语言输入有着极强的理解力、更少的幻觉以及更全面的意图覆盖，它现在已成为 Perplexity Computer 的默认编排模型。此外，它在处理现实世界中杂乱的输入时表现更佳，并具备更高的自主性 — 能够拆解问题结构、进行自我核查并推动结果达成 — 这使其成为大多数生产级智能体编排的最佳选择。”

— Denis Yarats，Perplexity 联合创始人兼 CTO

### 科学研究

GPT‑5.5 在科学和技术研究工作流中同样展现出显著优势。科研工作并非简单的问答，而是一个探索构思、搜集证据、验证假设、解读结果并决策下一步行动的完整循环。GPT‑5.5 在这一循环中的表现比以往任何模型都更加稳健持久。

值得注意的是，在 [**GeneBench**⁠（在新窗口中打开）](https://cdn.openai.com/pdf/6dc7175d-d9e7-4b8d-96b8-48fe5798cd5b/oai_genebench_benchmark.pdf) 测试中，GPT‑5.5 较 GPT‑5.4 有了跨越式的提升。这是一项专注于遗传学和定量生物学多阶段科学数据分析的新型评估，要求模型在极少的人工干预下，对具有模糊性或存在误差的数据进行推理，处理如隐藏混杂因素或质控 (QC) 失败等现实障碍，并精准实现及解读现代统计学方法。考虑到该测试中的任务通常对应科学专家数天的项目量，模型的表现确实令人瞩目。

#### GeneBench

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-2qOQXMakQ13luoq2asZPgU)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score | config | config_order | output_tokens |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 0.0194 | none | 0 | 566.321942 |
| GPT-5.5 | 0.0312 | low | 1 | 5310.6611 |
| GPT-5.5 | 0.092 | medium | 2 | 13735.91456 |
| GPT-5.5 | 0.2217 | high | 3 | 16734.60631 |
| GPT-5.5 | 0.2498 | xhigh | 4 | 24638.95356 |
| GPT-5.4 | 0.0201 | none | 0 | 1648.726214 |
| GPT-5.4 | 0.0427 | low | 1 | 9792 |
| GPT-5.4 | 0.0894 | medium | 2 | 19435 |
| GPT-5.4 | 0.1602 | high | 3 | 21186.45631 |
| GPT-5.4 | 0.1895 | xhigh | 4 | 36560.83835 |

同样，在围绕真实生物信息学及数据分析设计的 BixBench 测试中，GPT‑5.5 在所有已公布评分的模型中名列前茅。目前，该模型的科学能力已足以作为真正的“科学共同体”成员，切实加速生物医学研究的前沿进展。

#### BixBench

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-57GrhYyuwvo42OduEr0Xuh)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score |
| --- | --- |
| GPT-5.5 | 0.805 |
| GPT-5.4 | 0.74 |

在另一个案例中，一个搭载自定义框架的 GPT‑5.5 内部版本协助发现了关于拉姆齐数 (Ramsey numbers) 的[全新证明⁠（在新窗口中打开）](https://cdn.openai.com/pdf/6dc7175d-d9e7-4b8d-96b8-48fe5798cd5b/Ramsey.pdf)。拉姆齐数是组合数学的核心研究对象之一；组合数学主要研究离散对象（如路径、网络、集合和模式）如何相互关联。简单来说，拉姆齐数探究的是：一个网络必须达到多大规模，才能保证某种秩序必然出现。该领域的成果非常罕见且技术难度极大。GPT‑5.5 发现了一个关于非对角拉姆齐数长期存在的渐近事实证明，随后该证明在 Lean 形式化证明语言中得到了验证。该成果是一个具体的范例，表明 GPT‑5.5 不仅仅能提供代码或解释，更能为研究领域贡献出令人惊喜且极具价值的数学论证。

早期测试者在使用 ChatGPT 中的 GPT‑5.5 Pro 时，更多是将其视为研究伙伴而非单次应答机：它能通过多轮交互评议手稿、压力测试技术论证、提议分析方案，并结合代码、笔记和 PDF 上下文进行协作。这种转变的核心在于，GPT‑5.5 能够更有效地辅助研究人员完成从提出问题到设计实验，再到最终产出的全过程。

![备选](https://images.ctfassets.net/kftzwdyauwt9/3tvjV3IAWoNm6kBwh6XjQB/5d2c1ca28e25d5ee015fd220b919d5b3/Blog3.png?w=3840&q=90&fm=webp)

![备选](https://images.ctfassets.net/kftzwdyauwt9/2xO4DFtGj9mgmlKpR2EgBR/c8102d3256edfb11b21a8297d0891424/Blog3.png?w=3840&q=90&fm=webp)

Derya Unutmaz 是杰克逊基因组医学实验室 (Jackson Laboratory for Genomic Medicine) 的免疫学教授兼研究员，他使用 GPT‑5.5 Pro 分析了一个包含 62 个样本、近 28,000 个基因的基因表达数据集。他生成了一份详尽的研究报告，不仅总结了实验发现，还提出了关键问题和见解。他表示，这类工作以往通常需要团队耗时数月才能完成。

![备选](https://images.ctfassets.net/kftzwdyauwt9/5kx7uMF0Iq0fRIluO7JgN1/1e899be5fe72247475ecd8dc9a3a0dd4/Blog5.png?w=3840&q=90&fm=webp)

![备选](https://images.ctfassets.net/kftzwdyauwt9/2cUS16rFVukXEvhllfm5A4/ace05408b550de68da57ff5fce5ede90/Blog5.png?w=3840&q=90&fm=webp)

波兰波兹南亚当·密茨凯维奇大学 (Adam Mickiewicz University) 数学系助理教授 Bartosz Naskręcki 使用 Codex 中的 GPT‑5.5，仅凭一条提示词就在 11 分钟内构建了一个代数几何应用。该应用能够实现二次曲面交集的可视化，并能将生成的曲线转换为魏尔斯特拉斯模型 (Weierstrass model)。

随后，他进一步扩展了该应用，加入了更稳定的奇点可视化功能，并提供了可供后续研究复用的精确系数。对他而言，更重大的转变在于 Codex 现在能够辅助实现自定义的数学可视化和计算机代数工作流，而这些在以前往往需要专门的工具。综合来看，这些案例证明了 GPT‑5.5 正在将专家的意向转化为切实可用的研究工具和分析成果。

![""](https://images.ctfassets.net/kftzwdyauwt9/1WiRj8XUEoqruFEKNQJPRr/4063977e99833d7129b6a238b4d3d876/Bartosz_Visual.png?w=3840&q=90&fm=webp)

[图片来源：Bartosz Naskręcki⁠（在新窗口中打开）](https://bnaskrecki.faculty.wmi.amu.edu.pl/quadr/)

**Prompt: **# Algebraic geometry surface intersection

Make an app which draws two quadratic surfaces and colors in red the intersection curve. Use computational Riemann-Roch theorem to convert this into Weierstrass curve.

## Main window

Two tinted surfaces with a slightly transparent shading, high quality rendering intersect along a red colored algebraic curve

Rotation with mouses in both directions, full pinch mechanism for zoom, haptic press to show the little menu with sliders for changing the coefficients of each surface; detection via Z-buffor level

## Side right window

Short Weierstrass equation (over Q or quadratic field extension) computed on the go via effective Riemann-Roch theorem formulas

## Ambient mode where all the controls are hidden and the user can admire the beauty of the shapes

## Specs

App is running in the browser, light-weight implementation with full stack newest libraries, portable, deployable

## Docs

Git repo, journal, plan (Markdown files)

> “能在我们的系统框架中调用 OpenAI 全新的 GPT-5.5 模型，看到它在海量生化数据集上通过推理预测人体药物成效，并在我们最难的药物研发评估中实现准确率的显著飞跃，这真的非常令人振奋。如果 OpenAI 保持这种惊人的迭代速度，到今年年底，药物发现的基础格局将彻底改变。”

— Brandon White，Axiom Bio 联合创始人兼 CEO

## 新一代推理效率

为了在维持 GPT‑5.4 延迟水平的前提下提供 GPT‑5.5 的强大性能，我们必须将推理视为一个完整的集成系统进行重新思考，而非单纯的局部优化。GPT‑5.5 适配了 NVIDIA GB200 及 GB300 NVL72 系统，从联合设计、模型训练到在线服务均基于此。Codex 与 GPT‑5.5 对实现性能目标起到了决定性作用。Codex 协助团队快速将构思转化为可测试的方案，通过勾勒技术路径和搭建实验环境，帮助我们精准锁定最具投资价值的优化点。GPT‑5.5 甚至亲自参与了系统底层栈的改进与实现。简而言之，模型亲自优化了运行它自身的底层基础设施。

其中一项关键改进体现在负载均衡与分区启发式算法。在 GPT‑5.5 发布前，为了平衡计算核心的工作量并确保不同规模的请求能在同一 GPU 上运行，我们将加速器上的请求拆分为固定数量的区块。然而，静态区块分配并非面对各种流量形态的最优解。为了更充分地利用 GPU 性能，Codex 分析了数周的生产环境流量模式，并编写了定制的启发式算法，实现了任务的最优分区与平衡。这项工作产生了远超预期的影响，将 Token 生成速度提升了 20% 以上。

## 提升网络防御能力，守护全民安全

在模型能够精准发现并修复漏洞的时代，构建防御韧性是一项需要全行业参与的系统性工程。我们需要通过民主化的模型准入和迭代部署，为[下一个阶段的网络防御⁠](https://openai.com/index/scaling-trusted-access-for-cyber-defense/)构筑全生态的免疫力。

前沿模型在网络安全领域的实力正日益增强。由于这些能力终将走向普及，我们坚信，最有效的应对之道是确保这些力量能优先用于加速网络防御，从而增强整个生态系统。

在利用 AI 应对网络安全等全球性挑战的进程中，GPT‑5.5 迈出了虽小但至关重要的一步。继去年 12 月在 GPT‑5.2 中主动部署了必要的[网络安全护栏⁠](https://openai.com/index/strengthening-cyber-resilience/)以遏制潜在滥用后，我们在 GPT‑5.5 中引入了更严苛的风险分类器。虽然在后续的持续微调过程中，部分用户初期可能会感到些许不便，但这对于保障系统安全至关重要。

多年来，随着模型能力的递进式提升，我们始终在[准备框架⁠（在新窗口中打开）](https://cdn.openai.com/pdf/18a02b5d-6b67-4cec-ab64-68cdfbddebcd/preparedness-framework-v2.pdf)中将网络安全列为重点领域。通过不断开发并校准缓解方案，我们确保了能够在负责任的前提下，发布具备实质性网络安全能力的前沿模型。

- **针对这一级别的网络安全能力，我们部署了行业领先的防护措施。**自去年在 [GPT‑5.2⁠（在新窗口中打开）](https://deploymentsafety.openai.com/gpt-5-2/deception) 中首次引入专项安全护栏以来，我们持续在后续部署中进行测试与完善。针对 GPT‑5.5，我们围绕高风险活动和敏感网络请求设计了更严密的管控机制，并增加了针对重复性滥用行为的保护。通过在模型安全、身份认证以及违规监控方面的投入，我们才得以实现如此广泛的模型准入。数月以来，我们一直与外部专家合作，不断打磨并强化这些防护措施的稳健性。在 GPT‑5.5 中，我们致力于确保开发者能轻松加固代码，同时对恶意攻击者最可能利用的危害性工作流施加了更强有力的管控。
- **为了全面加速各层级的网络防御，我们正在扩大模型的使用权限。**通过 [网络安全受信访问 (Trusted Access for Cyber)⁠](https://openai.com/index/scaling-trusted-access-for-cyber-defense/) 计划，我们正率先在 Codex 中提供“网络安全放行版”模型。这意味着在发布之初，符合特定[信任信号⁠（在新窗口中打开）](https://developers.openai.com/codex/concepts/cyber-safety)的认证用户即可在更少限制的情况下，调用 GPT‑5.5 强大的网络安全能力。负责[保护关键基础设施⁠](https://openai.com/index/accelerating-cyber-defense-ecosystem/)的机构在满足严格安全要求的前提下，可申请使用 GPT‑5.4‑Cyber 等专项模型来加固其内部系统。这种模式不仅为广大认证防御者提供了更高效的专业工具，还减少了不必要的阻碍，确保核心防御能力得以真正普及。从事认证防御工作的用户可前往 [chatgpt.com/cyber⁠（在新窗口中打开）](http://chatgpt.com/cyber) 申请受信访问，以减少使用 GPT‑5.5 时的误报拦截。
- **我们正与政府合作伙伴共同守护关乎民生的关键基础设施。 **我们正在共同探索如何利用尖端 AI 技术，支持相关部门开展防御工作 — 从保障重要纳税人数据的数字系统，到社区的电网和水源供应，确保这些民众赖以生存的系统安全无虞。

我们根据[准备框架⁠（在新窗口中打开）](https://cdn.openai.com/pdf/18a02b5d-6b67-4cec-ab64-68cdfbddebcd/preparedness-framework-v2.pdf)，将 GPT‑5.5 的生物/化学及网络安全能力评定为“高” (high) 等级。尽管 GPT‑5.5 尚未达到“极高” (critical) 的网络安全能力水平，但评估显示，其防御实战能力较 GPT‑5.4 已有显著跨越。

同时，GPT‑5.5 在发布前经过了完整的安全与治理流程，包括准备性评估、领域专项测试、针对高级生物与网络安全能力的定向评估，以及由外部专家参与的深度压力测试。更多技术细节可在 GPT‑5.5 系统卡中查阅。

这些努力体现了我们构建“AI 韧性”的宏观思路。随着模型能力的进化，我们希望将强大的 AI 交到那些守护系统、机构和公众安全的人手中。受信访问、随能力动态扩展的防护体系、以及检测并响应严重滥用的实操能力 — 这才是行之有效的必经之路。

#### CyberGym

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-5oeFQiMl0wBEZ1HGwsEkCR)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score |
| --- | --- |
| GPT-5.5 | 0.8175 |
| GPT-5.4 | 0.79 |
| Claude Opus 4.7 | 0.731 |

#### 夺旗挑战任务（内部）

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/introducing-gpt-5-5/#chart-6dS2FSyypMuqgBiD2opOMT)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| model | score | config | config_order | output_tokens |
| --- | --- | --- | --- | --- |
| GPT-5.5 | 0.169 | none | 0 | 3631.3703703703704 |
| GPT-5.5 | 0.336 | low | 1 | 5084.111111111111 |
| GPT-5.5 | 0.724 | medium | 2 | 15995.357520786092 |
| GPT-5.5 | 0.844 | high | 3 | 30180.603174603173 |
| GPT-5.5 | 0.881 | xhigh | 4 | 50146.9395313681 |
| GPT-5.4 | 0.0990173847316704 | none | 0 | 5635.785336356765 |
| GPT-5.4 | 0.402116402116402 | low | 1 | 16372.015873015873 |
| GPT-5.4 | 0.6832955404383977 | medium | 2 | 57893.239606953895 |
| GPT-5.4 | 0.8163265306122449 | high | 3 | 117710.38699924416 |
| GPT-5.4 | 0.8374905517762659 | xhigh | 4 | 136101.62736205594 |

## 可用性与定价

即日起，GPT‑5.5 将全面登陆 ChatGPT、Codex 及 API 平台，并同步面向 Microsoft Foundry 的开发者开放。

在 ChatGPT 中，Plus、Pro、Business 和 Enterprise 用户均可使用 GPT‑5.5 Thinking。专为应对极端复杂问题、追求极高准确率而设计的 GPT‑5.5 Pro，则面向 Pro、Business 及 Enterprise 用户开放。

在 Codex 中，GPT‑5.5 已支持 Plus、Pro、Business、Enterprise、Edu 及 Go 套餐，并提供 400K 上下文窗口。此外，Codex 还推出了快速模式，能以 1.5 倍的生成速度响应请求（费用为标准模式的 2.5 倍）。

面向 API 开发者，gpt-5.5 即将接入 Responses 及 Chat Completions API。其定价为每百万输入 Token 5 美元，每百万输出 Token 30 美元，并支持高达 1M 的上下文窗口。此外，Batch 和 Flex 的价格仅为标准 API 费率的一半，而 Priority（优先）处理的费率为标准费率的 2.5 倍。我们还将在 API 中推出 gpt-5.5-pro，以实现更高的准确性，定价为每百万输入 Token 30 美元，每百万输出 Token 180 美元。详情请查看定价页面情。

尽管 GPT‑5.5 的定价高于 GPT‑5.4，但它在实现智能跃迁的同时，Token 利用效率也大幅提升。在 Codex 中，我们经过精心调优，确保 GPT‑5.5 在大多数场景下能以更少的 Token 交付优于 GPT‑5.4 的结果。此外，各订阅层级依然享有极具诚意的使用配额。

## 评估

### 编程

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| SWE-Bench Pro (Public) * | 58.6% | 57.7% | - | - | 64.3% | 54.2% |
| Terminal-Bench 2.0 | 82.7% | 75.1% | - | - | 69.4% | 68.5% |
| Expert-SWE (Internal) | 73.1% | 68.5% | - | - | - | - |

*实验室已在该评估项中发现存在[“记忆化”(memorization) 的证据⁠（在新窗口中打开）](https://www.anthropic.com/news/claude-opus-4-7)

### 专业能力

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| GDPval（胜出或平局） | 84.9% | 83.0% | 82.3% | 82.0% | 80.3% | 67.3% |
| FinanceAgent v1.1 | 60.0% | 56.0% | - | 61.5% | 64.4% | 59.7% |
| 投资银行建模任务（内部） | 88.5% | 87.3% | 88.6% | 83.6% | - | - |
| OfficeQA Pro | 54.1% | 53.2% | - | - | 43.6% | 18.1% |

### 计算机使用与视觉

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| OSWorld-Verified | 78.7% | 75.0% | - | - | 78.0% | - |
| MMMU Pro（无工具） | 81.2% | 81.2% | - | - | - | 80.5% |
| MMMU Pro（含工具） | 83.2% | 82.1% | - | - | - | - |

### 工具使用

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| BrowseComp | 84.4% | 82.7% | 90.1% | 89.3% | 79.3% | 85.9% |
| MCP Atlas** | 75.3% | 70.6% | - | - | 79.1% | 78.2% |
| Toolathlon | 55.6% | 54.6% | - | - | - | 48.8% |
| Tau2-bench Telecom*** （原始提示词） | 98.0% | 92.8% | - | - | - | - |

** MCP Atlas：Scale AI 在 2026 年 4 月最新更新后的结果。
*** Tau2-bench telecom：GPT‑5.5 与 5.4 采用原始提示词（即未进行提示词调整）的测试结果。此处忽略了其他实验室在评估时采用提示词调整后所得出的结果。

### 学术

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| GeneBench | 25.0% | 19.0% | 33.2% | 25.6% | - | - |
| FrontierMath Tier 1–3 | 51.7% | 47.6% | 52.4% | 50.0% | 43.8% | 36.9% |
| FrontierMath Tier 4 | 35.4% | 27.1% | 39.6% | 38.0% | 22.9% | 16.7% |
| BixBench | 80.5% | 74.0% | - | - | - | - |
| GPQA Diamond | 93.6% | 92.8% | - | 94.4% | 94.2% | 94.3% |
| Humanity's Last Exam（无工具） | 41.4% | 39.8% | 43.1% | 42.7% | 46.9% | 44.4% |
| Humanity's Last Exam（含工具） | 52.2% | 52.1% | 57.2% | 58.7% | 54.7% | 51.4% |

### 网络安全

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| 夺旗挑战任务（内部，注 4） | 88.1% | 83.7% | - | - | - | - |
| CyberGym | 81.8% | 79.0% | - | - | 73.1% | - |

注 4：在系统卡原有的最难 CTF（夺旗挑战）基础上进行了扩展，并新增了一系列极具挑战性的项目。

### 长上下文

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| Graphwalks BFS 256k f1 | 73.7% | 62.5% | - | - | 76.9% | - |
| Graphwalks BFS 1mil f1 | 45.4% | 9.4% | - | - | 41.2% (Opus 4.6) | - |
| Graphwalks parents 256k f1 | 90.1% | 82.8% | - | - | 93.6% | - |
| Graphwalks parents 1mil f1 | 58.5% | 44.4% | - | - | 72.0% (Opus 4.6) | - |
| OpenAI MRCR v2 8-needle 4K-8K | 98.1% | 97.3% | - | - | - | - |
| OpenAI MRCR v2 8-needle 8K-16K | 93.0% | 91.4% | - | - | - | - |
| OpenAI MRCR v2 8-needle 16K-32K | 96.5% | 97.2% | - | - | - | - |
| OpenAI MRCR v2 8-needle 32K-64K | 90.0% | 90.5% | - | - | - | - |
| OpenAI MRCR v2 8-needle 64K-128K | 83.1% | 86.0% | - | - | - | - |
| OpenAI MRCR v2 8-needle 128K-256K | 87.5% | 79.3% | - | - | 59.2% | - |
| OpenAI MRCR v2 8-needle 256K-512K | 81.5% | 57.5% | - | - | - | - |
| OpenAI MRCR v2 8-needle 512K-1M | 74.0% | 36.6% | - | - | 32.2% | - |

### 抽象推理

| **评估** | **GPT‑5.5** | **GPT‑5.4** | **GPT‑5.5 Pro** | **GPT‑5.4 Pro** | **Claude Opus 4.7** | **Gemini 3.1 Pro** |
| --- | --- | --- | --- | --- | --- | --- |
| ARC-AGI-1 (Verified) | 95.0% | 93.7% | - | 94.5% | 93.5% | 98.0% |
| ARC-AGI-2 (Verified) | 85.0% | 73.3% | - | 83.3% | 75.8% | 77.1% |
