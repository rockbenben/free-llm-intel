---
vendor: anthropic
title: Claude Tag 现已在 Slack 全面可用
original_title: Claude Tag is now generally available in Slack
url: https://claude.com/resources/articles/claude-tag-generally-available-in-slack
date: 2026-12-08
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 7ec8ad514c9f
---

在 Slack 中像标记队友一样 @Claude，或者让它监控频道，与团队一起分诊、调查并完成工作。

![Mila 在 Slack 中请 @Claude 总结这一周的反馈，Claude 回复了一份已经完成的清单](https://assets.claude.com/2d4ad15aee741526041fa24df17a825b7e721d37.png)

Claude Tag 现已在 Slack 全面可用，因此你可以在话题串里标记 **@Claude**，把工作交给它，就在团队日常聊天的地方。

当你把 Claude 邀请进某个频道，它能理解对话和话题，因此可以随时加入或承接工作，而不需要有人向它解释更大的上下文。Claude 像团队的另一名成员那样参与其中，并随着新消息的到来而调整，于是你的团队可以一起引导它，它也可以从别人停下的地方接着做。

如今，每周有 100 多个国家、超过 20,000 个组织在使用 Claude Tag，而且自 6 月最初的 [beta](https://www.anthropic.com/news/introducing-claude-tag) 发布以来，我们又加入了新能力和管理员控制。用户可以允许 Claude 在处理自己的请求时使用[个人 connector](https://claude.com/docs/claude-tag/concepts/personal-connectors)，也可以把它加入群组私信（group DM）。管理员现在可以在 [Slack Connect 频道](https://claude.com/changelog/claude-tag-slack-connect)中开启 Claude Tag。在 Enterprise 上，管理员还能获得委派管理以及处于 beta 的 [Claude Tag API](https://claude.com/changelog/claude-tag-api)，用来管理 Claude Tag 及其访问权限。

## 团队能在一个话题里完成什么

Claude 根据频道最近的消息、它的记忆以及你团队给它的指示，决定什么时候介入。它会为每个频道保存笔记，成员可以更正这些笔记，因此随着时间推移，它会积累关于你团队如何运作的上下文，并据此决定是否[在不被标记的情况下加入](https://claude.com/changelog/claude-tag-reads-the-channel)。要关掉这一行为，把频道设置为 Only when @-mentioned。

只要通过与它交谈给出具体指示，Claude 就能承担更多你组织独有的行为与角色。连接了 GitHub 的工程团队可以报告一个 bug，并[得到一份草稿 pull request](https://claude.com/resources/articles/claude-tag-guide-for-startups)。连接了 Snowflake 这样的数据仓库之后，频道里的任何人都能用平实的语言提出一个数据问题，并[得到一条查询和一张图](https://claude.com/resources/articles/self-service-data-analytics-in-slack-how-anthropic-deploys-claude-tag-for-ad-hoc-questions)，就像我们自己的团队那样。

![Theo 在 Slack 中向 @Claude 询问每周注册数，Claude 回复了一张连续四周上升的柱状图](https://assets.claude.com/c1d6c7c8e49ddc9d0a9ed0dd6c574e5eeb8608fd.png)

许多团队把 Claude 设为第一响应者，由它对值守警报、bug 报告和支持请求做分诊与调查。它的事故调查中，大约每五次有四次是在没有人标记它的情况下开始的。

一旦你[把它设置为监控你的警报](https://claude.com/docs/claude-tag/admins/setup-oncall)，Claude 就能用你已连接的工具进行调查，而它接手一条警报时，通常在一分钟内就会回复。

“我们的团队正在用 Claude Tag，从 Slack 里的一条生产警报，一路走到调查、pull request、人工审查，并最终解决问题，”Carvana 工程与分析高级副总裁（SVP of Engineering and Analytics）Alex Devkar 说。随着 Claude 帮助团队处理反复出现的根因，而不是一遍又一遍地清掉同样的警报，其零售科学频道的警报量[下降了 56%](https://claude.com/customers/carvana)。

当 Anthropic 自己的一个新服务上大约 44 个测试停止运行时，Claude [把它定位到当天早上打开的一个 feature flag](https://claude.com/resources/articles/ai-ci-cd-on-call)，并确认在团队回滚之后错误率回到了基线。

## 在可控与可见的前提下推广

![分配访问权限的表格，为 #eng-oncall 和 #incidents 授予只读监控访问权限](https://assets.claude.com/22fa64d14946379153dbc4b5f754024ee181830a.png)

Claude 起初对你外部系统没有任何自己的访问权限，由管理员选择哪些频道可以共享他们添加的每个 connector。在 connectors 标签页上为某个服务保存的第一份凭证，会在整个 Slack 中生效。每位成员也可以连接自己的账户，比如日历、drive 或 CRM，让 Claude 能为他做更多事。Claude 可以被设置为在频道中以[它自己的 service account](https://claude.com/resources/articles/agent-identity-access-model) 工作，这些账户会显示在每个工具的审计日志里；而它使用某位成员自己的 connector 所做的一切，都会记录在该成员名下。

由 Anthropic 托管的频道会话运行在沙箱中，管理员添加的凭证不会被放进这个沙箱。默认情况下，Claude 可以搜索它不在其中的公开频道。Owner 可以限制这一搜索权限，而且搜索不包含私有频道。

配对 workspace 中的任何人都可以标记 Claude，直到 Owner [加以限制](https://claude.com/docs/claude-tag/admins/restrict-access)；在访客频道和 Slack Connect 频道中，它默认关闭，直到管理员将其开启。频道中的权限检查器也可以标记或阻止 Claude 即将采取的某个动作。

把 Claude 加入 Slack 不按席位收费；频道和群组私信中的工作按用量计费，在有该功能的地方受[花费限额](https://claude.ai/admin-settings/usage/claude-tag)约束。从已连接账户发起的一对一私信，则按该人员的席位计费，不受这些限额约束。

![对照组织级限额和各频道限额的花费情况，#eng-oncall 已接近其限额](https://assets.claude.com/b0c88c2a4f09b887f90cd69a92c7134ae23e1919.png)

## 开始使用

Claude Tag 在 Team 和 Enterprise 方案中可用。Owner 通过配对 workspace 并设置花费限额来[设置 Claude Tag 并将其开启](https://claude.ai/admin-settings/claude-tag)。Team 方案需要先购买用量额度。

Claude Tag 不向启用了零数据保留（zero data retention）、客户托管加密密钥（customer-managed encryption keys），或针对 Claude Code 和 Cowork 的 HIPAA 配置的组织提供，也不支持数据驻留（data residency）。它不在 BAA 覆盖范围内，因此只适用于不涉及受保护健康信息的工作。[Help Center](https://support.claude.com/en/articles/15594475-what-is-claude-tag) 和[安全与数据文档](https://claude.com/docs/claude-tag/concepts/security-and-data)中涵盖了细节。

从一个繁忙的分诊频道或值守频道开始：把 Claude 加进去，并在下一个请求上标记它。
