---
vendor: openrouter
title: LLM API key 泄露了？现在该做什么
original_title: LLM API Key Leaked? What to Do Now
url: https://openrouter.ai/blog/tutorials/llm-api-key-leaked
date: 2026-12-08
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: agent
status: translated
body_sha: ebcc60d8bf51
---

# LLM API key 泄露了？现在该做什么

OpenRouter ·12/8/2026

![LLM API Key Leaked? What to Do Now](https://openrouter.ai/blog/images/llm-api-key-leaked.png)![LLM API Key Leaked? What to Do Now](https://openrouter.ai/blog/images/llm-api-key-leaked-dark.png)

如果你的 LLM API key 泄露在了公开仓库、客户端 bundle 或者部署日志里，那么任何拿到这串字符的人，都能在你的 key 失效之前把额度花掉。在 OpenRouter 上，一个没有额度上限的 key 可以花光你的全部余额，其中也包括自动充值进来的那部分。

修复只需要几分钟。先禁用这个 key，查清它花了多少，再把你的应用迁移到一个新 key 上，最后给每一个 key 都设上额度上限和有效期，这样下一次泄露就会停在你设定的上限处。如果这个 key 现在仍然有效，请从第 1 步开始；如果你只是想给其他 key 加上上限，可以直接跳到第 4 步。

## Tl;dr（速览）

- 先禁用那个已经暴露的 key。这个操作可以撤销，而且能立刻拦住请求。
- 在 Activity 页面按 API key 过滤，看看它花了多少，并在归档该 key 之前先把这份数据导出。
- 创建一个带额度上限（`limit` 和 `limit_reset`）和有效期（`expires_at`）的替代 key，并更新你的环境变量。
- 当剩余额度不足以覆盖某个请求时，有上限的 key 会返回 HTTP 402；额度完全用尽之后则返回 HTTP 403。被禁用或删除的 key 返回 HTTP 401。
- 设置 key 的最长存活时间以及工作区预算，然后在 Security settings 页面上把其余的 key 都审计一遍。

![Diagram of the four-step leaked API key response: disable key, audit spend, rotate credentials, and add spend limits and expiry.](https://openrouter.ai/blog/images/llm-api-key-leaked-checklist.png)

## 如果你的 API key 泄露了会怎样？

任何人只要拿到一个泄露的 key，就能一直以你的账号计费发出推理请求，直到这个 key 被禁用、删除、过期，或者被额度上限拦住为止。我们的[认证文档](https://openrouter.ai/docs/api-reference/authentication)说得很直白：“一个没有上限的 key，会让泄露出去的 key 或者失控的 agent 花光你的全部余额，其中也包括所有自动充值的部分。”

[在引导流程中为你创建的 key](https://openrouter.ai/docs/api-reference/authentication)会带上 100 美元的额度上限，并在 180 天之后过期。当某个 key 达到它的上限时，我们会拒绝它的请求，直到你提高上限或者额度被重置。

2026 年 10 月 21 日发生一起安全披露事件之后，Railway [告知其用户](https://blog.railway.com/p/security-disclosure-recommendation-check-for-unexpected-openrouter-usage)，要禁用所有可能已经暴露的 OpenRouter key，检查 Activity，并用新的 key 重新部署。下面的步骤遵循的正是这个顺序。

## 1. 禁用或删除该 key，阻止别人继续使用

打开 [Security settings](https://openrouter.ai/docs/guides/overview/auth/security-settings) 中的 Key safety 标签页。每个 key 那一行都有禁用和归档操作，你也可以同时对多个 key 执行操作。禁用是可撤销的；归档则是永久操作，需要你输入 archive 来确认。请先禁用，等你在第 2 步把该 key 的历史记录导出之后，再去归档。

如果用的是[管理 key](https://openrouter.ai/docs/guides/overview/auth/management-api-keys)，可以发送 [`PATCH /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/update-an-api-key) 并带上 `"disabled": true` 来禁用一个 key，或者发送 [`DELETE /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/delete-an-api-key) 把它删除。

要确认这个 key 确实被挡住了，用它发一个请求即可。我们的[错误文档](https://openrouter.ai/docs/api_reference/errors-and-debugging)把被禁用的 key 归在 HTTP 401 之下，和无效 key 是同一个状态码。2026 年 10 月 30 日，我们用一个并不存在的 key（也就是删除后的 key 看上去的样子）发了一个请求，结果它以 HTTP 401 失败。

```
{"error":{"message":"User not found.","code":401}}
```

本文并没有为被禁用的 key 捕获响应体。请确认响应状态是 HTTP 401，而不是 400、429 或 5xx，因为后者可能出于与 key 无关的原因而失败。如果旧 key 仍然能返回补全结果，或者返回了非 401 的错误，请检查一下你禁用的是不是正确的那个 key，然后重新测试。

## 2. 查清泄露的 key 花掉了多少

在 [Activity 页面](https://openrouter.ai/docs/guides/features/activity)上，按 API key 过滤，并把时间范围限定在该 key 暴露的那段时间里。重点留意那些你没有用过的模型、你的服务本来并不会运行的时间段里产生的花费，以及你不认识的应用。

点任意卡片上的 View logs，就会打开带着相同过滤条件的 [Logs](https://openrouter.ai/docs/guides/features/logs)。每一次生成都会显示模型、提供商、token 和成本。只有在 Input & Output Logging 原本就已开启的情况下，prompt 文本才会显示出来。

在归档该 key 之前，先把证据导出。把分组方式设为 API Key，打开某个指标卡片，然后在选项菜单里选 Export to…，即可导出覆盖 1 小时、1 天、1 个月或 1 年的 CSV 或 PDF（[Activity Export cookbook](https://openrouter.ai/docs/cookbook/administration/activity-export)）。如果用的是管理 key，可以用 [POST /api/v1/analytics/query](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) 按该 key 的 hash 过滤用量。

## 3. 创建一个新 key，并把应用迁移过去

[API Key Rotation cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-rotation)讲的是：在一次计划内的切换中，让两个 key 同时保持有效，最后再删除旧的那个。对于已经泄露的 key，顺序要反过来。几分钟的停机，比一个暴露出去的 key 代价小得多，所以请先禁用，再部署替代品。

如果用的是管理 key，[POST /api/v1/keys](https://openrouter.ai/docs/api/api-reference/api-keys/create-a-new-api-key) 会接受下面这些字段。

- name，长度为 1 到 256 个字符。
- `limit`，以美元计的额度上限。
- limit_reset，可以设为 daily、weekly 或 monthly。重置发生在 UTC 午夜，而每周从周一到周日计算。
- expires_at，一个 ISO 8601 的 UTC 时间戳，必须精确到秒，例如 2027-06-30T23:59:59Z。

明文 key 只会返回一次。请把它存进环境变量或者密钥管理器，绝不要放进代码库里。你无法给已有的 key 追加有效期，因为更新 endpoint 并没有 expires_at 字段，所以老 key 只能替换掉。

**4. 给每一个 key 都设上消费上限和有效期**

我们建议给每一个 key 都设一个额度上限，并把它与有效期以及下面这些账号级控制结合起来。

| 设置 | 在哪里设置 | 作用 |
| --- | --- | --- |
| 带重置的额度上限 | Key settings，或 `limit` 与 `limit_reset` | 按天、按周或按月在上限处停住该 key。剩余额度不足以覆盖请求时返回 402，额度完全用尽之后返回 403 |
| 有效期 | 创建 key 时的 `expires_at` | 该 key 在到期日停止工作 |
| 最长 key 存活时间 | Privacy settings | 拒绝那些永不过期、或者过期时间晚于最长存活时间的 key 所发出的请求，其中也包括已有的 key 和 OAuth key |
| 工作区预算 | Workspace budgets | 对工作区的总花费设置按天、按周、按月或终身的顶格上限。达到时返回 403 |
| IP 白名单（Enterprise） | Security settings | 以 403 拒绝来自其他 IP 地址的推理请求。不适用于管理 key |
| Sensitive Info guardrail 的 Secrets 预设 | Guardrails | 在 prompt 中检测 OpenRouter key（sk-or-v1- 加 64 个十六进制字符）以及其他机密，然后将其打码或以 403 直接阻断 |

最长 key 存活时间同样会作用于你已有的 key，所以在打开它之前，请先把那些永不过期的 key 轮换掉，否则这些请求就会开始失败。

2026 年 10 月 30 日，我们在一个设有 0.02 美元上限、所在工作区每日预算为 100 美元的 key 上，调用了 `GET /api/v1/key`。

```
{"data":{"limit":0.02,"limit_reset":null,"limit_remaining":0.0001263,"usage":0.0198737,
"expires_at":"2026-11-04T19:35:30.039Z",
"budgets":[{"scope":"workspace","limit_usd":100,"reset_interval":"daily"},
{"scope":"key_limit","limit_usd":0.02,"spend_usd":0.0198737}]}}
```

一次调用就会返回该 key 的上限、剩余额度、到期时间，以及所有适用的预算。我们是在请求结束时才计费的，因此用量里并不包含那些仍在运行中的请求。

接下来，我们用同一个只剩 0.0001 美元额度的 key，向 anthropic/claude-sonnet-5.5 请求最多 800 个输出 token。结果是返回了 HTTP 402（消息已截断）。

```
{"error":{"message":"This request requires more credits, or fewer max_tokens. You requested up to 800 tokens, but can only afford 12. ...","code":402,"metadata":{"limit_source":"openrouter_key_limit","remedy_hint":"Raise or remove this API key's usage limit at https://openrouter.ai/settings/keys, or use a key without a limit."}}}
```

这个请求在真正抵达模型之前就被拒绝了，而 `limit_source` 点明了是哪个上限拦住了它。当额度完全用尽时，[limits 文档](https://openrouter.ai/docs/api_reference/limits)说返回的仍然是同一个 `openrouter_key_limit` 来源，只不过状态码换成了 HTTP 403。不过那种情况我们并没有实测。文档还把 `openrouter_credits` 和 `openrouter_in_flight_budget` 列为其他会返回 402 的来源，把工作区预算和 guardrail 预算列为其他会返回 403 的来源。

对于共享同一个工作区的 agent key 和 CI key，[Capping Shared Agent Keys 指南](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys)会把工作区预算与每个 key 各自的额度上限搭配起来使用。

## 5. 查明 API key 是怎么泄露的，并把缺口补上

检查那些常见来源，例如被提交进仓库的 .env 文件、前端代码、CI 或部署日志，以及被粘贴进 prompt 的 key。绝不要把 key 放进客户端代码里。浏览器和移动端的请求，都要经由你自己的服务器中转。删掉一个 GitHub commit 并不能让 key 重新变回未泄露的状态，因为 fork 和克隆里可能还留着它。

要阻止 key 进入 prompt，请打开 [Secrets 预设](https://openrouter.ai/docs/guides/features/guardrails/secret-formats)，它会匹配 sk-or-v1- 这种格式，并将其打码成 [SECRET:openrouter-api-key]。本文并没有测试这套 guardrail，也没有测试 IP 白名单。

接下来[审计](https://openrouter.ai/blog/insights/ai-governance-checklist/)账号里剩下的部分。Security settings 的 Overview 标签页会标出那些 No spend limit、Never expires、Never used 或 idle 90+ days、以及 Safe to remove 的 key。Key safety 还会标出 1,000 美元及以上的上限，以及 365 天以后的到期时间。在代码里，[API Key Audit cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-audit)会从 GET /api/v1/keys 读取 limit、expires_at、last_used_at 和 usage。

## 结论

禁用 key、导出它花掉的记录，然后轮换到一个带额度上限和有效期的新 key。下一次有 key 泄露时，它会撞上自己的上限，带着 `openrouter_key_limit` 返回 402 或 403，而不是花光你的余额。工作区预算会给所有 key 的总花费加上顶格限制，而最长 key 存活时间则限制任何一个 key 能保持有效多久。如果你用的是 BYOK 提供商 key，那么由提供商计费的推理默认落在这些上限之外——请在工作区预算和 guardrails 上启用 **Include BYOK spend**（或通过管理 API 设置 `include_byok_in_budgets: true`），让 BYOK 用量也计入这些限制。请在下次泄露之前，就把这些控制设置好。

## 常见问题

### 如果我的 key 泄露了，OpenRouter 会告诉我吗？

当我们检测到时，会的。我们是 GitHub 的 secret scanning 合作伙伴，也会用其他方法来检测暴露的 key；一旦判定你的 key 已被攻陷，我们会给你发一封邮件。但请不要等这封邮件。放在私有日志或者客户端 bundle 里的 key 并不总能被发现，所以只要你觉得某个 key 已经暴露，就把它禁用掉。

### 我应该禁用还是删除这个 key？

先禁用它。禁用会立刻停住该 key，而且如果还有生产服务依赖它，这个操作还可以撤销。然后再导出该 key 的活动记录，并确认你的应用已经在替代 key 上正常运行。之后在 dashboard 里归档旧 key，或者用管理 key 通过 API 删除它。这两者都是永久性的，所以要放到最后来做。

### 泄露 key 所产生的用量能退款吗？

我们的文档并没有覆盖泄露 key 的消费退款，所以请联系 OpenRouter 支持。在联系之前，请先从 Activity 页面把暴露窗口内该 key 的活动记录导出为 CSV 或 PDF，并记下你禁用该 key 的时间。有了这份记录，你就能把那些并不是你发出的请求挑出来。

### 我怎样才能阻止别人使用我的 API key？

在你的 key 设置里禁用该 key，或者用管理 key 发送一个带有 “disabled”: true 的 PATCH 请求。这样用该 key 发出的请求就会失败，而不是花掉你的额度。然后换上一个带额度上限和有效期的新 key，好让将来的泄露停在你设定的上限处。

## 下一步

- 在 Security settings 页面上检查你的 key，并阅读 [Security settings 文档](https://openrouter.ai/docs/guides/overview/auth/security-settings)。
- 用 [API Key Rotation cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-rotation) 自动化轮换，用 [API Key Audit cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-audit) 自动化检查。
- 阅读 [limits 文档](https://openrouter.ai/docs/api_reference/limits)，了解有上限的 key 可能返回的每一种错误。
- 如果你是在为团队清理 key，请按 [AI governance 清单](https://openrouter.ai/blog/insights/ai-governance-checklist/)逐项过一遍。
