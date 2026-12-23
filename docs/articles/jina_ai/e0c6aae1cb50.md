---
vendor: jina_ai
title: 使用嵌入模型为文本添加水印以防止内容被盗
original_title: Watermarking Text with Embedding Models to Protect Against Content Theft
url: https://jina.ai/news/watermarking-text-with-embedding-models-to-protect-against-content-theft
date: 2024-11-27
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 22c9af9f7790
---

星期日晚上。你终于点击“发布”，推出那篇倾注了整个周末心血的文章。每一个词、每一个想法，都独属于你。零星收获几个点赞。虽然没有火起来，但这是你的作品。

三天后，你滑动信息流，赫然发现：自己的文章灵魂竟然装进了别人的躯壳！对方调换了措辞，但你认得自己的创作。最糟糕的是，对方的版本随处可见，流量成功建立在被窃取的创意之上。这不是我们想要的创意经济。

最显而易见的解决方案，是在自己的作品上署名。但说实话，这也恰恰是最容易被删除的东西。我们能做得更好吗？本文将展示一种利用嵌入模型的水印技术，可以为原创内容署名，也可以检测原创内容。它并非另一种老生常谈的搜索/RAG 技巧，而是借助 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 的独特特性，如长上下文能力和跨语言对齐，搭建稳健的认证系统，使我们在大语言模型改写、甚至翻译等内容变换后，依然能够可靠地验证内容。

## 理解文本水印

多年来，数字水印一直是内容保护的基石。当你看到一个表情包上叠加了半透明标志时，看到的就是最基本的图像水印形式。现代水印技术的发展早已超越简单的视觉叠加，许多水印如今对人眼不可察觉，却依然可以由机器读取。

