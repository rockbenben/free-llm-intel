---
vendor: openrouter
title: 如何评估 RAG 管道
original_title: How to Evaluate a RAG Pipeline
url: https://openrouter.ai/blog/tutorials/rag-evaluation
date: 2026-12-07
lang: zh
captured: 2026-12-07
extractor: readability-v1
translator: mt
status: translated
body_sha: 8fdc88387b19
---

# 如何评估 RAG 管道

OpenRouter·12/7/2026

![如何评估 RAG 管道](https://openrouter.ai/blog/images/rag-evaluation.png)![如何评估 RAG 管道](https://openrouter.ai/blog/images/rag-evaluation-dark.png)

用户告诉您，您的 RAG 机器人给出了错误的答案，现在您必须找出原因。 RAG 评估就是您的发现方式。

RAG 管道分两步回答问题。首先，它会在您的文档中搜索最有可能包含答案的短文。然后它将这些段落交给语言模型，由语言模型编写回复。任何一步都可能得出错误的答案。搜索可能会错过正确的段落，或者模型可能已经找到了正确的段落，但仍然得到错误的答案。仅最终答案并不能告诉您是哪一个。

我们想知道每个步骤发生故障的频率，因此我们构建了一个测试。我们为一家虚构的云提供商编写了 100 页文档，提出了 215 个我们事先知道答案的问题，并在 OpenRouter 上通过四个搜索模型、四个重新排序器和三个聊天模型运行它们。当模型根据我们的搜索结果进行回答时，搜索仅导致 11 个错误答案中的 3 个。在另外 8 个中，模型前面已经有正确的通道。

本指南展示了如何使用我们在 2026 年 11 月 19 日运行的数据在您自己的管道上运行相同的测试。我们在一个 API 密钥后面提供[嵌入](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request)、[重新排名](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request) 和聊天模型，并且[每个响应都会告诉您它的成本](https://openrouter.ai/docs/guides/administration/usage-accounting)，因此您可以在每一步交换模型并比较准确性和成本。

## Tl;dr

- 要找出哪个步骤出了问题，请使用您已经知道答案的问题单独测试每个步骤。
- 对于 97% 到 99.5% 的问题，搜索会将正确的段落放入前 5 个结果中。它错过的每个问题都只指定一个错误代码。
- 重新排名器（对搜索结果重新排序的第二种模型）将正确的段落放在 97% 至 99% 问题的第一位，高于 86.5%。
- 大多数错误答案不是搜索问题。当模型根据我们的搜索结果进行回答时，11 个错误答案中有 8 个在提示中出现了正确的段落，这通常是因为模型如何格式化其回复。
- Cohere 重新排序每个问题的成本比编写答案高 24 到 78 倍。 `mongodb/rerank-3` 的成本低于 DeepSeek 或 Haiku 答案。

##什么是RAG评估？

RAG评估是指分别测试RAG管道的搜索步骤和答案步骤。

[Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) 等流行工具通常通过要求第二语言模型对结果进行评分来实现此目的。例如，判断模型决定检索到的段落是否相关（[上下文精度](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/)）或答案是否符合给出的段落（[忠实性](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/)）。如果您的测试问题有确切的答案，例如数字或错误代码，您可以跳过法官并使用简短的脚本对所有内容进行评分。这就是本指南中的方法。

![对检索召回率、重排精度和最终答案准确性进行评分的三阶段 RAG 评估流程图。](https://openrouter.ai/blog/images/rag-evaluation-pipeline.png)

## 如何构建 RAG 评估数据集？

在建立索引之前，RAG 管道会将您的文档分割成称为块的短段落。对于每个测试问题，写下两件事。第一个是保存答案的块的 ID，我们称之为黄金块。第二个是脚本可以检查的答案，例如数字、错误代码或 `NOT_FOUND`（当文档未涵盖该问题时）。如果您有生产日志，我们的[从生产流量构建黄金评估数据集](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/) 指南将展示如何选择要标记的真实问题。

在我们的测试中，我们为一个具有 30 项服务的虚构云提供商编写了文档。每个服务有三个页面。一份列出了其限制和价格，一份给出了概述，一份解释了一个错误代码。我们为“旧版 v1 计划，2025 年 3 月之前创建的帐户”添加了 10 个较旧的页面，每个页面都为一个限制提供了一个过时的值。一个模型根据我们制作的情况说明书写下了全部 100 页，并用一个脚本检查每个事实是否逐字出现。我们将页面分为 309 个段落大小的块，每个块都以其页面标题开头。

我们一共写了 5 组 215 个问题。

- 140 个简单查找，例如“Vault Storage 将接受的最大请求主体是多少？”
- 10 个版本陷阱，其中旧的遗留页面给出不同的值。对于“如果我在 Atlas Compute 中删除某些内容，它需要多长时间才能永久消失？”，当前页面显示 21 天，旧页面显示 2 天。
- 30 个仅列出代码的错误代码问题，例如“当我遇到 SA-7955 时，我可以将并发设置提高到的最高值是多少？”答案是128。
- 20 个问题需要文档中的数字加上一些算术，例如 250 GB 的成本为每 GB 0.009 美元。答案是2.25。
- 文档无法回答的 15 个问题，例如服务 SLA 中承诺的正常运行时间。正确的回复是`NOT_FOUND`。

文档是编好的，集合很小，我们每个测试都运行一次。将我们的分数视为该方法的示例，而不是视为您自己的文档中期望的数字。

## 您如何评估 Recall@K 和 MRR 的检索？

大多数 RAG 管道中的搜索都使用嵌入模型。它将每个块和每个问题变成一个数字列表，以便具有相似含义的文本得到相似的数字。搜索返回数字最接近问题的块。要为这一步评分，请通过搜索运行每个问题并记下金块的落点。两项措施总结了结果。

- Recall@K 是黄金块出现在前 K 个结果中的问题比例。如果您的管道向模型发送 5 个块，Recall@5 会告诉您模型有机会回答多少个问题。
- 平均倒数排名（MRR），奖励将金块放在接近顶部的位置。第一名的金块得分为 1，第二名的得分为 0.5，第三名的得分为 0.33，以此类推。 [MRR](https://en.wikipedia.org/wiki/Mean_reciprocal_rank) 是这些分数的平均值，MRR@10 将前 10 名之外的块计为 0。

我们使用四个[我们提供的嵌入模型](https://openrouter.ai/models?output_modalities=embeddings) 将块和问题发送到 `POST /api/v1/embeddings`。我们的[嵌入模型排名](https://openrouter.ai/rankings/embeddings) 显示了开发人员最常使用哪些模型。以下百分比是 200 个问题中有答案的百分比。

|嵌入模型|尺寸|回忆@1 |回忆@3 |回忆@5 |回忆@30 | MRR@10 |错误代码召回@1 |错误代码召回@5 |成本（309 块 + 215 个问题）|
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [openai/text-embedding-3-small](https://openrouter.ai/openai/text-embedding-3-small) | 1,536 | 1,536 89.0% | 97.5% | 99.5% | 100% | 0.932 | 0.932 28/30 | 29/30 | 0.00027 美元 |
| [google/gemini-embedding-2](https://openrouter.ai/google/gemini-embedding-2) | 3,072 | 3,072 84.0% | 95.5% | 97.0% | 100% | 0.899 | 0.899 9/30 | 24/30 | 0.0027 美元 |
| [qwen/qwen3-embedding-8b](https://openrouter.ai/qwen/qwen3-embedding-8b) | 4,096 | 4,096 86.5% | 98.0% | 99.5% | 100% | 0.919 | 0.919 25/30 | 25/30 29/30 | 0.00015 美元 |
| [mongodb/voyage-4](https://openrouter.ai/mongodb/voyage-4) | 1,024 | 1,024 88.0% | 96.5% | 99.5% | 100% | 0.929 | 0.929 14/30 | 29/30 | 0.00084 美元 |

每个模型在每次查找、版本陷阱和算术问题的前 5 名中都找到了黄金块。所有未命中的问题都是错误代码问题。这些很难搜索，因为问题仅与页面共享代码。每个块都以其页面标题开头，因此 SA-7955 页面的所有四个块都包含代码，但只有一个包含答案。对于 `qwen/qwen3-embedding-8b`，该块排在第 15 位，落后于其他服务的故障排除页面中的类似段落。

版本陷阱也造成了麻烦。 `qwen/qwen3-embedding-8b` 在 10 个问题中的 7 个中将旧版块排在了第一位，位于当前页面上方。每个模型在每个问题的前 30 名中都有黄金块，因此可以找到正确的块。

## 重新排序器是否可以改善 RAG 检索？

是的，当搜索在前 30 个结果中找到正确的块，但不在发送给模型的前 5 个结果中时。 [重新排名器](https://openrouter.ai/blog/tutorials/reranking-rag/) 是对这些结果重新排序的第二个模型。嵌入模型将问题和每个块分别转换为数字，而重新排序器[一起读取问题和一个块](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) 并对它们的匹配程度进行评分。这比较慢，因此您可以在一个简短的列表上运行它，而不是在每个块上运行它。

我们使用四个[我们提供的重新排序模型](https://openrouter.ai/api/v1/models?output_modalities=rerank)，从 `qwen/qwen3-embedding-8b` 中获取每个问题的前 30 个块，并将它们发送到 `POST /api/v1/rerank`。我们选择嵌入模型是因为它是四个模型中最便宜的，并且它仍然将错误的块排在 5 个错误代码问题和 7 个版本陷阱的前面，这为重新排序器提供了帮助的空间。对于得分最高的 text-embedding-3-small，预计收益会较小。 [rerank API](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request) 有一些值得了解的规则。

- 您必须发送 `model`、`query` 以及 `documents` 中的至少一件商品。空列表返回带有 `Too small: expected array to have >=1 items` 的 HTTP 400。
- 可选的 `top_n` 限制返回的结果数量，必须至少为 1。发送 `top_n: 0` 将返回带有 `Too small: expected number to be >=1` 的 HTTP 400。
- 响应列出了按 `relevance_score` 排序的块，并包括 `usage`，例如 `cohere/rerank-4-fast` 中的 `"usage":{"search_units":1,"cost":0.002}`。

|重新排序 |回忆@1 |回忆@3 | MRR@10 |错误代码召回@1 |版本陷阱优先于遗留块 |每个请求的成本（30 个块）| p50 延迟 |
| --- | --- | --- | --- | --- | --- | --- | --- |
|无（嵌入顺序）| 86.5% | 98.0% | 0.919 | 0.919 25/30 | 25/30 7/10 |无 |无 |
| [凝聚/rerank-4-fast](https://openrouter.ai/cohere/rerank-4-fast) | 98.5% | 100% | 0.993 | 0.993 30/30 | 30/30 3/10 | 0.0020 美元 | 1,608 毫秒 |
| [cohere/rerank-4-pro](https://openrouter.ai/cohere/rerank-4-pro) | 98.5% | 100% | 0.993 | 0.993 30/30 | 30/30 3/10 | 0.0025 美元 | 1,789 毫秒 |
| [mongodb/rerank-3](https://openrouter.ai/mongodb/rerank-3) | 99.0% | 100% | 0.995 | 0.995 30/30 | 30/30 2/10 | 2/10 $0.000061 | 1,501 毫秒 |
| [qwen/qwen3-reranker-8b](https://openrouter.ai/qwen/qwen3-reranker-8b) | 97.0% | 100% | 0.985 | 0.985 30/30 | 30/30 5/10 | $0.00070 | 1,859 毫秒 |

所有四位重新排名者都将黄金块放在所有 200 个可回答问题的前 3 名中，并将所有 30 个错误代码问题放在第一名。他们将遗留块排在第一位的频率也低于搜索，尽管 `qwen/qwen3-reranker-8b` 仍然对 10 个版本陷阱中的 5 个这样做。四个重新排名者最多相距四个问题，这很难说清楚。我们测量了每个重新排序器一次处理 30 多个请求的速度，在一台机器上，即使是一个微小的嵌入请求也需要花费一秒钟以上的时间。使用延迟列来比较重新排序器，而不是您将看到的速度。

下面的函数对您自己的测试集进行重新排名。 `test_set` 中的每一行都包含一个问题、您的搜索以 `(chunk_id, text)` 对形式返回的块以及黄金块 ID。在我们的 30 个错误代码问题上，它在重新排名前打印出 83.3% 的 Recall@1，在重新排名后打印出 100%，价格为 0.06 美元。

```
import os

import requests

API = "https://openrouter.ai/api/v1"
HEADERS = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}


def rerank(query, docs, model="cohere/rerank-4-fast"):
    resp = requests.post(f"{API}/rerank", headers=HEADERS,
                         json={"model": model, "query": query, "documents": docs})
    resp.raise_for_status()
    body = resp.json()
    return [r["index"] for r in body["results"]], body["usage"]["cost"]


def gold_rank(chunk_ids, gold_ids):
    """1-based rank of the first gold chunk, or None if it is missing."""
    return next((i + 1 for i, cid in enumerate(chunk_ids) if cid in gold_ids), None)


def recall_at(ranks, k):
    return sum(1 for r in ranks if r and k >= r) / len(ranks)


def mrr_at(ranks, k=10):
    return sum(1 / r for r in ranks if r and k >= r) / len(ranks)


def score_rerank(test_set, model="cohere/rerank-4-fast"):
    """test_set rows: question, candidates (list of (chunk_id, text) from your retriever), gold_ids."""
    answerable = [row for row in test_set if row["gold_ids"]]
    before, after, cost = [], [], 0.0
    for row in answerable:
        if not row["candidates"]:
            before.append(None)
            after.append(None)
            continue
        ids = [cid for cid, _ in row["candidates"]]
        order, c = rerank(row["question"], [text for _, text in row["candidates"]], model)
        before.append(gold_rank(ids, row["gold_ids"]))
        after.append(gold_rank([ids[i] for i in order], row["gold_ids"]))
        cost += c
    for name, ranks in (("embeddings", before), ("reranked", after)):
        print(f"{name:10s} Recall@1 {recall_at(ranks, 1):.1%}  Recall@5 {recall_at(ranks, 5):.1%}  MRR@10 {mrr_at(ranks):.3f}")
    print(f"rerank cost ${cost:.4f} for {len(answerable)} answerable questions")
```

## 您如何评估生成的答案？

通过严格的指令将最重要的块发送到您的聊天模型，并将其回复与预期答案进行比较。然后再次运行相同的问题，但这次确保黄金块与其他 4 个检索到的块一起出现在提示中。我们称之为预言机上下文。如果模型即使在预言机上下文中也得到了错误的问题，那么错误就是模型的，因为答案就在它的前面。对于脚本无法评分的长篇自由格式答案，请参阅我们的[使用LLM作为评判](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/) 指南。

我们测试了[排名](https://openrouter.ai/rankings)、[`deepseek/deepseek-v4.1-flash`](https://openrouter.ai/deepseek/deepseek-v4.1-flash)、[`openai/gpt-6-luna`](https://openrouter.ai/openai/gpt-6-luna)和[`anthropic/claude-haiku-5.5`](https://openrouter.ai/anthropic/claude-haiku-5.5)中的三种流行[聊天模型](https://openrouter.ai/blog/tutorials/choose-best-ai-model/)。我们告诉每个模型仅从段落中回答，仅回复值及其单位，如果段落没有答案则回复 `NOT_FOUND`。对于 200 个可回答的问题，只有给出预期值且没有给出 `NOT_FOUND` 的答复才算正确，并且对于版本陷阱，也没有给出遗留值。对于15个无法回答的问题，只有回答`NOT_FOUND`才算正确。

|背景 | deepseek/deepseek-v4.1-flash | deepseek/deepseek-v4.1-flash |开放/gpt-6-luna |人类/claude-haiku-5.5 |
| --- | --- | --- | --- |
|嵌入的前 5 名 | 214/215 | 214/215 213/215 | 213/215 212/215 | 212/215
| `qwen/qwen3-reranker-8b` 之后的前 5 名 | 214/215 | 214/215 212/215 | 212/215 214/215 | 214/215
|甲骨文（金块加4检索）| 215/215 | 215/215 212/215 | 212/215 213/215 | 213/215

所有三个模型都回答了 `NOT_FOUND` 文档无法回答的所有 15 个问题。其他错误主要与模型的回答方式有关。

- `openai/gpt-6-luna` 六次给出了正确的数字，然后添加了 `NOT_FOUND`，如“48 NOT_FOUND”。所有六个都是并发限制，没有单位。也曾经赋予了遗产价值。
- `anthropic/claude-haiku-5.5` 五次给出了这两个值，按计划标记，如“3 天（旧版 v1 计划为 2 天）”。这发生在三个不同的版本陷阱问题上。我们要求提供一个值，因此我们将这些值标记为错误。如果算对的话，Haiku 的得分是 214、215 和 215。
- `deepseek/deepseek-v4.1-flash`曾经在答案在其段落中时回复过`NOT_FOUND`。

## 你如何找到哪个阶段失败了？

对于每个错误的答案，首先将无法回答的问题分开：如果文档不包含答案并且模型发明了一个答案而不是弃权，那么这始终是一代失败（没有黄金块可以检索）。对于可回答的问题，请检查黄金块是否在您发送到模型的块中。如果丢失，则搜索或重新排序失败。如果存在，则该模型失败。在我们的运行中，所有三个模型都在所有 15 个无法回答的问题上完全弃权，因此下面细分中的每个错误都来自可回答的问题。

![将可回答问题 RAG 评估失败归因于检索未命中、重新排序下降和生成错误的分解图（单独跟踪无法回答的弃权失败）。](https://openrouter.ai/blog/images/rag-evaluation-failure-attribution.png)

以下是错误答案的划分。前三个数字列涵盖使用我们的搜索结果的六次运行，无论有没有重新排序。最后一列涵盖了三个预言机运行，我们故意将黄金块放在提示中，因此每个错误都是模型的错误。

|型号|错误答案（搜索结果）|金块失踪（找回）|金块礼物（一代）|错误答案（oracle、所有代）|
| --- | --- | --- | --- | --- |
| deepseek/deepseek-v4.1-flash | deepseek/deepseek-v4.1-flash | 2 | 1 | 1 | 0 |
|开放/gpt-6-luna | 5 | 1 | 4 | 3 |
|人类/claude-haiku-5.5 | 4 | 1 | 3 | 2 |
|总计 | 11 | 11 3 | 8 | 5 |

在没有重新排序的情况下，这三个搜索失败都是同一问题 SA-7955。每个模型都回复 `NOT_FOUND`，因为包含答案的块在搜索结果中排名第 15。仅看最终答案，您会认为文档没有涵盖它。添加重新排序器修复了所有三个模型的问题。

在这六次运行中，另外 8 个错误发生在提示中的答案中，其中 6 个是格式问题，而不是误读。 oracle运行又加了5个，都是格式化问题。因此，对于这个测试集，下一个修复是模型的指令。例如，它应该说明当值没有单位或两个计划给出不同值时要回复什么。

使用 [RAG 食谱](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag) 在您自己的文档上运行相同的三个分数。

## RAG 管道的每个阶段的成本是多少？

使用 Cohere 重新排序器时，重新排序是成本最高的步骤，是编写答案成本的 24 到 78 倍。该表将每个响应的 `usage.cost` 相加。 [Rerank 4 Fast](https://openrouter.ai/cohere/rerank-4-fast) 按搜索定价，因此我们的每个请求成本相同，而 [Qwen3 Reranker 8B](https://openrouter.ai/qwen/qwen3-reranker-8b) 按其读取的文本量定价。

|舞台|型号|每个问题的费用|
| --- | --- | --- |
|嵌入问题 | qwen/qwen3-embedding-8b | 0.00000017 美元 |
|重新排列 30 个块 | mongodb/rerank-3 | mongodb/rerank-3 | $0.000061 |
|重新排列 30 个块 | cohere/rerank-4-fast | 一致/rerank-4-fast | 0.0020 美元 |
|重新排列 30 个块 | cohere/rerank-4-pro | 0.0025 美元 |
|重新排列 30 个块 | qwen/qwen3-reranker-8b | $0.00070 |
| 5 个大块的答案 |开放/gpt-6-luna | 0.000032 美元 |
| 5 个大块的答案 |人类/claude-haiku-5.5 | $0.000070 至 $0.000073 |
| 5 个大块的答案 | deepseek/deepseek-v4.1-flash | deepseek/deepseek-v4.1-flash | $0.000074 至 $0.000082 |

`mongodb/rerank-3` 的成本低于 DeepSeek 或 Haiku 的答案，大约是 GPT-6 Luna 答案的两倍。本指南中的所有内容（包括编写测试文档）的成本不到 2 美元。

## 常见问题

### 什么是 RAG 测试？

RAG 测试意味着在每次更改分块、嵌入模型、重新排序器或提示后，通过管道运行相同的问题。您可以使用我们的嵌入测试搜索更改，并在 OpenRouter 上重新排名 API，而无需支付任何聊天模型调用费用。

### RAG 的主要评估指标有哪些？

对于搜索，常用的衡量标准是 Recall@K，它检查正确的块是否出现在前 K 个结果中，以及平均倒数排名 (MRR)，它显示它与第一名的接近程度。对于答案，请测量回复与预期值匹配的频率，以及当文档无法回答时模型显示 `NOT_FOUND` 的频率。我们对 OpenRouter 的 215 个问题测试使用了全部四个问题。

### 我需要LLM法官来评估 RAG 吗？

如果你的测试问题有确切的答案，例如数字、代码或 `NOT_FOUND`，并且你记录了每个问题的黄金块，则不会。然后脚本可以对每个步骤进行评分。法官模型对于简单匹配无法评分的长答案非常有用，我们在 OpenRouter 博客上的 [LLM-as-a-judge](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/) 指南展示了如何设置该模型。

### RAG 评估数据集需要多少个问题？

我们对 OpenRouter 的测试使用了 215 个问题，其中每种硬类型有 10 到 30 个问题（错误代码、遗留页面、算术以及文档无法回答的问题）。这表明了哪些类型是困难的，但是模型之间一两个问题的差距太小，没有任何意义。

### 对于 RAG 管道来说，什么是好的 Recall@K？

目标是发送给模型的块数量接近 100%，因为模型无法回答它从未见过的黄金块的问题。在我们对 OpenRouter 的测试中，`qwen/qwen3-embedding-8b` 的 Recall@5 为 99.5%，这意味着它错过了 200 个可回答问题中的 1 个。因此，最好的得分是 215 分中的 214 分。DeepSeek V4.1 Flash 达到了这个分数，而其他两个模型则未能达到这个分数，因为它们错误地格式化了一些回复，例如在正确的数字后添加了 `NOT_FOUND`。

## 后续步骤

- [RAG 食谱](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag)，使用我们的嵌入和重新排序 API 构建完整的管道。
- [重新排名 API 参考](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request)，适用于添加重新排名步骤时的每个字段。
- [Embeddings API 参考](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request)，用于交换嵌入模型。
- [从生产流量构建黄金评估数据集](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/)，将真实的用户问题转化为测试集。
