# LLM 厂商博客 / 更新动态订阅源

<!-- LLM-NEWS:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->

## 厂商博客 / 更新动态订阅源

> 由 `crawler_llm_intel.py` 自动整理，最近更新：**2026-12-20 07:01:56**。
>
> 各厂商的官方博客、工程文章、更新日志**单独维护在此**，不混入 README 的免费额度情报；
> 每个厂商下方列出从官方 RSS / 博客页**实际抓取的最新文章**（标题自动汉化、附发布日期与原文链接）。
> 主文档每家仅展示**最新 5 篇**；**完整文章归档**按厂商拆分到 [`llm-news/`](llm-news/) 子目录（每厂商一个 `.md`，全量罗列该来源所有文章）。
> 可将同目录下的 `llm-news-feeds.opml` 导入任意 RSS 阅读器（如 Feedly / Inoreader / NetNewsWire / 本地阅读器）统一订阅（原生源 + 本仓库自建源 + 英文镜像，OPML 里分组）。
>
> 📡 **本仓库自建 RSS**：把下方归档直接转成订阅源，**官方没有原生 RSS 的厂商也能订阅**（标题同样已汉化，每日随巡检刷新）：
> - 网页浏览 / 一键订阅：[https://free-llm-intel.aishort.top/](https://free-llm-intel.aishort.top/)（可按厂商筛选、搜索，页脚列出**全部有动态源的厂商**单源）
> - 全部厂商动态（聚合有动态源的全部厂商）：[`llm-news-all.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-all.xml)（最近 100 条，带厂商前缀，可按 `category` 过滤）
> - 英文镜像（全部厂商动态 · 英文）：[`llm-news-all.en.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-all.en.xml)（源语言标题，中文原生源的厂商不出现在这里）
> - 单厂商源：`https://free-llm-intel.aishort.top/feeds/llm-news-{vendor_id}.xml`（最近 50 条；把 `{vendor_id}` 换成下方括号里的厂商 id，如 `llm-news-openai.xml`；英文镜像同名加 `.en.xml`）
> - ⚠️ 全部厂商动态与各厂商单源**内容重叠**，二选一订阅即可（都订会出现重复条目）；中英两版**同时订**会看到同一份新闻各一条（guid 加了 `?li=1` 后缀区分，阅读器不会自动去重）。**建议按语言偏好二选一**。
> - 全部厂商动态只收有日期的条目；要看全量请用浏览页或单厂商源。
> - 每条 feed 的全文顶部都带「在线阅读：中文 / English」链接（语料有哪版给哪版）；`<link>` 仍是原文，方便回源核对。
> - 周报 / 月报（按 ISO 周与自然月策展）：[往期浏览](https://free-llm-intel.aishort.top/digest.html) ｜ [周报 RSS](https://free-llm-intel.aishort.top/feeds/llm-weekly.xml) ｜ [月报 RSS](https://free-llm-intel.aishort.top/feeds/llm-monthly.xml)

### Anthropic Claude (anthropic)
- 页面：[官方博客](https://claude.com/resources/articles)
  - 📡 RSS/Atom：https://claude.com/resources/articles/rss.xml
- 页面：[新闻 / 更新](https://www.anthropic.com/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [防御者现在可以着手开展的七个安全项目](https://claude.com/resources/articles/seven-security-projects-defenders-start-now)（2026-12-18）
  2. [Salesforce 的 Meir Amiel 谈为什么保障措施应纳入架构](https://claude.com/resources/articles/salesforce-meir-amiel-on-why-safeguards-belong-in-architecture)（2026-12-18）
  3. [Morgan Stanley 与 Claude 合作调查财务差异并协助基金管理](https://claude.com/resources/articles/morgan-stanley-works-with-claude)（2026-12-18）
  4. [扩大我们在 AI 研究方面的保障措施](https://www.anthropic.com/news/expanding-safeguards-ai-research)（2026-12-18）
  5. [为符合条件的客户提供零数据保留和 Enterprise Frontier Safeguards](https://claude.com/resources/articles/offer-zero-data-retention-with-enterprise-frontier-safeguards)（2026-12-17）
  - 📄 完整文章归档（共 217 篇）：[anthropic.md](llm-news/anthropic.md)

### OpenAI (openai)
- 页面：[官方博客](https://openai.com/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 页面：[新闻 / 更新](https://openai.com/zh-Hans-CN/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 📡 [官方 RSS](https://openai.com/news/rss.xml)：`https://openai.com/news/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [保持参与：衡量人类对智能体辅助 AI 研究的监督](https://openai.com/index/human-oversight-of-ai-research)（2026-12-18）
  2. [我们如何在 ChatGPT 中构建 Intelligent UI](https://openai.com/index/how-we-built-intelligent-ui)（2026-12-18）
  3. [推出支持全双工视频的 GPT-Live-1.2](https://openai.com/index/introducing-gpt-live-1-2)（2026-12-18）
  4. [一家小型财富管理公司如何运用 ChatGPT、Codex 和 dots](https://openai.com/business/customer-stories/abundance-wealth-counselors)（2026-12-18）
  5. [Qodo 的代码审查速度提升 1.5 倍，token 用量减少 50%](https://openai.com/business/customer-stories/qodo)（2026-12-18）
  - 📄 完整文章归档（共 1478 篇）：[openai.md](llm-news/openai.md)

### Google Gemini (google_gemini)
- 页面：[变更日志](https://aistudio.google.com/docs/changelog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-google_gemini.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-google_gemini.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Gemini Helium（gemini-helium）正式开放使用（GA）：在 Google AI Studio 和 Gemini API（包括 Interactions API…）的免费和付费套餐中发布 Gemini Helium（gemini-helium）](https://aistudio.google.com/docs/changelog#12-18-2026)（2026-12-18）
  2. [Gemini Live 1（gemini-live-1）正式开放使用（GA）：发布 Gemini Live 1，这是我们的生产级实时对话音频和视频模型，面向免费和付费用户提供。该模型在 Live… 上提供。](https://aistudio.google.com/docs/changelog#12-16-2026)（2026-12-16）
  3. [Gemini 4 Argon deprecation: gemini-4-argon is deprecated and is no longer available to select in Google AI Studio. Effective December 15, 2026, API requests to gemini-4-argon from existing projects a…](https://aistudio.google.com/docs/changelog#12-15-2026)（2026-12-15）
  4. [Gemini 4 prompt caching 与定价即将调整（2027 年 1 月 12 日生效）](https://aistudio.google.com/docs/changelog#12-11-2026)（2026-12-11）
  5. [Gemini Transcribe 1 (gemini-transcribe-1)：在 Interactions API 和 generateContent API 上发布 Gemini Transcribe 1，作为 gemini-3.5-transcribe 的直接替代升级，支持长达 8 小时的音频……](https://aistudio.google.com/docs/changelog#12-10-2026)（2026-12-10）
  - 📄 完整文章归档（共 170 篇）：[google_gemini.md](llm-news/google_gemini.md)

### DeepSeek (deepseek)
- 页面：[更新日志](https://api-docs.deepseek.com/zh-cn/updates/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[版本动态](https://api-docs.deepseek.com/zh-cn/news/news260424/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepseek.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepseek.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [DeepSeek-V4.1-Flash-1214 发布](https://api-docs.deepseek.com/zh-cn/news/news261214/)（2026-12-14）
  2. [发布全家桶应用 API](https://api-docs.deepseek.com/zh-cn/updates/#%E6%97%B6%E9%97%B4-2026-11-13)（2026-11-13）
  3. [DeepSeek 全家桶应用 API 发布](https://api-docs.deepseek.com/zh-cn/news/news261113/)（2026-11-13）
  4. [开放自研搜索 API](https://api-docs.deepseek.com/zh-cn/updates/#%E6%97%B6%E9%97%B4-2026-10-17)（2026-10-17）
  5. [DeepSeek-V4.1-Flash-1017 发布](https://api-docs.deepseek.com/zh-cn/news/news261017/)（2026-10-17）
  - 📄 完整文章归档（共 47 篇）：[deepseek.md](llm-news/deepseek.md)

### 通义千问 (aliyun_qwen)
- 页面：[研究页](https://qwen.ai/research)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-aliyun_qwen.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-aliyun_qwen.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Qwen-SVG：以纯代码表示统一生成视觉、语言与音频](https://qwen.ai/blog?id=qwen-svg)（2026-12-10）
  2. [Qwen4-Max：新同事，已就位](https://qwen.ai/blog?id=qwen4-max)（2026-11-16）
  3. [Qwen-Image-2.1：小模强效，创改一体](https://qwen.ai/blog?id=qwen-image-2.1)（2026-09-20）
  4. [Qwen3.8-Omni-Flash：耳聪目明，办事得力](https://qwen.ai/blog?id=qwen3.8-omni-flash)（2026-09-18）
  5. [Qwen3.8-LiveTranslate：知其人，传其义](https://qwen.ai/blog?id=qwen3.8-livetranslate)（2026-09-18）
  - 📄 完整文章归档（共 42 篇）：[aliyun_qwen.md](llm-news/aliyun_qwen.md)

### 智谱 GLM (zhipu_glm)
- 页面：[更新日志](https://docs.bigmodel.cn/cn/update/new-releases)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-zhipu_glm.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-zhipu_glm.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [GLM-5.4 模型 API 上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-12-02)（2026-12-02）
  2. [GLM-5.4 新一代旗舰模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-11-23)（2026-11-23）
  3. [GLM-5.3-Flash 原生多模态模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-08-26)（2026-08-26）
  4. [GLM-5.3 新一代旗舰模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-8-19)（2026-08-19）
  5. [GLM-5.2 新一代旗舰模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-06-16)（2026-06-16）
  - 📄 完整文章归档（共 28 篇）：[zhipu_glm.md](llm-news/zhipu_glm.md)

### Kimi (moonshot_kimi)
- 页面：[官方博客](https://www.kimi.com/blog/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-moonshot_kimi.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-moonshot_kimi.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Kimi K3.1 Pro](https://www.kimi.com/blog/kimi-k3-1-pro)（2026-10-24）
  2. [Kimi K3](https://www.kimi.com/blog/kimi-k3)（2026-07-16）
  3. [PerceptionBench](https://www.kimi.com/blog/perception-bench)（2026-07-16）
  4. [Kimi K2.6](https://www.kimi.com/blog/kimi-k2-6)（2026-04-20）
  5. [Agent Swarm](https://www.kimi.com/blog/agent-swarm)（2026-02-09）
  - 📄 完整文章归档（共 10 篇）：[moonshot_kimi.md](llm-news/moonshot_kimi.md)

### xAI Grok (xai_grok)
- 页面：[新闻 / 更新](https://x.ai/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-xai_grok.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-xai_grok.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [使用 Grok Bot 建立会计团队](https://x.ai/news/grok-bot-accounting)（2026-11-16）
  2. [推出 Grok Bot 1.0](https://x.ai/news/grok-bot-1-0)（2026-11-11）
  3. [用 Grok Bot 给每个团队配一位数据科学家](https://x.ai/news/data-bot)（2026-11-02）
  4. [您的下一个销售团队成员应该是 Grok Bot](https://x.ai/news/grok-bot-sales)（2026-10-27）
  5. [SpaceX Super Intelligence 合作伙伴网络正式推出](https://x.ai/news/partnernetworkannouncement)（2026-10-22）
  - 📄 完整文章归档（共 119 篇）：[xai_grok.md](llm-news/xai_grok.md)

### MiniMax (minimax)
- 页面：[更新日志](https://platform.minimax.cn/docs/release-notes/models)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://platform.minimax.cn/docs/release-notes/apis)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[官方博客](https://www.minimax.cn/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-minimax.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-minimax.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [MiniMax-Internal-Model](https://platform.minimax.cn/docs/release-notes/models#2026-%E5%B9%B4-12-%E6%9C%88-11-%E6%97%A5)（2026-12-11）
  2. [MiniMax M4](https://platform.minimax.cn/docs/release-notes/models#2026-%E5%B9%B4-12-%E6%9C%88-3-%E6%97%A5)（2026-12-03）
  3. [MiniMax H3 Image](https://platform.minimax.cn/docs/release-notes/models#2026-%E5%B9%B4-11-%E6%9C%88-10-%E6%97%A5)（2026-11-10）
  4. [插件即应用：MiniMax Code Mini App 正式发布](https://www.minimax.cn/blog/minimax-code-mini-app-1792650729)（2026-10-22）
  5. [MiniMax M3.1 Flash](https://platform.minimax.cn/docs/release-notes/models#2026-%E5%B9%B4-10-%E6%9C%88-19-%E6%97%A5)（2026-10-19）
  - 📄 完整文章归档（共 54 篇）：[minimax.md](llm-news/minimax.md)

### Mistral AI (mistral)
- 页面：[新闻 / 更新](https://mistral.ai/news/)
  - 📡 RSS/Atom：https://mistral.ai/news/rss
- 📡 [官方 RSS](https://mistral.ai/news/rss)：`https://mistral.ai/news/rss`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Mistral 5. Nano 和 Flash](https://mistral.ai/news/mistral-5/)（2026-12-17）
  2. [推出 Mistral Crash Dynamics。](https://mistral.ai/news/mistral-crash-dynamics/)（2026-12-03）
  3. [Keyrings 与 TextOrca：在推测解码下提供保多样性、无失真的水印与更强的检测器](https://mistral.ai/news/keyrings-textorca-watermark/)（2026-12-02）
  4. [面向生成式 AI 透明度的内容真实性与检测工具](https://mistral.ai/news/content-authenticity/)（2026-12-02）
  5. [GLM-5.4 现已在 Mistral Cloud 上线，首日可用](https://mistral.ai/news/glm-5-4/)（2026-12-02）
  - 📄 完整文章归档（共 101 篇）：[mistral.md](llm-news/mistral.md)

### Groq Cloud (groq)
- 页面：[变更日志](https://console.groq.com/docs/changelog.md)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-groq.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-groq.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Qwen 3.6 27B](https://console.groq.com/docs/changelog.md#qwen-36-27b)（2026-09-21）
  2. [Compound 与 Compound Mini](https://console.groq.com/docs/changelog.md#compound-and-compound-mini)（2026-09-21）
  3. [Batch API 在验证时检查模型访问权限](https://console.groq.com/docs/changelog.md#batch-api-checks-model-access-at-validation)（2026-09-21）
  4. [Python SDK v1.7.0 与 TypeScript SDK v1.6.0](https://console.groq.com/docs/changelog.md#python-sdk-v170-and-typescript-sdk-v160)（2026-09-21）
  5. [Groq 率先将 NVIDIA Groq 3 LPX 与 Vera Rubin NVL72 推向市场](https://groq.com/blog/groq-among-the-first-to-bring-nvidia-groq-3-lpx-and-vera-rubin-nvl72-to-market)（2026-08-24）
  - 📄 完整文章归档（共 78 篇）：[groq.md](llm-news/groq.md)

### 小米 MiMo (xiaomi_mimo)
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/model)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/feature/platform)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-xiaomi_mimo.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-xiaomi_mimo.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [企业用户的账户充值支持对公汇款](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2272026-12-17)（2026-12-17）
  2. [新增对公合作协议线上申请能力](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2242026-12-08)（2026-12-08）
  3. [TokenPlan 限时支持 UltraSpeed 超高速旗舰推理模型](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2232026-11-19)（2026-11-19）
  4. [支持撤销退款](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2222026-11-12)（2026-11-12）
  5. [批量推理（Batch API）结果文件下载提升优化](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2212026-11-05)（2026-11-05）
  - 📄 完整文章归档（共 46 篇）：[xiaomi_mimo.md](llm-news/xiaomi_mimo.md)

### 腾讯混元 (tencent_hunyuan)
- 页面：[研究页](https://hunyuan.tencent.com/research)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-tencent_hunyuan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-tencent_hunyuan.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Hy Image3.5 正式版发布](https://hunyuan.tencent.com/research/hy-image35)（2026-12-17）
  2. [让开源模型成为数学家的好助手](https://hunyuan.tencent.com/research/hymath)（2026-12-03）
  3. [HyBioBench：面向真实生命科学研究的智能体评测基准](https://hunyuan.tencent.com/research/hybiobench)（2026-12-01）
  4. [Hy4 flash：日常工作的极致性价比模型](https://hunyuan.tencent.com/research/hy4-flash)（2026-11-16）
  5. [Hy4 正式发布](https://hunyuan.tencent.com/research/hy4)（2026-11-04）
  - 📄 完整文章归档（共 17 篇）：[tencent_hunyuan.md](llm-news/tencent_hunyuan.md)

### Hugging Face (huggingface)
- 页面：[官方博客](https://huggingface.co/blog)
  - 📡 RSS/Atom：https://huggingface.co/blog/feed.xml
- 📡 [官方 RSS](https://huggingface.co/blog/feed.xml)：`https://huggingface.co/blog/feed.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [使用 NVIDIA Nemotron 3.5 Transcribe 进行阿拉伯语 ASR：提示词语言为何重要](https://huggingface.co/blog/nvidia/nemotron-transcribe-arabic-prompts)（2026-12-18）
  2. [最优秀的 Qwen4 harness 适配器：一个 LoRA 适配器，高效支持各个推理级别的智能体编程](https://huggingface.co/blog/qwen4-harness-adapters)（2026-12-18）
  3. [为 Molmo 3 的 vLLM 添加分割和无文本指向功能](https://huggingface.co/blog/allenai/molmo3-vllm)（2026-12-17）
  4. [Granite Switch 4.1.2：用 Granite Switch 增强前沿模型](https://huggingface.co/blog/ibm-granite/granite-switch-4-1-2)（2026-12-17）
  5. [绘制 AI 评估生态图谱：专业知识、访问权限与开放性](https://huggingface.co/blog/mapping-evaluation-ecosystem)（2026-12-17）
  - 📄 完整文章归档（共 992 篇）：[huggingface.md](llm-news/huggingface.md)

### OpenRouter (openrouter)
- 📡 [官方 RSS](https://openrouter.ai/blog/feed.xml)：`https://openrouter.ai/blog/feed.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Decisions API v1: Decisions and Extractions, one endpoint](https://openrouter.ai/blog/announcements/decisions-api-v1/)（2026-12-15）
  2. [How to Build an AI 2D Game Generator with Nano Banana 3 and OpenRouter MCP](https://openrouter.ai/blog/tutorials/ai-2d-game-generator-nano-banana-3/)（2026-12-14）
  3. [将 Gemini 4 Neon、Nano Banana 3 和 Claude Fable 5.2 配对以获得更好的着陆页](https://openrouter.ai/blog/tutorials/multi-model-landing-page-mcp/)（2026-12-10）
  4. [Subagents：它们如何运作，何时能省钱](https://openrouter.ai/blog/tutorials/subagents/)（2026-12-09）
  5. [Claude Skills 是什么，它们如何运作？](https://openrouter.ai/blog/insights/what-are-claude-skills/)（2026-12-09）
  - 📄 完整文章归档（共 212 篇）：[openrouter.md](llm-news/openrouter.md)

### Cloudflare Workers AI (cloudflare_workers_ai)
- 📡 [官方 RSS](https://developers.cloudflare.com/workers-ai/changelog/index.xml)：`https://developers.cloudflare.com/workers-ai/changelog/index.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Workers AI - GLM-5.2 现已登陆 Workers AI](https://developers.cloudflare.com/workers-ai/changelog/#glm-52-now-available-on-workers-ai)（2026-06-16）
  2. [Workers AI - Moonshot AI Kimi K2.7 Code 现已登陆 Workers AI](https://developers.cloudflare.com/workers-ai/changelog/#moonshot-ai-kimi-k27-code-now-available-on-workers-ai)（2026-06-12）
  3. [Workers AI - 计划中的模型弃用](https://developers.cloudflare.com/workers-ai/changelog/#planned-model-deprecations)（2026-05-08）
  4. [Workers AI - Moonshot AI Kimi K2.6 现已登陆 Workers AI](https://developers.cloudflare.com/workers-ai/changelog/#moonshot-ai-kimi-k26-now-available-on-workers-ai)（2026-04-20）
  5. [Workers AI - Google Gemma 4 26B A4B 现已登陆 Workers AI](https://developers.cloudflare.com/workers-ai/changelog/#google-gemma-4-26b-a4b-now-available-on-workers-ai)（2026-04-04）
  - 📄 完整文章归档（共 35 篇）：[cloudflare_workers_ai.md](llm-news/cloudflare_workers_ai.md)

### Cohere (cohere)
- 页面：[官方博客](https://cohere.com/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-cohere.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-cohere.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [推出 North Code：面向企业控制打造的主权 AI 编码平台。借助 North Code，智能体可编写和审查代码、发现漏洞，并基于企业选择的模型运行](https://cohere.com/blog/introducing-north-code)（2026-12-17）
  2. [AI 如何放大我们独特之处](https://cohere.com/blog/how-ai-amplifies-what-makes-us-unique)（2026-12-17）
  3. [视频访谈：AMD 为何与 Cohere 合作](https://cohere.com/blog/video-interview-amd-cohere)（2026-12-17）
  4. [提升 AI 生产力：例外情况如何揭示节省更多时间的机会](https://cohere.com/blog/ai-workflow-exceptions)（2026-12-16）
  5. [Parse 5.1——支持 80 种语言的更快速、更智能的企业级解析](https://cohere.com/blog/parse-5-1)（2026-12-16）
  - 📄 完整文章归档（共 72 篇）：[cohere.md](llm-news/cohere.md)

### 商汤 日日新 (sensetime_sensenova)
- 页面：[新闻 / 更新](https://www.sensetime.com/cn/news)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-sensetime_sensenova.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-sensetime_sensenova.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [SenseNova 6.9 Flash 正式发布：让创作走向立体，让智能迈向现实](https://www.sensetime.com/cn/news/sensenova-6-9-flash-launch-20261214-1902)（2026-12-14）
  2. [SenseNova Realita 开源发布：边生成边换动作，单次生成可达 24 小时，同步上线 API](https://www.sensetime.com/cn/news/sensenova-realita-open-source-api-20261211-1238)（2026-12-11）
  3. [SenseNova-RoboRSI-27B 正式版：评测得分超越 GPT-6-Astra，以递归自我改进突破 27B 能力边界](https://www.sensetime.com/cn/news/sensenova-roborsi-27b-official-release-20261126-1025)（2026-11-25）
  4. [SenseNova U1.6 正式发布：美学进阶，字准意达](https://www.sensetime.com/cn/news/sensenova-u1-6-open-source-20261124-1152)（2026-11-24）
  5. [SenseNova Loop-9B 正式版：让更少的参数走更深的计算路径](https://www.sensetime.com/cn/news/sensenova-loop-9b-20261118-1059)（2026-11-17）
  - 📄 完整文章归档（共 40 篇）：[sensetime_sensenova.md](llm-news/sensetime_sensenova.md)

### Meta Llama (meta_llama)
- 页面：[官方博客](https://ai.meta.com/blog/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 [官方 RSS](https://about.fb.com/news/tag/ai/feed/)：`https://about.fb.com/news/tag/ai/feed/`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Meta 的 2026 年亮点：Muse、AI 眼镜，以及打造积极的 AI 未来](https://about.fb.com/news/2026/12/meta-2026-highlights-ai-glasses-data-centers-muse-youth-well-being/)（2026-12-18）
  2. [用全新的 Muse 图像与视频功能讲述你的故事](https://about.fb.com/news/2026/12/introducing-muse-image-2-muse-video-2-new-ai-features/)（2026-12-16）
  3. [认识 Muse Charm：首款专为你的 Muse 打造的设备](https://about.fb.com/news/2026/12/meet-muse-charm-the-on-the-go-device-made-just-for-your-muse/)（2026-12-03）
  4. [用 Instagram 打造你的 Facebook Dating 个人资料](https://about.fb.com/news/2026/12/build-your-facebook-dating-profile-with-instagram/)（2026-12-02）
  5. [研究人员用 Meta 的开放权重 AI 模型推动医学研究](https://about.fb.com/news/2026/11/researchers-using-meta-open-weight-ai-models-medical-breakthroughs/)（2026-11-23）
  - 📄 完整文章归档（共 38 篇）：[meta_llama.md](llm-news/meta_llama.md)

### 美团 LongCat (longcat_meituan)
- 页面：[新闻 / 更新](https://longcat.ai/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-longcat_meituan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-longcat_meituan.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [LongCat-2.5：面向智能体任务的原生多模态模型](https://longcat.ai/blog/longcat-2.5)（2026-11-01）
  2. [LongCat-2.0：万亿参数 MoE 大语言模型](https://longcat.ai/blog/longcat-2.0)（2026-06-29）
  3. [在噪声中学习行动：用噪声环境增强 agent 鲁棒性](https://huggingface.co/papers/2605.27209)（2026-05-26）

### 硅基流动 (siliconflow)
- 页面：[更新日志](https://docs.siliconflow.cn/docs/release-notes/overview)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-siliconflow.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-siliconflow.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [【接口服务调整】生图 API 下线 guidance_scale、cfg 与 image、image2、image3 参数](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%8E%A5%E5%8F%A3%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4%E7%94%9F%E5%9B%BE-api-%E4%B8%8B%E7%BA%BF-guidance_scalecfg-%E4%B8%8E-imageimage2image3-%E5%8F%82%E6%95%B0)（2026-12-18）
  2. [【模型服务调整】XingChenGSR-V1.0 模型将下线](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4xingchengsr-v10-%E6%A8%A1%E5%9E%8B%E5%B0%86%E4%B8%8B%E7%BA%BF)（2026-12-11）
  3. [【账户安全】关于 siliconflow.cn 平台 API Key 风险处置及密钥体系升级公告](https://docs.siliconflow.cn/docs/release-notes/overview#%E8%B4%A6%E6%88%B7%E5%AE%89%E5%85%A8%E5%85%B3%E4%BA%8E-siliconflowcn-%E5%B9%B3%E5%8F%B0-api-key-%E9%A3%8E%E9%99%A9%E5%A4%84%E7%BD%AE%E5%8F%8A%E5%AF%86%E9%92%A5%E4%BD%93%E7%B3%BB%E5%8D%87%E7%BA%A7%E5%85%AC%E5%91%8A)（2026-12-10）
  4. [【模型价格调整】XingChenAGI 语音识别系列 3 款模型开始计费](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E4%BB%B7%E6%A0%BC%E8%B0%83%E6%95%B4xingchenagi-%E8%AF%AD%E9%9F%B3%E8%AF%86%E5%88%AB%E7%B3%BB%E5%88%97-3-%E6%AC%BE%E6%A8%A1%E5%9E%8B%E5%BC%80%E5%A7%8B%E8%AE%A1%E8%B4%B9)（2026-12-07）
  5. [【模型价格调整】XingChenAGI 语音识别系列 4 款模型开始计费](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E4%BB%B7%E6%A0%BC%E8%B0%83%E6%95%B4xingchenagi-%E8%AF%AD%E9%9F%B3%E8%AF%86%E5%88%AB%E7%B3%BB%E5%88%97-4-%E6%AC%BE%E6%A8%A1%E5%9E%8B%E5%BC%80%E5%A7%8B%E8%AE%A1%E8%B4%B9)（2026-12-07）
  - 📄 完整文章归档（共 63 篇）：[siliconflow.md](llm-news/siliconflow.md)

### 快手万擎 (streamlake)
- 页面：[更新日志](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-streamlake.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-streamlake.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [【优化】支持将本地或自动化构建完成的镜像直接推送至万擎镜像仓库，无需重新编写 Dockerfile，简化镜像接入流程](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-11-20-0)（2026-11-20）
  2. [【新增】提供独立隔离的沙箱环境，打通环境配置、运行监控、日志及用量管理，让 AI 应用运行更安全、更可控](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-09-18-1)（2026-09-18）
  3. [【新增】数据分析任务完成后可将结果下载至本地，便于进一步处理与留存数据](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-08-14-0)（2026-08-14）
  4. [【新增】新增 Python 代码节点，支持灵活编写自定义处理逻辑，满足个性化数据加工需求](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-22-1)（2026-07-22）
  5. [【新增】新增 GLM-5.2-FP8 模型部署能力，支持预付费、后付费模式，丰富模型部署选择](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-03-2)（2026-07-03）
  - 📄 完整文章归档（共 25 篇）：[streamlake.md](llm-news/streamlake.md)

### Amazon Bedrock (aws_bedrock)
- 📡 [官方 RSS](https://aws.amazon.com/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/)：`https://aws.amazon.com/cn/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [在 Amazon Bedrock 上推出 GLM 5.4](https://aws.amazon.com/blogs/machine-learning/introducing-glm-5-4-on-amazon-bedrock/)（2026-12-18）
  2. [了解 AI agent 成本：通过 Amazon Bedrock AgentCore 查看 agent 级别的成本](https://aws.amazon.com/blogs/machine-learning/understanding-ai-agent-costs-agent-level-cost-visibility-with-amazon-bedrock-agentcore/)（2026-12-18）
  3. [Sevii 如何利用 Amazon Bedrock 构建自主网络防御智能体](https://aws.amazon.com/blogs/machine-learning/how-sevii-builds-autonomous-cyber-defense-agents-with-amazon-bedrock/)（2026-12-16）
  4. [Churchill Downs 如何在 Amazon Bedrock 上为 Derby 规模准备 Paddock PRO](https://aws.amazon.com/blogs/machine-learning/how-churchill-downs-prepared-paddock-pro-for-derby-scale-on-amazon-bedrock/)（2026-12-15）
  5. [在 Amazon Bedrock AgentCore 策略创作中引入了对 Amazon Bedrock Guardrails 新效果的支持](https://aws.amazon.com/blogs/machine-learning/introducing-support-for-new-effects-with-amazon-bedrock-guardrails-in-amazon-bedrock-agentcore-policy-authoring/)（2026-12-15）
  - 📄 完整文章归档（共 907 篇）：[aws_bedrock.md](llm-news/aws_bedrock.md)

### Cerebras Inference (cerebras)
- 页面：[官方博客](https://www.cerebras.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-cerebras.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-cerebras.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Gimlet Labs 将由 NVIDIA 和 Cerebras 驱动的超高速推理集群部署到生产环境](https://www.cerebras.ai/blog/gimlet-labs-deploys-ultrafast-inference-cluster-powered-by-nvidia-and-cerebras-into-production)
  2. [Thinking Machines Lab 的 Inkling 2 Small 在 Cerebras 上线，最高每秒 2,000 个 token](https://www.cerebras.ai/blog/inkling-2)
  3. [Cerebras 推出解耦式推理](https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference)
  4. [高级代码，晶圆级性能](https://www.cerebras.ai/blog/high-level-code-wafer-scale-performance)
  5. [如何实现晶圆级良率](https://www.cerebras.ai/blog/how-to-yield-at-wafer-scale)
  - 📄 完整文章归档（共 62 篇）：[cerebras.md](llm-news/cerebras.md)

### Together AI (together_ai)
- 📡 [官方 RSS](https://www.together.ai/blog/rss.xml)：`https://www.together.ai/blog/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [多集群是起点，而不是终点](https://www.together.ai/blog/multi-cluster-fine-tuning)（2026-12-18）
  2. [多教师策略内蒸馏（MOPD）](https://www.together.ai/blog/multi-teacher-on-policy-distillation)（2026-12-16）
  3. [Moonshot Kimi K3.1 Pro API：定价、微调与代码](https://www.together.ai/blog/kimi-k3-1-pro-api)（2026-12-07）
  4. [StepFun Step 5 API：定价、上下文窗口与代码](https://www.together.ai/blog/step-5-api)（2026-12-05）
  5. [把 Kimi-K3.1-Pro 蒸馏进 Qwen3.8-27B：教模型一门新语言](https://www.together.ai/blog/distilling-kimi-into-qwen)（2026-11-26）
  - 📄 完整文章归档（共 110 篇）：[together_ai.md](llm-news/together_ai.md)

### Fireworks AI (fireworks_ai)
- 页面：[官方博客](https://fireworks.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-fireworks_ai.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-fireworks_ai.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [数据保留控制、推理与专用训练地点](https://fireworks.ai/blog/data-retention-controls-and-inference-and-dedicated-training-location/)（2026-12-18）
  2. [MiniMax M4 为 Fireworks 带来专业工作的高性价比](https://fireworks.ai/blog/minimax-m4-fireworks/)（2026-12-16）
  3. [对 API 访问的更强保护：IP 允许列表和工作负载联合身份验证](https://fireworks.ai/blog/stronger-protection-for-api-access-ip-allowlist-and-workload-identity-federation/)（2026-12-15）
  4. [零数据保留对于 Fireworks 意味着什么](https://fireworks.ai/blog/what-zero-data-retention-means-at-fireworks)（2026-12-11）
  5. [Hy4 flash 在规格明确的 agent 工作上追平闭源模型，成本仅为其零头](https://fireworks.ai/blog/hy4-flash-keeps-pace-with-closed-models/)（2026-12-10）
  - 📄 完整文章归档（共 46 篇）：[fireworks_ai.md](llm-news/fireworks_ai.md)

### DeepInfra (deepinfra)
- 页面：[官方博客](https://deepinfra.com/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepinfra.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepinfra.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [DeepInfra API 上的后量子 TLS（X25519MLKEM768）](https://deepinfra.com/blog/post-quantum-tls-deepinfra-api)（2026-12-19）
  2. [为金融科技选择 AI 推理方案：各团队应提出哪些要求](https://deepinfra.com/blog/choosing-ai-inference-fintech)（2026-12-17）
  3. [什么样的 AI 基础设施才足以满足金融科技的安全要求？](https://deepinfra.com/blog/secure-ai-infrastructure-fintech)（2026-12-17）
  4. [并非每个决策都需要生成式 LLM：DeepInfra 上的 NVIDIA Nemotron 3.5 决策](https://deepinfra.com/blog/nvidia-nemotron-3-5-decision-release)（2026-12-15）
  5. [Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)](https://deepinfra.com/blog/hy4-model-overview)（2026-12-14）
  - 📄 完整文章归档（共 79 篇）：[deepinfra.md](llm-news/deepinfra.md)

### Modular (modular_cloud)
- 📡 [官方 RSS](https://www.modular.com/blog/rss.xml)：`https://www.modular.com/blog/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Modular：ai&签署意向书，加入由 Modular 主导的联盟计划，以加速异构 AI 计算](https://www.modular.com/blog/ai-signs-letter-of-intent-to-join-alliance-program-led-by-modular-to-accelerate-heterogeneous-ai-compute)（2026-12-18）
  2. [Modular：MAX 26.8：覆盖 13 种架构的 20 个新模型，以及 Mojo 1.3：求和类型](https://www.modular.com/blog/max-26-8-20-new-models-across-13-architectures-and-mojo-1-3-sum-types)（2026-12-17）
  3. [Modular：通过插件加速 MAX 中的硬件启动](https://www.modular.com/blog/accelerating-hardware-bringup-in-max-with-plugins)（2026-12-15）
  4. [Modular：Modular 社区资助计划：Mojo 中的人体工程学数据序列化](https://www.modular.com/blog/modular-community-grant-program-ergonomic-data-serialization-in-mojo)（2026-12-14）
  5. [Modular：宣布成立 Modular Research](https://www.modular.com/blog/announcing-modular-research)（2026-12-06）
  - 📄 完整文章归档（共 111 篇）：[modular_cloud.md](llm-news/modular_cloud.md)

### AI21 Labs (ai21_labs)
- 页面：[官方博客](https://www.ai21.com/blog)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-ai21_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-ai21_labs.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [Harness Optimizer 实战：六个真实场景](https://www.ai21.com/blog/real-world-use-cases-harness-optimizer/)（2026-12-17）
  2. [2026 年，我们不再手动调优智能体，转而构建 Harness Optimizer](https://www.ai21.com/blog/stop-tuning-agents-by-hand-harness-optimizer/)（2026-12-17）
  3. [推出 AI21 Platform：面向前沿级专业智能的 AI21 Platform](https://www.ai21.com/blog/ai21-post-training-platform/)（2026-12-16）
  4. [加固 NVIDIA Nemotron，抵御过度依赖风险](https://www.ai21.com/blog/hardening-nvidia-nemotron-against-over-reliance-risks/)（2026-12-01）
  5. [隆重推出 Teel – 面向 agent 的涡轮高效执行库（但不仅仅是）](https://www.ai21.com/blog/teel-turbo-efficient-execution-library/)（2026-11-05）
  - 📄 完整文章归档（共 79 篇）：[ai21_labs.md](llm-news/ai21_labs.md)

### Jina AI (jina_ai)
- 页面：[官方博客](https://jina.ai/news/)
  - 📡 RSS/Atom：https://jina.ai/feed.rss
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [jina-embeddings-v5.1-omni：同样大小下更强的图像、音频和视频嵌入；通过递归自我改进（RSI）调优每个训练阶段，打造同样大小下更强的 v5-omni](https://jina.ai/news/jina-embeddings-v5-1-omni-stronger-image-audio-and-video-embeddings-at-the-same-size/)（2026-12-19）
  2. [jina-decision-v1: A General Decision Model That Leads on SecurityHighest score on Decision Index 0.3 among the systems we compared, and 7.9 points ahead of the next model on agent security.](https://jina.ai/news/jina-decision-v1-a-general-decision-model-that-leads-on-security/)（2026-12-15）
  3. [jina-embeddings-v5-omni：文本、图像、音频与视频嵌入：一个模型覆盖四种模态（文本、图像、音频、视频），1.6B 与 0.9B 均为同类最优的全模态嵌入](https://jina.ai/news/jina-embeddings-v5-omni-multimodal-embeddings-for-text-image-audio-and-video/)（2026-05-12）
  4. [从多模态 LLM 自举音频嵌入：把任意多模态 LLM 变成小型音频嵌入模型，数据量少 25 倍即可超越 CLAP](https://jina.ai/news/bootstrapping-audio-embeddings-from-multimodal-llms/)（2026-03-11）
  5. [从原始数值识别嵌入模型：读原始数字即可为嵌入模型留指纹的微型 transformer，无需特征工程](https://jina.ai/news/identifying-embedding-models-from-raw-numerical-values/)（2026-03-06）
  - 📄 完整文章归档（共 10 篇）：[jina_ai.md](llm-news/jina_ai.md)

### Poolside (poolside)
- 页面：[官方博客](https://poolside.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-poolside.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-poolside.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [推出适用于 macOS 的 Poolside Desktop Assistant](https://poolside.ai/blog/introducing-poolside-desktop-assistant)（2026-07-28）
  2. [推出 Laguna S 2.1](https://poolside.ai/blog/introducing-laguna-s-2-1)（2026-07-21）
  3. [推出 Laguna XS 2.1](https://poolside.ai/blog/introducing-laguna-xs-2-1)（2026-07-02）
  4. [Poolside on Dell：在您的边界内实现前沿人工智能的有效途径](https://poolside.ai/blog/poolside-on-dell)（2026-05-28）
  5. [长上下文更新：Laguna XS.2 和 M.1](https://poolside.ai/blog/long-context-update-laguna-xs-2-and-m-1)（2026-05-26）
  - 📄 完整文章归档（共 23 篇）：[poolside.md](llm-news/poolside.md)

### Anyscale (anyscale)
- 📡 [官方 RSS](https://www.anyscale.com/rss.xml)：`https://www.anyscale.com/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [使用 Ray 编排机器人 rollout](https://anyscale.com/blog/physical-ai-robot-rollouts)（2026-12-17）
  2. [将我们的 Claude Code 流量从 Opus 迁移至自托管 GLM](https://anyscale.com/blog/migrating-claude-code-traffic)（2026-12-10）
  3. [我们保持独立，打造全栈 AI 云](https://anyscale.com/blog/building-a-multi-cloud-full-stack-ai-platform)（2026-12-09）
  4. [使用 Ray Train 在 epoch 中途恢复训练](https://anyscale.com/blog/mid-epoch-resumption-ray-train)（2026-11-24）
  5. [Ray Train：通过数据摄取可观测性诊断模型训练中的 GPU 饥饿](https://anyscale.com/blog/diagnosing-gpu-starvation-with-ray-train)（2026-11-17）
  - 📄 完整文章归档（共 125 篇）：[anyscale.md](llm-news/anyscale.md)

### InceptionLabs (inception_labs)
- 页面：[官方博客](https://www.inceptionlabs.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-inception_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-inception_labs.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [规模化扩散：Mercury 3 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-3)（2026-10-29）
  2. [Mercury 2 入选 TIME 2026 年度最佳发明](https://www.inceptionlabs.ai/blog/mercury-2-named-to-time-s-best-inventions-of-2026)（2026-10-16）
  3. [Mercury Voice 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-voice)（2026-10-01）
  4. [Mercury 2.5 简介](https://www.inceptionlabs.ai/blog/introducing-mercury-2-5)（2026-09-24）
  5. [Mercury 2 用于搜索：快到一次查询可以跑上百次](https://www.inceptionlabs.ai/blog/mercury-2-for-search)
  - 📄 完整文章归档（共 15 篇）：[inception_labs.md](llm-news/inception_labs.md)

### Inference.net (inference_net)
- 页面：[官方博客](https://inference.net/blog/)
  - 📡 RSS/Atom：https://inference.net/rss.xml
- 📰 **最新文章**（官方源抓取于 2026-12-20，标题自动汉化）：
  1. [AI 代码安全审查：自动化漏洞扫描指南](https://inference.net/guides/ai-code-security-review-and-vulnerability-scanning/)（2026-12-16）
  2. [Claude Code 定价（2026）：套餐、工作流与开源方案](https://inference.net/guides/claude-code-pricing-and-open-source-pass/)（2026-12-16）
  3. [开源模型订阅与按 token 付费 API（2026）](https://inference.net/guides/open-source-model-subscription-vs-pay-per-token-api/)（2026-12-16）
  4. [面向 DeepSeek 和 Kimi 的 Cline 与 Roo Code API 配置](https://inference.net/guides/cline-roo-code-deepseek-kimi-setup/)（2026-12-10）
  5. [面向 DeepSeek、Kimi 与 GLM-5.3 的 Cursor API 配置](https://inference.net/guides/cursor-deepseek-kimi-glm-setup/)（2026-12-10）
  - 📄 完整文章归档（共 106 篇）：[inference_net.md](llm-news/inference_net.md)

---
共整理 34 个厂商的动态入口（其中 34 个成功提取最新文章），RSS/Atom 源 17 个。

<!-- LLM-NEWS:END -->
