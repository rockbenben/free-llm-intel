# LLM 厂商博客 / 更新动态订阅源

<!-- LLM-NEWS:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->

## 厂商博客 / 更新动态订阅源

> 由 `crawler_llm_intel.py` 自动整理，最近更新：**2026-12-17 10:39:06**。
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [与 Arm 一起推进模型硬件标准](https://www.anthropic.com/news/model-hardware-standard-arm)（2026-12-16）
  2. [让 Claude Science 更易于使用和分享](https://claude.com/resources/articles/claude-science-easier-to-use-and-share)（2026-12-15）
  3. [将 Salesforce 引入 Claude](https://claude.com/resources/articles/salesforce-in-claude)（2026-12-15）
  4. [阻止利用 Claude 为俄罗斯乌克兰战争进行欺骗性招募行动](https://www.anthropic.com/news/disrupting-deceptive-recruitment-russia)（2026-12-15）
  5. [在前沿人工智能公司中嵌入独立评估者的政策原则](https://www.anthropic.com/news/policy-principles-embedded-evaluators)（2026-12-15）
  - 📄 完整文章归档（共 204 篇）：[anthropic.md](llm-news/anthropic.md)

### OpenAI (openai)
- 页面：[官方博客](https://openai.com/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 页面：[新闻 / 更新](https://openai.com/zh-Hans-CN/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 📡 [官方 RSS](https://openai.com/news/rss.xml)：`https://openai.com/news/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Deutsche Telekom 如何将对话转化为连接](https://openai.com/business/customer-stories/deutsche-telekom-iaw)（2026-12-16）
  2. [Brex 如何测试 Daybreak 以加快安全审查](https://openai.com/business/customer-stories/brex-daybreak-security-reviews)（2026-12-16）
  3. [动态奇怪的机器编程](https://openai.com/index/dynamic-weird-machine-programming)（2026-12-15）
  4. [判断泡沫](https://openai.com/index/the-judgement-bubble)（2026-12-15）
  5. [人工智能的使用正在加速。公司之间的差距也是如此。](https://openai.com/index/enterprise-ai-in-2027)（2026-12-15）
  - 📄 完整文章归档（共 1469 篇）：[openai.md](llm-news/openai.md)

### Google Gemini (google_gemini)
- 页面：[变更日志](https://aistudio.google.com/docs/changelog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-google_gemini.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-google_gemini.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Gemini Live 1（gemini-live-1）正式开放使用（GA）：发布 Gemini Live 1，这是我们的生产级实时对话音频和视频模型，面向免费和付费用户提供。该模型在 Live… 上提供。](https://aistudio.google.com/docs/changelog#12-16-2026)（2026-12-16）
  2. [Gemini 4 Argon deprecation: gemini-4-argon is deprecated and is no longer available to select in Google AI Studio. Effective December 15, 2026, API requests to gemini-4-argon from existing projects a…](https://aistudio.google.com/docs/changelog#12-15-2026)（2026-12-15）
  3. [Gemini 4 prompt caching 与定价即将调整（2027 年 1 月 12 日生效）](https://aistudio.google.com/docs/changelog#12-11-2026)（2026-12-11）
  4. [Gemini Transcribe 1 (gemini-transcribe-1)：在 Interactions API 和 generateContent API 上发布 Gemini Transcribe 1，作为 gemini-3.5-transcribe 的直接替代升级，支持长达 8 小时的音频……](https://aistudio.google.com/docs/changelog#12-10-2026)（2026-12-10）
  5. [Google AI Studio 新增 Managed Agents 仪表板](https://aistudio.google.com/docs/changelog#12-08-2026)（2026-12-08）
  - 📄 完整文章归档（共 169 篇）：[google_gemini.md](llm-news/google_gemini.md)

### DeepSeek (deepseek)
- 页面：[更新日志](https://api-docs.deepseek.com/zh-cn/updates/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[版本动态](https://api-docs.deepseek.com/zh-cn/news/news260424/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepseek.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepseek.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [推出 Mistral Crash Dynamics。](https://mistral.ai/news/mistral-crash-dynamics/)（2026-12-03）
  2. [Keyrings 与 TextOrca：在推测解码下提供保多样性、无失真的水印与更强的检测器](https://mistral.ai/news/keyrings-textorca-watermark/)（2026-12-02）
  3. [面向生成式 AI 透明度的内容真实性与检测工具](https://mistral.ai/news/content-authenticity/)（2026-12-02）
  4. [GLM-5.4 现已在 Mistral Cloud 上线，首日可用](https://mistral.ai/news/glm-5-4/)（2026-12-02）
  5. [Voxtral Transcribe 3：技术内幕](https://mistral.ai/news/voxtral-transcribe-3-tech-deep-dive/)（2026-12-01）
  - 📄 完整文章归档（共 100 篇）：[mistral.md](llm-news/mistral.md)

### Groq Cloud (groq)
- 页面：[变更日志](https://console.groq.com/docs/changelog.md)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-groq.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-groq.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Qwen 3.6 27B](https://console.groq.com/docs/changelog.md#qwen-36-27b)（2026-09-21）
  2. [Compound 与 Compound Mini](https://console.groq.com/docs/changelog.md#compound-and-compound-mini)（2026-09-21）
  3. [Batch API 在验证时检查模型访问权限](https://console.groq.com/docs/changelog.md#batch-api-checks-model-access-at-validation)（2026-09-21）
  4. [Python SDK v1.7.0 与 TypeScript SDK v1.6.0](https://console.groq.com/docs/changelog.md#python-sdk-v170-and-typescript-sdk-v160)（2026-09-21）
  5. [MiniMax M2.7（企业版）](https://console.groq.com/docs/changelog.md#minimax-m27-enterprise)（2026-08-10）
  - 📄 完整文章归档（共 78 篇）：[groq.md](llm-news/groq.md)

### 小米 MiMo (xiaomi_mimo)
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/model)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/feature/platform)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-xiaomi_mimo.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-xiaomi_mimo.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [新增对公合作协议线上申请能力](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2242026-12-08)（2026-12-08）
  2. [TokenPlan 限时支持 UltraSpeed 超高速旗舰推理模型](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2232026-11-19)（2026-11-19）
  3. [支持撤销退款](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2222026-11-12)（2026-11-12）
  4. [批量推理（Batch API）结果文件下载提升优化](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2212026-11-05)（2026-11-05）
  5. [账务查询 OpenAPI 上线](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2202026-11-03)（2026-11-03）
  - 📄 完整文章归档（共 45 篇）：[xiaomi_mimo.md](llm-news/xiaomi_mimo.md)

### 腾讯混元 (tencent_hunyuan)
- 页面：[研究页](https://hunyuan.tencent.com/research)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-tencent_hunyuan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-tencent_hunyuan.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [让开源模型成为数学家的好助手](https://hunyuan.tencent.com/research/hymath)（2026-12-03）
  2. [HyBioBench：面向真实生命科学研究的智能体评测基准](https://hunyuan.tencent.com/research/hybiobench)（2026-12-01）
  3. [Hy4 flash：日常工作的极致性价比模型](https://hunyuan.tencent.com/research/hy4-flash)（2026-11-16）
  4. [Hy4 正式发布](https://hunyuan.tencent.com/research/hy4)（2026-11-04）
  5. [Hyra 2.0：自动化科研的下一步](https://hunyuan.tencent.com/research/hyra2)（2026-11-02）
  - 📄 完整文章归档（共 16 篇）：[tencent_hunyuan.md](llm-news/tencent_hunyuan.md)

### Hugging Face (huggingface)
- 页面：[官方博客](https://huggingface.co/blog)
  - 📡 RSS/Atom：https://huggingface.co/blog/feed.xml
- 📡 [官方 RSS](https://huggingface.co/blog/feed.xml)：`https://huggingface.co/blog/feed.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Hugging Face 备忘录系列](https://huggingface.co/blog/huggingface/hugging-face-memo-series-security)（2026-12-16）
  2. [tokenizers v1.0.0：更快。正确。无处不在。](https://huggingface.co/blog/tokenizers-v1-release)（2026-12-16）
  3. [NVIDIA Kumo-Labs 表格语言预测模型为 LLM 带来表格情境学习](https://huggingface.co/blog/nvidia/nvidia-kumo-labs-tabular-language-prediction-model)（2026-12-15）
  4. [Ash 通过 8 GB Jetson 驱动真正的机器人手臂，并通过模拟学习技能](https://huggingface.co/blog/MultiverseComputingCAI/ash-on-a-real-robot-arm)（2026-12-15）
  5. [构建稳健且适应领域的表格基础模型](https://huggingface.co/blog/ibm-research/rad-tfm)（2026-12-15）
  - 📄 完整文章归档（共 985 篇）：[huggingface.md](llm-news/huggingface.md)

### OpenRouter (openrouter)
- 📡 [官方 RSS](https://openrouter.ai/blog/feed.xml)：`https://openrouter.ai/blog/feed.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Decisions API v1: Decisions and Extractions, one endpoint](https://openrouter.ai/blog/announcements/decisions-api-v1/)（2026-12-15）
  2. [How to Build an AI 2D Game Generator with Nano Banana 3 and OpenRouter MCP](https://openrouter.ai/blog/tutorials/ai-2d-game-generator-nano-banana-3/)（2026-12-14）
  3. [将 Gemini 4 Neon、Nano Banana 3 和 Claude Fable 5.2 配对以获得更好的着陆页](https://openrouter.ai/blog/tutorials/multi-model-landing-page-mcp/)（2026-12-10）
  4. [Subagents：它们如何运作，何时能省钱](https://openrouter.ai/blog/tutorials/subagents/)（2026-12-09）
  5. [Claude Skills 是什么，它们如何运作？](https://openrouter.ai/blog/insights/what-are-claude-skills/)（2026-12-09）
  - 📄 完整文章归档（共 212 篇）：[openrouter.md](llm-news/openrouter.md)

### Cloudflare Workers AI (cloudflare_workers_ai)
- 📡 [官方 RSS](https://developers.cloudflare.com/workers-ai/changelog/index.xml)：`https://developers.cloudflare.com/workers-ai/changelog/index.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [推出 North Code：面向企业控制打造的主权 AI 编码平台。借助 North Code，智能体可编写和审查代码、发现漏洞，并基于企业选择的模型运行](https://cohere.com/blog/introducing-north-code)（2026-12-17）
  2. [提升 AI 生产力：例外情况如何揭示节省更多时间的机会](https://cohere.com/blog/ai-workflow-exceptions)（2026-12-16）
  3. [气隙人工智能：它的工作原理、安全优势和局限性](https://cohere.com/blog/air-gapped-ai)（2026-12-16）
  4. [Parse 5.1——支持 80 种语言的更快速、更智能的企业级解析](https://cohere.com/blog/parse-5-1)（2026-12-16）
  5. [推出 Transcribe 2——开放权重语音识别的新前沿](https://cohere.com/blog/transcribe-2)（2026-12-07）
  - 📄 完整文章归档（共 70 篇）：[cohere.md](llm-news/cohere.md)

### 商汤 日日新 (sensetime_sensenova)
- 页面：[新闻 / 更新](https://www.sensetime.com/cn/news)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-sensetime_sensenova.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-sensetime_sensenova.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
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
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [用全新的 Muse 图像与视频功能讲述你的故事](https://about.fb.com/news/2026/12/introducing-muse-image-2-muse-video-2-new-ai-features/)（2026-12-16）
  2. [认识 Muse Charm：首款专为你的 Muse 打造的设备](https://about.fb.com/news/2026/12/meet-muse-charm-the-on-the-go-device-made-just-for-your-muse/)（2026-12-03）
  3. [用 Instagram 打造你的 Facebook Dating 个人资料](https://about.fb.com/news/2026/12/build-your-facebook-dating-profile-with-instagram/)（2026-12-02）
  4. [研究人员用 Meta 的开放权重 AI 模型推动医学研究](https://about.fb.com/news/2026/11/researchers-using-meta-open-weight-ai-models-medical-breakthroughs/)（2026-11-23）
  5. [共同推进科学：开源 AI for Science 峰会亮点](https://about.fb.com/news/2026/11/advancing-science-together-highlights-from-the-open-source-ai-for-science-summit/)（2026-11-20）
  - 📄 完整文章归档（共 37 篇）：[meta_llama.md](llm-news/meta_llama.md)

### 美团 LongCat (longcat_meituan)
- 页面：[新闻 / 更新](https://longcat.ai/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-longcat_meituan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-longcat_meituan.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [LongCat-2.5：面向智能体任务的原生多模态模型](https://longcat.ai/blog/longcat-2.5)（2026-11-01）
  2. [LongCat-2.0：万亿参数 MoE 大语言模型](https://longcat.ai/blog/longcat-2.0)（2026-06-29）
  3. [在噪声中学习行动：用噪声环境增强 agent 鲁棒性](https://huggingface.co/papers/2605.27209)（2026-05-26）

### 硅基流动 (siliconflow)
- 页面：[更新日志](https://docs.siliconflow.cn/docs/release-notes/overview)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-siliconflow.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-siliconflow.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [【模型服务调整】XingChenGSR-V1.0 模型将下线](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4xingchengsr-v10-%E6%A8%A1%E5%9E%8B%E5%B0%86%E4%B8%8B%E7%BA%BF)（2026-12-11）
  2. [【账户安全】关于 siliconflow.cn 平台 API Key 风险处置及密钥体系升级公告](https://docs.siliconflow.cn/docs/release-notes/overview#%E8%B4%A6%E6%88%B7%E5%AE%89%E5%85%A8%E5%85%B3%E4%BA%8E-siliconflowcn-%E5%B9%B3%E5%8F%B0-api-key-%E9%A3%8E%E9%99%A9%E5%A4%84%E7%BD%AE%E5%8F%8A%E5%AF%86%E9%92%A5%E4%BD%93%E7%B3%BB%E5%8D%87%E7%BA%A7%E5%85%AC%E5%91%8A)（2026-12-10）
  3. [【模型价格调整】XingChenAGI 语音识别系列 3 款模型开始计费](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E4%BB%B7%E6%A0%BC%E8%B0%83%E6%95%B4xingchenagi-%E8%AF%AD%E9%9F%B3%E8%AF%86%E5%88%AB%E7%B3%BB%E5%88%97-3-%E6%AC%BE%E6%A8%A1%E5%9E%8B%E5%BC%80%E5%A7%8B%E8%AE%A1%E8%B4%B9)（2026-12-07）
  4. [【模型价格调整】XingChenAGI 语音识别系列 4 款模型开始计费](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E4%BB%B7%E6%A0%BC%E8%B0%83%E6%95%B4xingchenagi-%E8%AF%AD%E9%9F%B3%E8%AF%86%E5%88%AB%E7%B3%BB%E5%88%97-4-%E6%AC%BE%E6%A8%A1%E5%9E%8B%E5%BC%80%E5%A7%8B%E8%AE%A1%E8%B4%B9)（2026-12-07）
  5. [【模型服务调整】tencent/Hy4-preview 模型将下线](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4tencenthy4-preview-%E6%A8%A1%E5%9E%8B%E5%B0%86%E4%B8%8B%E7%BA%BF)（2026-11-30）
  - 📄 完整文章归档（共 62 篇）：[siliconflow.md](llm-news/siliconflow.md)

### 快手万擎 (streamlake)
- 页面：[更新日志](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-streamlake.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-streamlake.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [【新增】数据分析任务完成后可将结果下载至本地，便于进一步处理与留存数据](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-08-14-0)（2026-08-14）
  2. [【新增】新增 Python 代码节点，支持灵活编写自定义处理逻辑，满足个性化数据加工需求](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-22-1)（2026-07-22）
  3. [【新增】新增 GLM-5.2-FP8 模型部署能力，支持预付费、后付费模式，丰富模型部署选择](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-03-2)（2026-07-03）
  4. [【优化】文本生成模型推理点监控新增缓存命中率曲线，支持 Cache 命中率及 Cache token 数量等指标](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-03-3)（2026-07-03）
  5. [【优化】推理监控输入输出 token 卡片增加影响因子数据，用户可直接查看因子维度 token 消耗](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-06-30-4)（2026-06-30）
  - 📄 完整文章归档（共 23 篇）：[streamlake.md](llm-news/streamlake.md)

### Amazon Bedrock (aws_bedrock)
- 📡 [官方 RSS](https://aws.amazon.com/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/)：`https://aws.amazon.com/cn/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Sevii 如何利用 Amazon Bedrock 构建自主网络防御智能体](https://aws.amazon.com/blogs/machine-learning/how-sevii-builds-autonomous-cyber-defense-agents-with-amazon-bedrock/)（2026-12-16）
  2. [Churchill Downs 如何在 Amazon Bedrock 上为 Derby 规模准备 Paddock PRO](https://aws.amazon.com/blogs/machine-learning/how-churchill-downs-prepared-paddock-pro-for-derby-scale-on-amazon-bedrock/)（2026-12-15）
  3. [在 Amazon Bedrock AgentCore 策略创作中引入了对 Amazon Bedrock Guardrails 新效果的支持](https://aws.amazon.com/blogs/machine-learning/introducing-support-for-new-effects-with-amazon-bedrock-guardrails-in-amazon-bedrock-agentcore-policy-authoring/)（2026-12-15）
  4. [通过 SageMaker AI 优化器中的生成式 AI 在线模型监控来监控、比较和改进模型](https://aws.amazon.com/blogs/machine-learning/monitor-compare-and-improve-models-with-generative-ai-online-model-monitoring-in-sagemaker-ai-optimizer/)（2026-12-15）
  5. [实践中的线束工程：将 Deep Insight 从开发转向生产](https://aws.amazon.com/blogs/machine-learning/harness-engineering-in-practice-moving-deep-insight-from-development-to-production/)（2026-12-15）
  - 📄 完整文章归档（共 905 篇）：[aws_bedrock.md](llm-news/aws_bedrock.md)

### Cerebras Inference (cerebras)
- 页面：[官方博客](https://www.cerebras.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-cerebras.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-cerebras.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Thinking Machines Lab 的 Inkling 2 Small 在 Cerebras 上线，最高每秒 2,000 个 token](https://www.cerebras.ai/blog/inkling-2)
  2. [来自我们的 CEO：打造晶圆级需要什么，以及它为何能持续下去](https://www.cerebras.ai/blog/what-it-took-to-build-wafer-scale-and-why-it-lasts)
  3. [Gimlet Labs 将由 NVIDIA 和 Cerebras 驱动的超高速推理集群部署到生产环境](https://www.cerebras.ai/blog/gimlet-labs-deploys-ultrafast-inference-cluster-powered-by-nvidia-and-cerebras-into-production)
  4. [Cerebras 推出解耦式推理](https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference)
  5. [高级代码，晶圆级性能](https://www.cerebras.ai/blog/high-level-code-wafer-scale-performance)
  - 📄 完整文章归档（共 62 篇）：[cerebras.md](llm-news/cerebras.md)

### Together AI (together_ai)
- 📡 [官方 RSS](https://www.together.ai/blog/rss.xml)：`https://www.together.ai/blog/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [多教师策略内蒸馏（MOPD）](https://www.together.ai/blog/multi-teacher-on-policy-distillation)（2026-12-16）
  2. [Moonshot Kimi K3.1 Pro API：定价、微调与代码](https://www.together.ai/blog/kimi-k3-1-pro-api)（2026-12-07）
  3. [StepFun Step 5 API：定价、上下文窗口与代码](https://www.together.ai/blog/step-5-api)（2026-12-05）
  4. [把 Kimi-K3.1-Pro 蒸馏进 Qwen3.8-27B：教模型一门新语言](https://www.together.ai/blog/distilling-kimi-into-qwen)（2026-11-26）
  5. [Hurdle 简介：在你的 API、技能与文档上运行 agent 评估](https://www.together.ai/blog/introducing-hurdle-run-agent-evals-on-your-api-skills-and-docs)（2026-11-25）
  - 📄 完整文章归档（共 109 篇）：[together_ai.md](llm-news/together_ai.md)

### Fireworks AI (fireworks_ai)
- 页面：[官方博客](https://fireworks.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-fireworks_ai.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-fireworks_ai.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [循环 transformer 的流水线并行](https://fireworks.ai/research/pipeline-parallelism-for-looped-transformers/)（2026-12-02）
  2. [一个默认 AI 模型的隐性成本](https://fireworks.ai/blog/hidden-cost-of-one-default-ai-model/)（2026-11-30）
  3. [Hy4 Flash 登陆 Fireworks：腾讯面向高性价比专业工作的开放模型](https://fireworks.ai/blog/hy4-flash-on-fireworks/)（2026-11-25）
  4. [Kimi K3.1 Pro 上线 Fireworks](https://fireworks.ai/blog/kimi-k3-1-pro-fireworks/)（2026-11-04）
  5. [No-GPU：训练并部署自有模型，按 token 付费](https://fireworks.ai/blog/no-gpu-train-and-serve-your-own-models)
  - 📄 完整文章归档（共 54 篇）：[fireworks_ai.md](llm-news/fireworks_ai.md)

### DeepInfra (deepinfra)
- 页面：[官方博客](https://deepinfra.com/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepinfra.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepinfra.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [并非每个决策都需要生成式 LLM：DeepInfra 上的 NVIDIA Nemotron 3.5 决策](https://deepinfra.com/blog/nvidia-nemotron-3-5-decision-release)（2026-12-15）
  2. [Tencent Hy4: Model Overview & API Guide (Hy4 and Hy4 Flash)](https://deepinfra.com/blog/hy4-model-overview)（2026-12-14）
  3. [Hy4 and Hy4 Flash on DeepInfra: Pricing, Benchmarks & API](https://deepinfra.com/blog/hy4-deepinfra)（2026-12-14）
  4. [Best Qwen4 API Providers (2026): Qwen4-Max and Qwen4-35B-A3B](https://deepinfra.com/blog/best-qwen4-api-providers)（2026-12-14）
  5. [Qwen4-35B-A3B: Model Overview & API Guide (plus Qwen4-Max)](https://deepinfra.com/blog/qwen4-model-overview)（2026-12-14）
  - 📄 完整文章归档（共 76 篇）：[deepinfra.md](llm-news/deepinfra.md)

### Modular (modular_cloud)
- 📡 [官方 RSS](https://www.modular.com/blog/rss.xml)：`https://www.modular.com/blog/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Modular：通过插件加速 MAX 中的硬件启动](https://www.modular.com/blog/accelerating-hardware-bringup-in-max-with-plugins)（2026-12-15）
  2. [Modular：Modular 社区资助计划：Mojo 中的人体工程学数据序列化](https://www.modular.com/blog/modular-community-grant-program-ergonomic-data-serialization-in-mojo)（2026-12-14）
  3. [Modular：宣布成立 Modular Research](https://www.modular.com/blog/announcing-modular-research)（2026-12-06）
  4. [Modular：重新引入 MAX 模块](https://www.modular.com/blog/reintroducing-max-module)（2026-11-19）
  5. [Modular：Modular 在 LLVM Developers' Meeting 2026 上](https://www.modular.com/blog/modular-llvm-dev-meeting-2026)（2026-11-16）
  - 📄 完整文章归档（共 109 篇）：[modular_cloud.md](llm-news/modular_cloud.md)

### AI21 Labs (ai21_labs)
- 页面：[官方博客](https://www.ai21.com/blog)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-ai21_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-ai21_labs.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [推出 AI21 Platform：面向前沿级专业智能的 AI21 Platform](https://www.ai21.com/blog/ai21-post-training-platform/)（2026-12-16）
  2. [加固 NVIDIA Nemotron，抵御过度依赖风险](https://www.ai21.com/blog/hardening-nvidia-nemotron-against-over-reliance-risks/)（2026-12-01）
  3. [隆重推出 Teel – 面向 agent 的涡轮高效执行库（但不仅仅是）](https://www.ai21.com/blog/teel-turbo-efficient-execution-library/)（2026-11-05）
  4. [后训练案例研究：与 Deel 一起把全球薪资情报做到前沿级](https://www.ai21.com/blog/ai21-deel-case-study/)（2026-11-04）
  5. [后训练案例研究：与 Alice 一起达到前沿级攻击韧性](https://www.ai21.com/blog/ai21-alice-case-study/)（2026-11-02）
  - 📄 完整文章归档（共 77 篇）：[ai21_labs.md](llm-news/ai21_labs.md)

### Jina AI (jina_ai)
- 页面：[官方博客](https://jina.ai/news/)
  - 📡 RSS/Atom：https://jina.ai/feed.rss
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [jina-decision-v1: A General Decision Model That Leads on SecurityHighest score on Decision Index 0.3 among the systems we compared, and 7.9 points ahead of the next model on agent security.](https://jina.ai/news/jina-decision-v1-a-general-decision-model-that-leads-on-security/)（2026-12-15）
  2. [jina-embeddings-v5-omni：文本、图像、音频与视频嵌入：一个模型覆盖四种模态（文本、图像、音频、视频），1.6B 与 0.9B 均为同类最优的全模态嵌入](https://jina.ai/news/jina-embeddings-v5-omni-multimodal-embeddings-for-text-image-audio-and-video/)（2026-05-12）
  3. [从多模态 LLM 自举音频嵌入：把任意多模态 LLM 变成小型音频嵌入模型，数据量少 25 倍即可超越 CLAP](https://jina.ai/news/bootstrapping-audio-embeddings-from-multimodal-llms/)（2026-03-11）
  4. [从原始数值识别嵌入模型：读原始数字即可为嵌入模型留指纹的微型 transformer，无需特征工程](https://jina.ai/news/identifying-embedding-models-from-raw-numerical-values/)（2026-03-06）
  5. [jina-embeddings-v5-text：新的 SOTA 小型多语言 embedding](https://jina.ai/news/jina-embeddings-v5-text-distilling-4b-quality-into-sub-1b-multilingual-embeddings/)（2026-02-19）
  - 📄 完整文章归档（共 9 篇）：[jina_ai.md](llm-news/jina_ai.md)

### Poolside (poolside)
- 页面：[官方博客](https://poolside.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-poolside.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-poolside.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [Poolside on Dell：在您的边界内实现前沿人工智能的有效途径](https://poolside.ai/blog/poolside-on-dell)（2026-07-28）
  2. [推出 Laguna XS 2.1](https://poolside.ai/blog/introducing-laguna-xs-2-1)（2026-07-21）
  3. [长上下文更新：Laguna XS.2 和 M.1](https://poolside.ai/blog/long-context-update-laguna-xs-2-and-m-1)（2026-07-02）
  4. [AI，你的方式：引入 Poolside 平台](https://poolside.ai/blog/introducing-the-poolside-platform)（2026-05-26）
  5. [Laguna XS.2 和 M.1：深入探讨](https://poolside.ai/blog/laguna-a-deeper-dive)（2026-05-11）
  - 📄 完整文章归档（共 19 篇）：[poolside.md](llm-news/poolside.md)

### Anyscale (anyscale)
- 📡 [官方 RSS](https://www.anyscale.com/rss.xml)：`https://www.anyscale.com/rss.xml`
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [将我们的 Claude Code 流量从 Opus 迁移至自托管 GLM](https://anyscale.com/blog/migrating-claude-code-traffic)（2026-12-10）
  2. [我们保持独立，打造全栈 AI 云](https://anyscale.com/blog/building-a-multi-cloud-full-stack-ai-platform)（2026-12-09）
  3. [使用 Ray Train 在 epoch 中途恢复训练](https://anyscale.com/blog/mid-epoch-resumption-ray-train)（2026-11-24）
  4. [Ray Train：通过数据摄取可观测性诊断模型训练中的 GPU 饥饿](https://anyscale.com/blog/diagnosing-gpu-starvation-with-ray-train)（2026-11-17）
  5. [用 Ray 实现 JEPA 世界模型架构的实时推理](https://anyscale.com/blog/real-time-inference-for-jepa-world-models-ray-anyscale)（2026-11-12）
  - 📄 完整文章归档（共 124 篇）：[anyscale.md](llm-news/anyscale.md)

### InceptionLabs (inception_labs)
- 页面：[官方博客](https://www.inceptionlabs.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-inception_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-inception_labs.xml)
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [规模化扩散：Mercury 3 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-3)（2026-10-29）
  2. [Mercury 2 入选 TIME 2026 年度最佳发明](https://www.inceptionlabs.ai/blog/mercury-2-named-to-time-s-best-inventions-of-2026)（2026-10-16）
  3. [Mercury Voice 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-voice)（2026-10-01）
  4. [Mercury 2.5 简介](https://www.inceptionlabs.ai/blog/introducing-mercury-2-5)（2026-09-24）
  5. [Mercury 2 用于搜索：快到一次查询可以跑上百次](https://www.inceptionlabs.ai/blog/mercury-2-for-search)
  - 📄 完整文章归档（共 15 篇）：[inception_labs.md](llm-news/inception_labs.md)

### Inference.net (inference_net)
- 页面：[官方博客](https://inference.net/blog/)
  - 📡 RSS/Atom：https://inference.net/rss.xml
- 📰 **最新文章**（官方源抓取于 2026-12-17，标题自动汉化）：
  1. [面向 DeepSeek 和 Kimi 的 Cline 与 Roo Code API 配置](https://inference.net/guides/cline-roo-code-deepseek-kimi-setup/)（2026-12-10）
  2. [面向 DeepSeek、Kimi 与 GLM-5.3 的 Cursor API 配置](https://inference.net/guides/cursor-deepseek-kimi-glm-setup/)（2026-12-10）
  3. [托管版 Abliterated LLM API：DeepSeek 与 Kimi Cyber](https://inference.net/guides/hosted-abliterated-uncensored-llm-api-guide/)（2026-12-10）
  4. [面向开放模型的 OpenAI Responses API 与 Codex CLI](https://inference.net/guides/openai-responses-api-open-models-guide/)（2026-12-10）
  5. [Batch LLM API 定价与 OpenAI 迁移指南 (2026)](https://inference.net/guides/batch-llm-api-pricing-and-migration-guide/)（2026-12-09）
  - 📄 完整文章归档（共 103 篇）：[inference_net.md](llm-news/inference_net.md)

---
共整理 34 个厂商的动态入口（其中 34 个成功提取最新文章），RSS/Atom 源 17 个。

<!-- LLM-NEWS:END -->
