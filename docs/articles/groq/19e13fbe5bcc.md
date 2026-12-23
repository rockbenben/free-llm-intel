---
vendor: groq
title: GPT-OSS 20B 启用提示词缓存
original_title: Prompt Caching Enabled for GPT-OSS 20B
url: https://console.groq.com/docs/changelog.md#prompt-caching-enabled-for-gptoss-20b
date: 2025-09-25
lang: zh
captured: 2026-10-08
extractor: readability-v1
translator: agent
status: translated
body_sha: b760a238c509
---

[openai/gpt-oss-20b](https://console.groq.com/docs/model/openai/gpt-oss-20b) 现已启用自动 提示词缓存。缓存命中会自动带来：

* 缓存的输入 token **节省 50% 成本**（每百万 token 0.037 美元，对比 0.075 美元（原文发布时定价））
* 通过复用计算带来**更低的延迟**
* **自动前缀匹配**，让缓存利用无缝衔接

无需额外配置。 当你的请求与近期请求共享相同前缀时，你会自动从缓存中受益。[了解更多关于 提示词缓存 的信息](https://console.groq.com/docs/prompt-caching)。
