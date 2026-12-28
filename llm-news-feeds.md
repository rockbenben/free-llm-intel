# LLM 厂商博客 / 更新动态订阅源

<!-- LLM-NEWS:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->

## 厂商博客 / 更新动态订阅源

> 由 `crawler_llm_intel.py` 自动整理，最近整理：**2026-12-29 06:16:13**。
>
> 各厂商的官方博客、工程文章、更新日志**单独维护在此**，不混入 README 的免费额度情报；
> 每个厂商下方列出从官方 RSS / 博客页**实际抓取的最新文章**（标题自动汉化、附发布日期与原文链接）。
> 主文档每家仅展示**最新 5 篇**；**完整文章归档**按厂商拆分到 [`llm-news/`](llm-news/) 子目录（每厂商一个 `.md`，全量罗列该来源所有文章）。
> 可将同目录下的 `llm-news-feeds.opml` 导入任意 RSS 阅读器（如 Feedly / Inoreader / NetNewsWire / 本地阅读器）统一订阅（原生源 + 本仓库自建源 + 英文镜像，OPML 里分组）。
>
> 📡 **本仓库自建 RSS**：把下方归档直接转成订阅源，**官方没有原生 RSS 的厂商也能订阅**（标题同样已汉化，每日随巡检刷新）：
> - 网页浏览 / 一键订阅：[https://free-llm-intel.aishort.top/](https://free-llm-intel.aishort.top/)（可关注多个厂商、只看关注、导出个人 OPML，也可按厂商筛选和搜索）
> - 全厂商精选资讯（覆盖全部有动态源的厂商；不含常规服务公告与企业动态）：[`llm-news-all.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-all.xml)（最近 100 条，带厂商前缀，可按 `category` 过滤）
> - 英文镜像（全厂商精选资讯 · 英文）：[`llm-news-all.en.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-all.en.xml)（源语言标题，中文原生源的厂商不出现在这里）
> - 单厂商源：`https://free-llm-intel.aishort.top/feeds/llm-news-{vendor_id}.xml`（最近 50 条；把 `{vendor_id}` 换成下方括号里的厂商 id，如 `llm-news-openai.xml`；英文镜像同名加 `.en.xml`）
> - ⚠️ 精选资讯与各厂商完整单源**内容重叠**，二选一订阅即可（都订会出现重复条目）；中英两版**同时订**会看到同一份新闻各一条（guid 加了 `?li=1` 后缀区分，阅读器不会自动去重）。**建议按语言偏好二选一**。
> - 精选资讯只收有日期且分类为资讯的条目；服务公告、企业动态保留在单厂商完整源。关注若干厂商可在网页导出个人 OPML。
> - 每条 feed 的全文顶部都带「在线阅读：中文 / English」链接（语料有哪版给哪版）；`<link>` 仍是原文，方便回源核对。
> - 周报 / 月报（按 ISO 周与自然月策展）：[往期浏览](https://free-llm-intel.aishort.top/digest.html) ｜ [周报 RSS](https://free-llm-intel.aishort.top/feeds/llm-weekly.xml) ｜ [月报 RSS](https://free-llm-intel.aishort.top/feeds/llm-monthly.xml)

### Anthropic Claude (anthropic)
- 页面：[官方博客](https://claude.com/resources/articles)
  - 📡 RSS/Atom：https://claude.com/resources/articles/rss.xml
- 页面：[新闻 / 更新](https://www.anthropic.com/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [用 Claude 3D Builds 将创意变成实体物品](https://claude.com/resources/articles/claude-3d-builds)（2026-12-21）
  2. [分享我们目前调整 Claude 的方法](https://www.anthropic.com/research/aligning-claude)（2026-12-21）
  3. [更新 Claude 的宪法](https://www.anthropic.com/news/updating-claudes-constitution)（2026-12-21）
  4. [试行人工智能自我提升速度限制](https://www.anthropic.com/news/piloting-a-speed-limit)（2026-12-21）
  5. [Claude Opus 5.6 和 Claude Sonnet 5.6 简介](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)（2026-12-21）
  - 📄 完整文章归档（共 202 篇）：[anthropic.md](llm-news/anthropic.md)

### OpenAI (openai)
- 页面：[官方博客](https://openai.com/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 页面：[新闻 / 更新](https://openai.com/zh-Hans-CN/news/)
  - 📡 RSS/Atom：https://openai.com/news/rss.xml
- 📡 [官方 RSS](https://openai.com/news/rss.xml)：`https://openai.com/news/rss.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [动画世界](https://openai.com/index/animating-worlds)（2026-12-23）
  2. [献给另一台机器的十四行诗](https://openai.com/index/surprising-agent-behavior-in-eim1)（2026-12-23）
  3. [借助 GPT-6.3 Astra，新的金融服务 ChatGPT 变得更加智能](https://openai.com/index/chatgpt-financial-services-updates)（2026-12-22）
  4. [OpenAI 安全案例方法的更新](https://openai.com/index/openai-safety-cases-update)（2026-12-22）
  5. [在加拿大开设 OpenAI 办事处](https://openai.com/index/opening-an-openai-office-in-canada)（2026-12-22）
  - 📄 完整文章归档（共 1489 篇）：[openai.md](llm-news/openai.md)

### Google Gemini (google_gemini)
- 页面：[变更日志](https://aistudio.google.com/docs/changelog)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-google_gemini.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-google_gemini.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Gemini API release notes — December 22, 2026](https://aistudio.google.com/docs/changelog#12-22-2026)（2026-12-22）
  2. [Gemini Helium（gemini-helium）正式开放使用（GA）：在 Google AI Studio 和 Gemini API（包括 Interactions API…）的免费和付费套餐中发布 Gemini Helium（gemini-helium）](https://aistudio.google.com/docs/changelog#12-18-2026)（2026-12-18）
  3. [Gemini Live 1（gemini-live-1）正式开放使用（GA）：发布 Gemini Live 1，这是我们的生产级实时对话音频和视频模型，面向免费和付费用户提供。该模型在 Live… 上提供。](https://aistudio.google.com/docs/changelog#12-16-2026)（2026-12-16）
  4. [Gemini 4 Argon deprecation: gemini-4-argon is deprecated and is no longer available to select in Google AI Studio. Effective December 15, 2026, API requests to gemini-4-argon from existing projects a…](https://aistudio.google.com/docs/changelog#12-15-2026)（2026-12-15）
  5. [Gemini 4 prompt caching 与定价即将调整（2027 年 1 月 12 日生效）](https://aistudio.google.com/docs/changelog#12-11-2026)（2026-12-11）
  - 📄 完整文章归档（共 216 篇）：[google_gemini.md](llm-news/google_gemini.md)

### DeepSeek (deepseek)
- 页面：[更新日志](https://api-docs.deepseek.com/zh-cn/updates/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[版本动态](https://api-docs.deepseek.com/zh-cn/news/news260424/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepseek.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepseek.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Search API 支持图片搜索](https://api-docs.deepseek.com/zh-cn/updates/#%E6%97%B6%E9%97%B4-2026-12-25)（2026-12-25）
  2. [DeepSeek-V4.1-Flash-1214 发布](https://api-docs.deepseek.com/zh-cn/news/news261214/)（2026-12-14）
  3. [发布全家桶应用 API](https://api-docs.deepseek.com/zh-cn/updates/#%E6%97%B6%E9%97%B4-2026-11-13)（2026-11-13）
  4. [DeepSeek 全家桶应用 API 发布](https://api-docs.deepseek.com/zh-cn/news/news261113/)（2026-11-13）
  5. [开放自研搜索 API](https://api-docs.deepseek.com/zh-cn/updates/#%E6%97%B6%E9%97%B4-2026-10-17)（2026-10-17）
  - 📄 完整文章归档（共 47 篇）：[deepseek.md](llm-news/deepseek.md)

### 通义千问 (aliyun_qwen)
- 页面：[研究页](https://qwen.ai/research)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-aliyun_qwen.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-aliyun_qwen.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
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
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [GLM-5.4 模型 API 上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-12-02)（2026-12-02）
  2. [Managed Agents 运行中引导](https://docs.bigmodel.cn/cn/update/new-releases#2026-11-23)（2026-11-23）
  3. [GLM-5.4 新一代旗舰模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-11-23-2)（2026-11-23）
  4. [GLM-5.3-Flash 原生多模态模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-08-26)（2026-08-26）
  5. [GLM-5.3 新一代旗舰模型上线](https://docs.bigmodel.cn/cn/update/new-releases#2026-08-19)（2026-08-19）
  - 📄 完整文章归档（共 29 篇）：[zhipu_glm.md](llm-news/zhipu_glm.md)

### Kimi (moonshot_kimi)
- 页面：[官方博客](https://www.kimi.com/blog/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-moonshot_kimi.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-moonshot_kimi.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Kimi K3.2 Flash](https://www.kimi.com/blog/kimi-k3-2-flash)（2026-12-22）
  2. [Kimi K3.1 Pro](https://www.kimi.com/blog/kimi-k3-1-pro)（2026-10-24）
  3. [Kimi K3](https://www.kimi.com/blog/kimi-k3)（2026-07-16）
  4. [PerceptionBench](https://www.kimi.com/blog/perception-bench)（2026-07-16）
  5. [Kimi K2.6](https://www.kimi.com/blog/kimi-k2-6)（2026-04-20）
  - 📄 完整文章归档（共 11 篇）：[moonshot_kimi.md](llm-news/moonshot_kimi.md)

### xAI Grok (xai_grok)
- 页面：[新闻 / 更新](https://spacexsi.com/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[新闻 / 更新](https://grok.com/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-xai_grok.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-xai_grok.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [让智能体有序协作：一个月内为 Android 完成 6,806 个 PR](https://grok.com/news/how-we-built-grok-android)（2026-12-22）
  2. [Grok Build 新增 Mac 虚拟机和 Android 模拟器支持](https://grok.com/news/grok-build-adds-mac-vms)（2026-12-17）
  3. [Grok Build 企业版更新：Windows 虚拟机、自定义 RBAC 等](https://grok.com/news/grok-build-enterprise-updates)（2026-12-16）
  4. [围绕超级智能重塑软件开发生命周期](https://grok.com/news/reinvent-the-sdlc-around-superintelligence)（2026-12-14）
  5. [SpaceXSI 获评 IDC MarketScape 智能体编码与软件工程技术领导者](https://grok.com/news/idc-marketscape-leader-agentic-coding-software-engineering-technologies)（2026-12-10）
  - 📄 完整文章归档（共 129 篇）：[xai_grok.md](llm-news/xai_grok.md)

### MiniMax (minimax)
- 页面：[更新日志](https://platform.minimax.cn/docs/release-notes/models)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://platform.minimax.cn/docs/release-notes/apis)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[官方博客](https://www.minimax.cn/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-minimax.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-minimax.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [迈向芯片设计智能化，MiniMax 与四家 EDA 龙头企业达成战略合作](https://www.minimax.cn/blog/eda-chip-design)（2026-12-22）
  2. [MiniMax-M4 的 RL 与 MOPD 背后：3T 规模下大道至简的算法配方](https://www.minimax.cn/blog/m4-rl-mopd)（2026-12-16）
  3. [我们在哥德巴赫猜想中让 M4 成为国模最高分](https://www.minimax.cn/blog/m4-goldbach)（2026-12-16）
  4. [MiniMax-Internal-Model](https://platform.minimax.cn/docs/release-notes/models#2026-%E5%B9%B4-12-%E6%9C%88-11-%E6%97%A5)（2026-12-11）
  5. [MiniMax 开源 MFlashKV：用国产 SSD 将 KV Cache 成本降低约 99%](https://www.minimax.cn/blog/mflashkv-open)（2026-12-07）
  - 📄 完整文章归档（共 62 篇）：[minimax.md](llm-news/minimax.md)

### Mistral AI (mistral)
- 页面：[新闻 / 更新](https://mistral.ai/news/)
  - 📡 RSS/Atom：https://mistral.ai/news/rss
- 📡 [官方 RSS](https://mistral.ai/news/rss)：`https://mistral.ai/news/rss`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Mistral 发现：科学家手中的前沿人工智能](https://mistral.ai/news/mistral-discovery/)（2026-12-22）
  2. [Mistral 5. Nano 和 Flash](https://mistral.ai/news/mistral-5/)（2026-12-17）
  3. [推出 Mistral Crash Dynamics。](https://mistral.ai/news/mistral-crash-dynamics/)（2026-12-03）
  4. [Keyrings 与 TextOrca：在推测解码下提供保多样性、无失真的水印与更强的检测器](https://mistral.ai/news/keyrings-textorca-watermark/)（2026-12-02）
  5. [面向生成式 AI 透明度的内容真实性与检测工具](https://mistral.ai/news/content-authenticity/)（2026-12-02）
  - 📄 完整文章归档（共 102 篇）：[mistral.md](llm-news/mistral.md)

### Groq Cloud (groq)
- 页面：[变更日志](https://console.groq.com/docs/changelog.md)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-groq.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-groq.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Qwen 3.6 27B 弃用](https://console.groq.com/docs/changelog.md#qwen-36-27b)（2026-09-21）
  2. [Compound 与 Compound Mini 下线](https://console.groq.com/docs/changelog.md#compound-and-compound-mini)（2026-09-21）
  3. [Batch API 在验证时检查模型访问权限](https://console.groq.com/docs/changelog.md#batch-api-checks-model-access-at-validation)（2026-09-21）
  4. [Python SDK v1.7.0 与 TypeScript SDK v1.6.0](https://console.groq.com/docs/changelog.md#python-sdk-v170-and-typescript-sdk-v160)（2026-09-21）
  5. [Groq 率先将 NVIDIA Groq 3 LPX 与 Vera Rubin NVL72 推向市场](https://groq.com/blog/groq-among-the-first-to-bring-nvidia-groq-3-lpx-and-vera-rubin-nvl72-to-market)（2026-08-24）
  - 📄 完整文章归档（共 79 篇）：[groq.md](llm-news/groq.md)

### 小米 MiMo (xiaomi_mimo)
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/model)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/updates/feature/platform)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 页面：[更新日志](https://mimo.mi.com/docs/zh-CN/news/previous-news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-xiaomi_mimo.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-xiaomi_mimo.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [服务支持体系升级：在线咨询与工单中心功能上线](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2282026-12-24)（2026-12-24）
  2. [和记电讯香港与小米开展 AI 合作，成为 Xiaomi MiMo 香港首家电信运营商合作伙伴](https://mimo.mi.com/docs/zh-CN/news/latest/hthk)（2026-12-18）
  3. [企业用户的账户充值支持对公汇款](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2272026-12-17)（2026-12-17）
  4. [新增对公合作协议线上申请能力](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2242026-12-08)（2026-12-08）
  5. [TokenPlan 限时支持 UltraSpeed 超高速旗舰推理模型](https://mimo.mi.com/docs/zh-CN/updates/feature/platform#v2232026-11-19)（2026-11-19）
  - 📄 完整文章归档（共 59 篇）：[xiaomi_mimo.md](llm-news/xiaomi_mimo.md)

### 腾讯混元 (tencent_hunyuan)
- 页面：[研究页](https://hunyuan.tencent.com/research)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-tencent_hunyuan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-tencent_hunyuan.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Hypa: 拓展物理世界智能体](https://hunyuan.tencent.com/research/hypa)（2026-12-28）
  2. [Hy Image3.5 正式版发布](https://hunyuan.tencent.com/research/hy-image35)（2026-12-17）
  3. [让开源模型成为数学家的好助手](https://hunyuan.tencent.com/research/hymath)（2026-12-03）
  4. [HyBioBench：面向真实生命科学研究的智能体评测基准](https://hunyuan.tencent.com/research/hybiobench)（2026-12-01）
  5. [Hy4 flash：日常工作的极致性价比模型](https://hunyuan.tencent.com/research/hy4-flash)（2026-11-16）
  - 📄 完整文章归档（共 18 篇）：[tencent_hunyuan.md](llm-news/tencent_hunyuan.md)

### Hugging Face (huggingface)
- 页面：[官方博客](https://huggingface.co/blog)
  - 📡 RSS/Atom：https://huggingface.co/blog/feed.xml
- 📡 [官方 RSS](https://huggingface.co/blog/feed.xml)：`https://huggingface.co/blog/feed.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Up to 4.5x faster LFM3 on laptops and phones with DFlash2 drafters](https://huggingface.co/blog/LiquidAI/lfm3-dflash2)（2026-12-21）
  2. [从提示到行动：Isaac Sim 和 Jetson Orin Nano 中 Microduck 的代理控制](https://huggingface.co/blog/nvidia/from-prompt-to-action-agentic-control-of-microduck)（2026-12-21）
  3. [最优秀的 Qwen4 harness 适配器：一个 LoRA 适配器，高效支持各个推理级别的智能体编程](https://huggingface.co/blog/qwen4-harness-adapters)（2026-12-18）
  4. [使用 NVIDIA Nemotron 3.5 Transcribe 进行阿拉伯语 ASR：提示词语言为何重要](https://huggingface.co/blog/nvidia/nemotron-transcribe-arabic-prompts)（2026-12-18）
  5. [为 Molmo 3 的 vLLM 添加分割和无文本指向功能](https://huggingface.co/blog/allenai/molmo3-vllm)（2026-12-17）
  - 📄 完整文章归档（共 994 篇）：[huggingface.md](llm-news/huggingface.md)

### OpenRouter (openrouter)
- 📡 [官方 RSS](https://openrouter.ai/blog/feed.xml)：`https://openrouter.ai/blog/feed.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Scaling Batch API：可靠且半价的大规模推理](https://openrouter.ai/blog/announcements/batch-api-update/)（2026-12-21）
  2. [确保推理供应链的安全：OpenRouter 如何测试和审核提供商](https://openrouter.ai/blog/announcements/securing-the-inference-supply-chain/)（2026-12-21）
  3. [提供商金丝雀测试](https://openrouter.ai/blog/announcements/provider-canary-testing/)（2026-12-21）
  4. [OpenRouter 上的提供商安全透明度](https://openrouter.ai/blog/announcements/provider-security-transparency/)（2026-12-21）
  5. [OpenRouter 上的加密推理：添加 :tee 并且您的提供商无法读取您的提示](https://openrouter.ai/blog/announcements/tee-encrypted-inference/)（2026-12-21）
  - 📄 完整文章归档（共 218 篇）：[openrouter.md](llm-news/openrouter.md)

### Cloudflare Workers AI (cloudflare_workers_ai)
- 📡 [官方 RSS](https://developers.cloudflare.com/workers-ai/changelog/index.xml)：`https://developers.cloudflare.com/workers-ai/changelog/index.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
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
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Cohere 与 Aleph Alpha 完成业务合并，打造全球领先的主权 AI 企业](https://cohere.com/blog/cohere-and-aleph-alpha-complete-business-combination)（2026-12-23）
  2. [从 AI 智能体到人的自主性：2027 年值得关注的四大趋势](https://cohere.com/blog/from-ai-agents-to-human-agency)（2026-12-22）
  3. [推出 North Code：为企业管控打造的主权 AI 编码平台](https://cohere.com/blog/introducing-north-code)（2026-12-17）
  4. [AI 如何放大我们独特之处](https://cohere.com/blog/how-ai-amplifies-what-makes-us-unique)（2026-12-17）
  5. [视频访谈：AMD 为何与 Cohere 合作](https://cohere.com/blog/video-interview-amd-cohere)（2026-12-17）
  - 📄 完整文章归档（共 74 篇）：[cohere.md](llm-news/cohere.md)

### 商汤 日日新 (sensetime_sensenova)
- 页面：[新闻 / 更新](https://www.sensetime.com/cn/news)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-sensetime_sensenova.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-sensetime_sensenova.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [商汤开源 SenseNova Decision 4B：让 AI 决策更快、更准、更省](https://www.sensetime.com/cn/news/sensenova-decision-4b-open-source-20261224-1518)（2026-12-23）
  2. [SenseNova 6.9 Flash 正式发布：让创作走向立体，让智能迈向现实](https://www.sensetime.com/cn/news/sensenova-6-9-flash-launch-20261214-1902)（2026-12-14）
  3. [SenseNova Realita 开源发布：边生成边换动作，单次生成可达 24 小时，同步上线 API](https://www.sensetime.com/cn/news/sensenova-realita-open-source-api-20261211-1238)（2026-12-11）
  4. [SenseNova-RoboRSI-27B 正式版：评测得分超越 GPT-6-Astra，以递归自我改进突破 27B 能力边界](https://www.sensetime.com/cn/news/sensenova-roborsi-27b-official-release-20261126-1025)（2026-11-25）
  5. [SenseNova U1.6 正式发布：美学进阶，字准意达](https://www.sensetime.com/cn/news/sensenova-u1-6-open-source-20261124-1152)（2026-11-24）
  - 📄 完整文章归档（共 41 篇）：[sensetime_sensenova.md](llm-news/sensetime_sensenova.md)

### Meta Llama (meta_llama)
- 页面：[官方博客](https://ai.meta.com/blog/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 [官方 RSS](https://about.fb.com/news/tag/ai/feed/)：`https://about.fb.com/news/tag/ai/feed/`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Muse Network：连接您的缪斯并一起完成更多工作](https://about.fb.com/news/2026/12/muse-network-connect-your-muses-and-get-more-done-together/)（2026-12-21）
  2. [Meta 的 2026 年亮点：Muse、AI 眼镜，以及打造积极的 AI 未来](https://about.fb.com/news/2026/12/meta-2026-highlights-ai-glasses-data-centers-muse-youth-well-being/)（2026-12-18）
  3. [用全新的 Muse 图像与视频功能讲述你的故事](https://about.fb.com/news/2026/12/introducing-muse-image-2-muse-video-2-new-ai-features/)（2026-12-16）
  4. [认识 Muse Charm：首款专为你的 Muse 打造的设备](https://about.fb.com/news/2026/12/meet-muse-charm-the-on-the-go-device-made-just-for-your-muse/)（2026-12-03）
  5. [用 Instagram 打造你的 Facebook Dating 个人资料](https://about.fb.com/news/2026/12/build-your-facebook-dating-profile-with-instagram/)（2026-12-02）
  - 📄 完整文章归档（共 39 篇）：[meta_llama.md](llm-news/meta_llama.md)

### 美团 LongCat (longcat_meituan)
- 页面：[新闻 / 更新](https://longcat.ai/)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-longcat_meituan.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-longcat_meituan.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [LongCat-2.5：面向智能体任务的原生多模态模型](https://longcat.ai/blog/longcat-2.5)（2026-11-01）
  2. [LongCat-2.0：万亿参数 MoE 大语言模型](https://longcat.ai/blog/longcat-2.0)（2026-06-30）
  3. [在噪声中学习行动：用噪声环境增强 agent 鲁棒性](https://huggingface.co/papers/2605.27209)（2026-05-26）

### 硅基流动 (siliconflow)
- 页面：[官方文章索引](https://www.siliconflow.cn/developer-talk)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 页面：[更新日志](https://docs.siliconflow.cn/docs/release-notes/overview)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-siliconflow.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-siliconflow.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [【模型服务调整】平台不再保留 Pro/ 版模型](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4%E5%B9%B3%E5%8F%B0%E4%B8%8D%E5%86%8D%E4%BF%9D%E7%95%99-pro-%E7%89%88%E6%A8%A1%E5%9E%8B)（2026-12-28）
  2. [【模型服务调整】DeepSeek-R1、DeepSeek-V3、DeepSeek-V3.1-Terminus 系列模型将下线](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4deepseek-r1deepseek-v3deepseek-v31-terminus-%E7%B3%BB%E5%88%97%E6%A8%A1%E5%9E%8B%E5%B0%86%E4%B8%8B%E7%BA%BF)（2026-12-24）
  3. [【接口服务调整】生图 API 下线 guidance_scale、cfg 与 image、image2、image3 参数](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%8E%A5%E5%8F%A3%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4%E7%94%9F%E5%9B%BE-api-%E4%B8%8B%E7%BA%BF-guidance_scalecfg-%E4%B8%8E-imageimage2image3-%E5%8F%82%E6%95%B0)（2026-12-18）
  4. [【模型服务调整】XingChenGSR-V1.0 模型将下线](https://docs.siliconflow.cn/docs/release-notes/overview#%E6%A8%A1%E5%9E%8B%E6%9C%8D%E5%8A%A1%E8%B0%83%E6%95%B4xingchengsr-v10-%E6%A8%A1%E5%9E%8B%E5%B0%86%E4%B8%8B%E7%BA%BF)（2026-12-11）
  5. [【账户安全】关于 siliconflow.cn 平台 API Key 风险处置及密钥体系升级公告](https://docs.siliconflow.cn/docs/release-notes/overview#%E8%B4%A6%E6%88%B7%E5%AE%89%E5%85%A8%E5%85%B3%E4%BA%8E-siliconflowcn-%E5%B9%B3%E5%8F%B0-api-key-%E9%A3%8E%E9%99%A9%E5%A4%84%E7%BD%AE%E5%8F%8A%E5%AF%86%E9%92%A5%E4%BD%93%E7%B3%BB%E5%8D%87%E7%BA%A7%E5%85%AC%E5%91%8A)（2026-12-10）
  - 📄 完整文章归档（共 94 篇）：[siliconflow.md](llm-news/siliconflow.md)

### 蚂蚁数科 Ling (ant_dtmaas)
- 页面：[新闻 / 更新](https://maas.antdigital.com/dt-maas-docs/updates)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-ant_dtmaas.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-ant_dtmaas.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Atria Dawn 折扣调整及 Preview 版本下线公告](https://maas.antdigital.com/dt-maas-docs/updates/atria-dawn-discount-adjustment)（2026-12-25）
  2. [LingSante-3.1-Flash 退出免费期公告](https://maas.antdigital.com/dt-maas-docs/updates/lingsante-3-1-flash-free-ending)（2026-12-23）
  3. [部分历史老旧模型下线通知](https://maas.antdigital.com/dt-maas-docs/updates/legacy-models-retirement)（2026-12-22）
  4. [Ling 及 Ming 部分模型恢复原价公告](https://maas.antdigital.com/dt-maas-docs/updates/ling-ming-list-price-restoration)（2026-12-21）
  5. [Ling 3.0 Sante、Fin 模型下线公告](https://maas.antdigital.com/dt-maas-docs/updates/ling-3-0-sante-fin-retirement)（2026-12-10）
  - 📄 完整文章归档（共 17 篇）：[ant_dtmaas.md](llm-news/ant_dtmaas.md)

### 快手万擎 (streamlake)
- 页面：[更新日志](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-streamlake.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-streamlake.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [【优化】支持将本地或自动化构建完成的镜像直接推送至万擎镜像仓库，无需重新编写 Dockerfile，简化镜像接入流程](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-11-20-0)（2026-11-20）
  2. [【新增】提供独立隔离的沙箱环境，打通环境配置、运行监控、日志及用量管理，让 AI 应用运行更安全、更可控](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-09-18-1)（2026-09-18）
  3. [【新增】数据分析任务完成后可将结果下载至本地，便于进一步处理与留存数据](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-08-14-0)（2026-08-14）
  4. [【新增】新增 Python 代码节点，支持灵活编写自定义处理逻辑，满足个性化数据加工需求](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-22-1)（2026-07-22）
  5. [【新增】新增 GLM-5.2-FP8 模型部署能力，支持预付费、后付费模式，丰富模型部署选择](https://www.streamlake.com/document/WANQING/mdptalisb06i7ai3zdd#t2026-07-03-2)（2026-07-03）
  - 📄 完整文章归档（共 25 篇）：[streamlake.md](llm-news/streamlake.md)

### Amazon Bedrock (aws_bedrock)
- 📡 [官方 RSS](https://aws.amazon.com/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/)：`https://aws.amazon.com/cn/blogs/machine-learning/category/artificial-intelligence/amazon-machine-learning/amazon-bedrock/feed/`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [How WEX built a shared, identity-aware MCP Gateway for people and agents with Amazon Bedrock AgentCore](https://aws.amazon.com/blogs/machine-learning/how-wex-built-a-shared-identity-aware-mcp-gateway-for-people-and-agents-with-amazon-bedrock-agentcore/)（2026-12-28）
  2. [Introducing Amazon Bedrock Managed Agents for OpenAI (preview)](https://aws.amazon.com/blogs/machine-learning/introducing-amazon-bedrock-managed-agents-for-openai-preview/)（2026-12-28）
  3. [Design for fast-changing models: Managing foundation model end-of-life on Amazon Bedrock](https://aws.amazon.com/blogs/machine-learning/design-for-fast-changing-models-managing-foundation-model-end-of-life-on-amazon-bedrock/)（2026-12-28）
  4. [在 Amazon Bedrock AgentCore 中为您的 AI 代理引入第三方护栏](https://aws.amazon.com/blogs/machine-learning/bring-third-party-guardrails-to-your-ai-agents-in-amazon-bedrock-agentcore/)（2026-12-24）
  5. [Zuora 关闭了代理优化循环：使用 Amazon Bedrock AgentCore 和 Amazon SageMaker AI 转变代理 RL 的生产跟踪](https://aws.amazon.com/blogs/machine-learning/zuora-closes-the-agent-optimization-loop-turning-production-traces-for-agentic-rl-with-amazon-bedrock-agentcore-and-amazon-sagemaker-ai/)（2026-12-22）
  - 📄 完整文章归档（共 920 篇）：[aws_bedrock.md](llm-news/aws_bedrock.md)

### Cerebras Inference (cerebras)
- 页面：[官方博客](https://www.cerebras.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-cerebras.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-cerebras.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Gimlet Labs 将由 NVIDIA 和 Cerebras 驱动的超高速推理集群部署到生产环境](https://www.cerebras.ai/blog/gimlet-labs-deploys-ultrafast-inference-cluster-powered-by-nvidia-and-cerebras-into-production)（2026-12-16）
  2. [Inkling 2 Small：独特的注意力机制及 Cerebras 上的优化](https://www.cerebras.ai/blog/inkling-2-small-unique-attention-optimized-on-cerebras)（2026-12-14）
  3. [Thinking Machines Lab 的 Inkling 2 Small 在 Cerebras 上线，最高每秒 2,000 个 token](https://www.cerebras.ai/blog/inkling-2)（2026-12-11）
  4. [Cerebras 推出解耦式推理](https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference)（2026-11-17）
  5. [高级代码，晶圆级性能](https://www.cerebras.ai/blog/high-level-code-wafer-scale-performance)（2026-11-16）
  - 📄 完整文章归档（共 63 篇）：[cerebras.md](llm-news/cerebras.md)

### Together AI (together_ai)
- 📡 [官方 RSS](https://www.together.ai/blog/rss.xml)：`https://www.together.ai/blog/rss.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Together AI 增加了对 GPU 集群的原生 SkyPilot 支持](https://www.together.ai/blog/skypilot-gpu-clusters)（2026-12-21）
  2. [我们如何管理 ZDR 提示的生命周期](https://www.together.ai/blog/zero-data-retention)（2026-12-21）
  3. [多集群是起点，而不是终点](https://www.together.ai/blog/multi-cluster-fine-tuning)（2026-12-18）
  4. [多教师策略内蒸馏（MOPD）](https://www.together.ai/blog/multi-teacher-on-policy-distillation)（2026-12-16）
  5. [Moonshot Kimi K3.1 Pro API：定价、微调与代码](https://www.together.ai/blog/kimi-k3-1-pro-api)（2026-12-07）
  - 📄 完整文章归档（共 112 篇）：[together_ai.md](llm-news/together_ai.md)

### Fireworks AI (fireworks_ai)
- 页面：[官方博客](https://fireworks.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-fireworks_ai.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-fireworks_ai.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [开放模型正在迅速改变构建人工智能代理的经济性](https://fireworks.ai/blog/open-models-are-rapidly-changing-the-economics-of-building-ai-agents/)（2026-12-23）
  2. [隐私设计：Fireworks 应对上下文损坏危险的方法](https://fireworks.ai/research/privacy-by-design-fireworks-approach-to-the-dangers-of-context-corruption/)（2026-12-22）
  3. [Flex 和 Spot 推理现已全面上市，让始终在线的智能变得经济实惠](https://fireworks.ai/blog/flex-spot-generally-available/)（2026-12-22）
  4. [MiniMax M4 follows through on tasks other models leave unfinished](https://fireworks.ai/blog/minimax-m4-agent-performance-and-cost/)（2026-12-21）
  5. [通过选择性重新计算重用文档 KV 缓存](https://fireworks.ai/research/reusing-document-kv-caches/)（2026-12-21）
  - 📄 完整文章归档（共 51 篇）：[fireworks_ai.md](llm-news/fireworks_ai.md)

### DeepInfra (deepinfra)
- 页面：[官方博客](https://deepinfra.com/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-deepinfra.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-deepinfra.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [US Data Residency for LLM Inference: Keeping Prompts on US Soil in 2026](https://deepinfra.com/blog/us-data-residency-llm-inference)（2026-12-29）
  2. [Best Managed GPU Cluster Providers That Build and Run Clusters You Own (2026)](https://deepinfra.com/blog/managed-gpu-cluster-providers-you-own)（2026-12-29）
  3. [Batch vs Flex vs Priority: Choosing an Inference Tier for Open-Source LLMs (2026)](https://deepinfra.com/blog/batch-flex-priority-inference-tiers)（2026-12-29）
  4. [AWS Bedrock Alternatives for Enterprise Open-Weight LLM Inference in 2026](https://deepinfra.com/blog/aws-bedrock-alternatives-open-weight-llms)（2026-12-29）
  5. [How to Serve an LLM for Spiky Consumer Traffic Without Paying for Idle GPUs (2026)](https://deepinfra.com/blog/serve-llm-spiky-traffic-cost)（2026-12-28）
  - 📄 完整文章归档（共 88 篇）：[deepinfra.md](llm-news/deepinfra.md)

### Modular (modular_cloud)
- 📡 [官方 RSS](https://www.modular.com/blog/rss.xml)：`https://www.modular.com/blog/rss.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [Modular: Mojo Language Design: The Case for enum and union](https://www.modular.com/blog/mojo-language-design-the-case-for-enum-and-union)（2026-12-28）
  2. [Modular：Modular 云上的一个提示、四个开放权重模型](https://www.modular.com/blog/one-prompt-four-open-weight-models-on-modular-cloud)（2026-12-21）
  3. [Modular：ai&签署意向书，加入由 Modular 主导的联盟计划，以加速异构 AI 计算](https://www.modular.com/blog/ai-signs-letter-of-intent-to-join-alliance-program-led-by-modular-to-accelerate-heterogeneous-ai-compute)（2026-12-18）
  4. [Modular：MAX 26.8：覆盖 13 种架构的 20 个新模型，以及 Mojo 1.3：求和类型](https://www.modular.com/blog/max-26-8-20-new-models-across-13-architectures-and-mojo-1-3-sum-types)（2026-12-17）
  5. [Modular：通过插件加速 MAX 中的硬件启动](https://www.modular.com/blog/accelerating-hardware-bringup-in-max-with-plugins)（2026-12-15）
  - 📄 完整文章归档（共 113 篇）：[modular_cloud.md](llm-news/modular_cloud.md)

### AI21 Labs (ai21_labs)
- 页面：[官方博客](https://www.ai21.com/blog)
  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-ai21_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-ai21_labs.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [初始化时的一个小推动即可恢复隐藏的 RL 更新](https://www.ai21.com/blog/frozen-dither-faster-rl-training/)（2026-12-22）
  2. [Harness Optimizer 实战：六个真实场景](https://www.ai21.com/blog/real-world-use-cases-harness-optimizer/)（2026-12-17）
  3. [2026 年，我们不再手动调优智能体，转而构建 Harness Optimizer](https://www.ai21.com/blog/stop-tuning-agents-by-hand-harness-optimizer/)（2026-12-17）
  4. [推出 AI21 Platform：面向前沿级专业智能的 AI21 Platform](https://www.ai21.com/blog/ai21-post-training-platform/)（2026-12-16）
  5. [加固 NVIDIA Nemotron，抵御过度依赖风险](https://www.ai21.com/blog/hardening-nvidia-nemotron-against-over-reliance-risks/)（2026-12-01）
  - 📄 完整文章归档（共 80 篇）：[ai21_labs.md](llm-news/ai21_labs.md)

### Jina AI (jina_ai)
- 页面：[官方博客](https://jina.ai/news/)
  - 📡 RSS/Atom：https://jina.ai/feed.rss
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [jina-embeddings-v5.1-omni：保持模型规模，提升图像、音频和视频嵌入表现](https://jina.ai/news/jina-embeddings-v5-1-omni-stronger-image-audio-and-video-embeddings-at-the-same-size/)（2026-12-19）
  2. [jina-decision-v1：在安全性上领先的通用决策模型](https://jina.ai/news/jina-decision-v1-a-general-decision-model-that-leads-on-security/)（2026-12-15）
  3. [EMNLP 2026 交流会：用嵌入、重排序和小语言模型改进搜索](https://jina.ai/news/emnlp2026-bof-embeddings-rerankers-smalllm-for-better-search/)（2026-10-11）
  4. [jina-ocr-v1：在低成本 GPU 上实现更快的文档解析](https://jina.ai/news/jina-ocr-v1-faster-document-parsing-on-low-budget-gpus/)（2026-09-14）
  5. [jina-reranker-v3.5：通过混合注意力和自蒸馏实现更快的列表式重排序](https://jina.ai/news/jina-reranker-v3-5-faster-listwise-reranking-hybrid-attention-self-distillation/)（2026-08-03）
  - 📄 完整文章归档（共 50 篇）：[jina_ai.md](llm-news/jina_ai.md)

### Poolside (poolside)
- 页面：[官方博客](https://poolside.ai/blog)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-poolside.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-poolside.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [推出适用于 macOS 的 Poolside Desktop Assistant](https://poolside.ai/blog/introducing-poolside-desktop-assistant)（2026-07-28）
  2. [推出 Laguna S 2.1](https://poolside.ai/blog/introducing-laguna-s-2-1)（2026-07-21）
  3. [推出 Laguna XS 2.1](https://poolside.ai/blog/introducing-laguna-xs-2-1)（2026-07-02）
  4. [Poolside on Dell：在您的边界内实现前沿人工智能的有效途径](https://poolside.ai/blog/poolside-on-dell)（2026-05-28）
  5. [长上下文更新：Laguna XS.2 和 M.1](https://poolside.ai/blog/long-context-update-laguna-xs-2-and-m-1)（2026-05-26）
  - 📄 完整文章归档（共 23 篇）：[poolside.md](llm-news/poolside.md)

### Anyscale (anyscale)
- 📡 [官方 RSS](https://www.anyscale.com/rss.xml)：`https://www.anyscale.com/rss.xml`
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [使用 Ray 编排机器人 rollout](https://anyscale.com/blog/physical-ai-robot-rollouts)（2026-12-17）
  2. [将我们的 Claude Code 流量从 Opus 迁移至自托管 GLM](https://anyscale.com/blog/migrating-claude-code-traffic)（2026-12-10）
  3. [我们保持独立，打造全栈 AI 云](https://anyscale.com/blog/building-a-multi-cloud-full-stack-ai-platform)（2026-12-09）
  4. [使用 Ray Train 在 epoch 中途恢复训练](https://anyscale.com/blog/mid-epoch-resumption-ray-train)（2026-11-24）
  5. [Ray Train：通过数据摄取可观测性诊断模型训练中的 GPU 饥饿](https://anyscale.com/blog/diagnosing-gpu-starvation-with-ray-train)（2026-11-17）
  - 📄 完整文章归档（共 128 篇）：[anyscale.md](llm-news/anyscale.md)

### InceptionLabs (inception_labs)
- 页面：[官方文章索引](https://www.inceptionlabs.ai/sitemap.xml)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-inception_labs.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-inception_labs.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [规模化扩散：Mercury 3 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-3)（2026-10-19）
  2. [Mercury 2 入选 TIME 2026 年度最佳发明](https://www.inceptionlabs.ai/blog/mercury-2-named-to-time-s-best-inventions-of-2026)（2026-10-15）
  3. [Mercury Voice 发布](https://www.inceptionlabs.ai/blog/introducing-mercury-voice)（2026-09-29）
  4. [Mercury 2.5 简介](https://www.inceptionlabs.ai/blog/introducing-mercury-2-5)（2026-09-24）
  5. [Mercury 2 用于搜索：快到一次查询可以跑上百次](https://www.inceptionlabs.ai/blog/mercury-2-for-search)
  - 📄 完整文章归档（共 15 篇）：[inception_labs.md](llm-news/inception_labs.md)

### Inference.net (inference_net)
- 页面：[官方博客](https://inference.net/blog/)
  - 📡 RSS/Atom：https://inference.net/rss.xml
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [AI 代码安全审查：自动化漏洞扫描指南](https://inference.net/guides/ai-code-security-review-and-vulnerability-scanning/)（2026-12-16）
  2. [Claude Code 定价（2026）：套餐、工作流与开源方案](https://inference.net/guides/claude-code-pricing-and-open-source-pass/)（2026-12-16）
  3. [开源模型订阅与按 token 付费 API（2026）](https://inference.net/guides/open-source-model-subscription-vs-pay-per-token-api/)（2026-12-16）
  4. [面向 DeepSeek 和 Kimi 的 Cline 与 Roo Code API 配置](https://inference.net/guides/cline-roo-code-deepseek-kimi-setup/)（2026-12-10）
  5. [面向 DeepSeek、Kimi 与 GLM-5.3 的 Cursor API 配置](https://inference.net/guides/cursor-deepseek-kimi-glm-setup/)（2026-12-10）
  - 📄 完整文章归档（共 106 篇）：[inference_net.md](llm-news/inference_net.md)

### 阶跃星辰 StepFun (stepfun)
- 页面：[新闻 / 更新](https://www.stepfun.com/news)
  - ⚠️ 页面 HTML 中未发现 RSS/Atom 链接，已尝试直接从页面提取文章条目
- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）：[`llm-news-stepfun.xml`](https://free-llm-intel.aishort.top/feeds/llm-news-stepfun.xml)
- 📰 **最新归档文章**（标题汉化，按发布日期排序）：
  1. [阶跃旗舰模型 Step 5 正式发布！让前沿智能成为日常生产力](https://www.stepfun.com/news/step-5)（2026-12-01）
  2. [阶跃发布旗舰模型 Step 5 Preview：向前一步，智能效率的新一代“帕累托前沿”](https://www.stepfun.com/news/step-5-preview)（2026-09-20）
  3. [阶跃发布语音大模型 StepAudio 3，拿下多个全球第一！](https://www.stepfun.com/news/stepaudio-3)（2026-09-15）
  4. [阶跃与上海期智研究院共建智能体前沿研究院](https://www.stepfun.com/news/shanghai-qizhi-institute)（2026-07-18）
  5. [WAIC 2026 开幕式主论坛 | 印奇：当智能体走进物理世界](https://www.stepfun.com/news/waic-2026-keynote)（2026-07-17）
  - 📄 完整文章归档（共 19 篇）：[stepfun.md](llm-news/stepfun.md)

---
共整理 36 个厂商的动态入口（其中 36 个成功提取最新文章），RSS/Atom 源 17 个。

<!-- LLM-NEWS:END -->
