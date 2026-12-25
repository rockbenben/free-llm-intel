---
vendor: openrouter
title: 看懂你的 AI 用量：每个 agent、模型与请求
original_title: 'Understand your AI usage: every agent, model, and request'
url: https://openrouter.ai/blog/announcements/activity-dashboard
date: 2026-08-17
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 77080b83ad41
---

Cailee Moberg · 2026-08-17 · 更新于 2026-08-20

![查看每个智能体、模型与请求的 AI 用量](https://openrouter.ai/blog/images/activity-dashboard.png)

过去两年部署 agent 的每一家公司，现在都在问同一个问题：它们花了我们多少钱，哪些是值得的？OpenRouter 的 [Activity 仪表盘](https://openrouter.ai/activity)和 [Analytics API](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data)能够按 agent、按模型、按请求回答这个问题。

打开 [Activity](https://openrouter.ai/activity)，查看支出如何拆分到各个 agent、应用和团队成员。找出哪些模型和任务在推高成本，以及缓存在哪里削减了你的账单。创建并保存自定义视图，然后从任意图表下钻到单个请求。

所有数据都可以通过 [Analytics API](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) 获取。让你的 agent 对接 [openrouter-analytics skill](https://github.com/OpenRouterTeam/skills/tree/main/skills/openrouter-analytics)，深入分析你的用量、在终端里快速得到答案，或把数据拉进你自己的仪表盘。

## 从大局开始

[Overview](https://openrouter.ai/activity) 让你一眼看清用量。顶部有五项指标：总支出、请求数、token 总量、缓存命中率、每百万 token 混合成本，每项都带一条迷你趋势线以及与上一周期的对比。同一屏上还有你的 Top 用户和应用、按模型的支出、OpenRouter 额度与 BYOK 支出对比、按模型的请求量、prompt 与 completion token 拆分，以及 prompt 缓存。

![活动概览：总支出、请求数、Token 总量、缓存命中率、每百万 Token 综合成本；并列出主要用户与应用及每日模型用量。](https://openrouter.ai/blog/images/activity-overview-summary.png)

![活动概览中的四张图表，展示 BYOK 与平台余额的支出趋势、各模型请求量、输入输出及推理 Token 构成，以及缓存与非缓存输入 Token。](https://openrouter.ai/blog/images/activity-overview-charts.png)

[Trends](https://openrouter.ai/activity/trends) 用同样的数据，但按变化幅度而非规模排序，并有一个面板显示哪些在上升、哪些在下降。查看模型、用户、API key 和应用维度的趋势。用它来发现失控的 agent、正在起量的新模型，或在组织内扩散的工具。

![活动趋势页按模型和用户显示支出随时间的变化，并列出用量上升或下降的模型与用户。](https://openrouter.ai/blog/images/activity-trends-models-users.png)

![活动趋势页按 API 密钥和应用显示支出变化，并列出支出上升或下降的密钥和应用。](https://openrouter.ai/blog/images/activity-trends-keys-apps.png)

## 探索任何疑问

Overview 和 Trends 上的每张卡片都会链接到 [Explore](https://openrouter.ai/activity/explore)，在那里由你自己组装视图：

- **Metric（指标）**：支出、请求数、tokens（prompt、completion、reasoning 或 cached）、缓存命中率、每百万 token 混合成本、BYOK 与额度支出对比，或精确到 P50/P90/P99 的延迟与吞吐
- **Group by（分组，最多两个维度）**：模型、variant、provider、API key、应用、用户、workspace、来源（origin）、国家、数据区域、结束原因（finish reason）、上下文长度、session、generation、自定义用户 ID，或任何你已定义的 [classifier](https://openrouter.ai/docs/guides/features/classifiers) 维度
- **Rollup（聚合粒度）**：分钟、小时、天、周或月，或去掉时间轴得到排名表
- **Chart type（图表类型）**：柱状图、折线图或点图

用它来看各 workspace 中哪些应用在驱动用量、你的 agent 对每类任务分别用了哪些模型，或你的 provider 延迟随时间的走势。

![探索页按工作区与应用分组的使用量，包含堆叠柱状图与排名表。](https://openrouter.ai/blog/images/activity-explore-workspace-app.png)

![探索页在单个工作区中按任务类别和模型分组的请求量及排名。](https://openrouter.ai/blog/images/activity-explore-task-model.png)

![探索页以周为单位显示十家提供商的平均延迟折线图。](https://openrouter.ai/blog/images/activity-explore-provider-latency.png)

保存你的常用视图。打开选项菜单，选择 **Save current chart**，命名即可。在组织中，你还要选择谁能看到它：**Only me**，或 **Everyone in my organization**。

![图表选项菜单，含其他项、累计值、图表类型、导出 CSV/PDF、保存当前图表及已保存图表。](https://openrouter.ai/blog/images/activity-explore-chart-menu.png)

用 **Download CSV** 或 **Download PDF** 把任意图表的数据直接发进电子表格或报告。

[Guardrails](https://openrouter.ai/activity/guardrails) 展示你的 prompt 注入与敏感信息规则拦截、脱敏或标记了什么，以及哪些规则在发挥作用。用它来监控敏感数据进入 prompt 的比率，以及哪些规则和数据类型在捕捉它们。按 workspace 或 classifier 过滤，可以聚焦问题的来源。

![安全护栏概览：请求在到达模型前被拦截，以及按敏感信息、提示词注入分类的脱敏与标记。](https://openrouter.ai/blog/images/activity-guardrails-overview.png)

展开卡片可获得完整拆分，包括是哪些检测模式的组合导致了每一次拦截、脱敏和标记。

![展开的脱敏与标记卡片，按电话、人物、位置、IP 地址及邮箱等检测实体统计。](https://openrouter.ai/blog/images/activity-guardrails-detail.png)

## 点一下图表，落到日志里

聚合数据告诉你某样东西变贵了。下一个问题是：哪些请求？

Activity 中的每张图表和排名表都会链接到背后的日志。点击周二的柱子、堆叠图中某个模型的那一块，或排名表中的一行，你就会落到已按这些请求过滤的 [logs](https://openrouter.ai/logs)。

![按模型展示的堆叠用量图点击某一天后，显示查看日志与在探索页打开的选项。](https://openrouter.ai/blog/images/activity-chart-view-logs.png)

在 [logs](https://openrouter.ai/logs) 中打开任意一行，进入 **Generation** 详情视图。它展示：

- **Cost（成本）**：上游推理、缓存、web 搜索和文件处理，外加已生效的折扣和缓存节省
- **Performance（性能）**：provider 延迟、吞吐和首 token 时间
- **Routing（路由）**：哪个 provider 服务了该请求、是否回退到了另一个，以及结束原因
- **Attribution（归属）**：背后的应用、API key 和 workspace，外加 session 与请求 ID 及数据区域
- **Context（上下文）**：任何 guardrail 事件、classifier 标签和原始元数据

![日志旁的单次生成详情，展示提供商延迟、吞吐量、成本、Token 数量、模型及规范 ID、数据政策及各级请求标识。](https://openrouter.ai/blog/images/activity-generation-overview.png)

![生成详情的瀑布图，展示路由、提供商调用、生成，以及用量、分类、提示词、补全和原始 JSON。](https://openrouter.ai/blog/images/activity-generation-responses.png)

**Prompt** 详情视图会渲染完整的 messages 数组，以及一张按角色着色的每条消息估算 token 火焰图：system、user、assistant 和 tool。一段成本超出预期三倍的对话，通常会在这里以一大片 tool 调用或过重的 system prompt 现形。已缓存的前缀会被阴影标记，你可以看到缓存深入到 prompt 的哪个位置、是哪条消息打破了它。

![包含 48 条消息的提示词详情，按角色着色显示每条消息的 Token 火焰图，并展示缓存与输入总量、成本、各角色用量、角色筛选及所选消息原始内容。](https://openrouter.ai/blog/images/activity-prompt-detail.png)

每条消息的 token 数是基于消息大小的估算值；generation 本身的总量才是记录的实测用量。只有当请求运行时启用了私有输入/输出日志，prompt 和 completion 的详情才会存在，你可以在 workspace 的可观测性设置中启用它。

## 同样的数据，通过 API 获取

Explore 里的一切也都可以通过 [Analytics API](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) 获取：让你的 agent 来做分析、在终端里快速得到答案，或把数据拉进你自己的仪表盘。Analytics 查询需要 [management key](https://openrouter.ai/settings/management-keys)。两个端点：

- [`GET /api/v1/analytics/meta`](https://openrouter.ai/docs/api/api-reference/analytics/get-available-analytics-metrics-and-dimensions) 返回当前支持的指标、维度、过滤操作符和聚合粒度。先调用元数据端点看看有什么可用；我们会不断新增指标和维度。
- [`POST /api/v1/analytics/query`](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) 执行查询，返回与 Explore 图表同源的同款聚合结果。

```
curl -X POST https://openrouter.ai/api/v1/analytics/query \
  -H "Authorization: Bearer $OPENROUTER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "metrics": ["total_usage", "tokens_total", "cache_hit_rate"],
    "dimensions": ["model"],
    "granularity": "day",
    "time_range": {"start": "2026-07-01T00:00:00Z", "end": "2026-08-01T00:00:00Z"},
    "limit": 20
  }'
```

## 面向 agent

[cost control cookbook](https://openrouter.ai/docs/cookbook/administration/analytics-cost-control) 把支出分析交给你的 agent。给你的编码 agent 一个 management key 和 [openrouter-analytics skill](https://github.com/OpenRouterTeam/skills/tree/main/skills/openrouter-analytics)，让它对你的 OpenRouter 账户跑一次成本审查。它会找出那些成本达到你每百万 token 混合成本数倍的模型，追溯到对应的 key 和流水线，并返回按优先级排序的建议。

我们在内部跑了这套流程，发现一个预览模型每月烧掉约 $6.2K，成本约为该组织混合成本的 25 倍。再一次下钻查询后发现，其中 98% 可追溯到一个批次流水线的 key，而它跑的任务根本不需要前沿模型。修复只需改一行模型配置。查询配方和我们用到的 agent 提示词见 [cookbook](https://openrouter.ai/docs/cookbook/administration/analytics-cost-control)。

## 开始使用

[打开 Activity](https://openrouter.ai/activity)，如果你已经知道要问什么问题，直接从 [Explore](https://openrouter.ai/activity/explore) 开始。想在终端里操作，就取一个 [management key](https://openrouter.ai/settings/management-keys)，调用 [Analytics API](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data)。

想好下一个要看什么了？请到 Discord 的 [#feedback](https://discord.gg/fVyRaUDgxW) 告诉我们。

## 常见问题

### Activity 仪表盘能查看什么？

总支出、请求量、token 用量、缓存命中率以及每百万 token 综合成本，可按模型、提供商、API key、应用、用户、工作区、国家等维度拆分。组织视图会列出用量最高的用户和应用；个人账户则列出用量最高的 API key 和应用。

### 如何在 Activity Explore 中保存图表？

创建图表，打开 Explore 控件中的选项菜单并选择 Save current chart。命名图表，在组织中还可选择仅自己可见或全组织可见。保存的图表保留指标、维度、筛选条件、图表类型、聚合粒度、排名和日期范围；可在 Saved charts 菜单加载、重命名或删除。

### 可以查看图表背后的单个请求吗？

可以。Activity 中的每个图表和排名表均可点击。点柱形、堆叠片段或排名表行后，会打开按对应请求筛选的日志，并沿用所选分组和时间段。

### 为什么某些请求的提示词不可见？

只有发出请求时已开启输入输出日志，提示词和补全文本才会保存。在 Workspace 的 Observability 中可以开启。事后启用无法恢复历史请求内容；组织成员也可能无权查看其他工作区的提示词。

### 可以通过 API 查询自己的用量吗？

可以。Analytics API 通过两个端点提供与 Activity Explore 相同的指标和维度：一个列出当前支持的指标、维度、筛选运算符和聚合粒度，另一个执行查询。需要管理密钥，普通推理密钥会返回 HTTP 403。

### 数据最长可追溯多久？

多数查询可追溯约 365 天。延迟、吞吐量、generation ID、数据区域以及分类器筛选等部分指标、筛选条件和维度读取原始生成记录而不是预聚合数据，因此最长约 31 天；按小时聚合也受此限制。按分钟聚合最多查询 3 小时。Activity 会提示时间范围是否已被缩减。
