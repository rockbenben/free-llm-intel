---
vendor: huggingface
title: Granite Docling V2: Compact Vision-Language Models for End-to-End Document Conversion
original_title: 
url: https://huggingface.co/blog/ibm-granite/granite-docling-v2-compact-vision-language-models
date: 2026-11-30
lang: zh
captured: 2026-12-01
extractor: readability-v1
translator: llm
status: translated
body_sha: 6e2715734c97
---

# Granite Docling V2：用于端到端文档转换的紧凑视觉语言模型

企业文章

发布于 November 30, 2026

[![01_carved_landscape (1)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)

文档不只是文本。表格、公式、代码、列表、图片以及阅读它们的顺序都承载着含义，而大多数转换工具会在处理过程中丢失部分信息。今天，IBM 的 [Docling](https://docling.ai) 团队发布 **Granite Docling V2**：两个紧凑的开放模型，可一步将任意页面转换为完整、结构化的文档，每个元素都各归其位。

Granite Docling V2 是继 [SmolDocling](https://huggingface.co/ds4sd/SmolDocling-256M-preview) 和 [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M) 之后的下一步。它保留了让这些模型实用的特点——用一个小模型读取整个页面——并将准确率进一步提升；新的 500M 模型也比 Granite Docling 258M 更快。

- **[Granite Docling V2 2B](https://huggingface.co/ibm-granite/granite-docling-v2-2b)**：我们最准确的模型，在十项基准测试中准确率最高，并具有最佳页面布局。它能读取密集页面、小字号印刷内容、复杂表格和公式，并能处理从科学论文、财务报告到表单、报纸和幻灯片等各种文档。
- **[Granite Docling V2 500M](https://huggingface.co/ibm-granite/granite-docling-v2-500m)**：准确率紧随其后，在单块 GPU 上达到每秒 18.49 页。它仅对需要更细致处理的页面（如密集页面和小字号印刷内容）进行更仔细的查看，因此在其他所有内容上都能保持快速。专为转换大型文档集合而构建。*Granite Docling V2 在十项文档转换基准测试中设定了准确率与速度的前沿：2B 模型最准确，500M 模型以更高速度提供接近的准确率。*

[![teaser](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)

Granite Docling V2 在十项文档转换基准测试中设定了准确率与速度的前沿：2B 模型最准确，500M 模型以更高速度提供接近的准确率。两个模型都支持 **[DocLang](https://doclang.ai)**，这是一种开放的文档格式，由 IBM、NVIDIA、Red Hat、ABBYY 和 HumanSignal 在 LF AI & Data 下创立的工作组开发。每个标题、段落、表格、公式和图片都保留其类型、在页面上的位置以及在阅读顺序中的位置，因此不会有任何内容被压平成纯文本。借助 Docling，单次输出可轻松转换为 Markdown、HTML 或 JSON，可供搜索、RAG 和 agent 使用。只需要页面的一部分？只需请求表格、公式或文本即可。

**需要更快的速度？** Granite Docling V2 2B Flash 和 500M Flash 在 Docling for IBM watsonx 与 Docling for IBM watsonx Software 中以更快的速度提供相同准确率。

两个模型均在 Apache 2.0 许可证下开放，并可与 [Hugging Face Transformers](https://github.com/huggingface/transformers)、用于快速服务的 [vLLM](https://github.com/vllm-project/vllm)、在 Apple silicon 上的 [MLX-VLM](https://github.com/Blaizzy/mlx-vlm) 以及 [Docling](https://github.com/docling-project/docling) 配合运行。

**开始使用：** 在 [Granite Docling V2 Playground](https://huggingface.co/spaces/ibm-granite/granite-docling-v2-playground) 中试用它们，在 [Docling Benchmark Explorer](https://docling.ai/benchmarks/) 中查看它们的对比，并阅读[技术报告](https://arxiv.org/pdf/2611.37727)了解它们是如何构建的。更多内容见 [docling.ai](https://docling.ai)。

## 本文提到的模型 3

## 本文提到的 Spaces 1

作者更多文章

## Granite Embedding Vision R2：快速、灵活的视觉文档搜索

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/639bcaa2445b133a4e942436/CEW-OjXkRkDNmTxSu8Egh.png)

11

November 30, 2026

## LLMON：一种 LLM 原生标记语言，现已支持 Granite 4.1 3B 和 8B

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/639bcaa2445b133a4e942436/CEW-OjXkRkDNmTxSu8Egh.png)

38

November 12, 2026

### 社区

## 本文提到的模型 3

## 本文提到的 Spaces 1
