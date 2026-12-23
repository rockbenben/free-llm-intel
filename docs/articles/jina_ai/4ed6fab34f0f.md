---
vendor: jina_ai
title: jina-embeddings-v5-omni：面向文本、图像、音频与视频的嵌入模型
original_title: jina-embeddings-v5-omni: Embeddings for Text, Image, Audio and Video
url: https://jina.ai/news/jina-embeddings-v5-omni-multimodal-embeddings-for-text-image-audio-and-video
date: 2026-05-12
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 9fa7a9889330
---

# jina-embeddings-v5-omni：面向文本、图像、音频与视频的嵌入模型

一个模型，四种模态：文本、图像、音频、视频。1.6B 和 0.9B 两个规模，提供同类最佳的 全模态嵌入s。

作者：Jina AI

[jina-embeddings-v5-omni：模型合集](https://huggingface.co/collections/jinaai/jina-embeddings-v5-omni)

与 jina-embeddings-v5-text-* 对齐的多模态（文本 + 图像 + 视频 + 音频）嵌入模型。两种规模，每种四个任务变体。

[jina-embeddings-v5-omni: Text-Geometry-Preserving Multimodal Embeddings via Frozen-Tower Composition](https://arxiv.org/abs/2605.08384)

在本工作中，我们提出冻结编码器模型组合（frozen-encoder model composition），一种面向多模态 嵌入模型的新方法。我们建立在 VLM 风格的架构之上：非文本编码器经过适配，为语言模型产出输入，而语言模型进而为各种输入生成 embedding。我们给出成果：jina-embeddings-v5-omni 系列，一对把文本、图像、音频和视频输入编码到单一语义 嵌入空间的模型。我们的做法是扩展两个 Jina Embeddings v5 Text 模型，通过加入图像和音频编码器来支持更多媒体。作为骨干的文本 嵌入模型和新加入的非文本媒体编码器都保持冻结。我们只训练连接各部分的组件，占联合模型总权重的 0.35%。因此训练远比全参数重训高效。此外，语言模型实际上未被改动，对文本输入产出的 embedding 与 Jina Embeddings v5 Text 模型完全一致。我们的评估表明，这一方法产出的结果足以与最先进水平竞争，性能与更大的多模态 嵌入模型几乎相当。

我们正在发布 **jina-embeddings-v5-omni**，将 v5-text 嵌入模型扩展至图像、音频和视频。两款模型共享与 v5-text 相同的冻结文本主干，这意味着文本嵌入**完全一致**，无需重建索引。[jina-embeddings-v5-omni-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-small) 在四种模态的平均得分为 **54.04**，比 LCO-7B（54.43）仅低 0.39 分，参数量约为其 1/5.7；[jina-embeddings-v5-omni-nano](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-nano) 则以 0.95B 参数实现具有竞争力的文档检索表现。

![帕累托前沿](https://cms.jina.ai/content/images/2026/05/v5_omni_frontier_v4.png)

所有开放权重的全模态嵌入模型（支持文本、图像、音频和视频）的帕累托前沿。

jina-embeddings-v5-omni-small（1.57B）得分 54.04，比 LCO-7B（8.93B，54.43）低 0.39 分，参数量约为其 1/5.7，并超过 LCO-3B（4.70B，53.83）。

jina-embeddings-v5-omni-nano（0.95B）比 LanguageBind（1.14B）高 11.67 分。基线包括 LanguageBind、Omni-Embed-Nemotron-3B、LCO-Embedding-Omni-3B 和 LCO-Embedding-Omni-7B。

v5-omni-small（1.57B）：文本 67.0、图像 58.0、视频 41.2、音频 50.0。

各模态得分。红色柱为 v5-omni-small；nano 在文本和图像表现上有所取舍，以换取更小的体积。

![各模态得分](https://cms.jina.ai/content/images/2026/05/v5_omni_modality_v4.png)

按模态拆分的表现：文本（MMTEB）、图像（MIEB）、视频（MMEB-Video）和音频（MAEB）。

jina-embeddings-v5-omni-small 在文本上以 67.0 领先所有全模态模型，完整继承了 jina-embeddings-v5-text-small 的质量。图像得分 58.00，擅长分类（68.99）和聚类（86.01，为所有模型中最佳）。音频综合得分 49.96，低于 LCO-7B（52.37），但音频分类得分 53.71 为所有模型中最高。视频得分 41.20，与 LCO-7B（47.41）仍有差距，因为时序推理更能受益于端到端训练。

![任务表现](https://cms.jina.ai/content/images/2026/05/v5_omni_task_breakdown_v4.png)

13 种任务类型的表现。金色星号表示 jina-embeddings-v5-omni-small 超过最佳开放权重基线（后者体积为其 2.6–5.7 倍）的任务。领先项：图像分类（68.99 对 64.30）、图像聚类（86.01 对 83.24）、视觉语义文本相似度（81.74 对 79.62）和音频分类（53.71 对 53.39）。主要差距在视频：检索（27.82 对 58.73）、分类（42.73 对 78.39）和问答（44.52 对 71.66）。

![文档检索](https://cms.jina.ai/content/images/2026/05/v5_omni_doc_retrieval_v4.png)

文档检索（ViDoRe-in-MIEB）。

jina-embeddings-v5-omni-small 的文本和图像激活参数量为 0.92B，得分 79.25，超过 LCO-3B（4.07B，78.24）。

jina-embeddings-v5-omni-nano 仅用 0.31B 激活参数即取得同样的 79.25 分，远高于 LanguageBind（37.33）。只有 LCO-7B（8.93B，80.32）和 Nemotron-3B（85.64，参数量为 small 的 5.1 倍）得分更高。

## 架构

v5-omni 把 v5-text 主干完全冻结，并加入预训练的视觉和音频编码器，通过小型可训练的投影层（projector）连接：

- **视觉**：Qwen3.5 视觉编码器（由 SigLIP2 适配而来），采用 2x2 空间合并（token 减少 4 倍）。除了最后的投影层（`fc_vision_2`）外，其余全部冻结；我们把该层替换为一个随机初始化的层，映射到文本主干的隐藏维度。
- **音频**：Qwen2.5-Omni 编码器（由 Whisper-large-v3 适配而来）。一个随机初始化的 `fc_audio` 层把 1280 维输出投影进文本主干。
- **视频**：作为一串视觉帧来处理，可选地在其前面接上一段抽取出的音频。

该模型继承了 v5-text 的四个任务专用 LoRA 适配器（retrieval、text-matching、classification、clustering），并为每个任务变体训练各自独立的投影层权重。架构完全模块化：纯文本部署不加载任何视觉或音频权重（与 v5-text 占用完全相同），仅图像部署跳过音频，完整 omni 则加载全部。

![模型架构](https://cms.jina.ai/content/images/2026/05/architecture.png)

v5-omni 架构。冻结的视觉和音频编码器把可训练的通过投影层连接到冻结的文本主干。只有投影层（占总权重 0.35%）被训练。任务专用 LoRA 适配器 负责检索、分类、聚类和文本匹配。

| 特性 | [jina-embeddings-v5-omni-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-small) | [jina-embeddings-v5-omni-nano](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-nano) |
| --- | --- | --- |
| 基础文本模型 | [jina-embeddings-v5-text-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-text-small)（Qwen3-0.6B） | [jina-embeddings-v5-text-nano](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-text-nano)（EuroBERT-210m） |
| 总参数 | ~1.56B | ~1.04B |
| 模态 | 文本、图像、音频、视频、PDF | 文本、图像、音频、视频、PDF |
| Embedding 维度 | 1024 | 768 |
| Matryoshka 维度 | 32, 64, 128, 256, 512, 768, 1024 | 32, 64, 128, 256, 512, 768 |
| 最大序列长度 | 32768 token | 8192 token |
| 视觉编码器 | Qwen3.5-2B ViT（SigLIP2） | SigLIP2 Base |
| 音频编码器 | Whisper-large-v3 | Whisper-large-v3 |
| 任务 | retrieval、text-matching、classification、clustering | retrieval、text-matching、classification、clustering |
| 文本兼容性 | 与 [jina-embeddings-v5-text-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-text-small) 完全一致 | 与 [jina-embeddings-v5-text-nano](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-text-nano) 完全一致 |
| 可训练参数 | 约 18M 投影层（0.35%） | 约 7M 投影层（0.35%） |
| 池化 | Last-token | Last-token |
| 许可证 | CC BY-NC 4.0 | CC BY-NC 4.0 |

## 快速上手

### Elasticsearch（Elastic Inference Service）

如果你已经在 Elasticsearch 中使用 `jina-embeddings-v5-text`，那么现有的文本索引可以直接用于 v5-omni。omni 模型对文本输入产出的 **embedding 与 v5-text 完全一致**——相同输入、相同向量，逐字节一致。你不需要重新嵌入或重建任何文本索引。要在现有文本数据旁边开始检索图像、音频和视频，只需用 v5-omni 新建一个索引，再把多模态内容写入其中即可。

以 v5-omni 作为推理端点，创建一个 `semantic_text` 索引。EIS 会自动为索引和检索选择正确的 LoRA 适配器：

```
PUT multimodal-semantic-index
{
  "mappings": {
    "properties": {
      "content": {
        "type": "semantic_text",
        "inference_id": ".jina-embeddings-v5-omni-small"
      }
    }
  }
}
```

把文本、图像（以 base64 data URI 形式）、音频和视频写入同一个字段、同一个索引：

```
// Ingest text
POST multimodal-semantic-index/_doc
{
  "content": "'Kraft Dinner' is what Canadians call macaroni and cheese when prepared from a kit."
}

// Ingest an image (base64)
POST multimodal-semantic-index/_doc
{
  "content": "data:image/png;base64,iVBORw0KGgoAAAAN..."
}
```

用一条文本查询跨所有模态检索：

```
GET multimodal-semantic-index/_search
{
  "query": {
    "semantic": {
      "field": "content",
      "query": "Was bedeutet 'Kraft Dinner' für Kanadier?"
    }
  }
}
```

### Jina Embedding API

```
curl https://api.jina.ai/v1/embeddings \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "jina-embeddings-v5-omni-small",
    "task": "retrieval.query",
    "dimensions": 1024,
    "input": ["What does this image show?"],
    "images": ["data:image/png;base64,..."]
  }'
```

### Hugging Face

```
from sentence_transformers import SentenceTransformer
import torch

model = SentenceTransformer(
    "jinaai/jina-embeddings-v5-omni-small-retrieval",
    model_kwargs={"dtype": torch.bfloat16},
)

# Text embedding (identical to v5-text)
text_emb = model.encode("What is knowledge distillation?", prompt_name="query")

# Image embedding
from PIL import Image
img = Image.open("photo.jpg")
img_emb = model.encode(img)

# Cross-modal similarity
similarity = model.similarity(text_emb, img_emb)
```

## 训练

核心思想是*冻结编码器模型组合*：取一个强大的文本 嵌入模型，加入预训练的视觉和音频编码器，用小型可训练的投影层把它们连接起来，然后除这些投影层外全部冻结。只有总权重的 0.35% 被训练，这带来三个特性：（1）文本一致性保持——主干未被改动，相同输入产出相同输出；（2）训练高效——仅训练投影层比全量训练快 1.8-3.9 倍，GPU 显存少用 31–69%；（3）模块化——各塔（tower）可独立加载。

![训练效率](https://cms.jina.ai/content/images/2026/05/v5_omni_efficiency_v3.png)

仅投影层训练与完整训练的对比，在 4x H100 GPU 上进行（批量大小 256，15K 步）。音频投影层训练尤其高效：small 快 3.2 倍（154 分钟对 497 分钟），nano 快 3.9 倍（112 分钟对 441 分钟）。显存节省 31–69% 来自不再为冻结编码器存储梯度和优化器状态。

v5-omni 从 v5-text 继承了 Matryoshka 维度支持。图像和音频嵌入 在截断后仍能保持大部分质量，而视频在小维度下退化较多。

![综合模态表现](https://cms.jina.ai/content/images/2026/05/v5_omni_radar_v4.png)

小结：v5-omni 与最强基线的各模态表现。

[jina-embeddings-v5-omni-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-small) 以 1.57B 规模在文本、图像和音频上都具备竞争力，视频则是尚待弥合的差距。

## 结论

通常的观念认为，多模态 embedding 需要端到端地训练整个模型。我们不同意。v5-omni 冻结文本主干、只训练 0.35% 的权重，却能追平规模为其 5–7 倍的模型。教训是：组合胜过重训。强大的文本编码器是最难的部分——一旦你有了它，通过轻量投影层挂上视觉和音频几乎是不花成本的。

这对生产环境意义重大。你现有的 v5-text 索引不受影响。相同查询、相同向量，逐字节一致。你没有重新嵌入任何一篇文档，就获得了图像、音频和视频检索。关键在于：把多模态检索当作即插即用的升级，而不是一个迁移项目。

[jina-embeddings-v5-omni-small](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-small) 是 2B 参数以下表现最佳的开源权重 omni 嵌入模型。[jina-embeddings-v5-omni-nano](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v5-omni-nano) 则在 0.9B 规模上做到了这一点。两者现已上线 [Hugging Face](https://huggingface.co/collections/jinaai/jina-embeddings-v5-omni-69f336b985c156b1d757029e)、[Jina Search Foundation API](https://jina.ai/embeddings/)，并作为原生推理端点提供于 Elasticsearch。
