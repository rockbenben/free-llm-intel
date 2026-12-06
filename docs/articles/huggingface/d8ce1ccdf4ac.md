---
vendor: huggingface
title: Granite Docling V2：面向端到端文档转换的紧凑视觉语言模型
original_title: Granite Docling V2: Compact Vision-Language Models for End-to-End Document Conversion
url: https://huggingface.co/blog/ibm-granite/granite-docling-v2-compact-vision-language-models
date: 2026-11-30
lang: zh
captured: 2026-12-02
extractor: readability-v1
translator: agent
status: translated
body_sha: 3524127331ed
---

# Granite Docling V2：面向端到端文档转换的紧凑视觉语言模型

[![01_carved_landscape (1)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)

文档不只是文本。表格、公式、代码、列表、图片以及阅读顺序都承载着含义，而大多数转换工具会在转换过程中丢失其中的一部分。今天，IBM 的 [Docling](https://docling.ai) 团队发布 **Granite Docling V2**：两个紧凑的开放模型，只需一步就能把任意页面转换为完整的结构化文档，每个元素都各归其位。

Granite Docling V2 是继 [SmolDocling](https://huggingface.co/ds4sd/SmolDocling-256M-preview) 和 [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M) 之后的下一步。它保留了两者之所以有用的特点——用一个小模型读取整个页面——并把准确率大幅提升；新的 500M 模型也比 Granite Docling 258M 更快。

- **[Granite Docling V2 2B](https://huggingface.co/ibm-granite/granite-docling-v2-2b)**：我们最准确的模型，在十项基准上准确率最高，页面版面也最好。它能读取密集页面、小字号印刷体、复杂表格和公式，可处理从科学论文、财务报告到表单、报纸和幻灯片等各种文档。
- **[Granite Docling V2 500M](https://huggingface.co/ibm-granite/granite-docling-v2-500m)**：准确率紧随其后，在单块 GPU 上达到每秒 18.49 页。它只对确实需要的页面（如密集页面和小字号印刷体）进行更仔细的查看，因此在其他页面上保持快速。为转换大规模文档集合而构建。*Granite Docling V2 在十项文档转换基准上设定了准确率—速度的前沿：2B 模型最准确，500M 模型则以高得多的速度提供接近的准确率。*

[![预告图](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)

Granite Docling V2 在十项文档转换基准上设定了准确率—速度的前沿：2B 模型最准确，500M 模型则以高得多的速度提供接近的准确率。两个模型都使用 **[DocLang](https://doclang.ai)**——一种由 IBM、NVIDIA、Red Hat、ABBYY 和 HumanSignal 共同创立的工作组在 LF AI & Data 下开发的开放文档格式。每个标题、段落、表格、公式和图片都保留其类型、在页面上的位置以及在阅读顺序中的位置，因此没有任何内容被压平成纯文本。用 Docling 可以轻松把输出转换为 Markdown、HTML 或 JSON，供搜索、RAG 和 agent 使用。只需要页面的一部分？直接指定要表格、公式还是文本即可。

**需要更快的速度？** Granite Docling V2 2B Flash 和 500M Flash 在 Docling for IBM watsonx 和 Docling for IBM watsonx Software 中提供相同的准确率，但速度更快。

两个模型均以 Apache 2.0 许可证开放，可配合 [Hugging Face Transformers](https://github.com/huggingface/transformers)、用于快速服务的 [vLLM](https://github.com/vllm-project/vllm)、在 Apple silicon 上的 [MLX-VLM](https://github.com/Blaizzy/mlx-vlm) 以及 [Docling](https://github.com/docling-project/docling) 运行。

**快速上手：**在 [Granite Docling V2 Playground](https://huggingface.co/spaces/ibm-granite/granite-docling-v2-playground) 中试用，在 [Docling Benchmark Explorer](https://docling.ai/benchmarks/) 中查看它们的对比，并阅读[技术报告](https://arxiv.org/pdf/2611.37727)了解它们的构建方式。更多信息见 [docling.ai](https://docling.ai)。

## 本文提到的模型 3

## 本文提到的 Space 1
