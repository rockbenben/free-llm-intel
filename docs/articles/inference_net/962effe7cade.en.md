---
vendor: inference_net
title: Run Claude Code with Open-Weight Models: Setup & Cost
original_title: Run Claude Code with Open-Weight Models: Setup & Cost
url: https://inference.net/guides/claude-code-with-open-weight-models
date: 2026-12-07
lang: en
captured: 2026-12-08
extractor: readability-v1
status: ok
body_sha: c30d6ced7168
---

deepseek-v4.1-flash-1017

Input $0.08/1MOutput $0.635/1MCached $0.007/1M1M context

1M context, low-cost coding and high-volume automation

```
curl https://api.inference.net/v1/chat/completions \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash-1017",
    "messages": [
      { "role": "user", "content": "Write a concise TypeScript helper that retries a failed fetch with backoff." }
    ]
  }'
```

## Direct answer: connect Claude Code to open-weight models without a proxy

Inference.net natively serves the Anthropic Messages API at `POST https://api.inference.net/v1/messages`, so you can run Claude Code on 1M-context open-weight models ([`moonshotai/kimi-k3.1-pro`](https://inference.net/models/kimi-k3-1-pro/), [`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/), [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/), and [`glm-5.3`](https://inference.net/models/glm-5-3/)) directly by setting `ANTHROPIC_BASE_URL="https://api.inference.net"` and overriding Claude Code's model environment variables. No local proxy, adapter server, or LiteLLM sidecar is required.

Tool calls, streaming SSE events, extended thinking (`thinking` and `output_config.effort`), automatic prefix caching, and [Zero Data Retention](https://inference.net/zero-data-retention/) work out of the box across every verified model below.

## Verified environment variables for Claude Code

Export all five Claude Code model variables together so main sessions, `/model` aliases, background compaction, and subagents all route to Inference.net instead of falling back to default Claude model IDs. These variable names match the [Claude Code integration docs](https://inference.net/docs/integrations/claude-code/) exactly.

### Tiered multi-model setup (recommended for quality and cost)

Route complex planning and architectural edits to `moonshotai/kimi-k3.1-pro` (`$1.80` / `$0.198` cached / `$9.00`), balanced coding turns to `glm-5.3` (`$0.277` / `$0.055` cached / `$3.00`), and high-volume subagent searches and test loops to `deepseek-v4.1-flash` (`$0.103` / `$0.007` cached / `$0.60`) or `deepseek-v4.1-flash-1017` (`$0.08` / `$0.007` cached / `$0.635`):

bash

```
export INFERENCE_API_KEY="inf_sk_..."
export ANTHROPIC_BASE_URL="https://api.inference.net"
export ANTHROPIC_AUTH_TOKEN="$INFERENCE_API_KEY"
export ANTHROPIC_MODEL='moonshotai/kimi-k3.1-pro[1m]'
export ANTHROPIC_DEFAULT_OPUS_MODEL='moonshotai/kimi-k3.1-pro[1m]'
export ANTHROPIC_DEFAULT_SONNET_MODEL='glm-5.3[1m]'
export ANTHROPIC_DEFAULT_HAIKU_MODEL='deepseek-v4.1-flash[1m]'
export CLAUDE_CODE_SUBAGENT_MODEL='deepseek-v4.1-flash[1m]'
claude
```

### Single-model budget setup (`deepseek-v4.1-flash` or `deepseek-v4.1-flash-1017`)

For the lowest per-session spend across every Claude Code role, bind all five variables to DeepSeek V4.1 Flash:

bash

```
export INFERENCE_API_KEY="inf_sk_..."
export ANTHROPIC_BASE_URL="https://api.inference.net"
export ANTHROPIC_AUTH_TOKEN="$INFERENCE_API_KEY"
export ANTHROPIC_MODEL='deepseek-v4.1-flash-1017[1m]'
export ANTHROPIC_DEFAULT_OPUS_MODEL='deepseek-v4.1-flash-1017[1m]'
export ANTHROPIC_DEFAULT_SONNET_MODEL='deepseek-v4.1-flash-1017[1m]'
export ANTHROPIC_DEFAULT_HAIKU_MODEL='deepseek-v4.1-flash-1017[1m]'
export CLAUDE_CODE_SUBAGENT_MODEL='deepseek-v4.1-flash-1017[1m]'
claude
```

## One-command setup with `fast` CLI or Inference Pass (`inf` CLI)

If you prefer managed `~/.claude/settings.json` updates with automatic backup and restore, use `@inference/fast`:

bash

```
npm install -g @inference/fast
fast login

# Route all roles to one model
fast claude on --model deepseek-v4.1-flash-1017

# Or assign models per Claude Code role
fast claude on \
  --main moonshotai/kimi-k3.1-pro \
  --opus moonshotai/kimi-k3.1-pro \
  --sonnet glm-5.3 \
  --haiku deepseek-v4.1-flash \
  --subagents deepseek-v4.1-flash
```

Check active wiring with `fast claude status`, or restore your original `~/.claude/settings.json` backup with `fast claude off`.

Teams using an Inference Pass subscription can connect with `@inference/cli` instead:

bash

```
npm install -g @inference/cli
inf auth login
inf pass on claude
inf pass status
```

Run `inf pass doctor` to repair drifted settings or rotated keys, and `inf pass off claude` to disconnect cleanly.

## Live pricing and 1M-context specs (verified 2026-12-07)

All model IDs, context windows, and per-1M-token rates below were verified against `GET https://api.inference.net/v1/models` and `https://inference.net/models.json` on **2026-12-07**. Every open-weight model listed supports native `/v1/messages`, tool calling, reasoning efforts, US-only serving (`https://us.api.inference.net`), and default [Zero Data Retention](https://inference.net/zero-data-retention/):

| Model ID | Context / max output | Fresh input ($/1M) | Cached read ($/1M) | Cache discount | Output ($/1M) | Best Claude Code role | Model page |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 / 393,216 | `$0.08` | `$0.007` | 91.3% | `$0.635` | Haiku / subagents / daily driver | [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 / 393,216 | `$0.103` | `$0.007` | 93.2% | `$0.60` | Fast coding and subagent loops | [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) |
| `glm-5.3-flash` | 1,048,576 / 262,144 | `$0.10` | `$0.029` | 71.0% | `$0.35` | Output-heavy refactors and multimodal | [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) |
| `glm-5.3` | 1,048,576 / 943,718 | `$0.277` | `$0.055` | 80.1% | `$3.00` | Sonnet slot and long multi-file edits | [GLM-5.3](https://inference.net/models/glm-5-3/) |
| `moonshotai/kimi-k3.1-pro` | 1,048,576 / 1,048,576 | `$1.80` | `$0.198` | 89.0% | `$9.00` | Main / Opus planning and architecture | [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) |
| `claude-sonnet-4-6` | 1,000,000 / 128,000 | `$3.00` | `$0.30` | 90.0%* | `$15.00` | Reference proprietary baseline | [Model catalog](https://inference.net/models/) |
| `claude-opus-5` | 1,000,000 / 128,000 | `$5.00` | `$0.50` | 90.0%* | `$25.00` | Reference frontier baseline | [Model catalog](https://inference.net/models/) |

**Proprietary Claude routes use explicit `cache_control` breakpoints and incur separate cache-write fees on misses. Open-weight models on Inference.net bill cache misses at standard fresh input pricing with zero cache-write surcharge.*

## Automatic prefix caching cost math (30-turn Claude Code session)

Claude Code resends the system instructions, tool schemas, `CLAUDE.md` rules, and read files on every turn. Across a **30-turn feature implementation or refactor** consuming **5,000,000 total input tokens** at a **90% prefix cache hit rate** (`500,000` uncached fresh input tokens + `4,500,000` cached input reads) and **100,000 output tokens**, automatic prefix caching dominates session economics:

| Model or configuration | Fresh input (0.5M) | Cached read (4.5M) | Output (0.1M) | Cached 30-turn session | Uncached session | Cache savings |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0400` | `$0.0315` | `$0.0635` | **`$0.1350`** | `$0.4635` | 70.9% |
| `deepseek-v4.1-flash` | `$0.0515` | `$0.0315` | `$0.0600` | **`$0.1430`** | `$0.5750` | 75.1% |
| `glm-5.3-flash` | `$0.0500` | `$0.1305` | `$0.0350` | **`$0.2155`** | `$0.5350` | 59.7% |
| `glm-5.3` | `$0.1385` | `$0.2475` | `$0.3000` | **`$0.6860`** | `$1.6850` | 59.3% |
| `moonshotai/kimi-k3.1-pro` | `$0.9000` | `$0.8910` | `$0.9000` | **`$2.6910`** | `$9.9000` | 72.8% |
| **Tiered split (20% Kimi K3.1 Pro + 80% DeepSeek V4.1 Flash)** | `$0.2212` | `$0.2034` | `$0.2280` | **`$0.6526`** | `$2.4400` | 73.3% |
| `claude-sonnet-4-6` (baseline without write fee) | `$1.5000` | `$1.3500` | `$1.5000` | **`$4.3500`** | `$16.5000` | 73.6% |
| `claude-opus-5` (baseline without write fee) | `$2.5000` | `$2.2500` | `$2.5000` | **`$7.2500`** | `$27.5000` | 73.6% |

Three numbers stand out from this workload:

- **Prefix caching cuts DeepSeek V4.1 Flash by 75.1%:** A 30-turn session drops from `$0.5750` uncached to **`$0.1430`** cached (`$0.1350` on `deepseek-v4.1-flash-1017`), over **30x cheaper** than `claude-sonnet-4-6` (`$4.35`).
- **Tiered role routing beats proprietary Sonnet by 85.0%:** Assigning 20% of planning turns to `moonshotai/kimi-k3.1-pro` and 80% of search, edit, and subagent turns to `deepseek-v4.1-flash` brings the blended session to **`$0.6526`** (6.7x lower than `claude-sonnet-4-6` before Anthropic cache-write fees).
- **Full-repo Kimi K3.1 Pro drops from `$9.90` to `$2.69`:** Keeping prefixes stable unlocks `$0.198/1M` cached reads (89.0% off) with zero cache-write markup.

Model your exact repository size, turn depth, and team seat count in the [Coding Agent Cost Calculator](https://inference.net/tools/coding-agent-cost-calculator/) and [Prompt Cache Calculator](https://inference.net/tools/prompt-cache-calculator/).

## Verify setup and troubleshoot common errors

Run a quick check against `/v1/messages` before starting a long refactor:

curl

```
curl -sS https://api.inference.net/v1/messages \
  -H "Authorization: Bearer $INFERENCE_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-v4.1-flash",
    "max_tokens": 128,
    "messages": [{"role": "user", "content": "Reply with OK."}]
  }'
```

Common setup mistakes and fixes:

- **`404 Not Found`:** Remove `/v1` from `ANTHROPIC_BASE_URL`. It must be `https://api.inference.net` (or `https://us.api.inference.net`).
- **`no matches found: ...[1m]` in zsh:** Always wrap model IDs ending in `[1m]` in single quotes (`'moonshotai/kimi-k3.1-pro[1m]'`).
- **Subagents fail or hit Claude billing:** Verify all five model env vars are exported in the shell starting `claude` (`ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, and `CLAUDE_CODE_SUBAGENT_MODEL`).
- **`401 Unauthorized`:** Confirm `ANTHROPIC_AUTH_TOKEN` holds a valid `inf_sk_...` key from [API keys](https://inference.net/dashboard/api-keys/).

## Frequently asked questions

### Do I need LiteLLM or a proxy to run open-weight models in Claude Code?

No. Inference.net implements Anthropic's `POST /v1/messages` endpoint natively for `moonshotai/kimi-k3.1-pro`, `deepseek-v4.1-flash`, `deepseek-v4.1-flash-1017`, `glm-5.3`, and `glm-5.3-flash`. Setting `ANTHROPIC_BASE_URL="https://api.inference.net"` connects Claude Code directly.

### Should I use `deepseek-v4.1-flash` or `deepseek-v4.1-flash-1017` in Claude Code?

Both provide a 1,040,000-token context window, `$0.007/1M` cached input reads, tool calling, vision, and US ZDR eligibility. `deepseek-v4.1-flash-1017` has lower fresh input pricing (`$0.08` vs `$0.103/1M`) with `$0.635/1M` output, while `deepseek-v4.1-flash` has slightly lower output pricing (`$0.60/1M`). For input-heavy Claude Code sessions, `deepseek-v4.1-flash-1017` is slightly cheaper overall (`$0.1350` vs `$0.1430` per 30-turn session).

### Does extended thinking work in Claude Code on open-weight models?

Yes. Inference.net's `/v1/messages` endpoint maps Anthropic `thinking` and `output_config.effort` parameters to the target model's reasoning efforts (`none`, `low`, `high`, `max` on DeepSeek V4.1 Flash and Kimi K3.1 Pro; `low`, `high`, `max` on GLM-5.3) and streams `thinking_delta` blocks back to Claude Code.

### Can I keep Claude Code traffic strictly in the US with Zero Data Retention?

Yes. Set `ANTHROPIC_BASE_URL="https://us.api.inference.net"` when using US-hosted open-weight models (`moonshotai/kimi-k3.1-pro`, `deepseek-v4.1-flash`, `deepseek-v4.1-flash-1017`, `glm-5.3`, `glm-5.3-flash`). New Inference.net teams have [Zero Data Retention](https://inference.net/zero-data-retention/) enabled by default, and prompts are never used to train models.

### How do I switch models mid-session inside Claude Code?

If you configured Claude Code with `fast claude on` or `inf pass on claude`, run `/model` inside Claude Code to open the model picker populated from the Inference.net catalog. Press Enter to set the model for future sessions, or press `s` to switch for the current session only. For manual shell setups, re-export `ANTHROPIC_MODEL` (or the relevant role variable) and restart `claude`, or pass an exact model ID directly to `/model <model-id>`.

## Related resources

- **Setup docs:** [Claude Code integration](https://inference.net/docs/integrations/claude-code/) · [Anthropic SDK reference](https://inference.net/docs/api/anthropic-sdk/) · [Reasoning API](https://inference.net/docs/api/reasoning/)
- **Model pages:** [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [GLM-5.3](https://inference.net/models/glm-5-3/)
- **Related guides & tools:** [Anthropic Messages API for Open Models](https://inference.net/guides/anthropic-messages-api-for-open-models/) · [Claude Code Alternatives](https://inference.net/guides/claude-code-alternatives/) · [Coding Agent Cost Calculator](https://inference.net/tools/coding-agent-cost-calculator/) · [Prompt Cache Calculator](https://inference.net/tools/prompt-cache-calculator/)

## Related reading & models

Back to all guides

GuideDecember 05, 2026

Claude Code Alternatives: Harnesses, Open Models, and Cost

Compare Claude Code alternatives (Cursor, Cline, OpenCode, Codex CLI) or keep Claude Code on DeepSeek, GLM-5.3, and Kimi K3.1 Pro via /v1/messages.


GuideDecember 07, 2026

Anthropic Messages API for Open Models: Setup & Pricing

Call Kimi K3.1 Pro, Kimi K3.1 Pro Cyber, DeepSeek V4.1 Flash, and GLM-5.3 over native Anthropic /v1/messages with Claude Code, SDKs, and prompt caching.


GuideDecember 06, 2026

OpenCode Setup: DeepSeek V4.1 Flash, Kimi K3 & GLM-5.3

Copy-paste OpenCode opencode.json config for DeepSeek V4.1 Flash, Kimi K3.1 Pro, and GLM-5.3 on Inference.net with real session cost math and ZDR.


GuideDecember 06, 2026

Prompt Caching for LLM APIs: Math, Keys, and Code

Cut multi-turn LLM API spend by 44%+ with prompt caching. Compare 40-turn cache math on DeepSeek V4.1, Kimi K3.1 Pro, and GLM-5.3 with SDK code.


Explore serverless models

Compare open-weight and frontier models, context windows, and per-token pricing.

Inference Pass plans

Predictable monthly access for coding agents and high-volume OpenAI-compatible API workloads.
