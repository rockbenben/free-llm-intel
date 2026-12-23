---
vendor: openai
title: 面向代码合成大语言模型的危害分析框架
original_title: A hazard analysis framework for code synthesis large language models
url: https://openai.com/index/a-hazard-analysis-framework-for-code-synthesis-large-language-models
date: 2022-07-25
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 81a2adfb10c4
---

# 面向代码合成大语言模型的危害分析框架

[阅读论文](https://arxiv.org/abs/2207.14157)

![面向代码合成大语言模型的危害分析框架](https://images.ctfassets.net/kftzwdyauwt9/453c4f2b-144d-4b4d-b460a026ec97/67e643380ad2fce35cff53a0d574bfc2/image-8.webp?w=3840&q=90&fm=webp)

## 摘要

Codex 是一个在多种代码库上训练的大语言模型（LLM），在合成与生成代码的能力上超越了此前的最先进水平。尽管 Codex 带来诸多好处，但能够如此规模化生成代码的模型存在显著局限、对齐问题、被误用的可能，以及可能加快某些技术领域的进步速度——而这些领域本身可能带来 破坏稳定的影响或误用风险。然而，此类安全影响目前尚不为人知，也有待探索。在本文中，我们概述了OpenAI 构建的一个危害分析框架，用以揭示部署 Codex 这类模型可能在技术、社会、政治和经济层面带来的危害或安全风险。该分析参考了一个新颖的评估框架：它衡量先进代码生成技术相对于规格提示词（specification prompts）的复杂度与表达力的能力，及其相对于人类能力对这些提示词的理解与执行水平。

**作者**：Heidy Khlaaf、Pamela Mishkin、Joshua Achiam、Gretchen Krueger、Miles Brundage
