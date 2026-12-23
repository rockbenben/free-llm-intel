---
vendor: xai_grok
title: Grok Build 现已开源
original_title: Grok Build is Now Open Source
url: https://x.ai/news/grok-build-open-source
date: 2026-07-15
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 87a127d1364d
---

SpaceXSI 的编程智能体及终端界面 Grok Build 现已开源，代码在 [GitHub](https://github.com/xai-org/grok-build) 上公开。

公开源码是构建可靠智能体运行框架的直接途径。开发者可检视其工作原理，包括上下文组装及工具调用分发。

开源也便于探索与扩展。如果你在使用技能、插件、钩子、MCP 服务器或子智能体，源码明确展示这些机制如何加载和调用。

Grok Build 还支持完全以本地为优先的运行方式：自行编译、接入自己的本地推理服务，并通过 `config.toml` 驱动。

## [代码库介绍](https://grok.com/news/grok-build-open-source#about-the-codebase)

公开代码包含：

- 智能体循环：组装上下文、解析模型响应和分发工具调用。
- 工具：读取、编辑及搜索代码、运行命令。
- 终端 UI：渲染、输入处理、计划审阅及内联差异查看器。
- 扩展系统：技能、插件、钩子、MCP 服务器和子智能体。

在 [GitHub](https://github.com/xai-org/grok-build) 查看源码，或访问 [Grok Build](https://grok.com/product/build) 了解应用。
