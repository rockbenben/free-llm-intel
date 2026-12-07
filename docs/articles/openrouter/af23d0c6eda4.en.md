---
vendor: openrouter
title: How to Evaluate a RAG Pipeline
original_title: How to Evaluate a RAG Pipeline
url: https://openrouter.ai/blog/tutorials/rag-evaluation
date: 2026-12-07
lang: en
captured: 2026-12-07
extractor: readability-v1
status: ok
body_sha: ca6f845e299b
---

# How to Evaluate a RAG Pipeline

OpenRouter ·12/7/2026

![How to Evaluate a RAG Pipeline](https://openrouter.ai/blog/images/rag-evaluation.png)![How to Evaluate a RAG Pipeline](https://openrouter.ai/blog/images/rag-evaluation-dark.png)

A user tells you your RAG bot gave a wrong answer, and now you have to work out why. RAG evaluation is how you find out.

A RAG pipeline answers a question in two steps. First it searches your documents for the short passages most likely to hold the answer. Then it hands those passages to a language model, which writes the reply. A wrong answer can come from either step. The search might have missed the right passage, or the model might have had it and still got the answer wrong. The final answer alone does not tell you which.

We wanted to know how often each step is to blame, so we built a test. We wrote 100 pages of documentation for a made-up cloud provider, asked 215 questions whose answers we knew in advance, and ran them through four search models, four rerankers, and three chat models on OpenRouter. When the models answered from our search results, search caused only 3 of the 11 wrong answers. In the other 8, the model already had the right passage in front of it.

This guide shows how to run the same test on your own pipeline, with the numbers from our run on November 19, 2026. We serve [embeddings](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request), [reranking](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request), and chat models behind one API key, and [every response tells you what it cost](https://openrouter.ai/docs/guides/administration/usage-accounting), so you can swap the model at each step and compare both accuracy and cost.

## Tl;dr

- To find out which step broke, test each step on its own, using questions whose answers you already know.
- Search put the right passage in its top 5 results for 97% to 99.5% of questions. Every question it missed named only an error code.
- A reranker, a second model that re-sorts the search results, put the right passage in first place for 97% to 99% of questions, up from 86.5%.
- Most wrong answers were not search problems. When the models answered from our search results, 8 of 11 wrong answers came with the right passage in the prompt, usually because of how the model formatted its reply.
- The Cohere rerankers cost 24 to 78 times more per question than writing the answer. `mongodb/rerank-3` cost less than a DeepSeek or Haiku answer.

## What is RAG evaluation?

RAG evaluation means testing the search step and the answer step of a RAG pipeline separately.

Popular tools such as [Ragas](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) usually do this by asking a second language model to grade the results. For example, the judge model decides whether a retrieved passage is relevant ([context precision](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/)) or whether an answer sticks to the passages it was given ([faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/)). If your test questions have exact answers, such as a number or an error code, you can skip the judge and grade everything with a short script. That is the approach in this guide.

![Diagram of a three-stage RAG evaluation pipeline scoring retrieval recall, reranking precision, and final answer accuracy.](https://openrouter.ai/blog/images/rag-evaluation-pipeline.png)

## How do you build a RAG evaluation dataset?

Before indexing, a RAG pipeline splits your documents into short passages called chunks. For each test question, write down two things. The first is the ID of the chunk that holds the answer, which we call the gold chunk. The second is an answer a script can check, such as a number, an error code, or `NOT_FOUND` when the docs do not cover the question. If you have production logs, our guide to [building a golden eval dataset from production traffic](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/) shows how to pick real questions to label.

For our test, we wrote documentation for a fictional cloud provider with 30 services. Each service has three pages. One lists its limits and prices, one gives an overview, and one explains a single error code. We added 10 older pages for a “legacy v1 plan, accounts created before March 2025,” each giving an out-of-date value for one limit. A model wrote all 100 pages from fact sheets we made, and a script checked that every fact appeared word for word. We split the pages into 309 paragraph-sized chunks, and each chunk starts with its page title.

We wrote 215 questions in five groups.

- 140 simple lookups, such as “What is the biggest request body Vault Storage will accept?”
- 10 version traps, where an old legacy page gives a different value. For “If I delete something in Atlas Compute, how long until it is gone for good?”, the current page says 21 days and the legacy page says 2 days.
- 30 error-code questions that name only the code, such as “What is the highest value I can raise the concurrency setting to when I hit SA-7955?” The answer is 128.
- 20 questions that need a number from the docs plus some arithmetic, such as the cost of 250 GB at $0.009 per GB. The answer is 2.25.
- 15 questions the docs cannot answer, such as the uptime promised in the service’s SLA. The right reply is `NOT_FOUND`.

The documents are made up, the set is small, and we ran each test once. Treat our scores as an example of the method, not as numbers to expect on your own documents.

## How do you evaluate retrieval with Recall@K and MRR?

Search in most RAG pipelines uses an embedding model. It turns each chunk and each question into a list of numbers, so that texts with similar meaning get similar numbers. The search returns the chunks whose numbers are closest to the question’s. To score this step, run every question through the search and note where the gold chunk lands. Two measures summarize the results.

- Recall@K is the share of questions where the gold chunk appears in the top K results. If your pipeline sends the model 5 chunks, Recall@5 tells you how many questions the model even has a chance to answer.
- Mean reciprocal rank, or MRR, rewards putting the gold chunk near the top. A gold chunk in first place scores 1, second place scores 0.5, third scores 0.33, and so on. [MRR](https://en.wikipedia.org/wiki/Mean_reciprocal_rank) is the average of those scores, and MRR@10 counts a chunk outside the top 10 as 0.

We sent the chunks and questions to `POST /api/v1/embeddings` using four of the [embedding models we serve](https://openrouter.ai/models?output_modalities=embeddings). Our [embedding model rankings](https://openrouter.ai/rankings/embeddings) show which ones developers use most. The percentages below are out of the 200 questions that have an answer.

| Embedding model | Dimensions | Recall@1 | Recall@3 | Recall@5 | Recall@30 | MRR@10 | Error-code Recall@1 | Error-code Recall@5 | Cost (309 chunks + 215 questions) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [openai/text-embedding-3-small](https://openrouter.ai/openai/text-embedding-3-small) | 1,536 | 89.0% | 97.5% | 99.5% | 100% | 0.932 | 28/30 | 29/30 | $0.00027 |
| [google/gemini-embedding-2](https://openrouter.ai/google/gemini-embedding-2) | 3,072 | 84.0% | 95.5% | 97.0% | 100% | 0.899 | 9/30 | 24/30 | $0.0027 |
| [qwen/qwen3-embedding-8b](https://openrouter.ai/qwen/qwen3-embedding-8b) | 4,096 | 86.5% | 98.0% | 99.5% | 100% | 0.919 | 25/30 | 29/30 | $0.00015 |
| [mongodb/voyage-4](https://openrouter.ai/mongodb/voyage-4) | 1,024 | 88.0% | 96.5% | 99.5% | 100% | 0.929 | 14/30 | 29/30 | $0.00084 |

Every model found the gold chunk in its top 5 for every lookup, version trap, and arithmetic question. All the misses were error-code questions. These are hard for search because the question shares only the code with the page. Every chunk starts with its page title, so all four chunks of the SA-7955 page contain the code, but only one holds the answer. With `qwen/qwen3-embedding-8b`, that chunk came 15th, behind similar paragraphs from other services’ troubleshooting pages.

Version traps also caused trouble. `qwen/qwen3-embedding-8b` ranked a legacy chunk first, above the current page, for 7 of the 10. Every model had the gold chunk somewhere in its top 30 for every question, so the right chunk was there to be found.

## Does a reranker improve RAG retrieval?

Yes, when search finds the right chunk somewhere in its top 30 results but not in the top 5 you send to the model. [A reranker](https://openrouter.ai/blog/tutorials/reranking-rag/) is a second model that re-sorts those results. An embedding model turns the question and each chunk into numbers separately, while a reranker [reads the question and one chunk together](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) and scores how well they match. That is slower, so you run it on a short list rather than on every chunk.

We took the top 30 chunks for each question from `qwen/qwen3-embedding-8b` and sent them to `POST /api/v1/rerank`, using four of the [rerank models we serve](https://openrouter.ai/api/v1/models?output_modalities=rerank). We picked that embedding model because it was the cheapest of the four, and it still ranked the wrong chunk first for 5 error-code questions and 7 version traps, which left room for a reranker to help. With text-embedding-3-small, which scored best, expect smaller gains. The [rerank API](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request) has a few rules worth knowing.

- You must send `model`, `query`, and at least one item in `documents`. An empty list returns HTTP 400 with `Too small: expected array to have >=1 items`.
- The optional `top_n`, which limits how many results come back, must be at least 1. Sending `top_n: 0` returns HTTP 400 with `Too small: expected number to be >=1`.
- The response lists the chunks sorted by `relevance_score` and includes `usage`, such as `"usage":{"search_units":1,"cost":0.002}` from `cohere/rerank-4-fast`.

| Reranker | Recall@1 | Recall@3 | MRR@10 | Error-code Recall@1 | Version traps with legacy chunk first | Cost per request (30 chunks) | p50 latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| None (embedding order) | 86.5% | 98.0% | 0.919 | 25/30 | 7/10 | none | none |
| [cohere/rerank-4-fast](https://openrouter.ai/cohere/rerank-4-fast) | 98.5% | 100% | 0.993 | 30/30 | 3/10 | $0.0020 | 1,608 ms |
| [cohere/rerank-4-pro](https://openrouter.ai/cohere/rerank-4-pro) | 98.5% | 100% | 0.993 | 30/30 | 3/10 | $0.0025 | 1,789 ms |
| [mongodb/rerank-3](https://openrouter.ai/mongodb/rerank-3) | 99.0% | 100% | 0.995 | 30/30 | 2/10 | $0.000061 | 1,501 ms |
| [qwen/qwen3-reranker-8b](https://openrouter.ai/qwen/qwen3-reranker-8b) | 97.0% | 100% | 0.985 | 30/30 | 5/10 | $0.00070 | 1,859 ms |

All four rerankers put the gold chunk in the top 3 for all 200 answerable questions, and in first place for all 30 error-code questions. They also ranked legacy chunks first less often than search did, although `qwen/qwen3-reranker-8b` still did so for 5 of the 10 version traps. The four rerankers were at most four questions apart, which is too close to call. We measured speed over 30 requests per reranker, one at a time, from a machine where even a tiny embedding request took over a second. Use the latency column to compare the rerankers with each other, not as the speed you will see.

The function below scores a reranker on your own test set. Each row in `test_set` holds a question, the chunks your search returned as `(chunk_id, text)` pairs, and the gold chunk IDs. On our 30 error-code questions it printed a Recall@1 of 83.3% before reranking and 100% after, for $0.06.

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

## How do you evaluate the generated answer?

Send the top chunks to your chat model with a strict instruction, and compare its reply with the expected answer. Then run the same questions again, but this time make sure the gold chunk is in the prompt, alongside 4 other retrieved chunks. We call this the oracle context. If the model gets a question wrong even with the oracle context, the fault is the model’s, because the answer was right in front of it. For long free-form answers that a script cannot grade, see our guide to [using an LLM as a judge](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/).

We tested three popular [chat models](https://openrouter.ai/blog/tutorials/choose-best-ai-model/) from our [rankings](https://openrouter.ai/rankings), [`deepseek/deepseek-v4.1-flash`](https://openrouter.ai/deepseek/deepseek-v4.1-flash), [`openai/gpt-6-luna`](https://openrouter.ai/openai/gpt-6-luna), and [`anthropic/claude-haiku-5.5`](https://openrouter.ai/anthropic/claude-haiku-5.5). We told each model to answer only from the passages, to reply with just the value and its unit, and to reply `NOT_FOUND` if the passages did not have the answer. For the 200 answerable questions, a reply counted as correct only if it gave the expected value, did not say `NOT_FOUND`, and, for version traps, did not also give the legacy value. For the 15 unanswerable questions, a reply counted as correct only if it replied `NOT_FOUND`.

| Context | deepseek/deepseek-v4.1-flash | openai/gpt-6-luna | anthropic/claude-haiku-5.5 |
| --- | --- | --- | --- |
| Top 5 from embeddings | 214/215 | 213/215 | 212/215 |
| Top 5 after `qwen/qwen3-reranker-8b` | 214/215 | 212/215 | 214/215 |
| Oracle (gold chunk plus 4 retrieved) | 215/215 | 212/215 | 213/215 |

All three models replied `NOT_FOUND` to all 15 questions the docs could not answer. The other mistakes were mostly about how the models replied.

- `openai/gpt-6-luna` six times gave the right number and then added `NOT_FOUND`, as in “48 NOT_FOUND.” All six were concurrency limits, which have no unit. It also gave the legacy value once.
- `anthropic/claude-haiku-5.5` five times gave both values, labeled by plan, as in “3 days (2 days on the legacy v1 plan).” That happened on three different version-trap questions. We had asked for one value, so we marked these wrong. If you count them as right, Haiku scores 214, 215, and 215.
- `deepseek/deepseek-v4.1-flash` once replied `NOT_FOUND` when the answer was in its passages.

## How do you find which stage is failing?

For each wrong answer, separate unanswerable questions first: if the docs don’t contain the answer and the model invents one instead of abstaining, that is always a generation failure (there is no gold chunk to retrieve). For answerable questions, check whether the gold chunk was among the chunks you sent to the model. If it was missing, the search or the reranker failed. If it was there, the model failed. In our runs, all three models abstained cleanly on all 15 unanswerable questions, so every error in the breakdown below came from answerable questions.

![Breakdown chart attributing answerable-question RAG evaluation failures across retrieval misses, rerank drops, and generation errors (unanswerable abstention failures are tracked separately).](https://openrouter.ai/blog/images/rag-evaluation-failure-attribution.png)

Here is how the wrong answers split. The first three number columns cover the six runs that used our search results, with and without a reranker. The last column covers the three oracle runs, where we put the gold chunk in the prompt on purpose, so every mistake there is the model’s.

| Model | Wrong answers (search results) | Gold chunk missing (retrieval) | Gold chunk present (generation) | Wrong answers (oracle, all generation) |
| --- | --- | --- | --- | --- |
| deepseek/deepseek-v4.1-flash | 2 | 1 | 1 | 0 |
| openai/gpt-6-luna | 5 | 1 | 4 | 3 |
| anthropic/claude-haiku-5.5 | 4 | 1 | 3 | 2 |
| Total | 11 | 3 | 8 | 5 |

The three search failures were all the same question, SA-7955, in the run without a reranker. Each model replied `NOT_FOUND`, because the chunk with the answer was 15th in the search results. Looking only at the final answer, you would think the docs did not cover it. Adding a reranker fixed it for all three models.

In those six runs, the other 8 mistakes happened with the answer in the prompt, and 6 of them were formatting problems, not misreadings. The oracle runs added 5 more, all formatting problems. So for this test set, the next fix is the instruction to the model. For example, it should say what to reply when a value has no unit, or when two plans give different values.

Run the same three scores on your own documents with the [RAG cookbook](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag).

## What does each stage of a RAG pipeline cost?

With a Cohere reranker, reranking was the most expensive step, at 24 to 78 times the cost of writing the answer. The table adds up `usage.cost` from every response. [Rerank 4 Fast](https://openrouter.ai/cohere/rerank-4-fast) is priced per search, so each of our requests cost the same, while [Qwen3 Reranker 8B](https://openrouter.ai/qwen/qwen3-reranker-8b) is priced by the amount of text it reads.

| Stage | Model | Cost per question |
| --- | --- | --- |
| Embed the question | qwen/qwen3-embedding-8b | $0.00000017 |
| Rerank 30 chunks | mongodb/rerank-3 | $0.000061 |
| Rerank 30 chunks | cohere/rerank-4-fast | $0.0020 |
| Rerank 30 chunks | cohere/rerank-4-pro | $0.0025 |
| Rerank 30 chunks | qwen/qwen3-reranker-8b | $0.00070 |
| Answer from 5 chunks | openai/gpt-6-luna | $0.000032 |
| Answer from 5 chunks | anthropic/claude-haiku-5.5 | $0.000070 to $0.000073 |
| Answer from 5 chunks | deepseek/deepseek-v4.1-flash | $0.000074 to $0.000082 |

`mongodb/rerank-3` cost less than an answer from DeepSeek or Haiku, and about twice as much as an answer from GPT-6 Luna. Everything in this guide, including writing the test documents, cost under $2.

## Frequently asked questions

### What is RAG testing?

RAG testing means running the same questions through your pipeline after every change to your chunking, embedding model, reranker, or prompt. You can test search changes with our embeddings and rerank APIs on OpenRouter without paying for any chat model calls.

### What are the main RAG evaluation metrics?

For search, the usual measures are Recall@K, which checks whether the right chunk appears in the top K results, and mean reciprocal rank (MRR), which shows how close to first place it is. For answers, measure how often the reply matches the expected value, and how often the model says `NOT_FOUND` when the docs cannot answer. Our 215-question test on OpenRouter used all four.

### Do I need an LLM judge to evaluate RAG?

Not if your test questions have exact answers, such as numbers, codes, or `NOT_FOUND`, and you record the gold chunk for each one. A script can then grade every step. A judge model is useful for long answers that simple matching cannot grade, and our guide to [LLM-as-a-judge](https://openrouter.ai/blog/tutorials/llm-as-a-judge-evaluate-ai-agents/) on the OpenRouter blog shows how to set one up.

### How many questions does a RAG evaluation dataset need?

Our test on OpenRouter used 215 questions, with 10 to 30 for each hard type (error codes, legacy pages, arithmetic, and questions the docs cannot answer). That showed which types were hard, but a gap of one or two questions between models is too small to mean anything.

### What is a good Recall@K for a RAG pipeline?

Aim for close to 100% at the number of chunks you send the model, because the model cannot answer a question whose gold chunk it never sees. In our test on OpenRouter, `qwen/qwen3-embedding-8b` had a Recall@5 of 99.5%, which means it missed 1 of 200 answerable questions. So the best possible score was 214 of 215. DeepSeek V4.1 Flash reached it, and the other two models fell short because they formatted some replies wrongly, for example by adding `NOT_FOUND` after a correct number.

## Next steps

- [RAG cookbook](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/rag), to build the full pipeline with our embeddings and rerank APIs.
- [Rerank API reference](https://openrouter.ai/docs/api/api-reference/rerank/submit-a-rerank-request), for every field when you add a rerank step.
- [Embeddings API reference](https://openrouter.ai/docs/api/api-reference/embeddings/submit-an-embedding-request), for swapping embedding models.
- [Building a golden eval dataset from production traffic](https://openrouter.ai/blog/tutorials/building-a-golden-eval-dataset-from-production-traffic/), to turn real user questions into a test set.
