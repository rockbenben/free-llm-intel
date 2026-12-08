---
vendor: openrouter
title: LLM API 密钥泄露？现在该怎么办
original_title: LLM API Key Leaked? What to Do Now
url: https://openrouter.ai/blog/tutorials/llm-api-key-leaked
date: 2026-12-08
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: mt
status: translated
body_sha: ee297810b3e4
---

# LLM API 密钥泄露？现在该怎么办

开放路由器 ·12/8/2026

![LLM API 密钥泄露？现在该怎么办](https://openrouter.ai/blog/images/llm-api-key-leaked.png)！[LLM API 密钥泄露？现在该怎么办](https://openrouter.ai/blog/images/llm-api-key-leaked-dark.png)

如果您的 LLM API 密钥在公共存储库、客户端捆绑包或部署日志中泄漏，则持有该字符串的任何人都可以花费您的积分，直到密钥停止工作。在 OpenRouter 上，没有信用额度的密钥可以花掉您的全部余额，包括任何自动充值。

修复需要几分钟。禁用该密钥，检查它花费了什么，将您的应用程序移至新密钥，然后为每个密钥提供信用限额和到期时间，以便下一次泄漏停止在您选择的上限。如果该密钥仍然有效，请从步骤 1 开始。要限制其他密钥，请跳至步骤 4。

## Tl;博士

- 首先禁用暴露的密钥。它是可逆的并立即停止请求。
- 按 API 密钥过滤活动页面以查看其花费情况，并在存档密钥之前将其导出。
- 创建具有信用限额（limit 和 limit_reset）和到期日（expires_at）的替换密钥，并更新环境变量。
- 当上限密钥的剩余限制无法覆盖请求时，它会返回 HTTP 402；一旦限制被完全使用，就会返回 HTTP 403。禁用或删除的密钥将返回 HTTP 401。
- 设置最长密钥生命周期和工作区预算，然后在“安全设置”页面上审核其余密钥。

![泄露 API 密钥响应的四步图：禁用密钥、审核支出、轮换凭证以及添加支出限制和到期日。](https://openrouter.ai/blog/images/llm-api-key-leaked-checklist.png)

## 如果您的 API 密钥泄露怎么办？

持有泄露密钥的人都可以发送推理请求，该请求将记入您的帐户，直到该密钥被禁用、删除、过期或因支出限制而停止。我们的[认证文档](https://openrouter.ai/docs/api-reference/authentication)说得很清楚。 “没有限制的密钥会让泄露的密钥或失控的代理花掉您的全部余额，包括任何自动充值。”

[在入职期间为您创建的密钥](https://openrouter.ai/docs/api-reference/authentication) 获得 100 美元的信用额度，并在 180 天后过期。当密钥达到其限制时，我们会拒绝其请求，直到您提高限制或重置。

2026 年 10 月 21 日安全披露后，Railway [告诉其用户](https://blog.railway.com/p/security-disclosure-recommendation-check-for-unexpected-openrouter-usage) 禁用任何可能已暴露的 OpenRouter 密钥，检查活动并使用新密钥重新部署。以下步骤遵循该顺序。

## 1. 禁用或删除密钥以阻止某人使用它

打开[安全设置](https://openrouter.ai/docs/guides/overview/auth/security-settings)中的密钥安全选项卡。每个键行都有禁用和存档操作，您可以同时对多个键进行操作。禁用是可逆的。存档是永久性的，并要求您输入存档进行确认。首先禁用，并在步骤 2 中导出密钥历史记录后存档。

对于[管理密钥](https://openrouter.ai/docs/guides/overview/auth/management-api-keys)，发送[`PATCH /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/update-an-api-key)和`"disabled": true`可禁用密钥，或发送[`DELETE /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/delete-an-api-key)可将其删除。

要确认该密钥已被阻止，请使用该密钥发送一个请求。我们的[错误文档](https://openrouter.ai/docs/api_reference/errors-and-debugging) 列出了 HTTP 401 下的禁用密钥，与无效密钥的代码相同。 2026 年 10 月 30 日，我们发送了一个带有不存在密钥的请求，这就是已删除密钥的样子，并且失败并显示 HTTP 401。

```
{"error":{"message":"User not found.","code":401}}
```

我们没有捕获本文中禁用键的响应正文。确认响应状态是 HTTP 401，而不是 400、429 或 5xx 错误，这些错误可能会因与密钥无关的原因而失败。如果旧密钥仍然返回完成或非 401 错误，请检查您是否禁用了正确的密钥并重新测试。

## 2. 检查泄露的密钥花费了什么

在[活动页面](https://openrouter.ai/docs/guides/features/activity) 上，按 API 密钥在密钥公开期间进行筛选。寻找您不使用的模型，花费您的服务不运行的时间以及您不认识的应用程序。

选择查看任意卡上的日志以使用相同的过滤器打开[日志](https://openrouter.ai/docs/guides/features/logs)。每一代都会显示模型、提供商、代币和成本。仅当输入和输出日志记录已打开时才会出现提示文本。

在存档密钥之前导出证据。将分组设置为 API 密钥，打开指标卡，然后在选项菜单中选择导出到...，获取涵盖 1 小时、1 天、1 个月或 1 年的 CSV 或 PDF（[活动导出说明书](https://openrouter.ai/docs/cookbook/administration/activity-export)）。使用管理密钥，[POST /api/v1/analytics/query](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) 可以通过密钥的哈希值过滤使用情况。

## 3. 创建一个新密钥并将您的应用程序移至其中

[API 密钥轮换说明书](https://openrouter.ai/docs/cookbook/administration/api-key-rotation) 在计划切换期间保持两个密钥有效，并最后删除旧密钥。对于泄漏的密钥，请颠倒顺序。几分钟的停机时间比暴露密钥的成本要低，因此首先禁用，然后部署替换。

使用管理密钥，[POST /api/v1/keys](https://openrouter.ai/docs/api/api-reference/api-keys/create-a-new-api-key) 会获取这些字段。

- 名称，1 到 256 个字符。
- `limit`，美元信用额度。
- limit_reset，设置为每日、每周或每月。重置发生在 UTC 午夜，每周周一至周日。
- expires_at，ISO 8601 UTC 时间戳，必须包含秒，例如 2027-06-30T23:59:59Z。

明文密钥仅返回一次。将其存储在环境变量或机密管理器中，而不是存储在代码库中。您无法向现有密钥添加过期时间，因为更新端点没有 expires_at 字段，因此旧密钥需要替换。

**4.设置每个密钥的支出限额和有效期**

我们建议对每把钥匙设定信用限额。将其与下面的到期日和帐户级别控制结合起来。

|设置|在哪里设置 |它有什么作用 |
| --- | --- | --- |
|重置信用额度 |关键设置，或 limit 和 limit_reset |在每天、每周或每月的限制处停止密钥。当剩余限制无法满足请求时返回 402，一旦完全使用限制则返回 403 |
|到期 |创建密钥时的 expires_at |钥匙在该日期停止工作 |
|最长密钥寿命 |隐私设置 |拒绝来自永不过期或晚于最大生命周期过期的密钥的请求，包括现有密钥和 OAuth 密钥 |
|工作空间预算 |工作空间预算 |工作区总支出的每日、每周、每月或终生上限。到达时返回 403 |
| IP 白名单（企业）|安全设置|使用 403 拒绝来自其他 IP 地址的推理请求。不适用于管理密钥 |
|敏感信息护栏的秘密预设 |护栏|检测提示中的 OpenRouter 密钥（sk-or-v1- 加 64 个十六进制字符）和其他机密，然后使用 403 | 进行编辑或阻止

最长密钥生命周期适用于您已有的密钥，因此在打开之前轮换任何永不过期的密钥，否则这些请求将开始失败。

2026 年 10 月 30 日，我们在每日预算为 100 美元的工作区中，使用限额为 0.02 美元的密钥调用了 `GET /api/v1/key`。

```
{"data":{"limit":0.02,"limit_reset":null,"limit_remaining":0.0001263,"usage":0.0198737,
"expires_at":"2026-11-04T19:35:30.039Z",
"budgets":[{"scope":"workspace","limit_usd":100,"reset_interval":"daily"},
{"scope":"key_limit","limit_usd":0.02,"spend_usd":0.0198737}]}}
```

一次调用即可返回密钥的限制、剩余金额、到期时间以及适用的每项预算。我们会在请求完成时对其进行收费，因此使用量会忽略仍在运行的请求。

接下来，我们在 anthropic/claude-sonnet-5.5 上请求相同的密钥（还剩下 0.0001 美元）最多 800 个输出令牌。我们返回了 HTTP 402（消息已修剪）。

```
{"error":{"message":"This request requires more credits, or fewer max_tokens. You requested up to 800 tokens, but can only afford 12. ...","code":402,"metadata":{"limit_source":"openrouter_key_limit","remedy_hint":"Raise or remove this API key's usage limit at https://openrouter.ai/settings/keys, or use a key without a limit."}}}
```

请求在到达模型之前被拒绝，`limit_source` 命名了阻止它的上限。一旦完全使用限制，[限制文档](https://openrouter.ai/docs/api_reference/limits) 就会说相同的 `openrouter_key_limit` 源会返回 HTTP 403。我们没有衡量这种情况。该文档将 `openrouter_credits` 和 `openrouter_in_flight_budget` 列为其他 402 来源，并将工作空间和护栏预算列为其他 403 来源。

对于共享工作区的代理和 CI 密钥，[限制共享代理密钥指南](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) 将工作区预算与每个密钥的信用限额配对。

## 5. 找出 API 密钥如何泄露并缩小差距

检查常用来源，例如提交的 .env 文件、前端代码、CI 或部署日志以及粘贴到提示中的密钥。切勿在客户端代码中传送密钥。通过您自己的服务器代理浏览器和移动请求。删除 GitHub 提交并不会释放密钥，因为分叉和克隆可能仍然保留它。

要阻止密钥到达提示，请打开 [Secrets 预设](https://openrouter.ai/docs/guides/features/guardrails/secret-formats)，它与 ​​sk-or-v1- 格式匹配并将其编辑为 [SECRET:openrouter-api-key]。我们没有在这篇文章中测试这个护栏或 IP 允许列表。

然后[审核](https://openrouter.ai/blog/insights/ai-governance-checklist/)您帐户的其余部分。安全设置的“概述”选项卡将密钥标记为“无支出限制”、“永不过期”、“从未使用过或闲置 90 天以上”以及“可以安全删除”。 Key safety 还标记了 1,000 美元或以上的限额，并且有效期超过 365 天。在代码中，[API 密钥审计手册](https://openrouter.ai/docs/cookbook/administration/api-key-audit) 从 GET /api/v1/keys 读取 limit、expires_at、last_used_at 和用法。

## 结论

禁用密钥，导出其花费的金额，然后轮换为具有信用限额和到期时间的密钥。下次密钥泄漏时，它会达到上限并返回带有 `openrouter_key_limit` 的 402 或 403，而不是花费您的余额。工作空间预算限制了所有密钥一起花费的时间，而最长密钥生命周期则限制了任何密钥的有效时间。如果您使用 BYOK 提供商密钥，则提供商计费的推理默认超出这些上限 - 在工作区预算和护栏上启用 **包括 BYOK 支出**（或通过管理 API 设置 `include_byok_in_budgets: true`），以便 BYOK 使用量也计入这些限制。在下一次泄漏之前设置这些控制。

## 常见问题

### 如果我的密钥泄露，OpenRouter 会告诉我吗？

当我们检测到它时，是的。我们是 GitHub 秘密扫描合作伙伴，并使用其他方法来检测暴露的密钥，如果我们确定您的密钥已被泄露，我们会向您发送一封电子邮件。不要等待一个。私人日志或客户端捆绑包中的密钥并不总是能找到，因此请禁用您认为暴露的任何密钥。

### 我应该禁用或删除该密钥吗？

首先禁用它。它会立即停止密钥，并且如果生产服务仍然依赖于它，则可以逆转。然后导出密钥的活动并确认您的应用程序在替代品上运行。将旧密钥存档在仪表板中，或使用管理密钥通过 API 删除它。两者都是永久性的，所以最后做。

### 使用泄露的密钥我可以拿回我的钱吗？

我们的文档不涵盖因密钥泄露而导致的退款，因此请联系 OpenRouter 支持。在此之前，请从“活动”页面将曝光窗口的密钥活动导出为 CSV 或 PDF，并记下禁用该密钥的时间。该记录可让您挑选出您未提出的请求。

### 如何阻止某人使用我的 API 密钥？

在密钥设置中禁用该密钥，或使用管理密钥发送带有“disabled”: true 的 PATCH 请求。使用该密钥的请求会失败，而不是花费您的积分。将其替换为具有信用限额和到期时间的新密钥，这样未来的泄漏就会在您设置的上限处停止。

## 后续步骤

- 在安全设置页面上检查您的密钥，并阅读[安全设置文档](https://openrouter.ai/docs/guides/overview/auth/security-settings)。
- 使用 [API 密钥轮换说明书](https://openrouter.ai/docs/cookbook/administration/api-key-rotation) 自动轮换，并使用 [API 密钥审核说明书](https://openrouter.ai/docs/cookbook/administration/api-key-audit) 检查。
- 阅读[限制文档](https://openrouter.ai/docs/api_reference/limits) 以查看上限键可能返回的每个错误。
- 如果您正在为团队清理密钥，请完成 [AI 治理清单](https://openrouter.ai/blog/insights/ai-governance-checklist/)。
