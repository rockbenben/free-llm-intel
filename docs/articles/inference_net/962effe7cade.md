---
vendor: inference_net
title: 使用开放权重模型运行 Claude 代码：设置和成本
original_title: Run Claude Code with Open-Weight Models: Setup & Cost
url: https://inference.net/guides/claude-code-with-open-weight-models
date: 2026-12-07
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: mt
status: translated
body_sha: 43653118f0d0
---

deepseek-v4.1-flash-1017

输入 $0.08/1M 输出 $0.635/1MCached $0.007/1M1M 上下文

1M 上下文、低成本编码和大批量自动化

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

## 直接回答：无需代理即可将 Claude Code 连接到开放权重模型

Inference.net 在 `POST https://api.inference.net/v1/messages` 上原生提供 Anthropic Messages API，因此您可以在 1M 上下文开放权重模型（[`moonshotai/kimi-k3.1-pro`](https://inference.net/models/kimi-k3-1-pro/)、[`deepseek-v4.1-flash`](https://inference.net/models/deepseek-v4-1-flash/)、[`deepseek-v4.1-flash-1017`](https://inference.net/models/deepseek-v4-1-flash-1017/) 和[`glm-5.3`](https://inference.net/models/glm-5-3/)) 直接通过设置 `ANTHROPIC_BASE_URL="https://api.inference.net"` 并覆盖 Claude Code 的模型环境变量。不需要本地代理、适配器服务器或 LiteLLM sidecar。

工具调用、流式 SSE 事件、扩展思维（`thinking` 和 `output_config.effort`）、自动前缀缓存和[零数据保留](https://inference.net/zero-data-retention/) 在以下每个经过验证的模型中开箱即用。

## 已验证Claude Code的环境变量

将所有五个 Claude 代码模型变量导出到一起，以便主会话、`/model` 别名、后台压缩和子代理全部路由到 Inference.net，而不是回退到默认的 Claude 模型 ID。这些变量名称与 [Claude 代码集成文档](https://inference.net/docs/integrations/claude-code/) 完全匹配。

### 分层多模型设置（推荐用于质量和成本）

将复杂的规划和架构编辑路由至 `moonshotai/kimi-k3.1-pro`（`$1.80` / `$0.198` 缓存 / `$9.00`），平衡编码转向 `glm-5.3`（`$0.277` / `$0.055` 缓存 / `$3.00`），并将大容量子代理搜索和测试循环路由至 `deepseek-v4.1-flash`（`$0.103` / `$0.007` 缓存 / `$0.60`) 或 `deepseek-v4.1-flash-1017` (`$0.08` / `$0.007` 缓存 / `$0.635`):

巴什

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

### 单模型预算设置（`deepseek-v4.1-flash` 或 `deepseek-v4.1-flash-1017`）

为了使每个 Claude Code 角色的每次会话支出最低，请将所有五个变量绑定到 DeepSeek V4.1 Flash：

巴什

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

## 使用 `fast` CLI 或推理通行证 (`inf` CLI) 进行单命令设置

如果您更喜欢具有自动备份和恢复功能的托管 `~/.claude/settings.json` 更新，请使用 `@inference/fast`：

巴什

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

使用 `fast claude status` 检查活动接线，或使用 `fast claude off` 恢复原始 `~/.claude/settings.json` 备份。

使用 Inference Pass 订阅的团队可以改为使用 `@inference/cli` 连接：

巴什

```
npm install -g @inference/cli
inf auth login
inf pass on claude
inf pass status
```

运行 `inf pass doctor` 修复漂移的设置或旋转的密钥，运行 `inf pass off claude` 彻底断开连接。

## 实时定价和 1M 上下文规格（2026 年 12 月 7 日验证）

以下所有模型 ID、上下文窗口和每 1M 代币费率均于 **2026-12-07** 针对 `GET https://api.inference.net/v1/models` 和 `https://inference.net/models.json` 进行了验证。列出的每个开放权重模型都支持本机 `/v1/messages`、工具调用、推理工作、仅限美国的服务 (`https://us.api.inference.net`) 和默认的[零数据保留](https://inference.net/zero-data-retention/)：

|型号 ID |上下文/最大输出|新投入（$/100 万美元）|缓存读取 ($/1M) |缓存折扣 |产出（$/1M）|最佳Claude·代码角色 |型号页面|
| --- | --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | 1,040,000 / 393,216 | `$0.08` | `$0.007` | 91.3% | `$0.635` |Haiku/分代理/日常司机| [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) |
| `deepseek-v4.1-flash` | 1,040,000 / 393,216 | `$0.103` | `$0.007` | 93.2% | `$0.60` |快速编码和子代理循环 | [DeepSeek V4.1 闪存](https://inference.net/models/deepseek-v4-1-flash/) |
| `glm-5.3-flash` | 1,048,576 / 262,144 | `$0.10` | `$0.029` | 71.0% | `$0.35` |输出密集型重构和多模式 | [GLM-5.3-闪光灯](https://inference.net/models/glm-5-3-flash/) |
| `glm-5.3` | 1,048,576 / 943,718 | `$0.277` | `$0.055` | 80.1% | `$3.00` | Sonnet 插槽和长多文件编辑 | [GLM-5.3](https://inference.net/models/glm-5-3/) |
| `moonshotai/kimi-k3.1-pro` | 1,048,576 / 1,048,576 | `$1.80` | `$0.198` | 89.0% | `$9.00` |主要/作品规划和建筑| [基米K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) |
| `claude-sonnet-4-6` | 1,000,000 / 128,000 | `$3.00` | `$0.30` | 90.0%* | `$15.00` |参考专有基线| [型号目录](https://inference.net/models/) |
| `claude-opus-5` | 1,000,000 / 128,000 | `$5.00` | `$0.50` | 90.0%* | `$25.00` |参考边界基线| [型号目录](https://inference.net/models/) |

**专有的 Claude 路由使用显式的 `cache_control` 断点，并在未命中时产生单独的缓存写入费用。 Inference.net 上的开放权重模型按标准新鲜输入定价计费缓存未命中，且缓存写入附加费为零。*

## 自动前缀缓存成本数学（30 回合 Claude Code 会话）

Claude Code 每次都会重新发送系统指令、工具模式、`CLAUDE.md` 规则并读取文件。在 **30 回合的功能实现或重构**中，消耗 **5,000,000 个总输入令牌**，**90% 前缀缓存命中率**（`500,000` 未缓存的新鲜输入令牌 + `4,500,000` 缓存的输入读取）和 **100,000 个输出令牌**，自动前缀缓存主导会话经济性：

|型号或配置|新输入（0.5M）|缓存读取（4.5M）|输出（0.1M）|缓存 30 回合会话 |未缓存的会话 |缓存节省 |
| --- | --- | --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` | `$0.0400` | `$0.0315` | `$0.0635` | **`$0.1350`** | `$0.4635` | 70.9% |
| `deepseek-v4.1-flash` | `$0.0515` | `$0.0315` | `$0.0600` | **`$0.1430`** | `$0.5750` | 75.1% |
| `glm-5.3-flash` | `$0.0500` | `$0.1305` | `$0.0350` | **`$0.2155`** | `$0.5350` | 59.7% |
| `glm-5.3` | `$0.1385` | `$0.2475` | `$0.3000` | **`$0.6860`** | `$1.6850` | 59.3% |
| `moonshotai/kimi-k3.1-pro` | `$0.9000` | `$0.8910` | `$0.9000` | **`$2.6910`** | `$9.9000` | 72.8% |
| **分层分割（20% Kimi K3.1 Pro + 80% DeepSeek V4.1 Flash）** | `$0.2212` | `$0.2034` | `$0.2280` | **`$0.6526`** | `$2.4400` | 73.3% |
| `claude-sonnet-4-6`（基线无写入费）| `$1.5000` | `$1.3500` | `$1.5000` | **`$4.3500`** | `$16.5000` | 73.6% |
| `claude-opus-5`（基线无写入费）| `$2.5000` | `$2.2500` | `$2.5000` | **`$7.2500`** | `$27.5000` | 73.6% |

此工作负载中的三个数字非常突出：

- **前缀缓存将 DeepSeek V4.1 Flash 削减了 75.1%：** 30 轮会话从 `$0.5750` 无缓存下降到 **`$0.1430`** 缓存（`deepseek-v4.1-flash-1017` 上的 `$0.1350`），比 `claude-sonnet-4-6` (`$4.35`) 便宜 **30 倍以上**。
- **分层角色路由比专有 Sonnet 领先 85.0%：** 将 20% 的计划轮次分配给 `moonshotai/kimi-k3.1-pro`，将 80% 的搜索、编辑和子代理轮次分配给 `deepseek-v4.1-flash`，从而将混合会话带到 **`$0.6526`**（在人为缓存写入费用之前，比 `claude-sonnet-4-6` 低 6.7 倍）。
- **完整仓库 Kimi K3.1 Pro 从 `$9.90` 下降到 `$2.69`：** 保持前缀稳定可解锁 `$0.198/1M` 缓存读取（89.0% 折扣），缓存写入标记为零。

在[编码代理成本计算器](https://inference.net/tools/coding-agent-cost-calculator/) 和[提示缓存计算器](https://inference.net/tools/prompt-cache-calculator/) 中对您的确切存储库大小、回合深度和团队席位数进行建模。

## 验证设置并排除常见错误

在开始长重构之前，对 `/v1/messages` 运行快速检查：

卷曲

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

常见的设置错误和修复：

- **`404 Not Found`：** 从 `ANTHROPIC_BASE_URL` 中删除 `/v1`。它必须是 `https://api.inference.net`（或 `https://us.api.inference.net`）。
- **zsh 中的 `no matches found: ...[1m]`：** 始终将以 `[1m]` 结尾的模型 ID 用单引号 (`'moonshotai/kimi-k3.1-pro[1m]'`) 括起来。
- **子代理失败或命中 Claude 计费：** 验证所有五个模型环境变量是否已在以 `claude` 开头的 shell 中导出（`ANTHROPIC_MODEL`、`ANTHROPIC_DEFAULT_OPUS_MODEL`、`ANTHROPIC_DEFAULT_SONNET_MODEL`、`ANTHROPIC_DEFAULT_HAIKU_MODEL` 和 `CLAUDE_CODE_SUBAGENT_MODEL`）。
- **`401 Unauthorized`：** 确认 `ANTHROPIC_AUTH_TOKEN` 持有 [API 密钥](https://inference.net/dashboard/api-keys/) 中的有效 `inf_sk_...` 密钥。

## 常见问题

### 我需要 LiteLLM 或代理才能在 Claude Code 中运行开放权重模型吗？

不需要。Inference.net 原生为 `moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3` 和 `glm-5.3-flash` 实现 Anthropic 的 `POST /v1/messages` 端点。设置 `ANTHROPIC_BASE_URL="https://api.inference.net"` 直接连接 Claude Code。

### 我应该在Claude Code中使用 `deepseek-v4.1-flash` 还是 `deepseek-v4.1-flash-1017` ？

两者都提供 1,040,000 个令牌上下文窗口、`$0.007/1M` 缓存输入读取、工具调用、愿景和 US ZDR 资格。 `deepseek-v4.1-flash-1017` 与 `$0.635/1M` 输出的新鲜投入定价较低（`$0.08` 与 `$0.103/1M`），而 `deepseek-v4.1-flash` 的输出定价稍低（`$0.60/1M`）。对于输入量大的Claude Code会话，`deepseek-v4.1-flash-1017` 总体上稍微便宜一些（`$0.1350` 与 `$0.1430` 每 30 回合会话）。

### Claude Code 中的扩展思维在开放权重模型上有效吗？

是的。 Inference.net 的 `/v1/messages` 端点将 Anthropic `thinking` 和 `output_config.effort` 参数映射到目标模型的推理工作（DeepSeek V4.1 Flash 和 Kimi K3.1 Pro 上的 `none`、`low`、`high`、`max`；`low`、 GLM-5.3 上的 `high`、`max`）并将 `thinking_delta` 块流回 Claude 代码。

### 我可以将 Claude Code 流量严格保留在美国并实现零数据保留吗？

是的。使用美国托管的开放重量模型（`moonshotai/kimi-k3.1-pro`、`deepseek-v4.1-flash`、`deepseek-v4.1-flash-1017`、`glm-5.3`、`glm-5.3-flash`）时设置`ANTHROPIC_BASE_URL="https://us.api.inference.net"`。新的 Inference.net 团队默认启用[零数据保留](https://inference.net/zero-data-retention/)，并且从不使用提示来训练模型。

### 如何在 Claude Code 中的会话中切换模型？

如果您使用 `fast claude on` 或 `inf pass on claude` 配置了 Claude Code，请在 Claude Code 内运行 `/model` 以打开从 Inference.net 目录填充的模型选择器。按 Enter 为将来的会话设置模型，或按 `s` 仅切换当前会话。对于手动 shell 设置，请重新导出 `ANTHROPIC_MODEL`（或相关角色变量）并重新启动 `claude`，或将准确的模型 ID 直接传递给 `/model <model-id>`。

## 相关资源

- **设置文档：** [Claude 代码集成](https://inference.net/docs/integrations/claude-code/) · [Anthropic SDK 参考](https://inference.net/docs/api/anthropic-sdk/) · [推理 API](https://inference.net/docs/api/reasoning/)
- **型号页面：** [Kimi K3.1 Pro](https://inference.net/models/kimi-k3-1-pro/) · [DeepSeek V4.1 Flash](https://inference.net/models/deepseek-v4-1-flash/) · [DeepSeek V4.1 Flash 1017](https://inference.net/models/deepseek-v4-1-flash-1017/) · [GLM-5.3](https://inference.net/models/glm-5-3/)
- **相关指南和工具：** [开放模型的Anthropic消息 API](https://inference.net/guides/anthropic-messages-api-for-open-models/) · [Claude 代码替代方案](https://inference.net/guides/claude-code-alternatives/) · [编码代理成本计算器](https://inference.net/tools/coding-agent-cost-calculator/) · [提示缓存计算器](https://inference.net/tools/prompt-cache-calculator/)

## 相关阅读和模型

返回所有指南

指南2026 年 12 月 05 日

Claude Code替代方案：利用、开放模型和成本

比较 Claude Code 替代方案（Cursor、Cline、OpenCode、Codex CLI）或通过 /v1/messages 将 Claude Code 保留在 DeepSeek、GLM-5.3 和 Kimi K3.1 Pro 上。

指南2026 年 12 月 7 日

适用于开放模型的Anthropic消息 API：设置和定价

使用 Claude 代码、SDK 和提示缓存，通过本机 Anthropic /v1/messages 调用 Kimi K3.1 Pro、Kimi K3.1 Pro Cyber、DeepSeek V4.1 Flash 和 GLM-5.3。

指南2026 年 12 月 6 日

OpenCode 设置：DeepSeek V4.1 Flash、Kimi K3 和 GLM-5.3

将 DeepSeek V4.1 Flash、Kimi K3.1 Pro 和 GLM-5.3 的 OpenCode opencode.json 配置复制粘贴到 Inference.net 上，并包含实际会话成本数学和 ZDR。

指南2026 年 12 月 6 日

LLM API 的提示缓存：数学、密钥和代码

通过即时缓存，将多轮 LLM API 支出减少 44% 以上。将 DeepSeek V4.1、Kimi K3.1 Pro 和 GLM-5.3 上的 40 转缓存数学与 SDK 代码进行比较。

探索无服务器模型

比较开放权重模型和前沿模型、上下文窗口和每个代币的定价。

推理通行证计划

编码代理和大容量 OpenAI 兼容 API 工作负载的可预测每月访问量。
