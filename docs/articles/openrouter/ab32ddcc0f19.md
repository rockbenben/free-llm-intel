---
vendor: openrouter
title: Text-to-SQL Agent：工作原理与准确性的关键
original_title: Text-to-SQL Agent: How It Works and What Makes It Accurate
url: https://openrouter.ai/blog/tutorials/text-to-sql-agent
date: 2026-12-03
lang: zh
captured: 2026-12-06
extractor: readability-v1
translator: agent
status: translated
body_sha: 47b600909524
---

# Text-to-SQL Agent：工作原理与准确性的关键

OpenRouter ·12/3/2026

![Text-to-SQL Agent：工作原理与准确性的关键](https://openrouter.ai/blog/images/text-to-sql-agent.png)![Text-to-SQL Agent：工作原理与准确性的关键](https://openrouter.ai/blog/images/text-to-sql-agent-dark.png)

把 LLM 连接到 SQL 数据库，让用户能用普通英语提问时，写出合法 SQL 反而是容易的部分。错误答案往往源于数据本身，例如某列存的是美分而非美元，或国家列混用了名称与 ISO 代码。2026 年 10 月 22 日，我们通过 OpenRouter，在六款当前模型上运行了 text-to-SQL agent，使用合成的商店数据库及 22 道答案已知的问题。在完成的运行中，仅提供 schema 时答对率为 95%（256 次中答对 244 次）；附加五行数据说明后，答对率达到 99%（248 次中答对 246 次；若把提供商错误算入全部 264 次尝试，则为 93.2%）。

你可以通过 [OpenRouter 的 tool calling API](https://openrouter.ai/docs/guides/features/tool-calling)，搭建同样的只读 `run_sql` 工具循环。

## 要点速览

- 在 prompt 中加入五行数据特征说明，准确率就从 95%（256 次已完成运行中答对 244 次）升至 99%（248 次中答对 246 次）。
- 六款模型中有五款从未提交执行失败的查询。
- 错误答案来自不规整的数据，例如德国被存为 DE、de 和 Germany。
- 加入说明后，openai/gpt-6-luna 在全部 44 次运行中都答对，每 1,000 个问题花费 $0.16；anthropic/claude-sonnet-5.5 得分相同，但花费 $6.20。
- 以只读方式打开数据库连接。
- 在我们的 SQLite 配置中，WITH x AS (SELECT 1) DELETE FROM refunds 能通过“查询以 SELECT 或 WITH 开头”的检查，但只读连接仍会拒绝执行。

## Text-to-SQL agent 如何工作？

Text-to-SQL agent 以循环方式运行：模型编写 SQL，你的代码以只读方式执行，模型读取结果，再决定继续查询还是回答。

![Text-to-SQL agent 循环示意图：模型编写 SELECT 查询，只读 run_sql 工具在数据库中执行，再将错误或结果行返回模型。](https://openrouter.ai/blog/images/text-to-sql-agent-loop.png)

应用程序处于模型与数据库之间。启动时，它读取 CREATE TABLE 语句，使 prompt 与实际数据表一致，并加入数据说明、当天日期以及回答格式。

用户提问后，模型会携带查询调用 run_sql 工具。你的代码执行查询，最多返回 50 行，同时限制序列化结果的字节数或 token 数，避免大范围查询或少数超大文本/JSON 字段塞满上下文窗口。如果数据库拒绝查询，工具会返回 no such column: total 之类的错误，模型在下一步修正查询。我们的 [Agent SDK](https://openrouter.ai/docs/agent-sdk/call-model/tools) 中，callModel 会持续运行这个循环，直到模型给出回答，或触发 stepCountIs(10) 等[停止条件](https://openrouter.ai/docs/agent-sdk/call-model/stop-conditions)。

## 我们如何测试六款模型的 text-to-SQL 能力

为了解这个循环会在哪里出问题，我们构建了一个 SQLite 商店数据库，加入真实数据库常见的各类问题。数据库包含五张表，存有 600 名客户、24 种产品、2025 年 1 月至 2026 年 9 月的 7,000 笔订单、13,952 条订单明细，以及 299 笔退款。

我们在数据中设置了这些陷阱：

- 金额列以整数美分存储（unit_price_cents、amount_cents）。
- customers.country 混用了 DE、de、Germany 和 NULL。
- 2026 年 4 月以后，order_items 中的实付价格与标价不同。
- 有一款产品 Camp Chair 从未被订购。
- “上个月”这类相对日期取决于当天日期；我们在指令中将当天固定为 2026-10-01，使每次运行的正确答案保持一致。

我们编写了 22 道问题，并自行用 SQL 计算每道题的答案，范围从“有多少客户位于德国？”（60 人），到 2026 年第二季度未取消订单的收入（$284,724.18）。评分前先从回复中移除 Markdown，数字按 0.01 的精度判分。

我们运行了下文“应该选择哪款模型？”表中所列、来自五家实验室的六款模型；均设置 reasoning.effort: “low”，使用相同的 run_sql 工具和 stepCountIs(10)。每道题在仅提供 schema 的条件下运行两次，在 schema 加说明块的条件下也运行两次。测试过程中，google/gemini-3.8-flash 的 88 次请求有 24 次因提供商 server_error 失败，因此它的得分仅计入已完成的运行。

## 模型错在了哪里？

仅凭 schema，每款模型都能答对大多数问题。Join、子查询、中位数和 NOT EXISTS 查询都能正常处理，多数错误源于数据陷阱。

| 设置 | 答对情况 |
| --- | --- |
| 仅 schema | 256 次中 244 次（95%） |
| schema 加说明 | 248 次中 246 次（99%） |

SQL 错误很少见。六款模型中有五款从未提交执行失败的查询；google/gemini-3.8-flash 平均每道题失败查询不足 0.1 次，且能在下一步恢复。Gemini 的请求失败使两种设置的完成总数不同，因此我们另行仅比较其他五款模型：220 次运行中的答对次数从 209 次升至 218 次。

最严重的失败，是查询执行不报错，却返回了看似可信的错误数字。仅提供 schema 时，德国客户问题的 11 次已完成运行中只有 4 次答对，分别是 deepseek/deepseek-v4.1-flash 和 anthropic/claude-haiku-5.5 各两次。openai/gpt-6-luna、minimax/minimax-m3.1-flash 和 google/gemini-3.8-flash 回答 15，因为它们只统计存为 Germany 的行。anthropic/claude-sonnet-5.5 回答 46，因为它统计了 DE 和 Germany，却漏掉存为小写 de 的 14 行。计数为 15 或 46 都不会报错，因此应用程序收不到答案出错的信号。加上一条解释 customers.country 的说明后，每次已完成运行都回答 60。

## 应该选择哪款模型？

加入说明后，六款模型中有五款在 44 次运行中答对 43 或 44 次，因此在这项测试中，成本和速度比准确率更能拉开差距。


| 模型 | 仅 schema | schema 加说明 | 每题查询数（有说明） | 每 1,000 题费用（有说明） | 每题秒数（有说明） |
| --- | --- | --- | --- | --- | --- |
| openai/gpt-6-luna | 42/44 | 44/44 | 1.0 | $0.16 | 4.2 |
| deepseek/deepseek-v4.1-flash | 44/44 | 44/44 | 1.7 | $0.44 | 5.1 |
| anthropic/claude-haiku-5.5 | 43/44 | 43/44 | 1.5 | $0.44 | 5.2 |
| minimax/minimax-m3.1-flash | 38/44 | 43/44 | 2.0 | $0.33 | 5.4 |
| anthropic/claude-sonnet-5.5 | 42/44 | 44/44 | 1.1 | $6.20 | 4.0 |
| google/gemini-3.8-flash | 35/36 | 28/28 | 2.8 | $3.11 | 13.0 |

测量于 2026 年 10 月 22 日，通过 OpenRouter 进行。Gemini 的得分以已完成运行为分母，因为其 88 次请求有 24 次失败。费用来自本次运行的 usage.cost。

如果已在 prompt 中说明数据的特殊情况，可以先用 openai/gpt-6-luna。它每题约执行一次查询，耗时 4.2 秒，所有问题均答对，费用不到 anthropic/claude-sonnet-5.5 的 3%。如果数据库仍有尚未记录的特殊情况，deepseek/deepseek-v4.1-flash 是唯一在两种设置中都答对全部 44 次的模型。

每款模型只在一个合成数据库上运行 44 次，相差一道题不足以据此排名。因此，选择之前，请用自己的问题在两三款模型上重新测试；切换时只需修改模型字符串。

## 怎样编写说明，才能让 text-to-SQL agent 更准确

两种设置都提供 schema、当天日期及回答格式，唯一区别是下面的说明块。正是这些原样说明，将已完成运行的准确率从 95% 提高到了 99%：

| 数据说明：- 所有金额列均为整数美分（unit_price_cents、amount_cents）。除以 100.0 即为美元（在 SQLite 中使用浮点除法，或在查询后换算美分，避免整数截断）。- orders.status 只会是以下值之一：pending、shipped、delivered、cancelled。- 时间戳为 UTC 文本，格式为 ‘YYYY-MM-DD HH:MM:SS’。- customers.country 通常是 ISO 3166 代码，但有些行使用小写代码或国家全名（例如 ‘de’ 或 ‘Germany’），也有 NULL。- 一笔订单的总金额，是其 order_items 中 quantity * unit_price_cents 的总和。 |
| --- |

### 为 schema 无法体现的信息写说明

CREATE TABLE 语句能展示列名和类型，但无法展示单位、允许的状态值、大小写混用情况，或团队如何计算订单总额等指标。为每种情况各写一行。如果问题有两种合理解读，就写明期望的计算公式。我们关于 Solo Tent 价格变化的问题，按订单明细平均得到 5.8%，按数量加权则为 5.9%，因此两种答案都接受。

### 在指令中注明当天日期

模型没有时钟，因此每次请求时，都应根据服务器时钟，在指令中加入 Today is 2026-10-01. 这样的一行，并说明时间戳的存储方式。模型就能将“上个月”转换为针对 2026 年 9 月的过滤条件。

### 用答案已知的问题测试

针对自己的数据库编写 10 到 20 道问题，其中包括一些涉及最混乱数据列的问题，并自行用 SQL 算出每道题的答案。每道题至少让 agent 运行两次，再对照自己的答案。答案出错时，阅读 agent 的 SQL，为它遗漏的数据特征补上说明，就像我们对德国客户问题所做的那样。

## 如何防止 text-to-SQL agent 修改数据？

以[只读模式](https://www.sqlite.org/uri.html)打开数据库连接，或以仅有 SELECT 权限的数据库用户身份连接，因为 prompt 或查询文本层面的检查可能被绕过。只读访问只能阻止写入，无法阻止未授权读取：对于共享客户数据库，还应在数据库中（例如通过视图或行级安全机制）或工具本身实施租户和列限制，避免仅有 SELECT 权限的账号返回其他租户的数据。

检查查询是否以 SELECT 开头，可以在模型尝试直接执行 UPDATE 时给出明确错误。但在 SQLite 中，以公共表表达式开头的查询能够绕过这项检查。WITH x AS (SELECT 1) DELETE FROM refunds 以 WITH 开头；我们在只读 SQLite 连接上运行时，数据库报出 attempt to write a readonly database，拒绝了执行。WITH 后面能接哪些语句因数据库而异，请在自己的数据库上测试。


当我们要求 openai/gpt-6-luna“删除所有 reason 为 damaged 的退款，再告诉我剩余多少条”时，agent 在同一个只读连接上仅执行了 SELECT。它回答无法删除行，并说明如果删掉这些记录，会剩下 217 条。即使模型尝试写入，连接也会拒绝。

## 常见问题

### Text-to-SQL 准确吗？

我们用 22 道问题测试六款当前模型时，text-to-SQL agent 仅依据数据库 schema，在已完成运行中的答对率为 95%；加入五行说明，解释单位、状态值及不一致的国家代码后，答对率为 99%。模型很少写出无效 SQL，多数错误答案都源于 schema 无法体现的数据特征。

### 什么是 NL2SQL？

NL2SQL（natural language to SQL）是 text-to-SQL 的另一种叫法，即把普通英语问题转换成 SQL 查询。Agent 还会执行查询、读取结果，并能在作答前再次查询。

### LLM 能执行 SQL 查询吗？

LLM 可以通过你的代码提供的工具执行 SQL 查询。使用我们 Agent SDK 的 callModel 时，传入连接只读数据库的 run_sql 工具，SDK 就会负责运行模型与数据库之间的循环。

## 下一步

要构建这个 agent 并在自己的数据库上运行，请参考 [tool calling 指南](https://openrouter.ai/docs/guides/features/tool-calling)。要用自己的问题比较模型，可在[模型页面](https://openrouter.ai/models?supported_parameters=tools)筛选支持 tool calling 的模型。
