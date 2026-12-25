---
vendor: inference_net
title: Run Claude Code with Open-Weight Models: Setup & Cost
original_title: Run Claude Code with Open-Weight Models: Setup & Cost
url: https://inference.net/guides/claude-code-with-open-weight-models
date: 2026-12-07
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 8583803876bb
---

## Direct answer: connect Claude Code to open-weight models without a proxy

Inference.net natively serves the Anthropic Messages API at `POST https://api.inference.net/v1/messages`, so you can run Claude Code on 1M-context open-weight models ([`moonshotai/kimi-k3.1-pro`](https://inference.net/models/kimi-k3-1-pro/), [`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/), [`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/), and [`glm-5.3`](https://inference.net/models/glm-5-3/)) directly by setting `ANTHROPIC_BASE_URL="https://api.inference.net"` and overriding Claude Code's model environment variables. No local proxy, adapter server, or LiteLLM sidecar is required.

Tool calls, streaming SSE events, extended thinking (`thinking` and `output_config.effort`), automatic prefix caching, and [Zero Data Retention](https://inference.net/zero-data-retention/) work out of the box across every verified model below.

## Verified environment variables for Claude Code

Export all five Claude Code model variables together so main sessions, `/model` aliases, background compaction, and subagents all route to Inference.net instead of falling back to default Claude model IDs. These variable names match the [Claude Code integration docs](https://inference.net/docs/integrations/claude-code/) exactly.

### Tiered multi-model setup (recommended for quality and cost)

Route complex planning and architectural edits to `moonshotai/kimi-k3.1-pro` (`$1.80` / `$0.198` cached / `$9.00`), balanced coding turns to `glm-5.3` (`$0.32` / `$0.064` cached / `$3.00`), and high-volume subagent searches and test loops to `deepseek-v4.1-flash` (`$0.103` / `$0.007` cached / `$0.60`) or `deepseek-v4.1-flash-1017` (`$0.08` / `$0.007` cached / `$0.635`):

```bash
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

```bash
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

## One-command setup with the `inf` CLI (Inference Pass)

With an active [Inference Pass](https://inference.net/subscription/) plan, `@inference/cli` (`inf`) manages `~/.claude/settings.json` with automatic backup, live usage status, and self-healing repair:

```bash
npm install -g @inference/cli
inf auth login

# Route Claude Code to one model from your plan
inf pass on claude --model deepseek-v4.1-flash-1017

# Or assign plan models per Claude Code tier (--haiku also sets small-fast and subagent models)
inf pass on claude \
  --model moonshotai/kimi-k3.1-pro \
  --opus moonshotai/kimi-k3.1-pro \
  --sonnet glm-5.3 \
  --haiku deepseek-v4.1-flash-1017

inf pass status
```

Run `inf pass doctor` to repair drifted settings or rotated keys, and `inf pass off claude` to restore your original `~/.claude/settings.json` backup cleanly. For pay-as-you-go API keys without an Inference Pass plan, use the manual shell variables above.

## Live pricing and 1M-context specs (verified 2026-12-07)

All model IDs, context windows, and per-1M-token rates below were verified against `GET https://api.inference.net/v1/models` and `https://inference.net/models.json` on **2026-12-07**. Every open-weight model listed supports native `/v1/messages`, tool calling, reasoning efforts, US-only serving (`https://us.api.inference.net`), and default [Zero Data Retention](https://inference.net/zero-data-retention/):

| Model ID | Context / max output | Fresh input ($/1M) | Cached read ($/1M) | Cache discount | Output ($/1M) | Best Claude Code role | Model page |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 / 943,718 | `$0.08` | `$0.007` | 91.3% | `$0.635` | Haiku / subagents / daily driver | [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 / 943,718 | `$0.103` | `$0.007` | 93.2% | `$0.60` | Fast coding and subagent loops | [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) |
| `glm-5.3-flash` | 1,048,576 / 262,144 | `$0.10` | `$0.029` | 71.0% | `$0.35` | Output-heavy refactors and multimodal | [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) |
| `glm-5.3` | 1,048,576 / 943,718 | `$0.32` | `$0.064` | 80.0% | `$3.00` | Sonnet slot and long multi-file edits | [GLM-5.3](https://inference.net/models/glm-5-3/) |
| `moonshotai/kimi-k3.1-pro` | 1,048,576 / 1,048,576 | `$1.80` | `$0.198` | 89.0% | `$9.00` | Main / Opus planning and architecture | [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) |
| `claude-sonnet-4-6` | 1,000,000 / 128,000 | `$3.00` | `$0.30` | 90.0%* | `$15.00` | Reference proprietary baseline | [Model catalog](https://inference.net/models/) |
| `claude-opus-5` | 1,000,000 / 128,000 | `$5.00` | `$0.50` | 90.0%* | `$25.00` | Reference frontier baseline | [Model catalog](https://inference.net/models/) |

*\*Proprietary Claude routes use explicit `cache_control` breakpoints and incur separate cache-write fees on misses. Open-weight models on Inference.net bill cache misses at standard fresh input pricing with zero cache-write surcharge.*

## Automatic prefix caching cost math (40-turn Claude Code session)

Claude Code resends the system instructions, tool schemas, `CLAUDE.md` rules, and read files on every turn. Across a **40-turn feature implementation or refactor** consuming **560,000 total input tokens** (14,000 input tokens/turn) at an **85% prefix cache hit rate** (`84,000` uncached fresh input tokens + `476,000` cached input reads) and **36,000 output tokens** (900 output tokens/turn), automatic prefix caching dominates session economics:

| Model or configuration | Fresh input (84K) | Cached read (476K) | Output (36K) | Cached 40-turn session | Uncached session | Cache savings |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0067` | `$0.0033` | `$0.0229` | **`$0.0329`** | `$0.0677` | 51.4% |
| `deepseek-v4.1-flash` | `$0.0087` | `$0.0033` | `$0.0216` | **`$0.0336`** | `$0.0793` | 57.6% |
| `glm-5.3-flash` | `$0.0084` | `$0.0138` | `$0.0126` | **`$0.0348`** | `$0.0686` | 49.3% |
| `glm-5.3` | `$0.0269` | `$0.0305` | `$0.1080` | **`$0.1653`** | `$0.2872` | 42.4% |
| `moonshotai/kimi-k3.1-pro` | `$0.1512` | `$0.0942` | `$0.3240` | **`$0.5694`** | `$1.3320` | 57.2% |
| **Tiered split (20% Kimi K3.1 Pro + 80% DeepSeek V4.1 Flash)** | `$0.0372` | `$0.0215` | `$0.0821` | **`$0.1408`** | `$0.3298` | 57.3% |
| `claude-sonnet-4-6` (baseline without write fee) | `$0.2520` | `$0.1428` | `$0.5400` | **`$0.9348`** | `$2.2200` | 57.9% |
| `claude-opus-5` (baseline without write fee) | `$0.4200` | `$0.2380` | `$0.9000` | **`$1.5580`** | `$3.7000` | 57.9% |

Three numbers stand out from this workload:

1. **Prefix caching cuts DeepSeek V4.1 Flash by 57.6%:** A 40-turn session drops from `$0.0793` uncached to **`$0.0336`** cached (`$0.0329` on `deepseek-v4.1-flash-1017`), **28.4x cheaper** than `claude-sonnet-4-6` (`$0.9348`).
2. **Tiered role routing beats proprietary Sonnet by 84.9%:** Assigning 20% of planning turns to `moonshotai/kimi-k3.1-pro` and 80% of search, edit, and subagent turns to `deepseek-v4.1-flash` brings the blended session to **`$0.1408`** (6.6x lower than `claude-sonnet-4-6` before Anthropic cache-write fees).
3. **Full-repo Kimi K3.1 Pro drops from `$1.3320` to `$0.5694`:** Keeping prefixes stable enables `$0.198/1M` cached reads (89.0% off) with zero cache-write markup.

Model your exact repository size, turn depth, and team seat count in the [Coding Agent Cost Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=coding-agent) and [Prompt Cache Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=prompt-cache).

## Verify setup and troubleshoot common errors

Run a quick check against `/v1/messages` before starting a long refactor:

```curl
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

Both provide a 1,040,000-token context window, `$0.007/1M` cached input reads, tool calling, vision, and US ZDR eligibility. `deepseek-v4.1-flash-1017` has lower fresh input pricing (`$0.08` vs `$0.103/1M`) with `$0.635/1M` output, while `deepseek-v4.1-flash` has slightly lower output pricing (`$0.60/1M`). For input-heavy Claude Code sessions, `deepseek-v4.1-flash-1017` is slightly cheaper overall (`$0.0329` vs `$0.0336` per 40-turn session).

### Does extended thinking work in Claude Code on open-weight models?

Yes. Inference.net's `/v1/messages` endpoint maps Anthropic `thinking` and `output_config.effort` parameters to the target model's reasoning efforts (`none`, `low`, `high`, `max` on DeepSeek V4.1 Flash and Kimi K3.1 Pro; `low`, `high`, `max` on GLM-5.3) and streams `thinking_delta` blocks back to Claude Code.

### Can I keep Claude Code traffic strictly in the US with Zero Data Retention?

Yes. Set `ANTHROPIC_BASE_URL="https://us.api.inference.net"` when using US-hosted open-weight models (`moonshotai/kimi-k3.1-pro`, `deepseek-v4.1-flash`, `deepseek-v4.1-flash-1017`, `glm-5.3`, `glm-5.3-flash`). New Inference.net teams have [Zero Data Retention](https://inference.net/zero-data-retention/) enabled by default, and prompts are never used to train models.

### How do I switch models mid-session inside Claude Code?

If you configured Claude Code with `inf pass on claude`, run `/model` inside Claude Code to open the model picker populated from your plan models. Press Enter to set the model for future sessions, or press `s` to switch for the current session only. For manual shell setups, re-export `ANTHROPIC_MODEL` (or the relevant role variable) and restart `claude`, or pass an exact model ID directly to `/model <model-id>`.

## Related resources

- **Setup docs:** [Claude Code integration](https://inference.net/docs/integrations/claude-code/) · [Anthropic SDK reference](https://inference.net/docs/api/anthropic-sdk/) · [Reasoning API](https://inference.net/docs/api/reasoning/)
- **Model pages:** [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [GLM-5.3](https://inference.net/models/glm-5-3/)
- **Related guides & tools:** [Anthropic Messages API for Open Models](https://inference.net/guides/anthropic-messages-api-for-open-models/) · [Claude Code Alternatives](https://inference.net/guides/claude-code-alternatives/) · [Coding Agent Cost Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=coding-agent) · [Prompt Cache Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=prompt-cache)
