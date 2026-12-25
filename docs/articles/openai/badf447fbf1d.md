---
vendor: openai
title: AI 安全需要社会科学家
original_title: AI safety needs social scientists
url: https://openai.com/index/ai-safety-needs-social-scientists
date: 2019-02-19
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 6b6dd061420f
---

[阅读论文](https://distill.pub/2019/safety-needs-social-scientists)

![AI 安全需要社会科学家](https://images.ctfassets.net/kftzwdyauwt9/ae436efa-9c1d-4a24-06cfeeaa608f/174c764f2e76ee39ec58f70805156fed/image-39.webp?w=3840&q=90&fm=webp)

我们撰写了一篇论文，主张长期 AI 安全研究需要社会科学家，以确保 AI 对齐算法在真实人类参与时能够成功。让先进 AI 系统正确对齐人类价值观，需要化解许多与人类理性、情绪和偏见的心理学相关的不确定性。本文旨在激发机器学习研究者与社会科学研究者之间更多的合作，我们计划在 OpenAI [招聘](https://jobs.lever.co/openai/dd3f7709-6651-4399-b2b4-4f27abcbd296)全职社会科学家从事这一方向的工作。

长期人工智能（AI）安全的目标，是确保先进 AI 系统与人类价值观对齐——可靠地做人们希望它们做的事。在 OpenAI，我们希望通过以下方式实现：向人们询问他们想要什么、用这些数据训练机器学习（ML）模型、并优化 AI 系统使其在这些学得的模型上表现良好。相关研究的例子包括[从人类偏好中学习](https://blog.openai.com/deep-reinforcement-learning-from-human-preferences/)、[通过辩论实现 AI 安全](https://blog.openai.com/debate/)，以及[用迭代式放大学习复杂目标](https://blog.openai.com/amplifying-ai-training/)。

遗憾的是，人类关于自身价值观的问题回答可能并不可靠。人类的知识和推理能力有限，表现出各种认知偏差和伦理信念，而细究之下这些信念往往彼此矛盾。我们预计，不同的提问方式会以不同方式与人类偏见相互作用，产出质量更高或更低的答案。例如，对一个行为"错得有多厉害"的判断，会因问题中是否出现"道德上"一词而[不同](http://journal.sjdm.org/10/101109/jdm101109.pdf)；而如果任务足够[复杂](https://psycnet.apa.org/record/2010-23289-003)，人们在多个赌局之间可能做出自相矛盾的选择。

我们有若干尝试触及人类价值观背后推理机制的方法，包括[放大（amplification）](https://blog.openai.com/amplifying-ai-training/)和[辩论（debate）](https://blog.openai.com/debate/)，但我们不知道它们在真实的人、真实的情境下表现如何。如果某个对齐算法的问题只在关于复杂价值议题的自然语言讨论中才会显现，现有的 ML 可能太弱、无法暴露该问题。

为了绕开 ML 的局限，我们提出完全由人参与的实验：让真人扮演 ML 智能体。例如，AI 对齐的[辩论](https://blog.openai.com/debate/)方法包含一场两个 AI 辩手、一名人类裁判的游戏；我们可以改为两个真人辩手加一名真人裁判。人类可以辩论我们想辩的任何问题，从人类实验中学到的经验可以迁移到 ML。

![将人类辩论实验经验应用于 AI 辩论的示意图](https://images.ctfassets.net/kftzwdyauwt9/f6ab6be9-5afb-440b-bcb8ac1b3ce4/d2d388dc39ee42ff9565605dccd875f6/debate-figure.png?w=3840&q=90&fm=webp)

这些纯人类实验将由机器学习算法启发，但不涉及任何 ML 系统，也不要求 ML 背景。它们需要精心的实验设计，以建设性地基于关于人类如何思考的既有知识。多数 AI 安全研究者专注于机器学习，而我们不认为这足以支撑开展这些实验。

要填补这一空缺，我们需要具备人类认知、行为与伦理经验、并擅长严谨实验设计的社会科学家。由于我们要回答的问题是跨学科的、且相对既有研究有些非常规，我们相信许多社会科学分支都适用，包括实验心理学、认知科学、经济学、政治学和社会心理学，以及神经科学、法学等邻近领域。

我们相信，社会科学家与机器学习研究者的紧密协作，对于加深我们对 AI 对齐中"人类一侧"的理解必不可少。作为第一步，几位 OpenAI 研究者协助在斯坦福大学[行为科学高等研究中心](https://casbs.stanford.edu/)（CASBS）组织了一场工作坊，由 [Mariano-Florentino Cuéllar](https://law.stanford.edu/directory/mariano-florentino-cuellar/)、[Margaret Levi](https://casbs.stanford.edu/people/margaret-levi) 和 [Federica Carugati](https://casbs.stanford.edu/people/federica-carugati) 主持；我们也持续定期会晤，讨论社会科学与 AI 对齐的相关议题。感谢他们的宝贵洞见与参与。

![CASBS 标志](https://images.ctfassets.net/kftzwdyauwt9/0f5f8055-1fdc-4db3-057e589bd13e/b401523544d1b85220893725f3f2aaf8/casbs-logo.png?w=3840&q=90&fm=webp)

[*我们的论文*](https://distill.pub/2019/safety-needs-social-scientists) *是一封面向 AI 安全领域社会科学家的召唤书。我们已在 OpenAI 启动这项研究，并正在*[*招聘*](https://jobs.lever.co/openai/dd3f7709-6651-4399-b2b4-4f27abcbd296)*全职社会科学研究者来推进这些实验。如果你有意从事这一方向，请*[*投递简历*](https://jobs.lever.co/openai/dd3f7709-6651-4399-b2b4-4f27abcbd296)*！*

**作者**：Geoffrey Irving、Amanda Askell
