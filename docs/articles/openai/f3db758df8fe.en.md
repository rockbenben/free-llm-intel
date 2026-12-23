---
vendor: openai
title: A hazard analysis framework for code synthesis large language models
original_title: A hazard analysis framework for code synthesis large language models
url: https://openai.com/index/a-hazard-analysis-framework-for-code-synthesis-large-language-models
date: 2022-07-25
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: e1ed64427145
---

# A hazard analysis framework for code synthesis large language models

[Read paper(opens in a new window)](https://arxiv.org/abs/2207.14157)

![A Hazard Analysis Framework For Code Synthesis Large Language Models](https://images.ctfassets.net/kftzwdyauwt9/453c4f2b-144d-4b4d-b460a026ec97/67e643380ad2fce35cff53a0d574bfc2/image-8.webp?w=3840&q=90&fm=webp)

## Abstract

Codex, a large language model (LLM) trained on a variety of codebases, exceeds the previous state of the art in its capacity to synthesize and generate code. Although Codex provides a plethora of benefits, models that may generate code on such scale have significant limitations, alignment problems, the potential to be misused, and the possibility to increase the rate of progress in technical fields that may themselves have destabilizing impacts or have misuse potential. Yet such safety impacts are not yet known or remain to be explored. In this paper, we outline a hazard analysis framework constructed at OpenAI to uncover hazards or safety risks that the deployment of models like Codex may impose technically, socially, politically, and economically. The analysis is informed by a novel evaluation framework that determines the capacity of advanced code generation techniques against the complexity and expressivity of specification prompts, and their capability to understand and execute them relative to human ability.

## Authors

Heidy Khlaaf, Pamela Mishkin, Joshua Achiam, Gretchen Krueger, Miles Brundage
