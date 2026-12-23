---
vendor: jina_ai
title: 用于文本选择、段落重新排序和上下文工程的子模块优化
original_title: Submodular Optimization for Text Selection, Passage Reranking & Context Engineering
url: https://jina.ai/news/submodular-optimization-for-text-selection-passage-reranking-context-engineering
date: 2025-07-14
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: df5a9e8c1d12
---

[jina-ai/submodular-optimization](https://github.com/jina-ai/submodular-optimization)

用于上下文工程的次模优化：查询扇出、文本选择、段落重排序

在此前关于 [DeepResearch 中扇出查询的次模优化](https://jina.ai/news/submodular-optimization-for-diverse-query-generation-in-deepresearch/)的文章发布后，我收到了很好的反馈，希望更深入地介绍**次模性**，尤其是在信息检索和智能体搜索领域。今天，我将介绍次模优化的另外两项应用：**文本选择**与**段落重排序**。两者旨在处理同一个核心挑战，即最优子集选择，这是每个类似 DeepResearch 的系统都必须解决的问题。

现实世界的文档包含语义冗余，并非每个句子对 LLM 的推理都同等重要。想象你拥有一篇长文档，需要在 token 限制内提取最具代表性的信息。这就是文本选择：在集合基数约束下，选择能捕捉文档精髓的内容。我们希望选择结果彼此*正交*，尽量减少共享信息，同时最大化整体覆盖率。这适用于多个层级：从文档中选择句子，或从句子中选择 token。也可将文本选择视为上下文优化或压缩。我们减少 LLM 的 token 消耗，同时保留推理所需的丰富语义。

![概念图展示如何在重叠的文档之间最大化语义覆盖率并选择文本，标注 P1 等](https://cms.jina.ai/content/images/2025/07/6.png)

从文档中选取文本的示意图，通过最小化共享信息来最大化整体覆盖率。

段落重排序根据候选段落与用户查询的语义相关性进行排序。在 Jina AI，我们为此构建了专门的重排序器（[jina-reranker-m0](https://jina.ai/api-dashboard/reranker/?model=jina-reranker-m0)、`jina-reranker-v2-multilingual-base`），尽管嵌入模型也能解决该问题。但这种方法存在局限：包括我们的产品在内，大多数重排序器采用点式方法，独立地为单个 `(query, document)` 对评分。他们没有考虑段落之间的共享信息。如果段落 1 和段落 3 都得分很高，却包含大部分相同的信息，只选择其中一个是否就足够了？

![两张结构化示意图展示根据查询进行段落重排序的过程，写有“Passage re-ranking given query”](https://cms.jina.ai/content/images/2025/07/7.png)

段落重排序任务示意图。文本选择仅优化文档内部的多样性，段落重排序则必须在多样性与查询相关性之间取得平衡。

在 DeepResearch 中，这点至关重要。当智能体调用搜索工具并收集网页片段时，我们必须确定哪些片段值得占用下一推理步骤中宝贵的上下文窗口空间。这一选择遵循与文本选择相同的“最小化重叠、最大化覆盖”原则，但有一个额外目标：优先考虑与原始查询的相关性。

许多研究人员意识到上下文工程日益重要。为了构建更有效的智能体工作流，我们需要构建、优化并恰到好处地“填满上下文窗口”（Andrej Karpathy 语）。但很多人只是[使用 LLM 提示“软性”解决这些问题](https://arxiv.org/abs/2507.06838)，没有保障、缺乏理论基础，效果也令人怀疑。我们可以做得更好。

> 赞同用“上下文工程”取代“提示工程”。人们往往将提示与日常使用 LLM 时给出的简短任务描述联系起来。而在每个工业级 LLM 应用中，上下文工程都是填充上下文窗口的精细艺术与科学…… https://t.co/Ne65F6vFcf —— Andrej Karpathy (@karpathy)，2025 年 6 月 25 日

本文将展示文本选择与段落重排序如何借助**次模优化**获得严谨的解决方案。如果你不熟悉次模函数，可以把它想成“边际收益递减”。我们从空集开始，逐步向其中加入选定的文本或段落。每次加入都有价值，但边际收益递减，体现出多样且非冗余的选择最有价值的直觉。形式上，如果对于任意集合 $A \subseteq B$ 和元素 $i \notin B$，函数 $f$ 满足以下条件，则该函数是次模的：

$f(A \cup {i}) - f(A) \geq f(B \cup {i}) - f(B)$

这完全符合我们的直觉：希望选中的元素共同覆盖整个文档的语义空间。选中的单元越多，每个新单元覆盖此前尚未覆盖的语义空间的可能性就越小。

## 通过次模优化选择文本

[观看原始视频](https://cms.jina.ai/content/media/2025/07/submodular-token.mp4)

首先使用 [jina-embeddings-v4](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v4) 的多向量特性，从段落中提取 token 级嵌入，再应用次模优化精心选出具有最佳覆盖率的 token，最后调用分词器将所选 token 转换回其原始位置的字符串。可以把它看成一种“压缩”，通过调节 top-k 滑块来设定不同“压缩率”。你还能读懂压缩后的文本吗？

[Google Colab](https://colab.research.google.com/drive/1J4kLSGTkcR59jM5Xc2EbIkJtoQ0CdbPE#scrollTo=UK1lLkhk5XeK)

使用次模优化实现文本选择。

首先解决文本选择问题，因为它对理解次模性至关重要，也是段落重排序的前置步骤。问题如下：

给定一个包含 $n$ 个元素（token 或句子）的文档 $D$，希望选择一个子集 $S \subseteq {1, 2, \ldots, n}$，且 $|S| = k$，最大化覆盖函数：

$f(S) = \sum_{i=1}^{n} \max_{j \in S} \text{sim}_{ij}$

其中 $\text{sim}_{ij}$ 表示元素 $i$ 与 $j$ 的嵌入之间的余弦相似度。注意覆盖函数 $f$ 是次模的，因为它满足边际收益递减性质。最大值操作确保我们衡量的是每个元素被最接近的选中单元表示得有多好，避免重复计算冗余信息。

### 获取 token/段落级嵌入

对于 token 级选择，我们利用 [jina-embeddings-v4](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v4) 新增的多向量嵌入能力。将 `return_multivector=True`，模型便会为每个 token 返回一个嵌入，让我们在子词级别进行选择。

对于段落级选择，只需按标点符号或换行符拆分文档，并分别对每个段落嵌入。也可以在调用 API 时启用延迟分块，获取含上下文的段落嵌入，这通常能给下游任务带来更好的表现。

[长上下文嵌入模型中的延迟分块](https://jina.ai/news/late-chunking-in-long-context-embedding-models/)

将长文档分块同时保留上下文信息是一项挑战。我们提出“延迟分块”（Late Chunking），利用长上下文嵌入模型生成具有上下文信息的分块嵌入，从而改进检索应用。

值得注意的是，由于我们衡量的是同质元素集合内部的语义相似度（所有元素承担同样的功能角色），而不是比较查询与文档等异质元素（如稍后段落重排序中的情况），因此调用 [jina-embeddings-v4](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v4) 时启用 `text-matching` LoRA 适配器。

[Jina Embeddings v4：用于多模态、多语言检索的通用嵌入](https://jina.ai/news/jina-embeddings-v4-universal-embeddings-for-multimodal-multilingual-retrieval/)

Jina Embeddings v4 是一款具有 38 亿参数的通用嵌入模型，面向多模态和多语言检索，支持单向量和多向量两种嵌入输出。

自 [jina-embeddings-v3](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v3) 起，我们的嵌入模型便配备了为不同任务优化的 LoRA。更多可用 LoRA 信息可参阅我们的 v4 嵌入模型介绍。

### 惰性贪心算法

[与前文相同](https://jina.ai/news/submodular-optimization-for-diverse-query-generation-in-deepresearch/#lazy-greedy-algorithm)，我们使用惰性贪心算法求解优化问题。对于单调次模函数，该算法提供 $(1 - 1/e) \approx 0.632$ 的近似保证，这一界限已被证明是紧的。惰性贪心优化利用了次模函数的两项基本性质：收益递减，以及不同迭代之间边际收益的相对排序保持。算法流程如下：

1. **初始化**：计算所有元素的初始边际收益，将其存放在优先队列中
2. **惰性求值**：每次迭代时，提取缓存收益最高的元素
3. **验证**：如果这个元素的收益是在当前迭代中计算的，立即选择它
4. **重新计算**：否则重新计算其当前边际收益，并将其重新插入队列

这种惰性贪心算法显著降低计算开销，尤其是在不同元素的边际收益差异较大时。

## 通过次模优化对段落重排序

[Google Colab](https://colab.research.google.com/drive/1gMc1Bf9Lk6HqXSoA6PyMblOb943-Pgjt?usp=sharing)

段落重排序任务为文本选择添加新的目标：选中的子集必须与给定查询相关。文本选择仅优化文档内的多样性，而段落重排序必须在多样性与查询相关性之间取得平衡。以下是关键符号：

- $S \subseteq \{1, 2, \ldots, P\}$ 是从 $P$ 个候选段落组成的集合中选出的段落索引子集，即 DeepResearch 系统某一给定步骤中的所有内容或记忆。$S$ 表示我们希望精心挑选并带入下一推理步骤的子集。有 $Q$ 个查询和 $P$ 个候选段落。在传统搜索中，$|Q|=1$，而在 DeepResearch 中，查询通常会被频繁改写和生成，因此可能有多个查询可用。
- $s_{ij}$ 是段落 $i$ 与 $j$ 的相似度。它使用 jina-embeddings-v4 的余弦相似度，并如文本选择任务一样，为所有段落启用 task="text-matching" LoRA。
- $r_{qi}$ 是查询 $q$ 与段落 $i$ 之间的相关性分数。使用 [jina-embeddings-v4](https://jina.ai/api-dashboard/embedding/?model=jina-embeddings-v4) 计算余弦相似度时，对查询使用 `task="retrieval", prompt_name="query"`，对段落使用 `task="retrieval", prompt_name="passage"`，启用非对称检索 LoRA，产生异质嵌入。

接下来可以采用两种不同的次模函数建模，每种都刻画相关性与多样性之间不同的权衡。

### 设施选址公式

每个段落都被最相似的所选段落“覆盖”，同时按照该选中段落对每个查询的相关性加权。这个公式选择的段落既与查询相关，又能代表许多其他段落。

$f_{FL}(S) = \sum_{q=1}^{Q} \sum_{i=1}^{P} \max_{j \in S} r_{qj} \cdot s_{ij}$

查询相关性（$r_{qj}$）与段落相似度（$s_{ij}$）的乘积交互产生“枢纽”，即兼具相关答案和多样性代表两方面作用的段落。高度相关的段落能够覆盖许多相似段落，而相关性较低的段落只有在不存在更好的代表时才提供覆盖。

### 饱和覆盖公式

对于每个段落，获得的收益等于它与查询的相关性及被最佳所选代表覆盖的程度中的较小值。这鼓励选择能够使许多其他段落的相关性达到“饱和”的段落。

$f_{SC}(S) = \sum_{q=1}^{Q} \sum_{i=1}^{P} \min(r_{qi}, \max_{j \in S} s_{ij})$

最小值操作设置了相关性上限，所获得的覆盖收益不能超过该段落本身与查询的相关性。此公式更保守，可以防止过度选取多样但不相关的段落。

两个函数都具有单调性和次模性，因此都可以采用相同的惰性贪心算法，获得 $(1-1/e)$ 的近似保证。

### 实验结果

在我们的实现中，使用 Jina Reader 获取过往博客文章的纯文本，然后通过段落重排序评估不同查询。我强烈建议读者使用自己的文章，在我们的 Google Colab 笔记本上进行实验，越熟悉的内容越能带来有意义的洞察。

实验中，我们从每个文档中选择前 10 个段落。注意，所有三种算法（仅按查询相关性、设施选址、饱和覆盖）都表现出*单调性*：增大 $k$ 不会改变前 $k-1$ 个元素的排序。例如，比较 $k=9$、$k=10$ 与 $k=11$ 时，各个取值的前 9 个段落保持一致。结果如下。

![黑色终端界面显示多样化查询生成的研究表格和指标，包含 Rank、Title 等字段](https://cms.jina.ai/content/images/2025/07/Heading---2025-07-13T183830.103.png)

![有关优化算法的技术文档，包含 Lazy Greedy Algorithm 和 Submodular Optimization 等标题](https://cms.jina.ai/content/images/2025/07/Heading---2025-07-13T184540.643.png)

![黑色背景上的基准测试相关表格，列名为 ID、Facility Location 和 Saturated Coverage](https://cms.jina.ai/content/images/2025/07/Heading---2025-07-13T191218.664.png)

![多语言检索嵌入实验汇总表格的截图，包含 Rank、ID、Rel 等指标](https://cms.jina.ai/content/images/2025/07/Heading---2025-07-13T191806.298.png)

以下是一些关键观察。首先，次模优化算法大致遵循查询相关性分数，同时实施有策略的重新排序，段落的排名会“上下移动”。这一行为符合我们的预期，因为这些算法优化的是冗余最小化，而不仅是相关性。最终的排名体现出很高的质量。

一些读者可能注意到，第一个、第二个和第四个示例中的次模优化结果似乎很早就达到了“饱和”，只是简单输出排序后的段落 0、1、2 等。这并非算法失败，而是体现了次模优化的一项极具价值的特性，现有重排序器无一能够保证。

为了更好地理解这一“饱和”或“收益递减”行为，我们绘制了集合大小 $k$ 从 1 到文档中段落最大数量的全部次模函数值，直观展示边际收益递减的性质。

![并排两张图用蓝色和红色曲线展示次模函数值与集合大小之间的关系](https://cms.jina.ai/content/images/2025/07/image-5.png)

文档=[https://jina.ai/news/submodular-optimization-for-diverse-query-generation-in-deepresearch](https://jina.ai/news/submodular-optimization-for-diverse-query-generation-in-deepresearch/) 查询="what is diminishing return"。红色虚线标记实际饱和点，越过这些点后，边际收益变得微不足道。

![两张图分别展示 Facility Location 与 Saturated Coverage 的函数值，坐标轴有标注](https://cms.jina.ai/content/images/2025/07/download--82-.png)

文档=[https://jina.ai/news/jina-embeddings-v4-universal-embeddings-for-multimodal-multilingual-retrieval](https://jina.ai/news/jina-embeddings-v4-universal-embeddings-for-multimodal-multilingual-retrieval/) 查询="how many lora adapters v4 has"。红色虚线标记实际饱和点，越过这些点后，边际收益变得微不足道。

上图显示随着选择规模增大，设施选址与饱和覆盖函数的表现。两者都呈现经典的次模模式：

- 初期快速增长：前几次选择取得的增长最为陡峭
- 收益递减：每新增一个段落，带来的边际收益逐渐减少
- 饱和平台：函数值趋于平坦，表明继续添加的收益很小

越过这些点后，边际收益变得微不足道。这解释了此前的实验排名为何出现顺序排列（0、1、2……），算法正确地识别出更多段落仅贡献很少的价值。

该行为直接体现出次模性的数学性质。观察到的边际收益递减并非算法产物，而是覆盖函数的基本特性。当函数值趋于平台时，说明我们已达到：

$\Delta_i(S) = f(S \cup \{i\}) - f(S) \approx 0$

对所有剩余的段落 $i \notin S$ 成立。

## 结语

上下文工程已经成为 AI 领域的流行术语，通常被誉为一种范式转变：构建能够精选最相关信息以填充 LLM 上下文窗口的智能体系统。这往往从通过 RAG 检索外部数据开始。

文本选择与段落重排序是上下文工程不可缺少的组成部分，特别是在知识库选择、检索与上下文压缩过程中。段落重排序则根据查询相关性，对所选文本重新排序进行进一步细化，确保 LLM 首先得到最有用的信息，避免信息过载并提高输出质量。

与传统文本选择和段落重排序方法相比，次模优化具有三项显著优势：

### 理论严谨且计算高效

与启发式方法不同，次模优化提供**可证明的保证**。惰性贪心算法的时间复杂度为 $O(nk \log n)$（对比穷举搜索的 $\binom{n}{k}$ 种组合），同时达到最优解 $(1-1/e) \approx 0.632$ 的近似值。这意味着数学上保证我们的解决方案至少达到理论上最佳选择的 63%。**任何基于提示的启发式方法都无法提供这种级别的性能保证。**

### 智能停止条件

我们观察到的饱和行为提供自动停止机制：当边际收益接近零时，就知道应停止增加元素。现有的点式或列表式重排序器独立地处理每个项目，不能理解集合层面的收益递减，因而无法做到这一点。函数本身告诉我们何时已达到充分的覆盖。

### 多查询扩展

该框架自然扩展至多查询场景，这在频繁改写和重新表述查询的 DeepResearch 中很常见。相同的理论基础和惰性贪心算法可以无缝适用。基于提示的方法缺乏这种系统性的可扩展性，往往需要为每种新场景提供临时解决方案。

这些优势来自次模性的数学基础，而不是工程技巧。当其他人依赖提示调优、期望获得良好结果时，你应该学习次模优化。它提供具有形式化保证的原则性框架，对于构建可靠、可扩展的上下文工程而言是关键优势。
