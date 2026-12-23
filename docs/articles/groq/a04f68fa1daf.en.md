---
vendor: groq
title: Add prompt caching (#14) · groq/groq-changelog@fc1e7dc · GitHub
original_title: Add prompt caching (#14) · groq/groq-changelog@fc1e7dc · GitHub
url: https://github.com/groq/groq-changelog/commit/fc1e7dc66859b831b42594389098d756e06fcd0c
date: 2025-08-20
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: cb1b35bc0052
---

### [CHANGELOG.md](https://github.com/groq/groq-changelog/commit/fc1e7dc66859b831b42594389098d756e06fcd0c#diff-06572a96a58dc510037d5efa622f9bec8519bc1beab13c9f251e97e657a9d4ed)

Lines changed: 16 additions & 0 deletions

# Groq Changelog

## 2025-08-20 (Python SDK v0.31.0, TypeScript SDK v0.30.0)

### [ADDED] Prompt Caching

Prompt caching automatically reuses computation from recent requests when they share a common prefix, delivering significant cost savings and improved response times while maintaining data privacy through volatile-only storage that expires automatically.

**How It Works**
- Prefix Matching: When you send a request, the system examines and identifies matching prefixes from recently processed requests stored temporarily in volatile memory. Prefixes can include system prompts, tool definitions, few-shot examples, and more.
- Cache Hit: If a matching prefix is found, cached computation is reused, dramatically reducing latency and token costs by 50% for cached portions.
- Cache Miss: If no match exists, your prompt is processed normally, with the prefix temporarily cached for potential future matches.
- Automatic Expiration: All cached data automatically expires within a few hours, which helps ensure privacy while maintaining the benefits.

Prompt caching is rolling out to [Kimi K2](https://console.groq.com/docs/model/moonshotai/kimi-k2-instruct) starting today with support for additional models coming soon. This feature works automatically on all your API requests with no code changes required and no additional fees.

[Learn more about prompt caching in our docs.](https://console.groq.com/docs/prompt-caching)

## 2025-08-05 (Python SDK v0.31.0, TypeScript SDK v0.30.0)

### [ADDED] OpenAI GPT-OSS 20B & OpenAI GPT-OSS 120B
