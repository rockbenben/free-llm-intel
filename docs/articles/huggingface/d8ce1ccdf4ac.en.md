---
vendor: huggingface
title: Granite Docling V2: Compact Vision-Language Models for End-to-End Document Conversion
original_title: 
url: https://huggingface.co/blog/ibm-granite/granite-docling-v2-compact-vision-language-models
date: 2026-11-30
lang: en
captured: 2026-12-01
extractor: readability-v1
status: ok
body_sha: 25365d09ee90
---


# Granite Docling V2: Compact Vision-Language Models for End-to-End Document Conversion

Enterprise  Article

Published November 30, 2026

[![01_carved_landscape (1)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ovpGAmfIvfg_7za3z1pD-.png)

Documents are more than text. Tables, formulas, code, lists, pictures and the order you read them in all carry meaning, and most conversion tools lose some of it on the way. Today the [Docling](https://docling.ai) team at IBM is releasing **Granite Docling V2**: two compact, open models that turn any page into a complete, structured document in a single step, with every element in its place.

Granite Docling V2 is the next step after [SmolDocling](https://huggingface.co/ds4sd/SmolDocling-256M-preview) and [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M). It keeps what made them useful, one small model that reads the whole page, and takes accuracy much further; the new 500M model is also faster than Granite Docling 258M.

- **[Granite Docling V2 2B](https://huggingface.co/ibm-granite/granite-docling-v2-2b)**: our most accurate model, with the highest accuracy across ten benchmarks and the best page layout. It reads dense pages, small print, complex tables and formulas, and handles a wide range of documents, from scientific papers and financial reports to forms, newspapers and slides.
- **[Granite Docling V2 500M](https://huggingface.co/ibm-granite/granite-docling-v2-500m)**: close behind in accuracy at 18.49 pages per second on a single GPU. It looks more closely only at pages that need it, such as dense pages and small print, so it stays fast on everything else. Built for converting large document collections. *Granite Docling V2 sets the accuracy–speed frontier across ten document conversion benchmarks: the 2B model is the most accurate, and the 500M model delivers close accuracy at much higher speed.*

[![teaser](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)](https://cdn-uploads.huggingface.co/production/uploads/63c64fdd77caf00391006211/ZN5wDWawhDn5YbCg0wqtB.png)

Granite Docling V2 sets the accuracy–speed frontier across ten document conversion benchmarks: the 2B model is the most accurate, and the 500M model delivers close accuracy at much higher speed. Both models speak **[DocLang](https://doclang.ai)**, an open format for documents developed by a working group founded by IBM, NVIDIA, Red Hat, ABBYY and HumanSignal under LF AI & Data. Every heading, paragraph, table, formula and picture keeps its type, its place on the page and its position in the reading order, so nothing is flattened into plain text. One output converts easily into Markdown, HTML or JSON with Docling, ready for search, RAG and agents. Need only part of a page? Just ask for the tables, the formulas or the text.

**Need even more speed?** Granite Docling V2 2B Flash and 500M Flash deliver the same accuracy, faster, in Docling for IBM watsonx and Docling for IBM watsonx Software.

Both models are open under the Apache 2.0 license and run with [Hugging Face Transformers](https://github.com/huggingface/transformers), [vLLM](https://github.com/vllm-project/vllm) for fast serving, [MLX-VLM](https://github.com/Blaizzy/mlx-vlm) on Apple silicon, and [Docling](https://github.com/docling-project/docling).

**Get started:** try them in the [Granite Docling V2 Playground](https://huggingface.co/spaces/ibm-granite/granite-docling-v2-playground), see how they compare in the [Docling Benchmark Explorer](https://docling.ai/benchmarks/), and read the [technical report](https://arxiv.org/pdf/2611.37727) to learn how they were built. More at [docling.ai](https://docling.ai).

## Models mentioned in this article 3

## Spaces mentioned in this article 1

More from this author

## Granite Embedding Vision R2: Fast, Flexible Visual Document Search

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/639bcaa2445b133a4e942436/CEW-OjXkRkDNmTxSu8Egh.png)

11

November 30, 2026

## LLMON: An LLM-Native Markup Language, now in Granite 4.1 3B and 8B

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/639bcaa2445b133a4e942436/CEW-OjXkRkDNmTxSu8Egh.png)

38

November 12, 2026

### Community

## Models mentioned in this article 3

## Spaces mentioned in this article 1
