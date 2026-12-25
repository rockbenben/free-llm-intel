---
vendor: modular_cloud
title: Modular 突破矩阵的赌注（AI 计算民主化第十篇）
original_title: Modular: Modular’s bet to break out of the Matrix (Democratizing AI Compute, Part 10)
url: https://www.modular.com/blog/modulars-bet-to-break-out-of-the-matrix-democratizing-ai-compute-part-10
date: 2025-05-08
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 471b23c00780
---

Chris Lattner

![](https://cdn.prod.website-files.com/68c9c3107effc2ea46e1a82c/695e4a6ec9ea525c9585bddb_685b34ac6e2a96ffb3f7cce5_685b34abec3180cd4eb825f0_551ea06ebaab2a4643fe2fbdd24d8b79.webp)

纵观整个系列，我们已经看到：想挣脱现状强加的那座约束矩阵有多难。人人都想要解决方案——开发者、初创公司、硬件厂商——但什么都立不住。有希望的努力燃起又熄灭，巧妙的 hacks 无法扩展。GenAI 在加速，**摩尔定律**却在褪色，软件栈只会越背越沉。

AI 这个行业有无限的乐观与炒作，也有实打实的问题——本系列的意义，就是把 AI 基础设施的复杂与艰难摊在光下。正是带着这些经历、满身伤疤和一点不服输的轴劲，我们最终说了：够了。想要不同的结果，就必须尝试不同的路。

这就是我和 Tim 创办 Modular 的原因。不是因为 CUDA 是邪恶的——它不是。CUDA 凭出色的工程和不懈的执行力赢得了今天的地位。真相是，大多数人对 CUDA 感到挫败，**恰恰因为它赢了**、**赌注太高，而人们渴望更好的东西。**

二十年过去，裂缝已经显现。CUDA——以及在其上建起的那座软件大教堂——正在变脆。复杂度层层叠加，创新放缓。当初的加速器，如今成了约束。真正的问题不是 CUDA 本身：[**是它注入 AI 软件栈的那份复杂度**](https://www.youtube.com/watch?v=pdJQ8iVTwj8&t=3884s)——一个背在我们所有人身上的包袱。

想要一个不同的未来，光对着现在这条路抱怨没用。我们必须**一起造出更好的东西**。不是复制 CUDA，而是超越它——解决它赖以成长的那些根问题。更简单、更灵活、更能赋能每一个 AI 开发者的东西。

难处在于，**这不是一小步改良**。要让指针动一下，需要一个庞大而专注的专家团队花*数年*时间。而就算你能招到这些专家，你怎么让他们**协同作战**、连续*数年*不被当天的救火任务拖下水？这一篇讲的就是我们如何创办 Modular——以及我们为什么相信，冲破约束矩阵、为 AI 搭建更好的地基是可能的。

让我们看看兔子洞到底有多深。🐇🕳️

# "民主化 AI 计算"对我意味着什么？

说到民主化 AI 计算，我们不只是指"在更多设备上跑"。我们指的是重新思考***谁*能造*什么*——以及*怎么造***。是赶走守门人、拆掉门槛、把竞技场拉平，让开发者、硬件厂商、研究者站在同一起跑线上。

早在 2021 年，我就在一个知名学术会议上做过一场[行业主题演讲](https://docs.google.com/presentation/d/1ZMtzT6nmfvNOlIaHRzdaXpFeaAklcT7DvfGjhgpzcxk/edit?slide=id.p#slide=id.p)，描绘了一个能真正把整个领域统合起来的软件层的愿景。我当时希望有人接过火炬把它造出来。人们很感兴趣，火花也擦出来了，但没有人跑到终点。

于是我们换了一个问题：**如果我们把整个栈设计成"AI 开发者优先"呢？** 如果性能工程不再是芯片厂商和编译器大师的专属领地呢？如果这些工具是*可编程*、*可组合*、*可理解*的——让*任何人*都能拿它构建东西呢？我想我们会看到更多"[DeepSeek 时刻](https://www.modular.com/blog/democratizing-compute-part-1-deepseeks-impact-on-ai)"——创新以更快的速度从更多创新者手中涌现，惠及全世界。

这种变革我见过。2010 年，iPhone 是了不起的技术平台——但 Objective-C 的复杂性把应用开发把守成了专家俱乐部。[Swift](https://www.swift.org/) 改变了这一点，释放了一波创造力，让多一个数量级的开发者能做出优秀应用。今天，CUDA 和其他 AI 基础设施面对的是同一个问题：工具强大，但复杂度高到压人。

##### 那么：**我们怎么破这个局？**

我相信答案在**易用性、可移植性与性能**的交点上。在为 TPU 和其他加速器做过高度专用的栈之后，我既看到垂直整合的好处——也看到在剧烈变化的格局中，僵脆系统跟不上进化节奏的坏处。

这段经历定义了我们的成功标准——也就是贯穿本系列的[那张记分卡](https://www.modular.com/blog/democratizing-ai-compute-part-8-what-about-the-mlir-compiler-infrastructure)：

- 它服务开发者吗？
- 它释放硬件的全部性能吗？
- 它能支持栈的*上层*与*下层*的创新吗？
- 它能跨用例、跨芯片类型扩展吗？
- 你真的能拿它上生产吗？

我们需要一个受 [LLVM 设计](https://aosabook.org/en/v1/llvm.html)启发——但为 AI 时代重新构想过的系统。一个硬件厂商可以插入自家芯片、表达自家独到之处、同时仍握有自己性能所有权的世界。一个 AI 软件开发者能站在前沿搞建设——而*不必*每次重写整个栈的世界。

这就是"**民主化 AI 计算**"对我们的含义。不只是更多设备，也不只是更低成本。而是一个彻底开放、现代的地基——为*每个人*打开前进之路，而不只是那些万亿美元市值的在位巨头。

# 如何应对一个行业级的问题？

只剩一个小挑战：为*一颗*芯片构建高性能 AI 栈[就已经很难了](https://www.modular.com/blog/democratizing-ai-compute-part-9-why-do-hw-companies-struggle-to-build-ai-software)。要在**行业规模**上解决——跨设备、跨厂商、跨工作负载——难上一个数量级。

这不是克莱顿·克里斯坦森的[《创新者的窘境》](https://en.wikipedia.org/wiki/The_Innovator%27s_Dilemma)——在位者因无视颠覆而跌倒。这是*相反*的问题：**每个人都看见了挑战，每个人都在试图解决它。** 然而，尽管有聪明人、真金白银和认真投入——大多数尝试还是熄火了。

坦白讲：今天很多人相信这个系统*无法*被改变。不是因为他们喜欢它，而是因为他们看着一队又一队人尝试——失败。与此同时世界不停转：GenAI 爆发，摩尔定律减速，栈越来越脆越来越重，新芯片不断发布，但 **CUDA 仍是这一切的引力中心**。那为什么什么都立不住？为什么带着大公司的雄厚资金聪明人反复撞上同一堵墙？

这些我经历过。这样的行业级难题，我见过、也参与解决过。凭我的经验，当变革反复失败，通常不是缺人才或缺资金，而是**这些项目没有解决整个问题**。比起颠覆理论，我们更需要理解**新方案**为什么立不住。

为此，我开始看重另一副透镜：[**Lippitt-Knoster 复杂变革管理模型**](https://sergiocaredda.eu/organisation/models-the-lippitt-knoster-model-for-managing-complex-change)。它列出每次成功变革都需要的六样东西：

![](https://cdn.prod.website-files.com/68c9c3107effc2ea46e1a82c/695e3edaeb9cb3524d0765f9_681b51c3393c4b635c96bbe3_w%253D3840%252Cquality%253D90%252Cfit%253Dscale-down.png)

Lippitt-Knoster 复杂变革管理模型。图片来源：[Sergio Caredda](https://sergiocaredda.eu/organisation/models-the-lippitt-knoster-model-for-managing-complex-change)

**愿景、共识、技能、激励、资源、行动计划。**

缺任何一样，变革都会失败——而且以*可预测*的方式失败。

- ❌ 愿景薄弱 → **困惑** 😵‍💫
- ⚔️ 共识薄弱 → **冲突与抵触** 🙅
- 🧠 技能不足 → **压力与焦虑** 😬
- 💸 激励错位 → **拖沓与延误** 🐌
- 🪫 资源不足 → **疲惫与沮丧** 😤
- 🌀 没有清晰计划 → **错误的起步与混乱** 🤯

这些我们在之前的博客里都见过：[OpenCL 与 SYCL](https://www.modular.com/blog/democratizing-ai-compute-part-5-what-about-cuda-c-alternatives)、[TVM 与 XLA](https://www.modular.com/blog/democratizing-ai-compute-part-6-what-about-ai-compilers)、[Triton](https://www.modular.com/blog/democratizing-ai-compute-part-7-what-about-triton-and-python-edsls)，甚至 [MLIR](https://www.modular.com/blog/democratizing-ai-compute-part-8-what-about-the-mlir-compiler-infrastructure)。这些模式是真实的——而失败不是技术性的，是**系统性的**。

所以想打破循环，光造出伟大的技术不够，必须解出*整个方程*。这就是我们在 Modular 立下的标准——不是写一个更好的点状方案或设计一个更花哨的 API，而是在整个生态里对齐**愿景、能力与势能**。

因为真正的变革要立得住，靠的就是这些——这也正是我们从出发时就计划好的事。

# 我们如何让 Modular 的成功概率最大化

当我们理解了问题的全部复杂性——以及那一长串失败的尝试史——我们就知道，Modular 从第一天起就必须用不同的方式打造。这意味着既要写出伟大的软件，也要设计一个能在别人止步的地方持续推进的团队、结构和使命。

**我们从清晰的愿景开始**：让 [AI 计算人人可用、性能强悍、可编程](https://www.modular.com/blog/the-future-of-ai-depends-on-modularity)——为所有人，不只是十亿美元级的芯片巨头或编译器巫师；为研究者、开发者、初创公司和硬件制造者。这意味着[重新思考并重建*整个*栈，而不是优化其中一层](https://www.modular.com/blog/the-case-for-a-next-generation-ai-developer-platform)。我们需要一个能跨用例扩展的系统，而不是又一个在 AI 再次转向时[注定被丢弃](https://petewarden.com/2023/10/15/the-unstoppable-rise-of-disposable-ml-frameworks/)的点状方案。

**我们**[**组建了一支亲身经历过这种痛**](https://www.modular.com/company/careers)**的队伍**。他们参与构建过 CUDA、TPU、MLIR、TensorFlow、PyTorch 和许多其他软件系统。我们不是纸上谈兵批评者——我们写过那些代码、建过那些基础设施、活在那些失败里。这让我们对问题的技术面和人性面都有深刻理解，也让我们共享一份"事未竟"的心气。

但只有优秀的人还不够。要接行业级的挑战，必须用合适的[环境与价值观](https://www.modular.com/company/culture)**赋能**他们。我们很早就聚焦**领导力、文化和产品卓越**，因为我们见过错位激励能多快把再好的技术带进沟里。我们给"把事情做对"留出空间——因为 AI 行业里真正做到位的东西太少了。

![](https://cdn.prod.website-files.com/68c9c3107effc2ea46e1a82c/695e3edaeb9cb3524d0765f5_681b614edc8ff3f82f1ec728_66a76980a81895c66b0ab3b5_mojo-wireframe%2520%281%29.jpeg)

**我们保持独立，专注 AI 基础设施**——因为我们知道，如果暗地里还在卖芯片、云服务、基础模型或自动驾驶汽车，就不可能真正服务这个生态。我们的激励必须与 AI 软件本身的长期成功对齐，而不是某一个狭窄应用。我们不做芯片，不做云，也不做基础模型。我们做的是*中立地带*——让别人在其上构建的基础设施。是使能者，不是竞争者。

**我们还需要体量。** 这是宏大的愿景，光有人才和对齐的激励不够，得有真金白银。幸运的是我们募到了足以启动这一使命的资金。更重要的是，我们得到了像 [GV 的 Dave Munichiello](https://www.gv.com/team/dave-munichiello) 和 [General Catalyst 团队](https://www.generalcatalyst.com/team)这样的投资人——他们不仅带来深厚的技术理解，更带来超长的时间维度和"成功对整场领域意味着什么"的信念。

所有这一切只是起点。基本盘就位——清晰的愿景、对的人、对齐的激励、充足的粮草——我们终于可以开始建造。但还有一个巨大的问题：**行业没有共同方向。** 没有共同地基，没有统一路线，只有一团互相竞争的工具、脆而不韧的抽象，以及跑在支撑软件前面的硬件。我们有很多想法——但不抱幻想。真正的进展，意味着解决这个行业十多年都没啃下来的东西：**一个庞大的开放性研究难题**，没有保证有答案。

# 如何攻克一个庞大的开放性研究难题

AI 不是一个发展缓慢的行业，系统建设的节奏也不从容。这是一场[惊涛骇浪中的帆船赛](https://www.modular.com/blog/democratizing-ai-compute-part-9-why-do-hw-companies-struggle-to-build-ai-software) 🌊。

人人都在竞赛——初创公司的快艇 🚤、专注的游艇 ⛵、巨型公司的邮轮 🛳️，当然还有 NVIDIA 的航母 🚢。大家抢占有利位置——造芯片、造栈，发基础模型、发平台，锁 API 的同时追逐下一个 GenAI 突破。而在他们相撞的地方，海面上满是残骸：折腾、复杂、碎片化……还有一片建了一半的栈的坟场。

**我们选了另一条路。我们离开水面，飞上了天。✈️**

与其参加同一场竞速、躲避鱼雷，我们为深度研究腾出了空间。我们退后一步，重新画地图，花*数年*安静地啃那些别人绕了十年也没解决的问题。是的，有人说我们疯了。

![](https://cdn.prod.website-files.com/68c9c3107effc2ea46e1a82c/695e3edaeb9cb3524d0765f1_681b53253bba9267940c2075_success-straight-768x542.jpeg)

（这张流行的梗图实际出自 Demetri Martin 的 [This is a Book](https://www.amazon.com/gp/product/0446539694?camp=1789&creative=390957&creativeASIN=0446539694)。）

> 🧪 花数年做基础研发听起来很慢……直到你意识到其他人已经原地卡了十年。

当别人在追加速器和点状方案时，[我们先在 CPU 上证明了通用性](https://www.modular.com/blog/the-worlds-fastest-unified-matrix-multiplication)——因为如果它能在 CPU 上成立，就能在任何地方成立。当世界在向垂直孤岛收窄时，我们加倍押注可编程性与灵活性。因为攻克重大挑战的唯一办法不是跑得更快——而是造出根本性的新东西。

我们还刻意保持封闭——不是因为我们不懂开放生态，而是因为**共识会杀死研究**。有时候，你需要先把事情*想明白*，再把世界请进来。我在 [OpenCL](https://www.modular.com/blog/democratizing-ai-compute-part-5-what-about-cuda-c-alternatives) 和 [MLIR](https://www.modular.com/blog/democratizing-ai-compute-part-8-what-about-the-mlir-compiler-infrastructure) 上吃过亏，学到过这一点：人人都有观点，尤其是在基础设施领域；太早引入太多意见和约束，只会拖慢你。

我们为此挨过骂。但说清楚：

> 我们不是来在 Twitter 上赢口水的。为了根本性的进展，我们愿意做难而正确的事。

# 刻意地稳步推进：一次一个里程碑

有了做基础工作的空间，我们直面对撞难题——一次一个里程碑地刻意扩展。首先，必须证明一种代码生成的新路子真的可行。然后是语法、易用性、性能、生态契合。

建平台的过程中，我们自己就是第一批用户。我们踩坑、撞上限制、熬过早期的痛苦——再用这些痛苦指导优先级。这让我们保持诚实。

不设代理指标，不搞模糊抽象。只有一个问题：

> 真实的工程师，能用它更快造出真实的系统吗？

我们不断抬高门槛。先是 PyTorch、TorchScript、ONNX；然后是 TensorRT-LLM、vLLM 和 GenAI 工作负载的最前沿。今年早些时候我们终于登上 H100——团队很小、没有厂商搀扶——我们从零把它带起来、自己调优，不到两个月就跑起了真实模型。

> 大多数团队两个月内连内核编译器都启动不了。我们已经在跑生产级的模型，性能追平世界上其他所有方案。而那还是全世界已经调教了好几年、最受欢迎的硬件。

突破就是被这种压力锻造出来的。因为在这个领域，如果你在标杆不断移动时还在奋力追赶，你根本不算在参赛。走到这里花了三年多的、有方法的封闭开发。但从第一天起我们就明白，这不是只为自己造的。我们早就知道，它必须超越我们自身而扩展。

我们不是来包办一切的——我们是来造**地基**的。一个快、灵活、开放的地基；一个能随行业一起成长、适配新用例、帮助所有人跑得更快的地基。但这一切只有在它开放、让全体社区都能参与时才成立。

# Modular 现在开放了！

在三年多埋头研发之后，我们正式出实验室、进入野外。Modular 已进入全面执行模式：每 6–8 周发一个大版本，几乎每晚有开发者构建。平台在工作了，栈在成形，API 开始稳定。

这意味着开门迎客的时候到了——看看*你*能用它造出什么。

[我们刚刚开源了超过五十万行](https://www.modular.com/blog/modular-platform-25-3-450k-lines-of-open-source-code-and-pip-install-modular)高性能 GPU 原语——经过优化、可移植、可在多种架构上直接运行。与此同时，我们发布了服务基础设施、模型及更多内容。你可以免费跑起这一切。

**这不是预告片。这是真实的软件，在跑真实的 GenAI 工作负载，按真实世界的速度打造。**

##### **我们的目标很简单：终于、真正地，把 AI 计算民主化。**

我们不是来"追赶 CUDA"的。CUDA 开启了 AI 革命——但下一步的时候到了。我们在为*所有*加速器构建更好的编程方式——包括 NVIDIA 的。

因为 NVIDIA 造出惊人硬件的同时，也面对和其他人一模一样的挑战：碎片化、易用性、AI 的高速变化。这就是我们签下的军令状——用足够*可移植*、*可编程*、*强大*的东西，服务整个 AI 社区。

结束把门守卡吧。别再假装 GPU 编程只属于编译器巫师或十亿美元级的芯片公司。是时候开放前沿了——让 AI 计算对人人可用、人人可及。就像 Swift 打开了 iOS 开发的大门，这是释放下一波开发者创新。

> "预测未来最好的方式，就是去发明它。" ——Alan Kay

下一期，我们来看这一切如何拼合在一起——先从 Modular 产品线的一次巡礼开始。

在那之前——凌于浪上，握稳罗盘，走自己的航线。✈️🌊

- Chris
