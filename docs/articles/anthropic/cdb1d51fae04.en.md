---
vendor: anthropic
title: Introducing Claude Haiku 5.5
original_title:
url: https://www.anthropic.com/claude-haiku-5-5
date: 2026-10-07
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: 12e01b7cb2a1
---

October 7, 2026

# Claude Haiku 5.5

Introducing Claude Haiku 5.5: the cheapest, fastest, and most capable small model we’ve ever released.

Claude Haiku 5.5 is designed for high-volume, cost-sensitive tasks. It reliably handles quick and repetitive workloads (like summaries, compactions, database queries, and classification requests). It pairs well with Opus 5.5 and Sonnet 5.5 as a subagent on coding work. And, since it’s also our fastest model to date, it works especially well for speed-sensitive tasks like live customer support and browser use.[1](https://www.anthropic.com/claude-haiku-5-5#footnote-1)

Haiku 5.5 is available at a much lower price than Haiku 4.5. On average, it now costs around 75% less to run.[2](https://www.anthropic.com/claude-haiku-5-5#footnote-2)

Along with this launch, we’re making improvements to the value of our model range. We’re halving the price of Claude Sonnet 5.5’s cache reads, which means Sonnet 5.5 now runs around 20% cheaper on most agentic work. And we’re introducing a new monthly API credit for our Claude Max, Ultra, and Team subscribers, designed to support our users in building new agents and applications that run on the Claude Platform.

## Performance

Here’s how Claude Haiku 5.5 performs across a range of benchmarks:

|  | Haiku 5.5 | Haiku 4.5 | GPT-6 Luna | Sonnet 5.5 (For reference) |
| --- | --- | --- | --- | --- |
| Knowledge work — GDPval-AA v2.1 | 1620 | 735 | 1437 | 1840 |
| Knowledge work — AA-Briefcase v1.1 | 1578 | 614 | 1336 | 1824 |
| Computer use — OSWorld 2.1 | 72.4% (Offline subset) | 15.7% (Offline subset) | 48.9% (Offline subset) | 83.9% (Offline subset) |
| Multidisciplinary reasoning — Humanity’s Last Exam | 45.9% (no tools) | 10.2% (no tools) | — | 56.9% (no tools) |
| Multidisciplinary reasoning — Humanity’s Last Exam | 57.4% (with tools) | 18.7% (with tools) | — | 64.5% (with tools) |
| Agentic coding — Terminal-Bench 4.0 | 39.2% | 0.0% | 16.4% | 70.6% |
| Agentic coding — FrontierCode 1.1 (Main) | 46.4% | — | 42.4% | 52.1% (Xhigh) |
| Visual reasoning — Chartography | 46.4% (no tools) | 6.4% (no tools) | 29.1% (no tools) | 61.6% (no tools) |

For details on how we run our evaluations, see the [Haiku 5.5 System Card](https://www.anthropic.com/claude-haiku-5-5-system-card).

Haiku 5.5 is our first Haiku-class model to come with an adjustable effort setting. This means that, as with our other models, users can decide whether to optimize for cost or intelligence. The charts below show how Haiku 5.5 performs on three benchmarks at each effort setting:

OSWorld 2.1 (offline subset) — Accuracy vs. cost

| Model | Effort | Cost per attempt (USD, log scale) | Partial-credit score (%) |
| --- | --- | --- | --- |
| Haiku 5.5 | Low | 0.0695 | 42.0 |
| Haiku 5.5 | Med | 0.1257 | 53.3 |
| Haiku 5.5 | High | 0.1827 | 61.3 |
| Haiku 5.5 | Xhigh | 0.2792 | 67.6 |
| Haiku 5.5 | Max | 0.6111 | 72.4 |
| Haiku 4.5 | Max | 1.45 | 15.7 |
| Sonnet 5.5 | Low | 0.6811 | 57.9 |
| Sonnet 5.5 | Med | 0.9327 | 66.0 |
| Sonnet 5.5 | High | 1.3842 | 73.2 |
| Sonnet 5.5 | Xhigh | 2.223 | 81.1 |
| Sonnet 5.5 | Max | 5.7328 | 83.9 |
| GPT-6 Luna | Low | 0.038 | 19.2 |
| GPT-6 Luna | Med | 0.1261 | 37.5 |
| GPT-6 Luna | High | 0.1435 | 42.3 |
| GPT-6 Luna | Xhigh | 0.1672 | 44.8 |
| GPT-6 Luna | Max | 0.205 | 48.9 |

OSWorld 2.1 measures how well agents can operate a real computer to finish long, multi-step tasks.

GDPval-AA v2.1 — Accuracy vs. cost

| Model | Effort | Cost per task (USD, log scale) | Elo, as reported |
| --- | --- | --- | --- |
| Haiku 5.5 | Low | 0.01167 | 1125 |
| Haiku 5.5 | Med | 0.03042 | 1277 |
| Haiku 5.5 | High | 0.08938 | 1420 |
| Haiku 5.5 | Xhigh | 0.26725 | 1513 |
| Haiku 5.5 | Max | 0.86593 | 1620 |
| Haiku 4.5 | Max | 0.24 | 735 |
| Sonnet 5.5 | Low | 0.2235 | 1179 |
| Sonnet 5.5 | Med | 0.2693 | 1324 |
| Sonnet 5.5 | High | 0.618 | 1551 |
| Sonnet 5.5 | Xhigh | 1.8834 | 1731 |
| Sonnet 5.5 | Max | 6.7776 | 1840 |
| GPT-6 Luna | Low | 0.0038 | 1036 |
| GPT-6 Luna | Med | 0.02 | 1262 |
| GPT-6 Luna | High | 0.03 | 1344 |
| GPT-6 Luna | Xhigh | 0.05 | 1364 |
| GPT-6 Luna | Max | 0.09 | 1437 |

Artificial Analysis’s GDPval-AA v2.1 evaluates agents on real-world professional work across 44 occupations.

Humanity’s Last Exam (no tools) — Accuracy vs. cost

| Model | Effort | Cost per attempt (USD, log scale) | Score (%) |
| --- | --- | --- | --- |
| Haiku 5.5 | Low | 0.00334 | 30.9 |
| Haiku 5.5 | Med | 0.00693 | 35.5 |
| Haiku 5.5 | High | 0.02043 | 39.7 |
| Haiku 5.5 | Xhigh | 0.06452 | 44.1 |
| Haiku 5.5 | Max | 0.21367 | 45.9 |
| Haiku 4.5 | Max | 0.09348 | 10.2 |
| Sonnet 5.5 | Low | 0.02879 | 41.4 |
| Sonnet 5.5 | Med | 0.03326 | 43.2 |
| Sonnet 5.5 | High | 0.07677 | 47.9 |
| Sonnet 5.5 | Xhigh | 0.20138 | 53.0 |
| Sonnet 5.5 | Max | 0.89469 | 56.9 |

Humanity’s Last Exam (HLE) is a test of expert-level academic knowledge and reasoning.

In early testing, our customers reported results consistent with the performance and cost improvements shown above. Here’s what they told us about the new model:

![Asana logo](https://assets.claude.com/7a7312842cf2ca53fb2b7346c08cca01df107834.svg)

> We’re very impressed with Claude Haiku 5.5, particularly its speed. We ran it through our eval suite for AI Teammates, our AI agent product, covering use cases like triaging bugs, setting up projects, and searching large portfolios to surface high-risk or overdue work. Compared with the model we use today, we saw over a 30% reduction in latency for task completions and up to 2.5x faster inference per agent turn. It’s a noticeably snappier experience.

Aaron Vinh

Staff Software Engineer

![HubSpot logo](https://assets.claude.com/9d3cc48409d490a361b2ca9b37f4c32d506165f4.png?w=256&q=70&fm=webp&fit=max)

> At HubSpot, we use simulated portals to evaluate new models on CRM tasks like reporting on deals. We mostly test the smaller, more efficient models, and Claude Haiku 5.5 got the best score we’ve seen on this suite yet, at 92.8% averaged over three runs. One CRM audit task asks models to identify stale but ambiguous records. Across all of the models we tested, Haiku 5.5 was fastest to complete the task, and had the highest hit rate and the lowest false positive rate.

Ze’ev Klapow

Distinguished Software Engineer

![AlphaSense logo](https://assets.claude.com/0b696a4b282479a5f98162712906dd89be98eace.svg)

> Ask in Document is one of our big sources of spend, doing about 8M calls a week in production. It answers very specific questions on top of one or a few documents. We ran 400 queries, and Claude Haiku 5.5 was a statistically significant improvement over Haiku 4.5: 0.84 vs. 0.76.

Daniel Campos

Distinguished Engineer

![Box logo](https://assets.claude.com/74fd0d2fd773a33a164b69619522debcc2bee296.svg)

> Our customers use Box AI across large volumes of their enterprise content. With widespread usage comes the need to manage efficiency and cost, and to find the best model to suit the task at hand. In early testing, Claude Haiku 5.5 scored 11 points higher than Haiku 4.5 at about half the latency. We’d put it to use on analytical work that runs at scale, from cost reports to financial summaries and weekly recurring reviews.

Yashodha Bhavnani

VP of AI Products

![Rogo logo](https://assets.claude.com/66a80d1b3afbd910e5065510a5acc304645ac015.svg)

> The short and high-volume work is where Claude Haiku 5.5 fits for us, like quick lookups, subagents, and summaries. While a bigger model builds the deck, a Haiku 5.5 subagent goes into the 10-K and pulls the segment revenue line the deck needs. It’s accurate enough that we’d trust it there, and fast and cheap enough that we can run it a lot.

Alex Wang

Applied AI

![Cognition logo](https://assets.claude.com/741e28554f5edeefb24d2019a7cde462a6306c3b.svg)

> Claude Haiku 5.5 joins the sidekick lineup in Devin Fusion as an excellent option. With Haiku 5.5 as the sidekick, Fusion holds a top-tier FrontierCode score of 66.2 while cutting cost and latency. You can try it today in the Devin CLI with Opus 5.5 as the lead.

Walden Yan

Co-Founder & CPO

## Pricing

The table below shows how Claude Haiku 5.5’s pricing compares to our other models. Haiku 5.5 is especially good value when used for tasks with prompts up to 100,000 tokens, which make up around 90% of requests to our previous Haiku model.

| Price per 1 million tokens | **Haiku 5.5** prompts up to / over 100k | **Haiku 4.5** | **Sonnet 5.5** |
| --- | --- | --- | --- |
| Cache reads | $0.01 / $0.05 | $0.10 | $0.10 |
| Cache writes | $0.125 / $0.625 | $1.25 | $2.50 |
| Input tokens | $0.10 / $0.50 | $1.00 | $2.00 |
| Output tokens | $0.50 / $2.50 | $5.00 | $10.00 |

## Safety

**Alignment.** Claude Haiku 5.5 shows major improvements across almost all of our alignment evaluations relative to Haiku 4.5. In particular, we found far fewer instances of misaligned behavior, and a lower willingness to cooperate with misuse. The model’s [system card](https://www.anthropic.com/claude-haiku-5-5-system-card) describes our evaluation process and results in more detail.

**Safeguards.** Consistent with its capabilities, Haiku 5.5’s cybersecurity safeguards are more restrictive than Haiku 4.5’s, but somewhat less restrictive than those we’ve applied to other recent models. In cybersecurity, they permit a wider range of defensive tasks than our safeguards for Sonnet 5.5, but they still block penetration testing and other techniques more likely to be used by attackers.

Haiku 5.5’s biology safeguards are the same as for Sonnet 5, Sonnet 5.5, and Opus 5. They allow research biology questions but restrict access to requests that we judge as likely to cause harm. Organizations working on wider-ranging biology and cyber activities can apply to our [Life Sciences Verification Program](https://www.anthropic.com/news/life-sciences-verification-program) and [Cyber Verification Program](https://www.anthropic.com/news/cyber-verification-program).

## Availability

Claude Haiku 5.5 is available now on all platforms, including Amazon Web Services, Google Cloud, and Microsoft Azure. On the Claude Platform, developers can get started with `claude-haiku-5-5`.

See our [migration guide](https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide) for details.

## Further updates

Alongside our new pricing for Claude Haiku 5.5, we’re making further improvements to the value of our models and products.

First, starting today, we’re **lowering the price of cache reads on Claude Sonnet 5.5**. Cache reads now cost 50% less: $0.10 per million tokens rather than $0.20. Because cache reads make up a large share of models’ token consumption, this reduces the cost of Sonnet 5.5 on most agentic tasks by around 20%.

For instance, here’s what the price cut means for Sonnet 5.5’s performance relative to cost on Terminal-Bench 4.0:

Terminal-Bench 4.0 — Accuracy vs. cost

| Model | Effort | Cost per attempt (USD, log scale) | Score (pass@1, %) |
| --- | --- | --- | --- |
| Haiku 5.5 | Low | 0.424 | 12.7 |
| Haiku 5.5 | Med | 0.6798 | 20.3 |
| Haiku 5.5 | High | 1.0372 | 24.8 |
| Haiku 5.5 | Xhigh | 1.7545 | 31.5 |
| Haiku 5.5 | Max | 2.6433 | 39.2 |
| Haiku 4.5 | Max | 0.7913 | 0.0 |
| Sonnet 5.5** ($0.10 cache reads) | Low | 0.6205 | 20 |
| Sonnet 5.5** ($0.10 cache reads) | Med | 0.6796 | 28.8 |
| Sonnet 5.5** ($0.10 cache reads) | High | 1.462 | 43 |
| Sonnet 5.5** ($0.10 cache reads) | Xhigh | 4.3352 | 61.5 |
| Sonnet 5.5** ($0.10 cache reads) | Max | 10.4421 | 70.6 |
| Sonnet 5.5** ($0.20 cache reads) | Low | 0.7903 | 20 |
| Sonnet 5.5** ($0.20 cache reads) | Med | 0.8615 | 28.8 |
| Sonnet 5.5** ($0.20 cache reads) | High | 1.9668 | 43 |
| Sonnet 5.5** ($0.20 cache reads) | Xhigh | 5.8308 | 61.5 |
| Sonnet 5.5** ($0.20 cache reads) | Max | 14.1511 | 70.6 |

Terminal-Bench 4.0 measures how well a model can complete complex, multi-step professional tasks within a command-line interface.

This chart illustrates an important difference between Haiku 5.5 and our larger models. Sonnet 5.5 and Opus 5.5 remain better choices for complex agentic coding tasks like those measured by Terminal-Bench 4.0. By contrast, Haiku 5.5 is best suited to more narrowly scoped tasks that might otherwise have been cost-prohibitive with previous versions of Claude—like compaction, summarization, or subagent work.

Second, this week, we’ll roll out **a new monthly API credit to all Max, Ultra, and Team subscribers for use on the Claude Platform**. Max users will get $100 in credits per month, Ultra users will get $200, and Team subscribers will receive up to $500, pooled across their users. These credits are designed to allow our users to experiment with building tools, apps, and agents that call our API. They can be used on any of our models. For more information, [see our Help Center article](https://support.claude.com/en/articles/17154008).

For developers, we’re also **updating our Claude Python and TypeScript SDKs to add support for computer use and browser use** in beta. Haiku 5.5 is especially well-suited to these tasks, given its combination of speed, capability, and price. You can read more about this [in our Claude Platform docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/browser-use-sdk).

## Footnotes

1. Claude Haiku 5.5 is our fastest model to date at each model’s standard speed, although it runs less quickly than our Opus models in Fast Mode.
2. Claude Haiku 5.5 is priced 90% lower than Claude Haiku 4.5 for requests up to 100,000 tokens, and 50% lower for requests over 100,000 tokens. On Haiku 4.5, 90% of requests fell into the former category. This calculation also accounts for changes between Haiku 4.5 and Haiku 5.5 in how many tokens are used to complete a given piece of work: Haiku 5.5 has an updated tokenizer (similar to Sonnet 5.5’s and Opus 5.5’s), which means it uses slightly more tokens per task.
