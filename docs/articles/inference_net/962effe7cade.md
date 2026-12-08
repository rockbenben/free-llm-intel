---
vendor: inference_net
title: 用开放权重模型运行 Claude Code：配置与成本
original_title: Run Claude Code with Open-Weight Models: Setup & Cost
url: https://inference.net/guides/claude-code-with-open-weight-models
date: 2026-12-07
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: agent
status: translated
body_sha: 09c1aa1d0961
---

deepseek-v4.1-flash-1017

Input $0.08/1MOutput $0.635/1MCached $0.007/1M1M context

100 万上下文，低成本编码与高批量自动化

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

## 直接答案：不用 proxy，把 Claude Code 接到开放权重模型上

Inference.net 原生提供 Anthropic Messages API，地址是 `POST https://api.inference.net/v1/messages`，因此你只要设置 `ANTHROPIC_BASE_URL="https://api.inference.net"` 并覆盖 Claude Code 的模型环境变量，就能在 100 万上下文的开放权重模型（[`moonshotai/kimi-k3.1-pro`](https://inference.net/models/kimi-k3-1-pro/)、[`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/)、[`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/) 和 [`glm-5.3`](https://inference.net/models/glm-5-3/)）上直接运行 Claude Code。不需要本地 proxy、适配服务器，也不需要 LiteLLM sidecar。

工具调用、流式 SSE 事件、扩展思考（`thinking` 和 `output_config.effort`）、自动前缀缓存，以及[零数据保留](https://inference.net/zero-data-retention/)，在下文每一个已验证的模型上都开箱可用。

## 已验证的 Claude Code 环境变量

把 Claude Code 的五个模型变量一起导出，这样主会话、`/model` 别名、后台压缩和 subagent 都会路由到 Inference.net，而不会回退到默认的 Claude 模型 ID。这些变量名与 [Claude Code 集成文档](https://inference.net/docs/integrations/claude-code/) 完全一致。

### 分层多模型配置（在质量与成本上都推荐）

把复杂的规划与架构性修改路由到 `moonshotai/kimi-k3.1-pro`（`$1.80` / 缓存 `$0.198` / `$9.00`），把常规的编码轮次路由到 `glm-5.3`（`$0.277` / 缓存 `$0.055` / `$3.00`），把高批量的 subagent 检索与测试循环路由到 `deepseek-v4.1-flash`（`$0.103` / 缓存 `$0.007` / `$0.60`）或 `deepseek-v4.1-flash-1017`（`$0.08` / 缓存 `$0.007` / `$0.635`）：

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

### 单模型省钱配置（`deepseek-v4.1-flash` 或 `deepseek-v4.1-flash-1017`）

若想把每一次会话的花费都压到最低、并且覆盖 Claude Code 的每一个角色，就把五个变量全部绑到 DeepSeek V4.1 Flash：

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

## 用 `fast` CLI 或 Inference Pass（`inf` CLI）一条命令搞定

如果你希望由工具托管 `~/.claude/settings.json` 的更新、并带上自动备份与还原，就用 `@inference/fast`：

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

用 `fast claude status` 查看当前的接线状态，或者用 `fast claude off` 还原原来的 `~/.claude/settings.json` 备份。

使用 Inference Pass 订阅的团队，可以改用 `@inference/cli` 连接：

bash

```
npm install -g @inference/cli
inf auth login
inf pass on claude
inf pass status
```

运行 `inf pass doctor` 可以修复漂移的设置或者已经轮换过的 key，运行 `inf pass off claude` 则干净地断开连接。

## 实时定价与 100 万上下文规格（已于 2026-12-07 核实）

下文所有模型 ID、上下文窗口和每 100 万 token 的费率，均已于 **2026-12-07** 对照 `GET https://api.inference.net/v1/models` 和 `https://inference.net/models.json` 核实过。列出的每一个开放权重模型都支持原生 `/v1/messages`、工具调用、多档推理强度、仅美国境内服务（`https://us.api.inference.net`），以及默认的[零数据保留](https://inference.net/zero-data-retention/)：

| 模型 ID | 上下文 / 最大输出 | 新输入（$/1M） | 缓存读取（$/1M） | 缓存折扣 | 输出（$/1M） | 最适合的 Claude Code 角色 | 模型页 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 / 393,216 | `$0.08` | `$0.007` | 91.3% | `$0.635` | Haiku / subagent / 日常主力 | [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 / 393,216 | `$0.103` | `$0.007` | 93.2% | `$0.60` | 快速编码与 subagent 循环 | [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) |
| `glm-5.3-flash` | 1,048,576 / 262,144 | `$0.10` | `$0.029` | 71.0% | `$0.35` | 输出密集的重构与多模态 | [GLM-5.3-Flash](https://inference.net/models/glm-5-3-flash/) |
| `glm-5.3` | 1,048,576 / 943,718 | `$0.277` | `$0.055` | 80.1% | `$3.00` | Sonnet 位与跨文件的长改动 | [GLM-5.3](https://inference.net/models/glm-5-3/) |
| `moonshotai/kimi-k3.1-pro` | 1,048,576 / 1,048,576 | `$1.80` | `$0.198` | 89.0% | `$9.00` | 主模型 / Opus 位，规划与架构 | [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) |
| `claude-sonnet-4-6` | 1,000,000 / 128,000 | `$3.00` | `$0.30` | 90.0%* | `$15.00` | 专有模型参考基线 | [模型目录](https://inference.net/models/) |
| `claude-opus-5` | 1,000,000 / 128,000 | `$5.00` | `$0.50` | 90.0%* | `$25.00` | 前沿模型参考基线 | [模型目录](https://inference.net/models/) |

**专有 Claude 路由使用显式的 `cache_control` 断点，未命中时会产生单独的缓存写入费用。Inference.net 上的开放权重模型按标准的新输入价格计费缓存未命中，不额外收缓存写入费。*

## 自动前缀缓存的成本账（一次 30 轮 Claude Code 会话）

Claude Code 在每一轮都会重发系统指令、工具 schema、`CLAUDE.md` 规则和已读取的文件。在一次消耗 **5,000,000 输入 token** 的 **30 轮功能实现或重构**中，按 **90% 的前缀缓存命中率**（`500,000` 未缓存的新输入 token + `4,500,000` 缓存输入读取）和 **100,000 输出 token** 计算，自动前缀缓存主导了整场会话的经济性：

| 模型或配置 | 新输入（0.5M） | 缓存读取（4.5M） | 输出（0.1M） | 缓存后的 30 轮会话 | 无缓存会话 | 缓存节省 |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0400` | `$0.0315` | `$0.0635` | **`$0.1350`** | `$0.4635` | 70.9% |
| `deepseek-v4.1-flash` | `$0.0515` | `$0.0315` | `$0.0600` | **`$0.1430`** | `$0.5750` | 75.1% |
| `glm-5.3-flash` | `$0.0500` | `$0.1305` | `$0.0350` | **`$0.2155`** | `$0.5350` | 59.7% |
| `glm-5.3` | `$0.1385` | `$0.2475` | `$0.3000` | **`$0.6860`** | `$1.6850` | 59.3% |
| `moonshotai/kimi-k3.1-pro` | `$0.9000` | `$0.8910` | `$0.9000` | **`$2.6910`** | `$9.9000` | 72.8% |
| **分层组合（20% Kimi K3.1 Pro + 80% DeepSeek V4.1 Flash）** | `$0.2212` | `$0.2034` | `$0.2280` | **`$0.6526`** | `$2.4400` | 73.3% |
| `claude-sonnet-4-6`（不含写入费用的基线） | `$1.5000` | `$1.3500` | `$1.5000` | **`$4.3500`** | `$16.5000` | 73.6% |
| `claude-opus-5`（不含写入费用的基线） | `$2.5000` | `$2.2500` | `$2.5000` | **`$7.2500`** | `$27.5000` | 73.6% |

这个负载里有三个数字特别值得注意：

- **前缀缓存把 DeepSeek V4.1 Flash 砍掉 75.1%：** 一次 30 轮会话从无缓存的 `$0.5750` 降到缓存后的 **`$0.1430`**（`deepseek-v4.1-flash-1017` 上是 `$0.1350`），比 `claude-sonnet-4-6`（`$4.35`）便宜 **30 倍以上**。
- **分层角色路由比专有的 Sonnet 便宜 85.0%：** 把 20% 的规划轮次分给 `moonshotai/kimi-k3.1-pro`，把 80% 的检索、编辑和 subagent 轮次分给 `deepseek-v4.1-flash`，混合会话就降到 **`$0.6526`**（在 Anthropic 的缓存写入费用之前，比 `claude-sonnet-4-6` 低 6.7 倍）。
- **全仓库都用 Kimi K3.1 Pro，从 `$9.90` 降到 `$2.69`：** 只要保持前缀稳定，就能用上 `$0.198/1M` 的缓存读取（省下 89.0%），而且没有任何缓存写入加价。

在 [Coding Agent Cost Calculator](https://inference.net/tools/coding-agent-cost-calculator/) 和 [Prompt Cache Calculator](https://inference.net/tools/prompt-cache-calculator/) 里，测算你自己的仓库规模、轮次深度和团队席位数。

## 验证配置并排查常见错误

在开始一次长时间重构之前，先对 `/v1/messages` 做一次快速检查：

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

常见的配置失误与对应的修法：

- **`404 Not Found`：** 从 `ANTHROPIC_BASE_URL` 里去掉 `/v1`。它必须是 `https://api.inference.net`（或者 `https://us.api.inference.net`）。
- **在 zsh 里报 `no matches found: ...[1m]`：** 以 `[1m]` 结尾的模型 ID 一律用单引号包起来（`'moonshotai/kimi-k3.1-pro[1m]'`）。
- **subagent 失败或者走到了 Claude 计费：** 确认启动 `claude` 的那个 shell 里，五个模型环境变量都已经导出（`ANTHROPIC_MODEL`、`ANTHROPIC_DEFAULT_OPUS_MODEL`、`ANTHROPIC_DEFAULT_SONNET_MODEL`、`ANTHROPIC_DEFAULT_HAIKU_MODEL` 和 `CLAUDE_CODE_SUBAGENT_MODEL`）。
- **`401 Unauthorized`：** 确认 `ANTHROPIC_AUTH_TOKEN` 里是可用的 `inf_sk_...` key，来自 [API keys](https://inference.net/dashboard/api-keys/)。

## 常见问题

### 在 Claude Code 里跑开放权重模型，需要 LiteLLM 或 proxy 吗？

不需要。Inference.net 为 `moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3` 和 `glm-5.3-flash` 原生实现了 Anthropic 的 `POST /v1/messages` endpoint。只要设置 `ANTHROPIC_BASE_URL="https://api.inference.net"`，Claude Code 就能直接连上。

### 在 Claude Code 里该用 `deepseek-v4.1-flash` 还是 `deepseek-v4.1-flash-1017`？

两者都提供 1,040,000 token 的上下文窗口、`$0.007/1M` 的缓存输入读取、工具调用、视觉，以及美国境内的 ZDR 资格。`deepseek-v4.1-flash-1017` 的新输入价格更低（`$0.08` 对 `$0.103/1M`），输出为 `$0.635/1M`；`deepseek-v4.1-flash` 的输出价格则略低（`$0.60/1M`）。对输入为主的 Claude Code 会话来说，`deepseek-v4.1-flash-1017` 总体上略便宜一些（每 30 轮会话 `$0.1350` 对 `$0.1430`）。

### 在开放权重模型上，Claude Code 的扩展思考能用吗？

能。Inference.net 的 `/v1/messages` endpoint 会把 Anthropic 的 `thinking` 和 `output_config.effort` 参数，映射到目标模型的推理档位上（DeepSeek V4.1 Flash 和 Kimi K3.1 Pro 上是 `none`、`low`、`high`、`max`；GLM-5.3 上是 `low`、`high`、`max`），并把 `thinking_delta` 块流式回传给 Claude Code。

### 能在零数据保留的前提下，让 Claude Code 的流量严格留在美国境内吗？

能。在使用美国境内托管的开放权重模型（`moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3`、`glm-5.3-flash`）时，设置 `ANTHROPIC_BASE_URL="https://us.api.inference.net"`。新建的 Inference.net 团队默认就开启[零数据保留](https://inference.net/zero-data-retention/)，prompt 绝不会被用来训练模型。

### 在 Claude Code 里如何中途切换模型？

如果你是用 `fast claude on` 或者 `inf pass on claude` 配置的 Claude Code，就在 Claude Code 里运行 `/model` 打开模型选择器，列表由 Inference.net 的模型目录填充。按 Enter 把该模型设为后续会话的模型，或者按 `s` 只切换当前会话。对手动配置 shell 的情况，重新导出 `ANTHROPIC_MODEL`（或者对应的角色变量）并重启 `claude`，也可以直接把确切的模型 ID 传给 `/model <model-id>`。

## 相关资源

- **配置文档：** [Claude Code 集成](https://inference.net/docs/integrations/claude-code/) · [Anthropic SDK 参考](https://inference.net/docs/api/anthropic-sdk/) · [Reasoning API](https://inference.net/docs/api/reasoning/)
- **模型页：** [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [GLM-5.3](https://inference.net/models/glm-5-3/)
- **相关指南与工具：** [Anthropic Messages API for Open Models](https://inference.net/guides/anthropic-messages-api-for-open-models/) · [Claude Code Alternatives](https://inference.net/guides/claude-code-alternatives/) · [Coding Agent Cost Calculator](https://inference.net/tools/coding-agent-cost-calculator/) · [Prompt Cache Calculator](https://inference.net/tools/prompt-cache-calculator/)

## 相关阅读与模型

返回全部指南

指南 2026 年 12 月 05 日

Claude Code 替代方案：harness、开放模型与成本

对比 Claude Code 的替代方案（Cursor、Cline、OpenCode、Codex CLI），或者继续用 Claude Code 跑 DeepSeek、GLM-5.3 和 Kimi K3.1 Pro，走 /v1/messages。

指南 2026 年 12 月 07 日

面向开放模型的 Anthropic Messages API：配置与定价

通过原生 Anthropic /v1/messages，用 Claude Code、各 SDK 和 prompt caching 调用 Kimi K3.1 Pro、Kimi K3.1 Pro Cyber、DeepSeek V4.1 Flash 和 GLM-5.3。

指南 2026 年 12 月 06 日

OpenCode 配置：DeepSeek V4.1 Flash、Kimi K3 与 GLM-5.3

可直接复制的 OpenCode opencode.json 配置，把 DeepSeek V4.1 Flash、Kimi K3.1 Pro 和 GLM-5.3 接到 Inference.net，附真实会话成本计算与 ZDR。

指南 2026 年 12 月 06 日

面向 LLM API 的 prompt 缓存：算法、键与代码

用 prompt caching 把多轮 LLM API 开销砍掉 44% 以上。对照 DeepSeek V4.1、Kimi K3.1 Pro 和 GLM-5.3 的 40 轮缓存账，附 SDK 代码。

探索 serverless 模型

对比开放权重模型与前沿模型、上下文窗口和每 token 定价。

Inference Pass 套餐

为编码 agent 和高批量的 OpenAI 兼容 API 负载提供可预测的按月访问。
