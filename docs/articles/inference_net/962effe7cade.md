---
vendor: inference_net
title: 用开放权重模型运行 Claude Code：配置与成本
original_title: Run Claude Code with Open-Weight Models: Setup & Cost
url: https://inference.net/guides/claude-code-with-open-weight-models
date: 2026-12-07
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 3c913c3dab7c
---

## 直接答案：不用 proxy，把 Claude Code 接到开放权重模型上

Inference.net 原生提供 Anthropic Messages API，地址是 `POST https://api.inference.net/v1/messages`，因此你只要设置 `ANTHROPIC_BASE_URL="https://api.inference.net"` 并覆盖 Claude Code 的模型环境变量，就能在 100 万上下文的开放权重模型（[`moonshotai/kimi-k3.1-pro`](https://inference.net/models/kimi-k3-1-pro/)、[`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/)、[`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/) 和 [`glm-5.3`](https://inference.net/models/glm-5-3/)）上直接运行 Claude Code。不需要本地 proxy、适配服务器，也不需要 LiteLLM sidecar。

工具调用、流式 SSE 事件、扩展思考（`thinking` 和 `output_config.effort`）、自动前缀缓存，以及[零数据保留](https://inference.net/zero-data-retention/)，在下文每一个已验证的模型上都开箱可用。

## 已验证的 Claude Code 环境变量

把 Claude Code 的五个模型变量一起导出，这样主会话、`/model` 别名、后台压缩和 subagent 都会路由到 Inference.net，而不会回退到默认的 Claude 模型 ID。这些变量名与 [Claude Code 集成文档](https://inference.net/docs/integrations/claude-code/) 完全一致。

### 分层多模型配置（在质量与成本上都推荐）

把复杂的规划与架构性修改路由到 `moonshotai/kimi-k3.1-pro`（`$1.80` / 缓存 `$0.198` / `$9.00`），把常规的编码轮次路由到 `glm-5.3`（`$0.32` / 缓存 `$0.064` / `$3.00`），把高批量的 subagent 检索与测试循环路由到 `deepseek-v4.1-flash`（`$0.103` / 缓存 `$0.007` / `$0.60`）或 `deepseek-v4.1-flash-1017`（`$0.08` / 缓存 `$0.007` / `$0.635`）：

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

### 单模型省钱配置（`deepseek-v4.1-flash` 或 `deepseek-v4.1-flash-1017`）

若想把每一次会话的花费都压到最低、并且覆盖 Claude Code 的每一个角色，就把五个变量全部绑到 DeepSeek V4.1 Flash：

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

## 使用 `inf` CLI 一键配置（Inference Pass）

持有生效的 [Inference Pass](https://inference.net/subscription/) 套餐时，`@inference/cli`（`inf`）可以管理 `~/.claude/settings.json`，支持自动备份、实时用量状态和自动修复：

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

运行 `inf pass doctor` 修复配置漂移或密钥轮换导致的问题，运行 `inf pass off claude` 可以恢复原先的 `~/.claude/settings.json` 备份并断开连接。如果使用按量付费 API 密钥且未开通 Inference Pass，请采用上文的手动环境变量配置。

## 实时定价与 100 万上下文规格（已于 2026-12-07 核实）

下文所有模型 ID、上下文窗口和每 100 万 token 的费率，据原文记载，均于 **2026-12-07** 对照 `GET https://api.inference.net/v1/models` 和 `https://inference.net/models.json` 核实过。列出的每一个开放权重模型都支持原生 `/v1/messages`、工具调用、多档推理强度、仅美国境内服务（`https://us.api.inference.net`），以及默认的[零数据保留](https://inference.net/zero-data-retention/)：

| 模型 ID | 上下文 / 最大输出 | 新输入（$/1M） | 缓存读取（$/1M） | 缓存折扣 | 输出（$/1M） | 最适合的 Claude Code 角色 | 模型页 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 / 943,718 | `$0.08` | `$0.007` | 91.3% | `$0.635` | Haiku / subagent / 日常主力 | [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 / 943,718 | `$0.103` | `$0.007` | 93.2% | `$0.60` | 快速编码与 subagent 循环 | [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) |
| `glm-5.3-flash` | 1,048,576 / 262,144 | `$0.10` | `$0.029` | 71.0% | `$0.35` | 输出密集的重构与多模态 | [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) |
| `glm-5.3` | 1,048,576 / 943,718 | `$0.32` | `$0.064` | 80.0% | `$3.00` | Sonnet 位与跨文件的长改动 | [GLM-5.3](https://inference.net/models/glm-5-3/) |
| `moonshotai/kimi-k3.1-pro` | 1,048,576 / 1,048,576 | `$1.80` | `$0.198` | 89.0% | `$9.00` | 主模型 / Opus 位，规划与架构 | [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) |
| `claude-sonnet-4-6` | 1,000,000 / 128,000 | `$3.00` | `$0.30` | 90.0%* | `$15.00` | 专有模型参考基线 | [模型目录](https://inference.net/models/) |
| `claude-opus-5` | 1,000,000 / 128,000 | `$5.00` | `$0.50` | 90.0%* | `$25.00` | 前沿模型参考基线 | [模型目录](https://inference.net/models/) |

*专有 Claude 路由使用显式的 `cache_control` 断点，未命中时会产生单独的缓存写入费用。Inference.net 上的开放权重模型按标准的新输入价格计费缓存未命中，不额外收缓存写入费。*

## 自动前缀缓存的成本计算（40 轮 Claude Code 会话）

Claude Code 每轮都会重新发送系统指令、工具结构定义、`CLAUDE.md` 规则及已读取的文件。设一次功能实现或重构包含 **40 轮**，消耗 **560,000 个输入 token**（每轮平均 14,000），前缀缓存命中率为 **85%**（84,000 个非缓存输入与 476,000 个缓存输入），另有 **36,000 个输出 token**（每轮平均 900）。自动前缀缓存对这种会话的费用影响很大：

| 模型或配置 | 非缓存输入 (84K) | 缓存读取 (476K) | 输出 (36K) | 有缓存的 40 轮会话 | 无缓存会话 | 缓存节省 |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0067` | `$0.0033` | `$0.0229` | **`$0.0329`** | `$0.0677` | 51.4% |
| `deepseek-v4.1-flash` | `$0.0087` | `$0.0033` | `$0.0216` | **`$0.0336`** | `$0.0793` | 57.6% |
| `glm-5.3-flash` | `$0.0084` | `$0.0138` | `$0.0126` | **`$0.0348`** | `$0.0686` | 49.3% |
| `glm-5.3` | `$0.0269` | `$0.0305` | `$0.1080` | **`$0.1653`** | `$0.2872` | 42.4% |
| `moonshotai/kimi-k3.1-pro` | `$0.1512` | `$0.0942` | `$0.3240` | **`$0.5694`** | `$1.3320` | 57.2% |
| **分层组合 (20% Kimi K3.1 Pro + 80% DeepSeek V4.1 Flash)** | `$0.0372` | `$0.0215` | `$0.0821` | **`$0.1408`** | `$0.3298` | 57.3% |
| `claude-sonnet-4-6` (不含写入费用的参考基线) | `$0.2520` | `$0.1428` | `$0.5400` | **`$0.9348`** | `$2.2200` | 57.9% |
| `claude-opus-5` (不含写入费用的参考基线) | `$0.4200` | `$0.2380` | `$0.9000` | **`$1.5580`** | `$3.7000` | 57.9% |

这组工作负载中值得关注三个结果：

1. **前缀缓存使 DeepSeek V4.1 Flash 的会话费用降低 57.6%：** 40 轮会话从无缓存 `$0.0793` 降至 **`$0.0336`**（`deepseek-v4.1-flash-1017` 为 `$0.0329`）。原文称比 `claude-sonnet-4-6`（`$0.9348`）便宜 28.4 倍；按表内数字，普通 Flash 约为其 1/27.8，1017 约为其 1/28.4。
2. **分层角色路由比专有 Sonnet 节省 84.9%：** 20% 的规划轮次使用 `moonshotai/kimi-k3.1-pro`，其余 80% 的检索、编辑和子智能体轮次使用 `deepseek-v4.1-flash`，按相同比例估计 token 用量，混合会话约 **`$0.1408`**（不计 Anthropic 缓存写入费用时，约为 `claude-sonnet-4-6` 的 1/6.6）。
3. **全程使用 Kimi K3.1 Pro 时，从 `$1.3320` 降至 `$0.5694`：** 保持前缀稳定后缓存读取为每百万 token `$0.198`，比非缓存输入降低 89.0%，不额外收取缓存写入费。

通过 [编程智能体成本计算器](https://inference.net/tools/llm-pricing-calculator/?preset=coding-agent) 和 [提示词缓存计算器](https://inference.net/tools/llm-pricing-calculator/?preset=prompt-cache) 可估算自己的仓库规模、讨论轮次和团队席位数。

## 验证配置并排查常见错误

在开始一次长时间重构之前，先对 `/v1/messages` 做一次快速检查：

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

常见的配置失误与对应的修法：

- **`404 Not Found`：** 从 `ANTHROPIC_BASE_URL` 里去掉 `/v1`。它必须是 `https://api.inference.net`（或者 `https://us.api.inference.net`）。
- **在 zsh 里报 `no matches found: ...[1m]`：** 以 `[1m]` 结尾的模型 ID 一律用单引号包起来（`'moonshotai/kimi-k3.1-pro[1m]'`）。
- **subagent 失败或者走到了 Claude 计费：** 确认启动 `claude` 的那个 shell 里，五个模型环境变量都已经导出（`ANTHROPIC_MODEL`、`ANTHROPIC_DEFAULT_OPUS_MODEL`、`ANTHROPIC_DEFAULT_SONNET_MODEL`、`ANTHROPIC_DEFAULT_HAIKU_MODEL` 和 `CLAUDE_CODE_SUBAGENT_MODEL`）。
- **`401 Unauthorized`：** 确认 `ANTHROPIC_AUTH_TOKEN` 里是可用的 `inf_sk_...` key，来自 [API keys](https://inference.net/dashboard/api-keys/)。

## 常见问题

### 在 Claude Code 里跑开放权重模型，需要 LiteLLM 或 proxy 吗？

不需要。Inference.net 为 `moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3` 和 `glm-5.3-flash` 原生实现了 Anthropic 的 `POST /v1/messages` endpoint。只要设置 `ANTHROPIC_BASE_URL="https://api.inference.net"`，Claude Code 就能直接连上。

### 在 Claude Code 里该用 `deepseek-v4.1-flash` 还是 `deepseek-v4.1-flash-1017`？

两者都提供 1,040,000 token 的上下文窗口、`$0.007/1M` 的缓存输入读取、工具调用、视觉，以及美国境内的 ZDR 资格。`deepseek-v4.1-flash-1017` 的新输入价格更低（`$0.08` 对 `$0.103/1M`），输出为 `$0.635/1M`；`deepseek-v4.1-flash` 的输出价格则略低（`$0.60/1M`）。对输入为主的 Claude Code 会话来说，`deepseek-v4.1-flash-1017` 总体上略便宜一些（每 40 轮会话 `$0.0329` 对 `$0.0336`）。

### 在开放权重模型上，Claude Code 的扩展思考能用吗？

能。Inference.net 的 `/v1/messages` endpoint 会把 Anthropic 的 `thinking` 和 `output_config.effort` 参数，映射到目标模型的推理档位上（DeepSeek V4.1 Flash 和 Kimi K3.1 Pro 上是 `none`、`low`、`high`、`max`；GLM-5.3 上是 `low`、`high`、`max`），并把 `thinking_delta` 块流式回传给 Claude Code。

### 能在零数据保留的前提下，让 Claude Code 的流量严格留在美国境内吗？

能。在使用美国境内托管的开放权重模型（`moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3`、`glm-5.3-flash`）时，设置 `ANTHROPIC_BASE_URL="https://us.api.inference.net"`。新建的 Inference.net 团队默认就开启[零数据保留](https://inference.net/zero-data-retention/)，prompt 绝不会被用来训练模型。

### 在 Claude Code 里如何中途切换模型？

如果你是用 `inf pass on claude` 配置的 Claude Code，就在 Claude Code 里运行 `/model` 打开模型选择器，列表由当前套餐支持的模型填充。按 Enter 把该模型设为后续会话的模型，或者按 `s` 只切换当前会话。对手动配置 shell 的情况，重新导出 `ANTHROPIC_MODEL`（或者对应的角色变量）并重启 `claude`，也可以直接把确切的模型 ID 传给 `/model <model-id>`。

## 相关资源

- **配置文档：** [Claude Code 集成](https://inference.net/docs/integrations/claude-code/) · [Anthropic SDK 参考](https://inference.net/docs/api/anthropic-sdk/) · [Reasoning API](https://inference.net/docs/api/reasoning/)
- **模型页：** [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [GLM-5.3](https://inference.net/models/glm-5-3/)
- **相关指南与工具：** [Anthropic Messages API for Open Models](https://inference.net/guides/anthropic-messages-api-for-open-models/) · [Claude Code Alternatives](https://inference.net/guides/claude-code-alternatives/) · [Coding Agent Cost Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=coding-agent) · [Prompt Cache Calculator](https://inference.net/tools/llm-pricing-calculator/?preset=prompt-cache)
