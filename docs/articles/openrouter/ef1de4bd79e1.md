---
vendor: openrouter
title: 什么是 agent harness？它如何工作
original_title: What Is an Agent Harness? How It Works, Explained
url: https://openrouter.ai/blog/insights/what-is-an-agent-harness
date: 2026-12-01
lang: zh
captured: 2026-12-03
extractor: readability-v1
translator: agent
status: translated
body_sha: 74e402167c55
---

# 什么是 agent harness？它如何工作

![什么是 agent harness？它如何工作](https://openrouter.ai/blog/images/what-is-an-agent-harness.png)![什么是 agent harness？它如何工作](https://openrouter.ai/blog/images/what-is-an-agent-harness-dark.png)

agent harness 是围绕 AI 模型的软件：它负责运行对话循环、执行工具、管理上下文，并落实权限与限制。当你让一个 coding agent 修复 bug 时，harness 会提供模型所需的文件和测试结果，然后执行模型请求的动作。

harness 提供给模型的工具与上下文，会影响 agent 能做什么，以及一次会话要花多少钱。每次调用都发送几十个工具定义的 harness，[可能比只在需要时加载工具的 harness 使用更多的输入 token](https://openrouter.ai/blog/tutorials/reduce-token-usage-ai-agents/)，即使两者使用同一个模型。

## 简要结论

- harness 检查模型请求的动作，执行被允许的动作，并返回其结果，好让模型决定接下来做什么。
- 两个使用同一模型的 harness，可能给模型提供对话历史的不同部分，并让它在任务的不同位置停下来。
- 在我们的小规模测试中，不启用缓存时，多加上 40 个未使用的工具，使 Haiku 的会话成本中位数从 $0.00082 升到 $0.00277。启用缓存后，44 工具配置的成本中位数为 $0.00071。
- 可以用 Ori Harness 把现有 agent 接到 OpenRouter，也可以用我们的 Agent SDK 和 cookbook 自己搭建。

## 什么是 agent harness？

AI agent harness 把模型 API 连接到执行环境，例如你的仓库、shell 和外部服务。Claude Code、Codex 和 Hermes Agent 都是例子。

在文本加工具的工作流中，模型会收到消息以及可用工具的描述。要请求某个动作时，它在结构化响应中返回工具名称和参数。例如，运行测试的请求会指明测试工具，并提供该工具所需的输入。

下面这段摘自我们 10 月 bug 修复运行的记录，展示了 Claude Haiku 5.5 通过 Chat Completions 请求两个工具：

```
{
  "finish_reason": "tool_calls",
  "message": {
    "role": "assistant",
    "content": null,
    "tool_calls": [
      {
        "id": "toolu_01WZ6P9cBkN8saE8hE5VNXSX",
        "type": "function",
        "function": { "name": "run_tests", "arguments": "{}" }
      },
      {
        "id": "toolu_01Bsk31sHj3a3K38PegJVXrK",
        "type": "function",
        "function": { "name": "list_files", "arguments": "{}" }
      }
    ]
  },
  "usage": { "prompt_tokens": 636, "completion_tokens": 50 }
}
```

在这个响应中，模型要求运行测试并列出项目的文件。harness 检查这两个工具调用是否有效、是否被允许，然后执行它们并把结果发回给模型。模型可以用这些结果决定接下来检查哪个文件、修复什么。

![agent harness 的六个组成部分，连接用户、模型 API 与执行环境。](https://openrouter.ai/blog/images/what-is-an-agent-harness-anatomy.png)

## agent harness 的组成部分

### 1. agent 循环

循环构造模型请求、处理回复、执行被允许的工具，并持续下去，直到满足某个停止条件。[Claude Code 这样描述它的循环](https://code.claude.com/docs/en/how-claude-code-works)：收集上下文、采取行动、验证结果。出错或一次尝试未完成之后，这一过程如何继续，由 harness 决定。

### 2. 工具

工具定义描述可用的动作及其参数。加载所有定义会增加发给模型的输入。[Claude Code 会延迟加载 MCP 工具定义](https://code.claude.com/docs/en/how-claude-code-works)，通过 tool search 发现它们，并在需要时加载更完整的定义。harness 可以[在每次调用时发送完整的工具目录](https://openrouter.ai/blog/insights/mcp-vs-cli-vs-skills/)、为任务挑选一个更小的集合，或者让模型在需要时自行发现更多工具。

### 3. 上下文

harness 决定哪些指令、消息和工具结果会进入下一次模型调用。把此前所有消息和工具结果都发过去，模型就能引用这些细节，但留给新信息的空间更少。裁剪旧结果或概括较早的消息可以腾出空间，不过[模型可能因此丢掉下一步所需的某个细节](https://openrouter.ai/blog/tutorials/context-rot/)。[Claude Code 会压缩长对话](https://code.claude.com/docs/en/how-claude-code-works)；长期有效的项目规则应写进 `CLAUDE.md`，而不是指望早期消息能在概括中幸存。

### 4. 权限

权限检查决定某个动作是否可以继续。sandbox 限制执行进程能访问哪些内容。[Codex 把这些控制分开](https://learn.chatgpt.com/docs/sandboxing)，因此你可以独立配置审批策略与文件系统或网络边界。在 prompt 里告诉模型避开敏感文件，靠的是模型遵循该指令。而配置为拒绝访问这些文件的 sandbox，能阻止运行在其中的工具读取它们。

### 5. 限制与停止

harness 可以在任务完成、达到轮次或花费限制、超时，或出现重复且无产出的动作时停止。限制检查的时机影响它能阻止什么。如果 harness 只在一次模型调用结束后才检查花费，那么这次调用可能已经把总额推过了预算。

### 6. 会话

harness 可以保存一次会话的消息、工具结果以及相关的审批状态。工作恢复时，它重新加载保存的记录，并把相关历史放进后续的模型请求。哪些审批仍然有效，取决于 harness 的策略。例如，恢复后的会话所保存的历史可能显示某个工具改动了一条数据库记录。这段历史并不会撤销该改动，所以要恢复记录需要另外执行一个动作。

## 循环的一轮如何运作

当模型请求编辑文件时，harness 依据权限检查该请求，在允许时执行编辑，并记录结果。随后它的停止规则决定模型能否继续工作。

![示例 agent 循环：从构造请求，到权限检查、工具执行、返回结果与停止。](https://openrouter.ai/blog/images/what-is-an-agent-harness-loop.png)

- **构造请求。** 拼装指令、可用工具和保留的对话历史。
- **调用模型。** 检查其响应与完成状态。正常回答可能就完成了任务；出错或被截断的响应需要另行处理。
- **校验并授权工具调用。** 检查工具名称、参数与权限。被拒绝的调用不会执行。
- **执行被允许的动作。** 把结果或可据以行动的报错放回对话。有依赖的动作按顺序执行；相互独立的调用适合并行执行。
- **检查进度与限制。** 需要时停止，或者带着更新后的上下文准备下一次请求。

随着循环推进，每个工具结果都会为模型增加需要考量的信息。为了让后续请求不超出模型的上下文上限，harness 可能缩短过长的输出或概括较早的消息，同时尽量保留未完成任务所需的细节。

我们用一个针对 OpenRouter API 搭建的最小 harness，测试 agent 能否修复购物车计算中的两个 bug。小计忽略了每件商品的数量；折扣只在超过 100 时才生效，而它本该在正好等于 100 时也生效。

在四次模型调用中，Haiku 请求了测试结果与文件信息，读取受影响的文件，请求编辑并再次运行测试，然后返回最终答案。harness 执行了这些工具请求，并在每次调用后把结果回传给 Haiku。

开发者可以自己实现这个循环，也可以用框架或 SDK 处理模型调用、工具执行与对话历史。然后他们配置组成自己 harness 的工具、权限与限制。

## Harness、framework 与 SDK 的区别

| 术语 | 它提供什么 |
| --- | --- |
| Harness | 运行中的系统，包含选定的工具、指令、上下文策略、权限与限制。 |
| Framework | 一种可复用的方式，用来组织 agent 的各个步骤，例如调用模型、运行工具、根据结果决定下一步。 |
| SDK | 用来使用某个平台的库与接口，有时包含 agent 循环。 |

我们的 [Agent SDK](https://openrouter.ai/docs/agent-sdk/overview) 提供 `callModel` 来调用模型、执行工具并跟踪对话。你围绕这些函数选择工具、权限与限制，从而搭建自己的 harness。

## harness 会改变模型的成本吗？

harness 控制它发送多少输入、多久调用一次模型，以及如何配置缓存。会话记录显示用户在不同任务上使用各 harness 的花费。受控测试则固定任务、只改变某一项设置（例如工具定义的数量），以考察该设置如何影响成本。

### 不同 harness 的会话成本

我们 10 月的会话成本快照给出截至 2026 年 10 月 18 日的 30 天内、以美元计的会话费用中位数。不同 harness 服务不同的用户与任务，因此这些并不是受控对比。

| 模型与 harness | 1 轮 | 2–9 轮 | 10–49 轮 | 50+ 轮 |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 · Claude Code | $0.136 | $0.305 | $1.390 | $9.092 |
| Claude Opus 5.5 · Codex | $0.062 | $0.540 | $4.147 | n/a |
| Claude Opus 5.5 · Hermes Agent | $0.021 | $0.200 | $1.340 | $8.480 |
| Claude Opus 5.5 · Kilo Code | $0.155 | $0.368 | $1.678 | $8.248 |
| Claude Sonnet 5.5 · Claude Code | $0.071 | $0.155 | $0.596 | $4.347 |
| Claude Sonnet 5.5 · Codex | $0.032 | n/a | n/a | n/a |
| Claude Sonnet 5.5 · Hermes Agent | $0.022 | $0.085 | $0.534 | $3.923 |
| Claude Sonnet 5.5 · Kilo Code | n/a | $0.193 | $0.812 | $4.794 |
| GPT-6.1 Sol · Claude Code | $0.042 | $0.102 | $0.396 | $2.238 |
| GPT-6.1 Sol · Codex | $0.030 | $0.100 | $0.469 | $2.708 |
| GPT-6.1 Sol · Hermes Agent | $0.021 | $0.070 | $0.424 | $3.096 |
| GPT-6.1 Sol · Kilo Code | n/a | $0.155 | $0.539 | $2.395 |

来源：OpenRouter 会话成本快照，取自 2026 年 10 月 19–20 日。要查询 `GET /api/v1/datasets/session-cost`，请把你的 OpenRouter API key 作为 bearer token 发送。我们的[会话成本 API 参考](https://openrouter.ai/docs/api/api-reference/datasets/cost-per-session-by-harness-and-model)展示了该请求，并说明了响应字段。“n/a” 表示快照中没有提供数值。

对 Opus 而言，2–9 轮区间的中位数在 Codex 上比 Hermes 高 2.7 倍。这一差异并不能单独归因于 harness 开销。处于同一轮次区间的会话仍可能包含不同的任务和输入长度。为了考察某个具体机制，我们改变了同一任务下发送的工具。

### 工具与缓存的受控测试

我们对六种配置各把双 bug 任务跑了五次，每次运行之间重置项目。30 次运行全都修复了两个 bug。四种配置使用 Haiku，分别配 4 个或 44 个工具，缓存开或关；另外两种使用 GPT-6 Luna，采用自动缓存。多出的 40 个工具是未被使用的合成定义。

![按轮次统计的输入 token：四个必需工具，对比四个必需工具加 40 个未使用的定义。](https://openrouter.ai/blog/images/what-is-an-agent-harness-tokens.png)

按轮次的测量对每种工具数量使用三次运行，而下方的配置表报告每种设置五次运行的结果。图表显示第一轮为 636 对 5,396 个输入 token，相差 4,760。随着工具结果累积成历史，后续的差值也保持在这个量级附近。

| 模型 | 工具数 | 缓存 | 轮次 | Prompt token | 缓存 token | 会话成本中位数 |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | 4 | 关 | 4 | 5,149 | 0 | $0.00082 |
| Claude Haiku 5.5 | 4 | 开 | 4 | 5,140 | 3,853 | $0.00052 |
| Claude Haiku 5.5 | 44 | 关 | 4 | 24,299 | 0 | $0.00277 |
| Claude Haiku 5.5 | 44 | 开 | 4 | 24,180 | 22,897 | $0.00071 |
| GPT-6 Luna | 4 | 自动 | 5 | 2,007 | 0 | $0.00033 |
| GPT-6 Luna | 44 | 自动 | 5 | 11,519 | 10,706 | $0.00030 |

来源：我们 2026 年 10 月 22–23 日的测试结果。这些小任务的结果仅作示例，并不是对模型或 harness 的总体排名。

未启用缓存时，Haiku 的 44 工具会话成本约为四工具版本的 3.4 倍。启用缓存后，其中位数降至 $0.00071。Luna 尽管工具目录更大，报告的成本却很接近，因为 44 工具配置中缓存复用相当多。

在另一项预算停止测试中，$0.001 的限制在第二轮后让 44 工具的运行停下，此时已花到 $0.00119，而测试仍未通过。调用后的检查只是发现了超支，而不是阻止它。

比较会话成本时，要检查每种配置是否完成了任务。要理解收费，可看 harness 发送了多少输入 token，以及 provider 从缓存读取了多少、写入了多少。[Prompt caching](https://openrouter.ai/docs/guides/best-practices/prompt-caching) 取决于模型、provider、前缀和缓存寿命。更大的 prompt 在复用时可能更便宜，但本实验并不能证明未使用的工具能提升效率。

## 在 OpenRouter 上，哪些 CLI agent harness 占用的 token 最多？

我们 2026 年 9 月 22 日至 10 月 21 日的快照显示，按 CLI agent 的 token 量排名，Hermes Agent、Claude Code 和 Kilo Code 位居前三，分别为 53.1T、39.2T 和 26.0T 个 token。Cline、pi 和 Codex 也进入前十。

token 量描述的是通过 OpenRouter 的使用情况，而非任务质量或整体市场份额。当前视图见 [CLI agent 排名](https://openrouter.ai/apps/category/coding/cli-agent)。使用 Ori Harness，受支持的 coding agent 可以管理你的文件与工具，同时通过 OpenRouter 发送模型请求。

## OpenRouter 在 harness 中的位置

harness 管理它本地的循环、工具、权限与会话。我们通过一个 API 把 harness 的模型请求路由到各 provider。

![harness 连接到 OpenRouter，以获得模型访问、provider 路由、缓存、server 工具、guardrails 与 tracing。](https://openrouter.ai/blog/images/what-is-an-agent-harness-openrouter.png)

[Ori Harness](https://openrouter.ai/ori/harness) 通过 OAuth 登录和模型选择，把受支持的 agent CLI 配置为使用 OpenRouter。你继续使用同一个 agent，但所选模型必须支持该 agent 所需的功能（例如 tool calling），工作流才能正常运行。

在请求侧，我们提供：

- [模型回退](https://openrouter.ai/docs/guides/routing/model-fallbacks)与 [Auto Exacto](https://openrouter.ai/docs/guides/routing/auto-exacto)，用于模型可用性和 tool calling 的 provider 选择。
- 带粘性路由的 [Prompt caching](https://openrouter.ai/docs/guides/best-practices/prompt-caching)，以提高复用。provider 变更（包括 Auto Exacto 的重排序）仍可能造成未命中。
- [Server 工具](https://openrouter.ai/docs/guides/features/server-tools)，包括搜索、subagent 委派与 advisor 调用，受 API 支持与配置限制。
- [Guardrails](https://openrouter.ai/docs/guides/features/guardrails)，用于分配的花费与访问策略；以及 [Broadcast](https://openrouter.ai/docs/guides/features/broadcast)，用于导出配置好的请求 trace。

我们 10 月的 Chat Completions Tool Search 请求返回了 HTTP 400。当前的 [Tool Search 文档](https://openrouter.ai/docs/guides/features/server-tools/tool-search?utm_source=chatgpt.com)区分了 Responses/Messages 的 server 工具格式与 Chat Completions 的 deferred-tools 协议。启用 Tool Search 之前，先确认你的 harness 是通过 Chat Completions、Responses 还是 Messages 发送请求，然后使用该 API 文档中规定的请求格式。

在构建自定义 agent 时，你仍然需要决定它能运行哪些工具、什么时候必须请求审批，以及它在各次调用之间携带哪些信息。我们的 Agent SDK 提供循环与工具处理函数，你可以围绕这些决策进行配置。

## 构建你自己的 harness

| harness 部件 | 配方或文档 |
| --- | --- |
| 循环、工具与限制 | [Agent SDK](https://openrouter.ai/docs/agent-sdk/overview) 与[停止条件](https://openrouter.ai/docs/agent-sdk/call-model/stop-conditions) |
| 无头应用 | [构建你自己的无头 agent](https://openrouter.ai/docs/cookbook/building-agents/create-headless-agent) |
| 终端界面 | [构建你自己的 agent TUI](https://openrouter.ai/docs/cookbook/building-agents/create-agent-harness-tui) |
| 长时间运行与可恢复状态 | [长时程 agent](https://openrouter.ai/docs/cookbook/building-agents/long-horizon-agents) |
| 上下文压缩 | [压缩 agent 会话](https://openrouter.ai/docs/cookbook/building-agents/compact-agent-sessions-with-scaledown) |
| 权限 | [工具审批与状态](https://openrouter.ai/docs/agent-sdk/call-model/tool-approval-state) 和 [human-in-the-loop 控制](https://openrouter.ai/docs/cookbook/building-agents/hitl-tools) |
| 检查或拦截调用 | [生命周期钩子](https://openrouter.ai/docs/agent-sdk/call-model/lifecycle-hooks) |
| 重复且无产出的动作 | [Doom-loop 检测](https://openrouter.ai/docs/agent-sdk/call-model/doom-loop-detection)与 [supervisor 配方](https://openrouter.ai/docs/cookbook/building-agents/detect-agent-loops-with-scaledown) |
| 委派 | [Subagent 配方](https://openrouter.ai/docs/cookbook/building-agents/subagent-server-tool) |
| 引导式起点 | [用 Agent SDK 构建你自己的 harness](https://openrouter.ai/blog/tutorials/create-agent-harness-with-agent-sdk/) |

从一个任务所需的工具开始，然后检查 agent 能否在遵守审批规则与花费限制的前提下正确完成它。

## 常见问题

### 机器学习里的 harness 是什么？

harness 是用于运行或评估某个系统的外围软件。agent harness 则专门管理模型调用、工具、上下文与执行控制。这个词也可以指一套测试装置；另外，Harness 也是一家 CI/CD 公司的名字。

### 什么是 harness engineering？

harness engineering 指通过指令、工具、上下文处理、执行控制与反馈循环来改进 agent。这些改动会影响模型执行任务的方式，却不改变它训练好的权重。

### Claude Code 是 harness 吗？

是。Claude Code 提供工具，管理发给模型的上下文，并运行收集信息、采取行动、检查结果这一过程。

### 使用工具需要一个 harness 吗？

你需要有软件来执行工具请求并返回其结果。SDK 或托管服务可以提供这一执行层。对于单次工具交互，你不需要构建一个完整的自定义 harness。

## 后续步骤

[安装 Ori Harness](https://openrouter.ai/ori/harness)，把受支持的 agent 接到 OpenRouter。对于自定义工作流，先从[无头 agent 配方](https://openrouter.ai/docs/cookbook/building-agents/create-headless-agent)开始，然后围绕你需要它完成的任务，加上上下文管理、审批规则与限制。
