---
vendor: openrouter
title: 如何评估 RAG Pipeline
original_title: How to Evaluate a RAG Pipeline
url: https://openrouter.ai/blog/tutorials/rag-evaluation
date: 2026-12-07
lang: zh
captured: 2026-12-07
extractor: readability-v1
translator: agent
status: translated
body_sha: 851e74b4da79
---

# 如何评测 RAG 流水线

OpenRouter ·12/7/2026

![如何评测 RAG 流水线](https://openrouter.ai/blog/images/rag-evaluation.png)![如何评测 RAG 流水线](https://openrouter.ai/blog/images/rag-evaluation-dark.png)

用户告诉你，你的 RAG bot 给出了错误答案，现在你得弄清原因。RAG 评测就是找出原因的方式。

RAG 流水线回答一个问题分两步。首先在你的文档中检索最可能包含答案的短段落。然后把这些段落交给语言模型，由它写出回复。错误的答案可能来自其中任何一步。检索可能漏掉了正确的段落，也可能模型手里有它却仍然答错了。只看最终答案，你无法判断是哪一种。

我们想知道每一步各该负多少责任，于是做了一个测试。我们为一个虚构的云厂商写了 100 页文档，提出了 215 个事先知道答案的问题，并让它们在 OpenRouter 上经过四个检索模型、四个 reranker 和三个 chat 模型。当模型基于我们的检索结果作答时，11 个错误答案中只有 3 个由检索造成。另外 8 个里，正确的段落已经摆在模型面前。

本指南展示如何在你自己的流水线上跑同样的测试，并附上我们 2026 年 11 月 19 日那次运行的数字。我们在一个 API key 后面提供 [embeddings](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request)、[reranking](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request) 和 chat 模型，并且[每个响应都会告诉你它花了多少](https://openrouter.ai/docs/guides/administration/usage-accounting)，因此你可以替换每一步的模型，同时比较准确率和成本。

## 要点速览

- 要找出是哪一步出了问题，就单独测试每一步，用你已经知道答案的问题。
- 检索在 97% 到 99.5% 的问题上把正确段落放进了前 5 条结果。它漏掉的每个问题都只提到了一个错误码。
- reranker 是第二个模型，会重新排序检索结果，它把正确段落放到第一位的比例是 97% 到 99%，高于原来的 86.5%。
- 大多数错误答案不是检索问题。当模型基于我们的检索结果作答时，11 个错误答案中有 8 个的 prompt 里已经带着正确段落，通常是因为模型回复的格式。
- Cohere 的 reranker 每个问题的成本是写出答案的 24 到 78 倍。`mongodb/rerank-3` 的成本低于一次 DeepSeek 或 Haiku 的作答。

## 什么是 RAG 评测？

RAG 评测意味着把 RAG 流水线的检索步骤和作答步骤分开测试。

像 [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) 这样的流行工具通常让第二个语言模型来给结果打分。例如，裁判模型判断检索到的段落是否相关（[context precision](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/)），或者判断答案是否紧扣给定的段落（[faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/)）。如果你的测试问题有精确答案，比如一个数字或一个错误码，你可以跳过裁判，用一小段脚本给所有结果打分。这就是本指南采用的方法。

![三阶段 RAG 评测流水线示意图，分别给检索召回、rerank 精度和最终答案正确率打分。](https://openrouter.ai/blog/images/rag-evaluation-pipeline.png)

## 如何构建 RAG 评测数据集？

在建立索引之前，RAG 流水线会把文档切成称为 chunk 的短段落。对每个测试问题，记下两样东西。第一是包含答案的 chunk 的 ID，我们称之为 gold chunk。第二是脚本可以校验的答案，比如一个数字、一个错误码，或者当文档不覆盖该问题时写 `NOT_FOUND`。如果你有生产日志，我们关于[从生产流量构建黄金评测集](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/)的指南展示了如何挑选真实问题来标注。

针对我们的测试，我们为一个有 30 项服务的虚构云厂商写了文档。每项服务有三页。一页列出它的限制和价格，一页给出概述，一页解释单个错误码。我们还加了 10 个较旧的页面，对应“legacy v1 plan，2025 年 3 月之前创建的账户”，每页给出某一项限制的过期值。一个模型根据我们制作的事实表写完了全部 100 页，脚本校验了每个事实都逐字出现。我们把页面切成 309 个段落大小的 chunk，每个 chunk 以其页面标题开头。

我们把 215 个问题写成五组。

- 140 个简单查找，比如“Vault Storage 接受的最大请求体是多少？”
- 10 个版本陷阱，其中旧的 legacy 页面给出不同的值。对于“如果我在 Atlas Compute 里删掉某个东西，要多久才会彻底消失？”，当前页面说 21 天，legacy 页面说 2 天。
- 30 个只提到错误码的错误码问题，比如“当我遇到 SA-7955 时，并发设置最高能调到多少？”答案是 128。
- 20 个需要从文档取一个数字再做点算术的问题，比如 250 GB 按每 GB $0.009 计的成本。答案是 2.25。
- 15 个文档无法回答的问题，比如服务 SLA 中承诺的正常运行时间。正确的回复是 `NOT_FOUND`。

文档是虚构的，数据集很小，而且每个测试我们只跑了一次。请把我们的分数当作方法的示例，而不是你自己的文档上应当期待的数字。

## 如何用 Recall@K 和 MRR 评测检索？

多数 RAG 流水线中的检索使用 embedding 模型。它把每个 chunk 和每个问题变成一串数字，使含义相近的文本得到相近的数字。检索返回数字与问题最接近的 chunk。要给这一步打分，就把每个问题都过一遍检索，记下 gold chunk 落在哪里。两个指标可以概括结果。

- Recall@K 是 gold chunk 出现在前 K 条结果中的问题占比。如果你的流水线给模型送 5 个 chunk，Recall@5 告诉你模型至少在多少个问题上有机会答对。
- 平均倒数排名（MRR）奖励把 gold chunk 放在靠前的位置。gold chunk 排第一得 1 分，第二得 0.5 分，第三得 0.33 分，依此类推。[MRR](https://en.wikipedia.org/wiki/Mean_reciprocal_rank) 是这些分数的平均值，MRR@10 把前 10 名之外的 chunk 记为 0。

我们用[我们所服务的 embedding 模型](https://openrouter.ai/models?output_modalities=embeddings)中的四个，把 chunk 和问题发到 `POST /api/v1/embeddings`。我们的[embedding 模型排行榜](https://openrouter.ai/rankings/embeddings)展示了开发者最常用的是哪些。下面的百分比是在 200 个有答案的问题上算的。

| Embedding 模型 | 维度 | Recall@1 | Recall@3 | Recall@5 | Recall@30 | MRR@10 | 错误码 Recall@1 | 错误码 Recall@5 | 成本（309 个 chunk + 215 个问题） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [openai/text-embedding-3-small](https://openrouter.ai/openai/text-embedding-3-small) | 1,536 | 89.0% | 97.5% | 99.5% | 100% | 0.932 | 28/30 | 29/30 | $0.00027 |
| [google/gemini-embedding-2](https://openrouter.ai/google/gemini-embedding-2) | 3,072 | 84.0% | 95.5% | 97.0% | 100% | 0.899 | 9/30 | 24/30 | $0.0027 |
| [qwen/qwen3-embedding-8b](https://openrouter.ai/qwen/qwen3-embedding-8b) | 4,096 | 86.5% | 98.0% | 99.5% | 100% | 0.919 | 25/30 | 29/30 | $0.00015 |
| [mongodb/voyage-4](https://openrouter.ai/mongodb/voyage-4) | 1,024 | 88.0% | 96.5% | 99.5% | 100% | 0.929 | 14/30 | 29/30 | $0.00084 |

每个模型都对每个查找、版本陷阱和算术问题在前 5 条里找到了 gold chunk。所有失误都发生在错误码问题上。这类问题对检索很难，因为问题与页面只共享那个错误码。每个 chunk 都以页面标题开头，所以 SA-7955 页面的四个 chunk 都包含这个码，但只有一个含有答案。用 `qwen/qwen3-embedding-8b` 时，那个 chunk 排在第 15 位，落在其他服务排障页面的相似段落之后。

版本陷阱也带来了麻烦。`qwen/qwen3-embedding-8b` 在 10 个中有 7 个把 legacy chunk 排在第一，压过了当前页面。每个模型对每个问题都在前 30 名内的某处包含 gold chunk，所以正确的 chunk 是能找到的。

## reranker 能改进 RAG 检索吗？

能，当检索在前 30 条结果中的某处找到了正确的 chunk，却没进你发给模型的前 5 条时。[reranker](https://openrouter.ai/blog/tutorials/reranking-rag/) 是第二个模型，会重新排序这些结果。embedding 模型分别把问题和每个 chunk 变成数字，而 reranker [把问题和单个 chunk 一起读](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html)并给出它们匹配程度的分数。这更慢，所以你在一个短名单上跑它，而不是在每个 chunk 上跑。

我们从 `qwen/qwen3-embedding-8b` 取每个问题的前 30 个 chunk，发到 `POST /api/v1/rerank`，使用[我们所服务的 rerank 模型](https://openrouter.ai/api/v1/models?output_modalities=rerank)中的四个。我们选那个 embedding 模型是因为它是四个里最便宜的，而它仍然在 5 个错误码问题和 7 个版本陷阱上把错误的 chunk 排在第一，这给 reranker 留出了发挥作用的空间。换成得分最好的 text-embedding-3-small，预期收益会更小。[rerank API](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request) 有几条规则值得了解。

- 你必须发送 `model`、`query`，以及 `documents` 里至少一个条目。空列表会返回 HTTP 400，错误为 `Too small: expected array to have >=1 items`。
- 可选的 `top_n` 限制返回多少条结果，必须至少为 1。发送 `top_n: 0` 会返回 HTTP 400，错误为 `Too small: expected number to be >=1`。
- 响应按 `relevance_score` 排序列出 chunk，并包含 `usage`，例如来自 `cohere/rerank-4-fast` 的 `"usage":{"search_units":1,"cost":0.002}`。

| Reranker | Recall@1 | Recall@3 | MRR@10 | 错误码 Recall@1 | legacy chunk 排第一的版本陷阱 | 每请求成本（30 个 chunk） | p50 延迟 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 无（embedding 排序） | 86.5% | 98.0% | 0.919 | 25/30 | 7/10 | 无 | 无 |
| [cohere/rerank-4-fast](https://openrouter.ai/cohere/rerank-4-fast) | 98.5% | 100% | 0.993 | 30/30 | 3/10 | $0.0020 | 1,608 ms |
| [cohere/rerank-4-pro](https://openrouter.ai/cohere/rerank-4-pro) | 98.5% | 100% | 0.993 | 30/30 | 3/10 | $0.0025 | 1,789 ms |
| [mongodb/rerank-3](https://openrouter.ai/mongodb/rerank-3) | 99.0% | 100% | 0.995 | 30/30 | 2/10 | $0.000061 | 1,501 ms |
| [qwen/qwen3-reranker-8b](https://openrouter.ai/qwen/qwen3-reranker-8b) | 97.0% | 100% | 0.985 | 30/30 | 5/10 | $0.00070 | 1,859 ms |

四个 reranker 都让 gold chunk 在全部 200 个可回答问题中进入前 3，并在全部 30 个错误码问题中排第一。它们把 legacy chunk 排在第一的次数也比检索少，尽管 `qwen/qwen3-reranker-8b` 在 10 个版本陷阱中仍有 5 个如此。四个 reranker 之间的差距最多四个问题，近到无法分出高下。速度是在每个 reranker 30 次请求、逐个请求的条件下测的，用的机器上连一个很小的 embedding 请求都要一秒以上。延迟列用于 reranker 之间互相比较，不代表你会看到的速度。

下面的函数在你自己的测试集上给 reranker 打分。`test_set` 的每一行包含一个问题、你的检索以 `(chunk_id, text)` 对形式返回的 chunk，以及 gold chunk 的 ID。在我们 30 个错误码问题上，它打印出 rerank 前 Recall@1 为 83.3%、rerank 后为 100%，花费 $0.06。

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

## 如何评测生成的答案？

用严格的指令把前几条 chunk 发给你的 chat 模型，把它的回复与期望答案比较。然后重跑同样的问题，但这次确保 gold chunk 在 prompt 里，与另外 4 个检索到的 chunk 并列。我们称之为 oracle context。如果模型即使在 oracle context 下也答错某个问题，错就在模型，因为答案就摆在它面前。对于脚本无法打分的长篇自由回答，见我们关于[用 LLM 做裁判](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/)的指南。

我们测试了来自[排行榜](https://openrouter.ai/rankings)的三个热门 [chat 模型](https://openrouter.ai/blog/tutorials/choose-best-ai-model/)：[`deepseek/deepseek-v4.1-flash`](https://openrouter.ai/deepseek/deepseek-v4.1-flash)、[`openai/gpt-6-luna`](https://openrouter.ai/openai/gpt-6-luna) 和 [`anthropic/claude-haiku-5.5`](https://openrouter.ai/anthropic/claude-haiku-5.5)。我们告诉每个模型只依据这些段落作答、只回复数值及其单位，并在段落中没有答案时回复 `NOT_FOUND`。对 200 个可回答问题，只有给出期望值、没有说 `NOT_FOUND`，且对版本陷阱没有同时给出 legacy 值，才算回复正确。对 15 个不可回答的问题，只有回复了 `NOT_FOUND` 才算正确。

| 上下文 | deepseek/deepseek-v4.1-flash | openai/gpt-6-luna | anthropic/claude-haiku-5.5 |
| --- | --- | --- | --- |
| embedding 的前 5 | 214/215 | 213/215 | 212/215 |
| `qwen/qwen3-reranker-8b` 之后的前 5 | 214/215 | 212/215 | 214/215 |
| Oracle（gold chunk 加 4 个检索结果） | 215/215 | 212/215 | 213/215 |

三个模型都对文档无法回答的全部 15 个问题回复了 `NOT_FOUND`。其他错误大多与模型如何回复有关。

- `openai/gpt-6-luna` 有六次给出正确的数字后又加了 `NOT_FOUND`，比如“48 NOT_FOUND”。六次都是并发上限，它们没有单位。它还有一次给出了 legacy 值。
- `anthropic/claude-haiku-5.5` 有五次给出了两个值，并按套餐标注，比如“3 days (2 days on the legacy v1 plan)”。这发生在三个不同的版本陷阱问题上。我们要求只给一个值，所以把这些标为错误。如果你把它们算作正确，Haiku 的分数是 214、215 和 215。
- `deepseek/deepseek-v4.1-flash` 有一次在答案就在其段落中时回复了 `NOT_FOUND`。

## 如何找出是哪一阶段在失败？

对每个错误答案，先把不可回答的问题分出来：如果文档不含答案，模型却编了一个而不是弃答，那永远是生成失败（没有 gold chunk 可检索）。对可回答的问题，检查 gold chunk 是否在你发给模型的 chunk 之中。如果缺失，是检索或 reranker 失败。如果在，是模型失败。在我们的运行中，三个模型都对全部 15 个不可回答的问题干净地弃答，因此下面分解中的每个错误都来自可回答的问题。

![分解图，把可回答问题的 RAG 评测失败归因于检索漏检、rerank 掉出和生成错误（不可回答的弃答失败单独统计）。](https://openrouter.ai/blog/images/rag-evaluation-failure-attribution.png)

错误答案是这样分布的。前三列数字覆盖使用我们检索结果的六次运行，含 reranker 和不含 reranker。最后一列覆盖三次 oracle 运行，我们有意把 gold chunk 放进 prompt，所以那里的每个错误都是模型的。

| 模型 | 错误答案（检索结果） | gold chunk 缺失（检索） | gold chunk 存在（生成） | 错误答案（oracle，全为生成） |
| --- | --- | --- | --- | --- |
| deepseek/deepseek-v4.1-flash | 2 | 1 | 1 | 0 |
| openai/gpt-6-luna | 5 | 1 | 4 | 3 |
| anthropic/claude-haiku-5.5 | 4 | 1 | 3 | 2 |
| 总计 | 11 | 3 | 8 | 5 |

三个检索失败都是同一个问题 SA-7955，出现在不含 reranker 的那次运行里。每个模型都回复了 `NOT_FOUND`，因为带答案的 chunk 在检索结果中排第 15。只看最终答案，你会以为文档没有覆盖它。加上 reranker 后，三个模型都修好了。

在那六次运行中，另外 8 个错误发生时答案就在 prompt 里，其中 6 个是格式问题，不是读错。oracle 运行又多了 5 个，全是格式问题。所以对这个测试集来说，下一步要改的是给模型的指令。例如，它应当说明当某个值没有单位、或两个套餐给出不同值时该回复什么。

用 [RAG cookbook](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag) 在你自己的文档上跑同样的三项分数。

## RAG 流水线每个阶段的成本是多少？

用 Cohere 的 reranker 时，rerank 是最贵的一步，成本是写出答案的 24 到 78 倍。表中累加了每个响应的 `usage.cost`。[Rerank 4 Fast](https://openrouter.ai/cohere/rerank-4-fast) 按检索次数计价，因此我们每个请求的成本相同，而 [Qwen3 Reranker 8B](https://openrouter.ai/qwen/qwen3-reranker-8b) 按它读取的文本量计价。

| 阶段 | 模型 | 每问题成本 |
| --- | --- | --- |
| Embed 问题 | qwen/qwen3-embedding-8b | $0.00000017 |
| Rerank 30 个 chunk | mongodb/rerank-3 | $0.000061 |
| Rerank 30 个 chunk | cohere/rerank-4-fast | $0.0020 |
| Rerank 30 个 chunk | cohere/rerank-4-pro | $0.0025 |
| Rerank 30 个 chunk | qwen/qwen3-reranker-8b | $0.00070 |
| 基于 5 个 chunk 作答 | openai/gpt-6-luna | $0.000032 |
| 基于 5 个 chunk 作答 | anthropic/claude-haiku-5.5 | $0.000070 to $0.000073 |
| 基于 5 个 chunk 作答 | deepseek/deepseek-v4.1-flash | $0.000074 to $0.000082 |

`mongodb/rerank-3` 的成本低于一次 DeepSeek 或 Haiku 的作答，约为一次 GPT-6 Luna 作答的两倍。本指南中的所有内容，包括撰写测试文档，花费不到 $2。

## 常见问题

### 什么是 RAG 测试？

RAG 测试意味着在每次改动你的 chunking、embedding 模型、reranker 或 prompt 之后，把同样的问题跑一遍流水线。你可以在 OpenRouter 上用我们的 embeddings 和 rerank API 测试检索侧的改动，而不必为任何 chat 模型调用付费。

### RAG 评测的主要指标有哪些？

对检索而言，常用的度量是 Recall@K，检查正确的 chunk 是否出现在前 K 条结果中，以及平均倒数排名（MRR），显示它离第一名有多近。对答案而言，度量回复与期望值匹配的频率，以及文档无法回答时模型说 `NOT_FOUND` 的频率。我们在 OpenRouter 上的 215 问题测试用到了全部四项。

### 评测 RAG 需要 LLM 裁判吗？

如果你的测试问题有精确答案，比如数字、错误码或 `NOT_FOUND`，并且你为每个问题记录了 gold chunk，就不需要。脚本就能给每一步打分。对于简单匹配无法打分的长篇答案，裁判模型很有用，我们 OpenRouter 博客上关于 [LLM-as-a-judge](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/) 的指南展示了如何搭建一个。

### RAG 评测数据集需要多少问题？

我们在 OpenRouter 上的测试用了 215 个问题，每种困难类型（错误码、legacy 页面、算术，以及文档无法回答的问题）各 10 到 30 个。这足以显示哪些类型困难，但模型之间一两个问题的差距太小，说明不了什么。

### RAG 流水线什么样的 Recall@K 算好？

以你发给模型的 chunk 数量为 K，让 Recall@K 接近 100%，因为模型无法回答一个它从未见过 gold chunk 的问题。在我们 OpenRouter 的测试中，`qwen/qwen3-embedding-8b` 的 Recall@5 为 99.5%，意味着它在 200 个可回答问题上漏了 1 个。因此可能拿到的最高分是 215 中的 214。DeepSeek V4.1 Flash 达到了它，另外两个模型因把某些回复格式化错了而没达到，例如在正确的数字后加了 `NOT_FOUND`。

## 下一步

- [RAG cookbook](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag)，用我们的 embeddings 和 rerank API 搭建完整流水线。
- [Rerank API 参考](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request)，加入 rerank 步骤时查看每个字段。
- [Embeddings API 参考](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request)，用于更换 embedding 模型。
- [从生产流量构建黄金评测集](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/)，把真实用户问题变成测试集。