![深蓝色背景上的流程图，展示文档验证过程，包含“DOCUMENT”“VERIFY_ORIGIN”等标签](https://cms.jina.ai/content/images/2024/11/banner--3-.png)

文本水印在嵌入可检测签名的同时保留原有含义。

文本水印遵循类似原则，但在**语义空间**中运行。文本水印并非修改像素，而是以不改变原意的方式微妙地修改内容，同时嵌入可检测的签名。因此，有效文本水印的关键要求是：

- **保持语义**：带水印的文本应保留原有含义和可读性，正如视觉水印不应遮挡图像的关键元素。
- **不可察觉性**：水印不应被人类读者察觉，保证他们在转换内容时无法刻意保留或去除水印。
- **可由机器检测**：虽然水印对人类读者可能十分隐蔽，但它应创建算法能够可靠识别的清晰、可测量模式。
- **变换不变性**：任何内容变换（如改写或翻译），无论是刻意进行还是并不知道水印的存在，都应当保留水印，或者需要如此大幅度的修改，以至于从根本上改变原文的结构或含义。

## 使用嵌入进行文本水印

我们来搭建一个基于嵌入的文本水印系统。首先，定义这个系统的关键组成部分：

![说明水印验证流程的流程图，包含“Adversary”“Verifier”和“Injector”等组件](https://cms.jina.ai/content/images/2024/11/banner--7-.png)

基于嵌入的文本水印系统。Verifier（验证者）对原文添加水印，之后检测这些水印以识别抄袭。Adversary（对手）试图修改带水印文本以规避检测。

- **Input（输入）**：需要添加水印的原始文本。
- **Watermark Table（水印表）**：包含候选水印词的秘密词汇表。为了达到最佳水印效果，这些词应当足够常见，能够自然地融入不同语境。词汇表不包括功能词、专有名词及可能显得格格不入的罕见词，例如 `delve into` 和 `embark` 是良好的候选词，而 `good` 则过于常见。下文将使用高级英语词汇构建 WatermarkTable。
- **Embedder（嵌入模型）**：有两个用途：根据 `input` 文本从 `WatermarkTable` 中选择语义恰当的词，以及协助在可能经过改写的文本中检测水印。我们使用 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3)，因为它非常擅长处理超长文本和多种语言。这意味着我们可以给长篇文档添加水印，即使对方翻译文本仍能发现抄袭者。
- **Watermarks（水印）**：通过计算输入文本嵌入与水印表中嵌入之间的余弦相似度，从 WatermarkTable 中选出的词语。词语数量由插入比例确定，通常为输入词数的 12%。
- **Injector（注入器）**：遵循指令的大语言模型，将水印词融入输入文本，同时保持语义连贯、事实准确、行文自然，并使水印词均匀分布于全文。
- **Watermarked Text（带水印文本）**：注入器将水印词插入 `input` 后的输出。
- **Adversary（对手，内容窃取者）**：尝试在不注明来源的情况下重新利用带水印文本的实体，通常通过改写、翻译或小幅编辑实现。如今，这只需要用 `Paraphrase [text]` 提示大语言模型进行自动改写。
- **Modified Text（修改后文本）**：对手修改带水印文本后的结果。这就是我们需要检测水印的文本。

### 算法

[观看原始视频](https://cms.jina.ai/content/media/2024/11/waermarks.mp4)

给定一个 **Input**，首先通过选择函数选取水印，该函数识别 **Watermark Table** 中与输入语义相似的词。选择过程使用 **Embedder** 计算相似度分数。获得 **Watermarks** 后，使用 **Injector** 将其自然融入输入文本，创建 **Watermarked Text**。

检测时，我们遵循类似流程：分析可能被修改过的 **Modified Text**，寻找与 **Watermark Table** 中词语语义相似的词。然后将提取出的水印与最初插入的水印进行比较。如果两组水印大量重合，就可以得出结论：待检测文本源自我们带水印的原文。

请注意，**Input**、**WatermarkTable**、**Embedder** 和 **Injector** 必须保密。对手只能访问 **Watermarked Text**。

### 实现

[Google Colab](https://colab.research.google.com/drive/1sbIdU2tr-18sAtLvVVyhYtrIw2Cgjp8F)

完整实现可在上方链接找到。该代码展示文本水印的简化实现，作为概念验证。

这段代码为使用语义嵌入添加文本水印提供了概念验证。实现从一个小型预定义词汇表开始，其中包含约 60 个我们从英语学习网站找到的高级英语词，作为候选水印，并利用 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 处理语义关系。

![](https://cms.jina.ai/content/images/2024/11/preview-1.webp)

![](https://cms.jina.ai/content/images/2024/11/image-6.png)

对于注入器，我们使用 `gpt4o` 与以下提示：

```
Please insert [words] into [section] while maintaining maximum coherence and preserving as much of the original content as possible.
```

为模拟对手的改写和翻译操作，我们使用 `gpt4o` 及各自的提示：

```
Paraphrase [section]
```

```
Translate [section] into Chinese
```

当然，攻击模拟只是实际可能发生情况的简化版本。三项大语言模型生成服务均利用了 PromptPerfect 的“提示即服务”功能。

水印选择过程利用余弦相似度从水印表中寻找与输入文本语义相似的词，绘制其分布，并选取相似度最高的 3 个词作为水印。

## 定性分析

我们采用公司介绍作为输入：

```
Founded in 2020 in Berlin, Jina AI is a leading search AI company. The future of AI is multimodal,
and we are part of it. We recognize that businesses face challenges in leveraging multimodal data.
In response, we provide the Search Foundation, the core infrastructure for GenAI and multimodal applications.
Our mission is to help businesses and developers unlock the value of multimodal data through better search.
```

原始输入

基于 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 和所定义的水印表，选出的三个水印为：`adjoining`、`Open-minded`、`inquisitive`。

![柱状图展示 inquisitive、open-minded 和 adhering 各组的余弦相似度分布。](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_005652.svg)

直方图展示水印表中每个词与输入文本之间的余弦相似度，使用 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 计算得到。竖直点线和虚线分别表示相似度均值和中位数，白点突出显示被选作水印的三个最高相似度词语。

经过 Injector，我们获得下列带水印的文本：

```
Founded in 2020 in Berlin, Jina AI is a leading search AI company. The future of AI is multimodal, and we are part of it. We recognize that businesses face challenges in leveraging multimodal data. In response, we provide the Search Foundation, the core infrastructure for GenAI and multimodal applications. Our mission is to help businesses and developers unlock the value of multimodal data through better search. Adjoining our technical expertise is our open-minded and inquisitive approach, which drives our continuous innovation and commitment to solving complex problems.
```

将水印（`adjoining`、`Open-minded`、`inquisitive`）注入原始文本

经过对手的改写，我们获得这个修改后的文本：

```
Established in Berlin in 2020, Jina AI is a prominent company specializing in search AI. Our team is characterized by our open-mindedness and curiosity, consistently aiming to expand the capabilities of AI. Believing that the future of AI lies in its multimodal potential, we are excited to be at the forefront of this evolution. We understand the interconnected challenges businesses encounter when utilizing multimodal data. To address these, we offer the Search Foundation, essential infrastructure for Generative AI (GenAI) and multimodal applications. Our goal is to assist businesses and developers in unlocking the full potential of multimodal data through enhanced search capabilities.
```

从该文本提取的前三个水印为：

```
adjoining: 0.300
Open-minded: 0.287
inquisitive: 0.278
```

![柱状图展示不同类别的余弦相似度分布，含平均值等统计标记](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_005702.svg)

从改写文本中提取的水印。

它们与原始水印集合完全匹配，证明该文本源自原始输入。

类似地，当我们分析带水印文本的中文译文时：

```
成立于2020年，Jina AI是一家领先的搜索AI公司。我们是一个开放且好奇心强的团队，始终努力突破AI的界限。AI的未来是多模态的，我们很自豪能够成为其中的一部分。我们意识到企业在利用多模态数据时会面临相邻的挑战。为此，我们提供Search Foundation，这是GenAI和多模态应用的核心基础设施。我们的使命是通过更好的搜索，帮助企业和开发者释放多模态数据的价值。
```

从该文本提取的前三个水印为：

```
adjoining: 0.413
forthcoming: 0.380
Open-minded: 0.379
```

![标题为“Distribution of Cosine Similarities”的柱状图，展示 Open-minded、Forthcoming 和 Adjoining 组的相似度分布](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_005706.svg)

从译文中提取的水印。

提取的三个水印中有两个来自我们的原始水印表，表明该译文很可能源自原始输入。

让我们尝试一个略具挑战性的示例：采用《爱丽丝梦游仙境》第一章“掉进兔子洞”共 2010 token 的文本作为输入，重复水印流程。

![柱状图展示余弦相似度从 0.00 到 0.30 的分布及均值、中位数等关键统计量](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_011003.svg)

选出的三个水印为 `inquisitive`、`Deep-seated`、`Two-year-old`。

![柱状图展示 deep-seated、two-year-old 和 inquisitive 数据的余弦相似度分布，纵轴为频率](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_011052.svg)

从改写文本中提取的水印，3/3 匹配。

![余弦相似度分布图，包含 Slow-moving、Inquisitive 和 Two-year-old 三组，均值为 0.317](https://cms.jina.ai/content/images/2024/11/similarity_distribution_20241127_011117.svg)

从翻译文本中提取的水印，2/3 匹配。

## 结语

从这些示例可以看出，即使在这样基础的设置下，我们基于嵌入的水印技术也相当稳健。尤其值得注意的是，即使经过翻译，水印依然可以检测到。这种跨语言鲁棒性得益于 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 模型强大的多语言能力；如果缺乏强大的多语言和跨语言能力，便无法实现这种经过翻译仍然存在的水印。

有几种方法可改进该水印系统的准确性与鲁棒性。首先，可以扩展并精心构建水印表，确保其多样性。这一点很重要，因为更大且更多样化的词汇表可以更好地覆盖语义空间，使寻找适合任意给定文本语境的水印更加容易，同时降低重复或明显模式出现的风险。

Injector 组件可通过实施更精细的插入策略得到改进。例如，可指示其将水印均匀分布在全文中，以保持不可察觉性。此外，我们还可以使用[延迟分块](https://jina.ai/news/late-chunking-in-long-context-embedding-models/)技术，为单个片段或句子生成水印，让 Injector 更细致地决定水印的位置。这将有助于在最终文本中同时保持整体不可察觉性和语义连贯性。

[PostMark：面向大语言模型的稳健黑盒水印](https://arxiv.org/abs/2406.14517)

最有效的大语言模型生成文本检测技术依赖于在模型解码过程中插入可检测的签名，也就是水印。大多数现有的水印方法要求访问底层大语言模型的 logits，由于担心模型被蒸馏，大语言模型 API 提供商不愿共享它们。因此，这些水印必须由各个大语言模型提供商独立实现。本文研发了 PostMark，一种模块化的事后水印流程，在解码过程结束后，将依赖输入的一组词（通过语义嵌入确定）插入文本中。关键在于，PostMark 不需要访问 logits，这意味着它可以由第三方实现。我们还证明，PostMark 对改写攻击的鲁棒性强于现有水印方法：实验覆盖八种基线算法、五个基础大语言模型和三个数据集。最后，通过自动和人工评估，我们考察了 PostMark 对文本质量的影响，突出展示文本质量与抵御改写鲁棒性之间的权衡。代码、输出和标注发布于 https://github.com/lilakk/PostMark。

对于有兴趣深入探索的读者，《POSTMARK: A Robust Blackbox Watermark for Large Language Models》（Chang 等人，EMNLP 2024）提供了包括数学表述和大量实验在内的完整框架。作者系统探索了水印词汇表的构建、最优插入策略及对各种攻击的鲁棒性。他们也通过自动和人工评估，彻底分析了水印检测与文本质量之间的权衡。
