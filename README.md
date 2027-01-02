# Free LLM Intel · LLM 免费额度与活动情报

> 每日自动巡检官方页的 LLM 免费 API 额度、永久免费模型与厂商动态，每条附官方链接可复核。

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![365 开源计划 #038](https://img.shields.io/badge/365%20%E5%BC%80%E6%BA%90%E8%AE%A1%E5%88%92-%23038-1f6feb)](https://github.com/rockbenben/365opensource)

[🌐 在线情报台](https://free-llm-intel.aishort.top/) · [免费 API 对比](https://free-llm-intel.aishort.top/free-api/) · [English](https://free-llm-intel.aishort.top/en/) · [🗓 周报 / 月报](https://free-llm-intel.aishort.top/digest.html) · [🔍 筛选免费额度](https://free-llm-intel.aishort.top/?tab=quotas) · [🎯 白嫖攻略](#白嫖攻略) · [⚡ 一键接入](#一键接入) · [📡 RSS 订阅](#订阅与在线浏览)

![懒人首选速览](docs/images/top-picks.svg)

| 你想做什么 | 推荐入口 | 说明 |
|---|---|---|
| 找免绑卡与永久免费 API | [在线筛选免费额度](https://free-llm-intel.aishort.top/?tab=quotas) · [白嫖攻略](#白嫖攻略) | 支持按国内、国际、云平台、编程工具及免绑卡、长期免费、OpenAI 兼容筛选 |
| 客户端一键接入 | [OpenAI 兼容端点速查](#一键接入) | 含 Base URL、推荐模型名与 Key 申请入口，在线页面支持一键复制 |
| 追最新官方动态与双语全文 | [在线阅读动态与全文](https://free-llm-intel.aishort.top/) · [RSS / OPML 订阅](#订阅与在线浏览) | 汇总各厂商更新并收录官方无 RSS 的来源，支持中英全文在线阅读 |
| 跟踪平台额度与接入 | [查看额度与接入](https://free-llm-intel.aishort.top/?tab=changes) · [变化流 RSS](https://free-llm-intel.aishort.top/feeds/llm-intel-changes.xml) | 筛选费用与使用规则、模型与接口，附官方依据及历史对比 |

[数据来源与核查方法](https://free-llm-intel.aishort.top/methodology/) · [免绑卡 API](https://free-llm-intel.aishort.top/free-api/no-card/) · [常设免费 API](https://free-llm-intel.aishort.top/free-api/recurring/)

不提供、不分发任何 API Key；所有数字来自巡检脚本对官方页的实时核查，无法复核的历史说法一律标注「不予采信」。

<!-- LLM-GUIDE:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->
---

<a id="白嫖攻略"></a>

## 🎯 白嫖攻略

> 本章节与下方厂商总表同源，每次巡检自动重建；免费政策随时变化（活动到期、限速调整、模型下架），注册 / 充值前请点进对应厂商的官方链接复核。

### 0. 懒人首选：不知道选谁，先注册这 6 个

> 这 6 家都是有成熟行业或开发者生态的知名平台，提供**常设免费 API**，权益来自官方免费模型或定期刷新的免费档。常设不等于永远不变，开发／研究评估不等于生产授权。按用途挑选，接入前核对免费模型、限额与使用条款。已核实绑卡条件会单独标注。

1. [智谱 GLM](#3-智谱-glm) —— **国内对话与图片理解**。官方免费模型包括 `glm-4.7-flash`（文本）和 `glm-4.6v-flash`（视觉）。具体限速以控制台为准。
2. [硅基流动](#14-硅基流动-siliconflow)（免绑卡） —— **国内向量检索与重排**。官方定价表将 `BAAI/bge-m3` 和 `BAAI/bge-reranker-v2-m3` 列为免费模型，可直接用 API 接入。
3. [Google Gemini](#29-google-gemini-google-ai-studio)（免绑卡） —— **多模态 API**。`gemini-3.8-flash` 的标准输入和输出在 Gemini API 免费层为 0 元。每日请求额度按项目刷新，具体限额见 AI Studio。 部分免费项目需设备验证，按账户实际资格为准。
4. [Groq Cloud](#32-groq-cloud-lpu-推理)（免绑卡） —— **低延迟文本推理**。Free Plan 的 `openai/gpt-oss-120b` 官方基础限速为 10 RPM、100 RPD、8K TPM，适合轻量试用。
5. [OpenRouter](#34-openrouter-模型统一网关)（免绑卡） —— **多模型试用与备用**。`openrouter/free` 自动选择符合请求能力要求的免费模型。未充值可用 20 RPM、50 RPD，实际模型会随请求和供给变化。
6. [Cloudflare Workers AI](#35-cloudflare-workers-ai)（免绑卡） —— **备用对话 API**。Workers Free 可调用 `@cf/google/gemma-4-26b-a4b-it`，每日共享 10,000 Neurons，UTC 00:00 重置。

### 1. 免费权益与使用条件

> 先看是否需要付款方式，再看免费权益的适用范围、使用期限和领取条件。
>
> ⚠️ 表里混着两类完全不同的额度：**大模型开放平台**发 API Key、可在自己程序里调用；**AI 编程工具**（Trae、Copilot 等，见文末 Part 4）只给编辑器内使用的积分 / Credits，**不发可外带的 API Key**——想接自己的应用别选它们。

| 类型 | 特点与正确用法 | 代表平台（点击跳下方档案） |
|---|---|---|
| **A. 常设免费权益** | 现行方案提供常设免费用量，未标注需验证付款方式；具体领取条件和适用范围以官方规则为准 | 国内：[智谱 GLM](#3-智谱-glm)（GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准）、[科大讯飞星火](#11-科大讯飞星火-spark-api)（Spark-X2.5-1.7B 标免费，Spark-X2.6-4B 标限时免费；按产品页面领取）、[硅基流动](#14-硅基流动-siliconflow)（bge/OCR/画图等指定模型 0 元调用）、[云知声 Token Hub](#17-云知声-token-hub)（U Plan Free：每周 2,500 积分、每 5 小时 500 积分；套餐有效期与再次领取以账户为准）、[ModelScope 魔搭社区](#25-modelscope-魔搭社区)（每日登录免费领取 200 积分（魔粒），需绑定阿里云并实名）、[腾讯云 WorkBuddy Code](#77-腾讯云-workbuddy-code-原-codebuddy)（国内每月 500 积分；国际每月 100 基础积分、手动签到 25/日；限时加码另计）、[Trae](#78-trae-字节跳动-ai-ide--中国版为主)（国内每月登录领 500 积分、新号 1,000 一次性；国际 Free 一次性 AI 用量 + 每月 5,000 次补全）、[通义灵码 / Qoder CN](#79-通义灵码--qoder-cn-阿里云)（Qoder CN 免费基础模型（限量）、14 天体验 300 Credits；旧社区版另有存量规则）、[文心快码 Comate](#80-文心快码-comate-百度智能云)（个人标准版长期免费：智能补全免费 + 首次赠 5000 积分（7天有效））<br>海外：[Google Gemini](#29-google-gemini-google-ai-studio)（AI Studio：Gemini 3.x Flash 免费层）、[Groq Cloud](#32-groq-cloud-lpu-推理)（gpt-oss 免费层 10 RPM / 100 RPD）、[OpenRouter](#34-openrouter-模型统一网关)（免费路由与 :free 模型，免费档 20 RPM / 50 RPD）、[Cloudflare Workers AI](#35-cloudflare-workers-ai)（每日 1 万 Neurons（kimi / GLM-5 / DeepSeek-V4 等前沿模型需付费））、[Cohere](#36-cohere)（免费评估密钥每月最多 1,000 次，仅供非商业开发测试）、[NVIDIA NIM](#37-nvidia-nim-api-catalog)（Developer Program 的免费 NIM 端点持续开放，无公开固定期限；仅限开发评估）、[Jina AI](#46-jina-ai-reader--embeddings--reranker)（Reader 网页转 Markdown 免 Key 限速可用；人工官网创建 Key 符合条件另赠一次性 1,000 万 tokens）、[Mancer](#50-mancer)（页面标 FREE 的角色扮演向模型 0 元调用）、[Munito AI](#52-munito-ai)（Free 档 DeepSeek-V4.1-Flash-1214 每日 1,000,000 tokens，需手机验证）、[Typhoon](#61-typhoon-opentyphoon)（research showcase 免费：文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM）、[Modal](#69-modal-serverless-ai-云平台)（$30 / 月免费算力，按月重置）、[Lightning AI](#73-lightning-ai-gpu-云--studio)（Free 档含 1 个免费 CPU Studio（每 4 小时需重启）；GPU 促销额度资格待核）、[Kernel](#74-kernel-托管云浏览器)（free $0/月：每月 $5 用量额度 + 5 并发云浏览器、1 天 session replay（免绑卡））、[Zilliz Cloud](#75-zilliz-cloud-托管-milvus-向量库)（Free Cluster：5GB 存储 + 2.5M vCU/月 + 5 collections（每组织 1 个））、[Qoder](#76-qoder-agentic-coding-platform--国际版)（Free 档限量使用基础模型；符合资格的新用户可试用 Pro 14 天，含 300 Credits）、[GitHub Copilot Free](#81-github-copilot-free)（Free 每月 2,000 次补全，有限 AI Credits 与 Agent；仅 Auto 自动选模型）、[Kiro](#82-kiro-aws-背景-agentic-ide)（Kiro Free 每月 50 Credits；首次升级 Pro 另有试用权益）、[Zed](#83-zed-编辑器--ai-托管额度)（Personal 档 $0 forever：仅编辑器免费，自带 Key / 外接 Agent 不限次；托管模型与编辑预测需 Pro（试用 14 天含 $5））、[Arcade](#84-arcade-agent-工具调用层)（Free $0/月：每月 2,000 次 tool calls（Agent 工具层，非模型 token））、[CrewAI](#85-crewai-多-agent-编排)（Basic 免费：每月 50 次 workflow executions（编排执行次数，模型 token 另算））、[Dify](#86-dify-云版-sandbox)（Dify Cloud Sandbox 免费：基础模型 200 AI credits 一次性额度、每月 500 次应用运行，另含 5 Apps、50 个知识库文档及 50 MB 向量存储。）、[Nango](#87-nango-第三方集成--api-连接)（Free 档每月 10 小时集成计算、10 GB 数据传输、10k 次工具调用、20k 个 webhook、20k 次代理请求；另有 10 个连接）、[Portkey](#88-portkey-prisma-airs-ai-gateway)（官方文档：托管网关 Free 档每月 10,000 请求；上游模型另计） |
| **B. 一次性赠额或试用** | 未标注需验证付款方式；核对领取资格、有效期和适用范围 | 国内：[通义千问](#2-通义千问-阿里云)（北京地域部分模型各有独立免费额度，通常为 100 万 Token、有效期通常 90 天；其他地域不适用。）、[火山引擎](#6-火山引擎-火山方舟--豆包)（方舟新用户可试用部分模型，各模型额度以开通管理页为准）、[小米 MiMo](#7-小米-mimo)（中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。）、[文心 ERNIE](#9-文心-ernie-百度千帆)（17 个模型各 100 万 / 3 个月 + 20 元券）、[蚂蚁数科 Ling](#15-蚂蚁数科-ling)（Token Plan for Agent 新客 ¥0 领 1,000 Credits（一次性、跨模型共用）；LingSante-3.1-Flash 限免截至北京时间 2027-01-04 10:00）、[StreamLake](#16-streamlake-快手万擎)（注册开通后分批送免费调用次数（仅基础模型推理））、[摩尔线程 MUSA Coding Plan](#18-摩尔线程-musa-coding-plan)（MUSA Coding Plan 限时开放一次 30 天试用，名额以官方页面为准）、[中国电信](#22-中国电信-天翼云--息壤智算)（星辰 TokenHub 部分模型一次性免费量包，具体以控制台为准）、[360 智脑](#24-360-智脑)（官方文档列出 50 元新用户体验金；Mem360 记忆库为限时免费）<br>海外：[Stability AI](#44-stability-ai)（新号 25 积分；开源权重年营收 < $100 万免费）、[Inference.net](#54-inferencenet)（符合资格的团队经手机号验证一次性领 $5，无需购买；非普遍赠额）、[Regolo.ai](#57-regoloai-欧盟托管推理)（30 天试用：每日 100 万 tokens，全部 Core Chat 模型）、[Amazon Bedrock](#63-amazon-bedrock-aws-free-tier)（新 AWS Free Plan $100，完成任务最多合计 $200 / 6 个月；部分账号需付款方式）、[Modular](#70-modular-原-bentocloudbentoml)（新组织免卡获 Free credits；额度与续期未公布，社区版可免费自托管）、[v0 by Vercel](#89-v0-by-vercel-生成式前端)（新用户一次性 $5；存量 Free $5/月，每日最多 7 条消息） |
| **C. 需绑卡 · 免费额度或试用** | 需注册付款方式（可能有验证扣款）；按具体免费计划核对用量、到期日和超额计费，设置预算并避免自动扣款 | 海外：[Cerebras Inference](#39-cerebras-inference-晶圆级推理)（$5 赠金 / 30 天（需添加付款方式后发放））、[Anyscale](#51-anyscale)（$100 注册额度（需工作邮箱；无独立免费层，抵扣 Ray 算力））、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)（Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80）、[Azure OpenAI / Azure AI Foundry](#64-azure-openai--azure-ai-foundry)（$200 / 30 天（需信用卡或身份验证））、[Oracle OCI Generative AI](#66-oracle-oci-generative-ai)（$300 / 30 天 + Always Free（需信用卡验证））、[IBM watsonx.ai](#67-ibm-watsonxai-free-toolbox)（Runtime Lite 每月 300,000 tokens 免费评估，普通新账号需绑卡验证）、[DigitalOcean Inference Engine](#71-digitalocean-inference-engine)（$5 / 90 天通用试用金（非 LLM 免费层，需绑卡））、[Akamai Cloud](#72-akamai-cloud-原-linode)（新客 $100 云抵扣额度 / 60 天（需绑卡）） |
| **D. 开源权重 / 自托管** | 没有「额度」概念，自己出算力；也可走 A 类平台免费托管调用 | 国内：[小米 MiMo](#7-小米-mimo)（中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。）<br>海外：[Meta Llama](#38-meta-llama-开源权重)（Llama/Muse 开放权重自托管；Meta 托管 Muse Model API 按量收费）、[Stability AI](#44-stability-ai)（新号 25 积分；开源权重年营收 < $100 万免费）、[Poolside](#49-poolside)（代码模型限时免费（官方未公布截止日））、[Modular](#70-modular-原-bentocloudbentoml)（新组织免卡获 Free credits；额度与续期未公布，社区版可免费自托管） |
| **E. 限时免费 / 公测** | 活动或公测期间可用，关注截止时间和资格变更 | 国内：[小米 MiMo](#7-小米-mimo)（中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。）、[商汤 日日新](#10-商汤-日日新-sensenova)（Token Plan 公测免费：5 小时 12 万 + 每周 120 万积分）、[科大讯飞星火](#11-科大讯飞星火-spark-api)（Spark-X2.5-1.7B 标免费，Spark-X2.6-4B 标限时免费；按产品页面领取）、[蚂蚁数科 Ling](#15-蚂蚁数科-ling)（Token Plan for Agent 新客 ¥0 领 1,000 Credits（一次性、跨模型共用）；LingSante-3.1-Flash 限免截至北京时间 2027-01-04 10:00）、[摩尔线程 MUSA Coding Plan](#18-摩尔线程-musa-coding-plan)（MUSA Coding Plan 限时开放一次 30 天试用，名额以官方页面为准）、[七牛云 Conatus](#20-七牛云-conatus)（Nemotron 免费评估模型，额度待核。Conatus 限免至 2027-01-31，实名用户每日 1 亿 Token）、[360 智脑](#24-360-智脑)（官方文档列出 50 元新用户体验金；Mem360 记忆库为限时免费）、[腾讯云 WorkBuddy Code](#77-腾讯云-workbuddy-code-原-codebuddy)（国内每月 500 积分；国际每月 100 基础积分、手动签到 25/日；限时加码另计）<br>海外：[Fireworks AI](#41-fireworks-ai)（Inkling 2 Small 与 GLM-5.3-Flash 训练限免至 2027-01-07）、[Poolside](#49-poolside)（代码模型限时免费（官方未公布截止日））、[无问芯穹 Infini AI](#62-无问芯穹-infini-ai-genstudio)（网页体验与指定嵌入/重排接口当前暂不计费，常规推理 API 按量付费） |
| **F. 免费评估 / 研究** | 供开发评估或研究体验，按官方条件使用，生产用途需另行核对授权 | 国内：[七牛云 Conatus](#20-七牛云-conatus)（Nemotron 免费评估模型，额度待核。Conatus 限免至 2027-01-31，实名用户每日 1 亿 Token）<br>海外：[Cohere](#36-cohere)（免费评估密钥每月最多 1,000 次，仅供非商业开发测试）、[NVIDIA NIM](#37-nvidia-nim-api-catalog)（Developer Program 的免费 NIM 端点持续开放，无公开固定期限；仅限开发评估）、[Typhoon](#61-typhoon-opentyphoon)（research showcase 免费：文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM）、[IBM watsonx.ai](#67-ibm-watsonxai-free-toolbox)（Runtime Lite 每月 300,000 tokens 免费评估，普通新账号需绑卡验证） |

### 2. 付款方式要求

- 已标注 **10 家需验证付款方式**。账号验证、试用资格和额度领取条件见各家档案。
- ⚠️ **需绑卡**（可能有验证扣款或最低首付，赠金到账后也请立即设预算告警）：[Cerebras Inference](#39-cerebras-inference-晶圆级推理)、[Nebius](#43-nebius-token-factory--ai-cloud)、[Anyscale](#51-anyscale)、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)、[Azure OpenAI / Azure AI Foundry](#64-azure-openai--azure-ai-foundry)、[Google Gemini Enterprise Agent Platform](#65-google-gemini-enterprise-agent-platform)、[Oracle OCI Generative AI](#66-oracle-oci-generative-ai)、[IBM watsonx.ai](#67-ibm-watsonxai-free-toolbox)、[DigitalOcean Inference Engine](#71-digitalocean-inference-engine)、[Akamai Cloud](#72-akamai-cloud-原-linode)。
- 邮箱、手机号或实名仅表示注册渠道或身份要求，不代表已确认免绑卡。具体付款方式与免费额度领取条件请核对官方说明。

### 3. 按场景选

- **写代码 / 编程 Agent**：[智谱 GLM](#3-智谱-glm)（GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准）、[StreamLake](#16-streamlake-快手万擎)（注册开通后分批送免费调用次数（仅基础模型推理））、[摩尔线程 MUSA Coding Plan](#18-摩尔线程-musa-coding-plan)（MUSA Coding Plan 限时开放一次 30 天试用，名额以官方页面为准）、[七牛云 Conatus](#20-七牛云-conatus)（Nemotron 免费评估模型，额度待核。Conatus 限免至 2027-01-31，实名用户每日 1 亿 Token）、[ModelScope 魔搭社区](#25-modelscope-魔搭社区)（每日登录免费领取 200 积分（魔粒），需绑定阿里云并实名）、[Groq Cloud](#32-groq-cloud-lpu-推理)（gpt-oss 免费层 10 RPM / 100 RPD）、[OpenRouter](#34-openrouter-模型统一网关)（免费路由与 :free 模型，免费档 20 RPM / 50 RPD）、[Cloudflare Workers AI](#35-cloudflare-workers-ai)（每日 1 万 Neurons（kimi / GLM-5 / DeepSeek-V4 等前沿模型需付费））、[Poolside](#49-poolside)（代码模型限时免费（官方未公布截止日））、[Munito AI](#52-munito-ai)（Free 档 DeepSeek-V4.1-Flash-1214 每日 1,000,000 tokens，需手机验证）、[Regolo.ai](#57-regoloai-欧盟托管推理)（30 天试用：每日 100 万 tokens，全部 Core Chat 模型）、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)（Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80）、[Typhoon](#61-typhoon-opentyphoon)（research showcase 免费：文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM）、[Qoder](#76-qoder-agentic-coding-platform--国际版)（Free 档限量使用基础模型；符合资格的新用户可试用 Pro 14 天，含 300 Credits）、[腾讯云 WorkBuddy Code](#77-腾讯云-workbuddy-code-原-codebuddy)（国内每月 500 积分；国际每月 100 基础积分、手动签到 25/日；限时加码另计）、[Trae](#78-trae-字节跳动-ai-ide--中国版为主)（国内每月登录领 500 积分、新号 1,000 一次性；国际 Free 一次性 AI 用量 + 每月 5,000 次补全）、[通义灵码 / Qoder CN](#79-通义灵码--qoder-cn-阿里云)（Qoder CN 免费基础模型（限量）、14 天体验 300 Credits；旧社区版另有存量规则）、[文心快码 Comate](#80-文心快码-comate-百度智能云)（个人标准版长期免费：智能补全免费 + 首次赠 5000 积分（7天有效））、[GitHub Copilot Free](#81-github-copilot-free)（Free 每月 2,000 次补全，有限 AI Credits 与 Agent；仅 Auto 自动选模型）、[Kiro](#82-kiro-aws-背景-agentic-ide)（Kiro Free 每月 50 Credits；首次升级 Pro 另有试用权益）、[Zed](#83-zed-编辑器--ai-托管额度)（Personal 档 $0 forever：仅编辑器免费，自带 Key / 外接 Agent 不限次；托管模型与编辑预测需 Pro（试用 14 天含 $5））、[Arcade](#84-arcade-agent-工具调用层)（Free $0/月：每月 2,000 次 tool calls（Agent 工具层，非模型 token））、[CrewAI](#85-crewai-多-agent-编排)（Basic 免费：每月 50 次 workflow executions（编排执行次数，模型 token 另算））、[Dify](#86-dify-云版-sandbox)（Dify Cloud Sandbox 免费：基础模型 200 AI credits 一次性额度、每月 500 次应用运行，另含 5 Apps、50 个知识库文档及 50 MB 向量存储。）、[Nango](#87-nango-第三方集成--api-连接)（Free 档每月 10 小时集成计算、10 GB 数据传输、10k 次工具调用、20k 个 webhook、20k 次代理请求；另有 10 个连接）、[v0 by Vercel](#89-v0-by-vercel-生成式前端)（新用户一次性 $5；存量 Free $5/月，每日最多 7 条消息）。
- **免费体验旗舰通用模型**：[通义千问](#2-通义千问-阿里云)（北京地域部分模型各有独立免费额度，通常为 100 万 Token、有效期通常 90 天；其他地域不适用。）、[文心 ERNIE](#9-文心-ernie-百度千帆)（17 个模型各 100 万 / 3 个月 + 20 元券）、[Google Gemini](#29-google-gemini-google-ai-studio)（AI Studio：Gemini 3.x Flash 免费层）。
- **超长上下文（约 1M tokens）**：[科大讯飞星火](#11-科大讯飞星火-spark-api)（Spark-X2.5-1.7B 标免费，Spark-X2.6-4B 标限时免费；按产品页面领取）、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)（Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80）。
- **图像 / 视频生成**：[智谱 GLM](#3-智谱-glm)（GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准）、[Stability AI](#44-stability-ai)（新号 25 积分；开源权重年营收 < $100 万免费）。
- **Embedding / Rerank / OCR / 语音**：[小米 MiMo](#7-小米-mimo)（中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。）、[硅基流动](#14-硅基流动-siliconflow)（bge/OCR/画图等指定模型 0 元调用）、[云知声 Token Hub](#17-云知声-token-hub)（U Plan Free：每周 2,500 积分、每 5 小时 500 积分；套餐有效期与再次领取以账户为准）、[Jina AI](#46-jina-ai-reader--embeddings--reranker)（Reader 网页转 Markdown 免 Key 限速可用；人工官网创建 Key 符合条件另赠一次性 1,000 万 tokens）、[无问芯穹 Infini AI](#62-无问芯穹-infini-ai-genstudio)（网页体验与指定嵌入/重排接口当前暂不计费，常规推理 API 按量付费）、[Zilliz Cloud](#75-zilliz-cloud-托管-milvus-向量库)（Free Cluster：5GB 存储 + 2.5M vCU/月 + 5 collections（每组织 1 个））。
- **自建私有端点 / 跑任意开源模型**：[Fireworks AI](#41-fireworks-ai)（Inkling 2 Small 与 GLM-5.3-Flash 训练限免至 2027-01-07）、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)（Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80）、[Modal](#69-modal-serverless-ai-云平台)（$30 / 月免费算力，按月重置）、[Modular](#70-modular-原-bentocloudbentoml)（新组织免卡获 Free credits；额度与续期未公布，社区版可免费自托管）、[Lightning AI](#73-lightning-ai-gpu-云--studio)（Free 档含 1 个免费 CPU Studio（每 4 小时需重启）；GPU 促销额度资格待核）、[Kernel](#74-kernel-托管云浏览器)（free $0/月：每月 $5 用量额度 + 5 并发云浏览器、1 天 session replay（免绑卡））。
- **邀请返利 / 拉新奖励**：[智谱 GLM](#3-智谱-glm)（GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准）、[小米 MiMo](#7-小米-mimo)（中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。）。
- **学生 / 高校师生扶持**：[智谱 GLM](#3-智谱-glm)（GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准）。
- **大额云厂商体验金（海外需绑卡，国内需实名）**：[中国电信](#22-中国电信-天翼云--息壤智算)（星辰 TokenHub 部分模型一次性免费量包，具体以控制台为准）、[Parallel Web API](#59-parallel-web-api-数据--搜索-api)（Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80）、[Amazon Bedrock](#63-amazon-bedrock-aws-free-tier)（新 AWS Free Plan $100，完成任务最多合计 $200 / 6 个月；部分账号需付款方式）、[Azure OpenAI / Azure AI Foundry](#64-azure-openai--azure-ai-foundry)（$200 / 30 天（需信用卡或身份验证））、[Oracle OCI Generative AI](#66-oracle-oci-generative-ai)（$300 / 30 天 + Always Free（需信用卡验证））、[DigitalOcean Inference Engine](#71-digitalocean-inference-engine)（$5 / 90 天通用试用金（非 LLM 免费层，需绑卡））、[Akamai Cloud](#72-akamai-cloud-原-linode)（新客 $100 云抵扣额度 / 60 天（需绑卡））。

### 4. 防扣费清单（白嫖最容易翻车的地方）

1. [通义千问](#2-通义千问-阿里云)：须使用北京地域接入地址和 API Key；开启「免费额度用尽即停」以防额度耗尽后按量计费。
2. [智谱 GLM](#3-智谱-glm)：0 元只限 4.x 代，GLM-5.4 与 5.3 系列按量计费；此前官方公示的新用户赠额以控制台实际发放为准。
3. [Kimi](#4-kimi-月之暗面)：代金券需先完成首次充值才能领取，等于先付费后得券；另外非流式请求服务端超时 900 秒，超时后仍按实际资源消耗计费，建议设置 stream = true。
4. [火山引擎](#6-火山引擎-火山方舟--豆包)：在控制台开启「安心体验模式」，超限即停，避免自动扣费。
5. [小米 MiMo](#7-小米-mimo)：语言模型按量计费（v2.6-pro ¥3/¥6 每百万 tokens），免费只覆盖 TTS 与缓存写入且官方标注「限时」；注册赠金 40 天过期、不可抵 Token Plan 订阅。
6. [腾讯混元](#8-腾讯混元-tokenhub)：未开通后付费时额度用尽停止调用；勿将主账号共享额度视为逐模型独立赠额。
7. [商汤 日日新](#10-商汤-日日新-sensenova)：只有公测期免费（官方原话「当前额度和活动规则属于公测期权益」）；按积分计量、5 小时 + 周双层窗口；**非 SenseNova 自研模型（DeepSeek / GLM / Kimi）容易 429**，先退避重试或改用 `sensenova-6.8-flash`。
8. [科大讯飞星火](#11-科大讯飞星火-spark-api)：Spark-X2.6-4B 为限时免费，调用前确认免费额度状态
9. [讯飞星辰](#12-讯飞星辰)：本次活动页未再列 10 亿 Tokens 注册免费额度，不将付费尝鲜包或 AStudio 积分视为 MaaS 免费 API；已领权益以控制台为准。
10. [蚂蚁数科 Ling](#15-蚂蚁数科-ling)：只用对应套餐专属 Key；通用按量计费 Key 不抵扣套餐。另一个以 Prompt 计量的 Token Plan 免费版新客开通资格仍待核。
11. [StreamLake](#16-streamlake-快手万擎)：免费额度**分批发放**（初识/探索/首金礼包）、**仅限基础模型推理**、**不可抵扣 Batch 批量推理**，具体额度以活动说明为准 ——「Air 永久免费」与「Pro 送 2000 万 tokens/30 天」均无官方依据，不予采信。
12. [云知声 Token Hub](#17-云知声-token-hub)：仅套餐专属 Key 在有效期内可用；Free 再次领取资格与具体周期待核，不按无限续期推荐。
13. [复旦 MOSS](#19-复旦-moss-mosi)：MOSS-MOVA-1.1 480p ¥0.05/秒、768p ¥0.10/秒；MOSS-VL-Realtime-1.0 计划 2027-01-04 下线。
14. [七牛云 Conatus](#20-七牛云-conatus)：Conatus 活动截至 2027-01-31 23:59 北京时间，单笔充值大于 100 元才可提升至每日 10 亿 Token，活动结束后停止调用。
15. [PPIO 派欧云](#21-ppio-派欧云-分布式大模型算力)：未实名认证用户有请求频率限制；注册页通用金额不证明渠道券实际到账。
16. [ModelScope 魔搭社区](#25-modelscope-魔搭社区)：魔粒是按次消耗的积分、每日登录奖励当日有效不累计；必须绑阿里云账号并实名（否则 401），勿按「每天 2000 次」旧口径排期
17. [xAI Grok](#30-xai-grok)：原 Cursor 已并入 Grok Build；工具订阅与开发者 API 计费分开核对。
18. [Mistral AI](#31-mistral-ai)：Labs 实验模型与 Moderation 2 可标零价，创建和使用 API Key 仍需开通计费。
19. [Groq Cloud](#32-groq-cloud-lpu-推理)：旧 Llama-3.1-8b / 3.3-70b 已转 Enterprise 付费，勿按旧清单调用。
20. [Hugging Face](#33-hugging-face-inference-providers)：免费账号已无免费调用额度，需购买 Credits 或升级 PRO 会员
21. [OpenRouter](#34-openrouter-模型统一网关)：只用 `openrouter/free` 或目录中的 `:free` 模型。自行配置付费模型作为回退时，命中后按该模型计费。 使用付费插件等辅助服务也可能计费。
22. [Cloudflare Workers AI](#35-cloudflare-workers-ai)：Workers Free 用尽当日额度后会拒绝请求。Workers Paid 超出每日免费额度后按 $0.011 / 1,000 Neurons 计费。
23. [Cohere](#36-cohere)：Trial Key 明确仅限非商业用途，商用需升级付费套餐。
24. [NVIDIA NIM](#37-nvidia-nim-api-catalog)：免费接口面向开发评估，不可用于生产环境。
25. [Fireworks AI](#41-fireworks-ai)：训练限时免费（截止 2027-01-07），推理调用另行计费。
26. [Jina AI](#46-jina-ai-reader--embeddings--reranker)：赠额限非商用；dashboard、机器人、脚本、AI Agent 创建或超过当日免费 Key 名额均无赠额。
27. [Morph Labs](#47-morph-labs)：按量预付费，余额扣到 $0 时请求会暂停；若不希望被提前扣款，注意别开启 Auto-reload 自动充值。
28. [Relace](#48-relace)：没有免费额度兜底，调用即产生 token 费用，务必先设预算与用量告警。
29. [Munito AI](#52-munito-ai)：输入、缓存读取、输出均计入每日上限；免费请求使用闲置容量，禁止将旧模型别名重复计入额度。
30. [Regolo.ai](#57-regoloai-欧盟托管推理)：30 天后不订阅即无法按试用条件调用；试用档带更严限速与 fair usage throttling
31. [Novita AI](#58-novita-ai)：历史上线价不作为当前免费用量，调用前先核对模型目录。
32. [Parallel Web API](#59-parallel-web-api-数据--搜索-api)：月度额度月底清零；超额按标准费率扣卡
33. [Typhoon](#61-typhoon-opentyphoon)：beta 服务无正式支持或 SLA；官方收集调用数据用于改进模型与 API，敏感内容先核对隐私条款
34. [无问芯穹 Infini AI](#62-无问芯穹-infini-ai-genstudio)：免费的是**嵌入 / 重排接口**与**网页体验**；GenStudio **API 推理不设试用额度**、按量付费（官方计费文档已明确），「注册送 200 万 token」是旧说法，不予采信。
35. [Baseten](#68-baseten)：试用额度**金额未公开**，以注册后控制台显示为准；Startup Program（最高 $25,000 算力 + $2,500 Model APIs）需申请审核，非注册即得。
36. [Akamai Cloud](#72-akamai-cloud-原-linode)：超额计入绑卡账单；GPU 套餐与 Marketplace 不参与；窗口结束后仍在运行的服务照标准价扣费
37. [Lightning AI](#73-lightning-ai-gpu-云--studio)：公开常设 CPU 免费，促销 credits 金额和续期待核，不算常设模型 API。
38. [Kernel](#74-kernel-托管云浏览器)：浏览器按 $0.0000166667/GB-sec 计费（闲置不计费），$5 用尽即产生费用；免费代理额度有限
39. [Zilliz Cloud](#75-zilliz-cloud-托管-milvus-向量库)：vCU 是计算单元，向量检索密集时消耗快；Dedicated 档另算
40. [Qoder](#76-qoder-agentic-coding-platform--国际版)：自 2026-11-19 起 Free 用户不再享有每日 100 Credits 领取资格（仅 Pro 试用期或付费订阅可用）；已领 Credits 30 天有效且跨日结转
41. [腾讯云 WorkBuddy Code](#77-腾讯云-workbuddy-code-原-codebuddy)：新签到替代旧30每日活跃奖励；实际可选模型和临时增强以当期规则为准。
42. [通义灵码 / Qoder CN](#79-通义灵码--qoder-cn-阿里云)：已并入 Qoder CN 品牌（原通义灵码）；VSC 插件停止演进，团队版覆盖范围与个人版不同
43. [文心快码 Comate](#80-文心快码-comate-百度智能云)：首次赠送的 5000 积分仅 7 天有效；个人版额度体系已由代金券调整为积分制
44. [GitHub Copilot Free](#81-github-copilot-free)：无需信用卡；已验证学生可使用 Student plan，教师及热门开源维护者可申请免费 Copilot Pro
45. [Kiro](#82-kiro-aws-背景-agentic-ide)：MiniMax M2.1 可用；Kimi K3 从 Pro 起可用。部分模型受地区与速率限制
46. [Zed](#83-zed-编辑器--ai-托管额度)：免费档不含任何托管额度；用内置模型会走到 Pro（$10/月含 $5 tokens，超出按 list price +10%），建议先设 spending cap 防止试用结束后自动扣费
47. [Dify](#86-dify-云版-sandbox)：200 AI credits 是一次性额度；每月 500 次应用运行与 credits 是不同额度，用完 credits 后使用自己的 API Key 将按提供商费率计费。
48. [Nango](#87-nango-第三方集成--api-连接)：Free 档额度每月重置且为硬上限；超出需升级，Pay-as-you-go 从首个用量开始计费。Startup Program 需申请。
49. [Portkey](#88-portkey-prisma-airs-ai-gateway)：免费用量属于网关；上游模型由供应商单独计费。
50. [v0 by Vercel](#89-v0-by-vercel-生成式前端)：7 条是上限非额度保证；余额用完暂停，存量月额不可当作新用户周期权益。
51. 所有绑卡平台（见第 2 节名单）注册后立刻设置 **Budget 预算与用量告警**，记下赠金到期日，到期前关停资源、删除计费实例。
52. 使用免费层跑批量任务前，先核对请求频率与额度上限。
53. 站外遇到的第三方聚合中转（非官方转售平台）存在跑路风险，只放低敏测试流量，不要充大额余额。

### 5. 限时 / 易变信息（最容易过期，看到请先核对官方页）

- [DeepSeek](#1-deepseek-深度求索)：语音 API 限时 5 折：语音合成（TTS）1.5 元/万字符（刊例 3 元）、语音识别（ASR）0.39 元/小时音频（刊例 0.78 元）
- [火山引擎](#6-火山引擎-火山方舟--豆包)：Small/Medium 前两个月 2.5 折普惠活动（截止 2027-03-31）：Small ¥9.9/月、Medium ¥49.9/月，每账号最多两个月且名额有限
- [小米 MiMo](#7-小米-mimo)：另有 MiMo Claw 限时特惠 ¥14.9 / 月
- [商汤 日日新](#10-商汤-日日新-sensenova)：Token Plan 公测期免费（¥0/月，限时放量）：通用积分池滚动 5 小时 120,000 积分 + 每周 1,200,000 积分
- [科大讯飞星火](#11-科大讯飞星火-spark-api)：Spark-X2.5-1.7B 标明“免费”，Spark-X2.6-4B 标明“限时免费”，产品页支持“免费领取”
- [讯飞星辰](#12-讯飞星辰)：原注册免费权益的领取资格、截止日及已发额度有效期均待核
- [硅基流动](#14-硅基流动-siliconflow)：已获得的推荐官活动代金券自获得日起 180 天有效，领取截止日不等于券失效日
- [蚂蚁数科 Ling](#15-蚂蚁数科-ling)：lingsante-3.1-flash —— 限时免费（截至北京时间 2027-01-04 10:00，随后按量计费）
- [云知声 Token Hub](#17-云知声-token-hub)：页面顶部横幅标注：U Plan 正式上线，Free 档免费领，套餐升级限时 7 折，低至 41.3 元/月
- [摩尔线程 MUSA Coding Plan](#18-摩尔线程-musa-coding-plan)：Free Trial 即左栏 30 天免费试用（每日限量 100 名），无独立注册赠金

### 6. 免费额度用完之后

国内厂商的包月「编程套餐」（火山方舟 Coding Plan、智谱 GLM 套餐等）价格与档位调整频繁，本仓库不转抄未经官方页面核实的价格数字——请从下方对应厂商表格的「官方直达」进入定价页查看现行档位。挑选时重点对比三点：

1. **计费方式**：按请求次数（低频友好）还是按 token（长上下文 / 重度使用友好）；
2. **限速与并发**：套餐是否仍保留 RPM 上限，Batch / 夜间折扣是否可用；
3. **工具兼容**：是否支持你在用的 IDE / Agent 与 OpenAI 兼容端点。

<a id="一键接入"></a>

### 7. 常见免费 API · OpenAI 兼容端点与申请直达（一键接入）

> 适用于 NextChat、Cherry Studio、Chatbox、Dify、Cursor、Cline 等几乎所有支持自定义 OpenAI 格式的客户端：

| 平台名称 | 免费额度简述 | API Key 申请直达 | OpenAI 兼容 Base URL | 推荐填写的免费模型名称 |
|---|---|---|---|---|
| **通义千问** | 北京地区按量额度；千问 AI 平台与原百炼的 API Key 及地址不可假定互通 | [千问 AI 平台工作台](https://platform.qianwenai.com/home) | `https://cn-beijing.maas.qianwenaiapi.com/compatible-mode/v1` | qwen4-max, qwen3.7-plus, qwen3.8-flash |
| **智谱 GLM** | 4.x 代 Flash 0 元（5.x 旗舰付费） | [控制台申请](https://bigmodel.cn/usercenter/apikeys) | `https://open.bigmodel.cn/api/paas/v4` | `glm-4.7-flash`, `glm-4-flash-250414`, `glm-4v-flash` |
| **Kimi** | 国内用户首次充值后领取 15 元券（可抵扣 K3/K3.1 Pro） | [控制台申请](https://platform.kimi.com/console/api-keys) | `https://api.moonshot.cn/v1` | `kimi-k3.2-flash`, `kimi-k3.1-pro`, `kimi-k3`, `kimi-k2.7-code`, `kimi-k2.6` |
| **MiniMax** | 按量付费 API Key 与 M Plan 订阅 Key 不通用 | [接口密钥或 M Plan 订阅 Key](https://platform.minimax.cn/console/access?tab=api-keys) | `https://api.minimax.cn/v1` | MiniMax-M4, MiniMax-M3.1-Flash, DeepSeek-Flash |
| **小米 MiMo** | TTS 系列限时免费；语言模型按量计费 | [控制台申请](https://platform.xiaomimimo.com/#/console/api-keys) | `https://api.xiaomimimo.com/v1` | `mimo-v2.6-pro`, `mimo-v2.6-flash`, `mimo-v2.5-tts` |
| **文心 ERNIE** | 17 个模型各 100 万 / 3 个月 | [控制台申请](https://console.bce.baidu.com/qianfan/overview) | `https://qianfan.baidubce.com/v2` | `ERNIE-4.5-Turbo-128K`, `DeepSeek-V3.1-250821`, `Qwen3-Coder-30B-A3B-Instruct` |
| **硅基流动** | 指定免费模型可直接调用 | [控制台申请](https://cloud.siliconflow.cn/account/ak) | `https://api.siliconflow.cn/v1` | `THUDM/GLM-Z1-9B-0414`, `PaddlePaddle/PaddleOCR-VL-1.5`, `BAAI/bge-m3`, `Kolors` |
| **蚂蚁数科 Ling** | 新客 ¥0 领取 1,000 Credits（一次性） | [控制台获取对应套餐 API Key](https://maas.antdigital.com/dt-maas-docs/console/api-key) | `https://maas-api.antdigital.com/v1` | `ling-3.2-air`, `qwen3.7-plus`, `deepseek-v4.1-flash-1017`（以对应套餐可用模型为准） |
| **复旦 MOSS** | Nex-N2.6 为多模态语言模型，采用标准价格按 Token 计费 | [控制台创建](https://platform.moss.cn/app/api-keys/) | `https://api.moss.cn/v1` | `nex-n2.6`, `nex-n2.6-2026-11-05` |
| **七牛云 Conatus** | 独立 Nemotron 免费非生产评估端点，额度以平台配置为准 | [七牛云 API Key](https://portal.qiniu.com/) | `https://api.qnaigc.com/v1` | nvidia/nemotron-3-ultra-550b-a55b0-free |
| **ModelScope 魔搭社区** | OpenAI 兼容（API-Inference 共享池） | [ModelScope SDK 令牌](https://modelscope.cn/my/myaccesstoken) | `https://api-inference.modelscope.cn/v1` | ['Qwen/Qwen3.5-35B-A3B', 'Qwen/Qwen2.5-Coder-32B-Instruct'] |
| **Google Gemini** | 免绑卡；RPD 在太平洋时间午夜重置（12 月北京时间 16:00） | [AI Studio 申请](https://aistudio.google.com/apikey) | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash-lite`, `gemini-3.8-flash` |
| **Groq Cloud** | 10 RPM / 100 RPD 高速推理（免绑卡） | [控制台申请](https://console.groq.com/keys) | `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` |
| **OpenRouter** | 免费档 20 RPM / 50 RPD（未购满 $10 额度） | [控制台申请](https://openrouter.ai/keys) | `https://openrouter.ai/api/v1` | `openrouter/free`，或从目录选带 `:free` 后缀的模型 |
| **Munito AI** | OpenAI 与 Anthropic 兼容；Free 档有模型限制 | [Munito API Key](https://console.munito.ai/) | `https://api.munito.ai/inference/v1` | ['deepseek-ai/deepseek-v4.1-flash-1214'] |
| **InceptionLabs** | 新号 1 亿 free tokens，免信用卡 | [Dashboard 申请](https://platform.inceptionlabs.ai/dashboard/api-keys) | `https://api.inceptionlabs.ai/v1` | `mercury-3` |
| **Regolo.ai** | 30 天试用：每日 100 万 tokens（免绑卡） | [官网注册开通](https://regolo.ai/) | `https://api.regolo.ai/v1` | glm5.2、qwen3.8-27b、qwen3.5-122b、qwen3.5-9b、mistral-small-4-119b、gemma4-31b、apertus-70b 等（价表 Subscription 列标 Included） |
| **Typhoon** | research showcase 免费，文本 5 RPS / 200 RPM | [Typhoon Playground](https://playground.opentyphoon.ai/) | `https://api.opentyphoon.ai/v1` | ['typhoon-v2.5-30b-a3b-instruct', 'typhoon-v2.1-12b-instruct'] |
| **Modular** | Free credits 可用于共享文本推理端点 | [Modular API Key](https://console.modular.com/) | `https://api.modular.com/v1` | ['MiniMaxAI/MiniMax-M3.1-Flash'] |

<!-- LLM-GUIDE:END -->

<a id="订阅与在线浏览"></a>

## 📡 在线浏览与 RSS 订阅

不想在长文档里翻找，直接打开 **[在线情报台](https://free-llm-intel.aishort.top/)**（支持浅色与深色主题、关键词检索与快捷键 `/`）：

| 需求 | 直达入口 | 说明 |
|---|---|---|
| 筛选全部厂商免费额度并复制端点 | [免费额度与活动](https://free-llm-intel.aishort.top/?tab=quotas) | 支持按分区、有免费额度、免绑卡、长期或周期重置、OpenAI 兼容筛选，并可展开避坑提示 |
| 读各厂商最新动态与双语全文 | [厂商动态](https://free-llm-intel.aishort.top/) | 手机点「筛选」，桌面点「厂商与关注」选择厂商。关注后可切换「只看关注」或导出 OPML。手机的「显示公告和案例」也在「筛选」里。点文章旁的 **中 / EN** 链接可打开或分享对应语言的全文 |
| 按周 / 按月看重要内容 | [周报 / 月报](https://free-llm-intel.aishort.top/digest.html) ｜ [周报 RSS](https://free-llm-intel.aishort.top/feeds/llm-weekly.xml) ｜ [月报 RSS](https://free-llm-intel.aishort.top/feeds/llm-monthly.xml) | 周报每周一出上一周、月报次月 1 日出上个月，历史永久保留；收口额度变化、第一方原厂模型发布与 AI/Agent 策展精选，页面可直接复制 Markdown 对外发布 |
| 跟踪费用规则和模型接口 | [额度与接入](https://free-llm-intel.aishort.top/?tab=changes) ｜ [变化流 RSS](https://free-llm-intel.aishort.top/feeds/llm-intel-changes.xml) | 优先看事实摘要，展开完整历史记录；独立 RSS 不与新闻混流 |
| RSS 阅读器订阅精选资讯 | [导入 OPML](llm-news-feeds.opml) ｜ [全厂商精选资讯（中文）](https://free-llm-intel.aishort.top/feeds/llm-news-all.xml) ｜ [英文镜像](https://free-llm-intel.aishort.top/feeds/llm-news-all.en.xml) | 关注多个厂商可按精选或完整动态导出个人 OPML；单厂商完整源地址：`https://free-llm-intel.aishort.top/feeds/llm-news-<厂商id>.xml`（英文加 `.en.xml`）；博文明细见 [`llm-news-feeds.md`](llm-news-feeds.md) |

<!-- LLM-INTEL:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->

> 实时追踪国内外大语言模型（LLM）厂商官方公开的**免费 API 额度**、**永久免费模型**与**限时活动调用**情报。
> 本区块由 `crawler_llm_intel.py` 在**每次运行时**实时巡检官方页面生成（非人工编辑、非服务端持续监控），最近一次巡检：**2027-01-02 13:23:01**；本地手动运行与 GitHub Actions 定时刷新的方法见文首「快速开始 / 更新机制」。
>
> 💡 **核心特性**：覆盖 **89 家厂商**（深度抓取 **213 个情报页 + 53 个动态页**）；海外一手情报自动汉化（品牌与型号名保留原文）；自动过滤页面抓取状态噪点，直接展示具体额度（Tokens/代金券/免费层）、可用模型、有效期与限制条件。
> 📡 **博客动态订阅**：各厂商官方技术博客与更新日志单独维护至 [`llm-news-feeds.md`](llm-news-feeds.md)（共 36 个厂商），可导入 [`llm-news-feeds.opml`](llm-news-feeds.opml) 至 RSS 阅读器跟踪官方动态。
> 📡 **自建 RSS**（官方没有原生订阅源的厂商也能订）：[网页浏览 / 一键订阅](https://free-llm-intel.aishort.top/) ｜ [全厂商精选资讯（中文）](https://free-llm-intel.aishort.top/feeds/llm-news-all.xml) ｜ [全厂商精选资讯（英文）](https://free-llm-intel.aishort.top/feeds/llm-news-all.en.xml) ｜ 单厂商源 `https://free-llm-intel.aishort.top/feeds/llm-news-{vendor_id}.xml`（英文加 `.en.xml`）。精选资讯排除常规服务公告与企业动态；精选资讯与单厂商完整动态都带 `<content:encoded>` 全文（正文来自 `docs/articles/`），阅读器里就地读完；feed 正文顶部也带在线阅读（中 / EN）链接；浏览页每条都有独立的中 / EN 深链（单语条目只给存在的一版，`?read=` 可分享），点开即就地读对应语言正文；中英两版按语言偏好**二选一**订阅（同订会看到重复条目，`guid` 已用 `?li=1` 区分）。
> 🛰 **额度变化订阅**（新活动 / 额度调整，前值 → 后值）：[llm-intel-changes.xml](https://free-llm-intel.aishort.top/feeds/llm-intel-changes.xml)
> 🗓 **周报 / 月报**：按 ISO 周与自然月收口额度变化、第一方原厂模型发布与策展精选，每期带中英全文阅读链接，可复制 Markdown 外发：[往期周报 / 月报](https://free-llm-intel.aishort.top/digest.html) ｜ [周报 RSS](https://free-llm-intel.aishort.top/feeds/llm-weekly.xml) ｜ [月报 RSS](https://free-llm-intel.aishort.top/feeds/llm-monthly.xml)

---

## Part 1：国内主流大语言模型（免费额度与接入指南）

> 以下平台面向开发者与个人用户，注册/认证后可获得**实实在在的免费额度**或**永久免费调用模型**。

---

### 1. DeepSeek (深度求索)

| 字段 | 详情 |
|------|------|
| **平台名称** | [DeepSeek (深度求索)](https://www.deepseek.com/) |
| **免费模型与额度** | • **无免费模型层**，全量模型按量计费：`deepseek-flash`（DeepSeek-V4.1-Flash-1214，支持图像理解与思考模式）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813）；上下文 1M（最大输出 384K）<br>• 峰谷定价（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8 高峰/4 空闲、缓存命中输入 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中输入 0.30/0.15<br>• 旧模型名 `deepseek-v4-flash`、`deepseek-v4-flash-vision-exp` 仍可调用，但对应模型已下线，请求由 DeepSeek-V4.1-Flash-1214 提供服务并按 Flash 计费 |
| **注册福利 / 账户赠送** | **无公开赠送政策**：现行官方定价页与更新日志均无新用户赠送 token 政策（历史“500 万 tokens/30 天”无法复核，不予采信）；账户扣费顺序中存在“赠送余额”项，实际以注册后账户到账为准 |
| **额度有效期** | 以账户内余额标注为准 |
| **前置条件 / 限制** | 注册平台账号；按量计费，并发限制随账户充值等级（Tier）提升 |
| **邀请 / 特惠活动** | 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8.0/4.0、缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中 0.30/0.15。**周边 API 计费**：Search API（文字）与 Fetch API 每 1,000 次成功请求 5 元（自 2026 年 11 月 18 日起调用模型触发的服务端搜索与网页抓取工具本身不再计费，结果按模型 Token 用量计费）；文件解析与 OCR 每 1,000 页 1.5 元；**语音 API 限时 5 折**：语音合成（TTS）1.5 元/万字符（刊例 3 元）、语音识别（ASR）0.39 元/小时音频（刊例 0.78 元）。费用优先扣减赠送余额。 |
| **实时巡检证据** | • 当充值余额与赠送余额同时存在时，优先扣减赠送余额。<br>• (3) 更多并发限制细节，请参考限速与隔离。 |
| **官方直达** | [定价文档（人民币峰谷价）](https://api-docs.deepseek.com/zh-cn/quick_start/pricing) ｜ [API Key 管理](https://platform.deepseek.com/api_keys) ｜ [更新日志](https://api-docs.deepseek.com/zh-cn/updates/) ｜ [API 平台](https://platform.deepseek.com/) |
| **特别说明** | V3/R1 时代价格（缓存 0.5 元、输出 8 元）已作废；官方无 RSS，更新见 updates 页。 |

### 2. 通义千问 (阿里云)

| 字段 | 详情 |
|------|------|
| **平台名称** | [通义千问 (阿里云)](https://platform.qianwenai.com/home) |
| **免费模型与额度** | • Qwen4-Max 官方确认北京按量付费免费额度 100 万 Token；其他符合条件的模型通常各有独立 100 万 Token、90 天额度，以工作台为准。快照与主版本额度独立，仅抵扣实时推理。<br>• `qwen-max`、`qwen3.7-max`、`qwen-plus` 等已下架免费额度的模型 —— 新用户**不再获得**该模型免费额度，已发放给老用户的额度仍可继续使用至到期或耗尽，具体以权益页面显示为准 |
| **注册福利 / 账户赠送** | 新用户完成实名认证并首次开通千问AI平台后，仅北京地域的部分模型会自动获得独立免费额度；其他地域调用按目标地域价格计费。 |
| **额度有效期** | **90 天**（开通时已有模型自账号开通起算；新上线模型自发布起算） |
| **前置条件 / 限制** | 新用户需先完成实名认证才能开通千问AI平台并获得免费额度；此前已开通但未完成实名认证的用户可继续使用已有免费额度 |
| **免费层限制 / 注意事项** | • **额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数<br>• **快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度<br>• **适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部署<br>• **扣费风险**：免费额度用尽即停（安心模式）在开通千问AI平台后默认关闭，需自行前往权益页面开启以防超额按量扣费<br>• **Key 类型限制**：Token Plan 专属 API Key 不消耗免费额度，用它调用模型会直接消耗 Token Plan 的 Credits 额度，也不会转为按量付费；如需使用免费额度，请改用 API Keys 页面按量付费区域中的 API Key<br>• 千问 AI 平台与原阿里云百炼分别遵照各自地域、Key 与接口文档；不可把新平台免费权益直接套到旧端点。 |
| **邀请 / 特惠活动** | 阿里云云大使是独立的付费推广计划，并非千问 AI 平台注册赠额；其他福利须有对应产品的官方条款。 |
| **邀请 / 拉新奖励** | 阿里云云大使按符合条件的付费产品返佣，2026 年 5 月起不再按等级确定返利；具体产品与比例见每月官方规则。不能将其认作千问 AI 平台免费额度。 |
| **实时巡检证据** | • 免费额度的有效期通常为 90 天，但两类额度的起算时间不同：<br>• 支持免费试用的模型各有独立的免费额度（通常为 100 万 Token），不能跨模型合并或转移使用。<br>• qwen4-max-preview 已于 2026 年 11 月 25 日 10:00（UTC+8）下线。原模型 ID 仍可调用，请求自动路由至 qwen4-max，Credits 抵扣和用量统计均按 qwen4-max 计算；预览期的限… |
| **官方直达** | [阿里云云大使返佣规则（非千问免费额度）](https://help.aliyun.com/zh/document_detail/125318.html) ｜ [免费额度官方文档](https://help.aliyun.com/zh/model-studio/new-free-quota) ｜ [API Key 申请直达](https://bailian.console.aliyun.com/?apiKey=1) ｜ [模型服务控制台](https://bailian.console.aliyun.com/) ｜ [千问 AI 平台（开发者工作台）](https://platform.qianwenai.com/home) ｜ [千问 AI 平台地域与接入地址](https://platform.qianwenai.com/docs/developer-guides/getting-started/regions) ｜ [千问 AI 平台免费额度](https://platform.qianwenai.com/docs/resources/free-quota) ｜ [千问 AI 平台最新模型](https://platform.qianwenai.com/docs/developer-guides/getting-started/latest-model) |
| **特别说明** | 账户欠费时，只有产生欠费的服务会被停止（即使该服务仍有免费额度也无法调用），其他服务不受影响；工作台显示的免费额度数据存在分钟级延迟。 千问 AI 平台新端点按地域区分，原百炼 DashScope 文档仍独立有效；不要直接替换旧密钥/地址。 |

### 3. 智谱 GLM

| 字段 | 详情 |
|------|------|
| **平台名称** | [智谱 GLM](https://bigmodel.cn/) |
| **免费模型与额度** | • **免费的是 4.x 代 Flash，不含 5.x 新旗舰**：`glm-4.7-flash`（30B 级、200K 上下文、Agentic Coding 强化；GLM-4.5-Flash 下线后自动路由至此）、`glm-4-flash-250414`（智谱首个免费大模型 API）、`glm-z1-flash`（推理）—— 0 元<br>• 视觉（4.x 代）：`glm-4v-flash`（首个免费图像理解模型）、`glm-4.6v-flash`、`glm-4.1v-thinking-flash` —— 0 元<br>• 多模态生成：`CogView-3-Flash`（图像）、`CogVideoX-Flash`（视频）—— 0 元<br>• **当前旗舰 `glm-5.3-flash`（1M 上下文、原生多模态）是付费模型**，定价为 GLM-5.3 的 1/10，免费层不覆盖；`glm-5.3` / `glm-5.2` 同为付费（资源包抵扣以控制台券面为准） |
| **注册福利 / 账户赠送** | 此前官方公示新用户注册专享 2000 万 Tokens 及 120 次图像/视频资源包；当前账户实际发放待核。官方价格表的历史 4.x 模型区明确列有多个输入、输出均免费的 Flash 模型；实际可用性仍以模型目录及独立下线公告为准。 |
| **额度有效期** | 免费模型长期 0 元但**会换代**：旧版下线后请求自动路由到新版（如 GLM-4.5-Flash 2026-01-30 下线后自动路由至 GLM-4.7-Flash），旧 model id 可能失效 |
| **前置条件 / 限制** | 注册并完成实名认证 |
| **免费层限制 / 注意事项** | • **版本代差**：4.x 免费 Flash 与 5.x 付费旗舰须区分；历史价格表不能证明旧模型仍可调用，当前 GLM-5.4、5.3 系列均按量收费；赠额抵扣须以账户实际适用范围为准。<br>• **限速按模型独立设置且数值不公开**：官方速率限制文档未给统一 RPM/TPM 数值，需登录控制台「速率限制」页查看本账户额度；触发限流返回错误码 1302、平台过载返回 1305；可申请提并发<br>• **旧模型会下线**：GLM-4.5-Flash 已于 2026-01-30 下线（自动路由至 4.7-Flash）；调用方不应把免费 model id 写死，需关注官方下线公告<br>• 此前官方公示注册赠送 2000 万 Tokens 和 120 次图像/视频资源包；当前实际发放、模型范围以控制台为准。 |
| **邀请 / 特惠活动** | 活动专区公开宣传邀请好友注册认证最高可得 2 亿 Tokens 资源包，详细资格待核。GLM Coding「拼好模」是独立付费订阅优惠：受邀者首单 9 折，邀请人满 3 个有效付费好友后发放首单实付金额 10% 赠金，非无门槛免费 API。 |
| **邀请 / 拉新奖励** | 官方活动专区公开宣传邀请好友注册认证最高可得 2 亿 Tokens 资源包；个人实际发放额度、活动期限、适用模型及双方领取条件须登录查看，不再采用旧前端文案中的固定金额。 |
| **学生 / 高校扶持** | 未核实当前学生专属 API 免费额度；教育专区若有付费优惠，以实际资格与页面规则为准。 |
| **实时巡检证据** | • > | GLM-4-Voice | 语音模型 | 文本、音频 | 80 元/百万 Tokens |<br>• * **限制**：赠金**不可提现、不可转让、不可赠送**，也**不可用于要求订阅服务的退款**。<br>• 邀请好友注册认证，狂得2亿最新模型Tokens！ |
| **官方直达** | [官方主页](https://bigmodel.cn/) ｜ [官方 API 定价（包括免费模型）](https://docs.bigmodel.cn/cn/guide/start/pricing) ｜ [活动专区](https://www.bigmodel.cn/special_area) ｜ [Coding Plan 拼好模（付费订阅）](https://docs.bigmodel.cn/cn/coding-plan/credit-campaign-rules) ｜ [API Key 申请直达](https://bigmodel.cn/usercenter/apikeys) ｜ [免费模型 GLM-4.7-Flash 文档](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash) ｜ [免费模型 GLM-4V-Flash 文档](https://docs.bigmodel.cn/cn/guide/models/free/glm-4v-flash) ｜ [速率限制说明（1302/1305 错误码）](https://docs.bigmodel.cn/cn/api/rate-limit) |
| **特别说明** | GLM-5.4 最新旗舰标准价输入 8 元、输出 28 元、缓存命中 2 元/百万 tokens；5.3-Flash 标准价输入 0.8 元、输出 2.8 元、缓存命中 0.23 元/百万 tokens。注册赠额沿用此前官方公示，当前官方价表仍列出多个历史 4.x 免费模型，但价格标注不等同于实际模型可用性；实际到账与适用范围需登录确认。 |

### 4. Kimi (月之暗面)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Kimi (月之暗面)](https://www.moonshot.cn/) |
| **免费模型与额度** | • `kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型，**完成首次充值后领取的 15 元代金券可用其抵扣**；不可用于高速版 `Kimi K3.1 Pro Highspeed`<br>• `kimi-k3.2-flash`（1,048,576 tokens 上下文）—— 官方开放平台已提供原生 API 接入说明，模型推理按量付费；当前代金券适用模型清单未包含 K3.2 Flash。<br>• `kimi-k2.7-code`、`kimi-k2.6`（262,144 tokens 上下文）—— 付费模型；官方提示将于 2026 年 10 月 31 日起停止向新注册用户开放，计划 12 月底下线<br>• 旧 `moonshot-v1` 全系列与 `kimi-k2.5` 已下线 |
| **注册福利 / 账户赠送** | 国内用户完成个人或企业实名认证，并在首次充值后领取 15 元代金券；注册或认证本身不送券。 |
| **额度有效期** | 自代金券发放日起 3 个月，到期失效。 |
| **前置条件 / 限制** | 国内用户，完成实名认证并完成首次充值后领取 |
| **免费层限制 / 注意事项** | • 送的是 **15 元代金券而非免费模型**，且需**完成首次充值后领取**（不再是完成实名认证即送）<br>• 代金券可抵扣 `kimi-k3.1-pro` 与 `kimi-k3`，但**不可用于高速版 Kimi K3.1 Pro Highspeed**<br>• K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线<br>• 代金券自发放日起 3 个月有效，余额用完后从充值现金余额扣费 |
| **邀请 / 特惠活动** | 首充福利：官方问答明确：**国内用户完成首次充值后领取的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed**。 |
| **邀请 / 拉新奖励** | **邀请活动官方页不存在**：第三方情报库所指 `platform.kimi.com/docs/guide/invite-rewards` 已 308 重定向到 `/docs/get-api-key`；所称「邀请双方各得 240 元」不予采信。 |
| **实时巡检证据** | • 查看 Kimi 开放平台的充值、余额、赠送金、发票、账单和企业实名认证等账号与财务问题。<br>• 了解 Kimi 模型推理的 token 计费单位、输入输出计费方式、缓存优惠和各模型价格入口。<br>• Kimi API 开放平台提供的模型推理服务是「按量计费」模式，不提供订阅制方案，请注意与 Kimi 会员、Kimi Code 等产品区分，查看产品差异。 |
| **官方直达** | [免费测试权益（首充券规则）](https://www.kimi.com/help/kimi-api/api-free-trial) ｜ [API Key 管理直达](https://platform.kimi.com/console/api-keys) ｜ [API Key 获取指南](https://platform.kimi.com/docs/get-api-key) ｜ [账号与支付（15 元代金券说明）](https://platform.kimi.com/docs/guide/account-and-payments) ｜ [模型列表](https://platform.kimi.com/docs/models) ｜ [K3 定价](https://platform.kimi.com/docs/pricing/chat) |
| **特别说明** | 开放平台已统一至新域名 platform.kimi.com（moonshot.cn 入口均跳转至此）。 |

### 5. MiniMax (稀宇科技)

| 字段 | 详情 |
|------|------|
| **平台名称** | [MiniMax (稀宇科技)](https://www.minimax.cn/) |
| **免费模型与额度** | • **无公开免费 API 模型层**；API 按量充值或使用已付费的 M Plan 权益。<br>• M Plan 语言模型含 MiniMax-M4、MiniMax-M3.1-Flash 与 DeepSeek-Flash；MiniMax-M4-Highspeed 仅按量付费，MiniMax-M3 为历史模型。 |
| **注册福利 / 账户赠送** | **无公开注册赠金**：现行官方文档目录中无注册赠送代金券页面（历史“注册送券/90 天”说法无法复核，不予采信），以控制台实际到账为准 |
| **额度有效期** | 以账户内券面标注为准 |
| **前置条件 / 限制** | 账号注册并完成实名认证 |
| **邀请 / 特惠活动** | M Plan 四档 Go、Explore、Build、Scale，用量相对于 Go 约 1、3、12、33 倍；前三档 M4、DeepSeek V4.1 Flash、图片和视频模型仅消耗周额度，其他模型另有 5 小时额度；Scale 仅周额度。具体价格以购买页为准。 |
| **实时巡检证据** | • 赠送 10 个快速克隆音色<br>• MiniMax Code · 官方推荐<br>• 请结合有效期内的预估用量选择套餐。各套餐的调用频率限制与权益见对应套餐价格表。资源包优惠需结合实际使用模型、规格与额度利用情况比较，详见付费方式对比。 |
| **官方直达** | [API Key 申请直达](https://platform.minimax.cn/console/keys?tab=api-keys) ｜ [模型介绍文档](https://platform.minimax.cn/docs/guides/models-intro) ｜ [Token Plan 定价](https://platform.minimax.cn/docs/m-plan/intro) ｜ [官方网站](https://www.minimax.cn/) |
| **特别说明** | 大陆站官方 OpenAI SDK base_url 为 https://api.minimax.cn/v1。按量付费与 M Plan 订阅 Key 分别获取。 |

### 6. 火山引擎 (火山方舟 / 豆包)

| 字段 | 详情 |
|------|------|
| **平台名称** | [火山引擎 (火山方舟 / 豆包)](https://www.volcengine.com/product/doubao) |
| **免费模型与额度** | • **适用的豆包大语言模型** —— 安心体验模式列有 50 万 tokens 免费额度；按模型分别计算、主账号共享，是否适用以开通管理页为准。<br>• **Managed Agents（Agent 编排）** —— 赠送 **30 小时运行时长 + 500 次 web_search 工具调用，有效期 2 年** |
| **注册福利 / 账户赠送** | 适用豆包模型的安心体验模式列有 50 万 tokens 免费推理额度，按模型独立计算；实际适用模型及余额以开通管理页为准。Managed Agents 首次开通另赠 30 小时运行时长和 500 次 web_search 调用。 |
| **额度有效期** | Agent 免费额度有效期 **2 年**；文本模型以开通页展示为准 |
| **前置条件 / 限制** | 注册火山引擎账号可领取符合条件的免费试用并创建 API Key；额度耗尽后需实名认证、手动开通后续服务。 |
| **免费层限制 / 注意事项** | • 免费推理试用按模型分开，仅抵扣符合条件的在线推理；批量推理、插件、知识库和缓存存储等费用另计。安心体验模式下，官方现行说明为免费额度用尽后暂停服务，避免产生额外推理费。<br>• 仅方舟付费 Agent Plan 套餐：glm-5.3 已于 2026-12-22 10:00 停止向该模型的新用户提供服务，计划 2027-01-05 14:00 下线，建议 glm-5.4；kimi-k2.8-preview、deepseek-v4-flash 已于 2026-12-23 10:00 停止向该模型的新用户提供服务，计划 2027-01-06 14:00 下线，分别建议 kimi-k3.1-pro、deepseek-v4.1-flash（均 UTC+8）。此公告不代表普通按量 API 或安心体验模式的模型下线。<br>• 普通按量 Kimi-K3.2-Flash 在线推理缓存写入按成功写入的 token 数与有效期档位计费（5min ¥2/M token、1h ¥4/M token），不按存储时长累计；不等于新增免费额度。<br>• 付费 Agent Plan Large 及以上新增支持 doubao-seed-audio-1.5，覆盖文生音频、多模态参考生音频、音频分轨和视频翻配；不代表普遍免费 API。 |
| **邀请 / 特惠活动** | Small/Medium 前两个月 2.5 折普惠活动（截止 2027-03-31）：Small ¥9.9/月、Medium ¥49.9/月，每账号最多两个月且名额有限。连续包季 9.7 折、包年 9.5 折自动续费首个订阅周期活动（截止 2028-05-19），续费按届时规则。Agent/Coding Plan 指定模型抵扣系数优惠为付费套餐内抵扣，逐模型期限见官方活动公告。协作奖励计划的公开文档仍列授权入口与资源包机制，但旧合作期条款与现行入口并存，当前实际资格及合作期限待核。需实名、开通模型服务、关闭安心模式并明确授权推理数据用于模型优化，不作为普遍可领取免费额度。 |
| **学生 / 高校扶持** | 未核实当前高校师生专属 API 免费额度。 |
| **实时巡检证据** | • | Medium | 200元 | 49.9元 | ^^ |<br>• | |2. 模型停止对新用户提供服务：2026-12-23 10:00:00（UTC+8） | | \<br>• # Agent Plan Small & Medium 套餐限时邀请活动 |
| **官方直达** | [Agent Plan 活动及公告](https://docs.volcengine.com/docs/ark/agent-plan-personal-announcements?lang=zh) ｜ [Agent Plan Small/Medium 邀请规则](https://docs.volcengine.com/docs/ark/agent-plan-personal-small-medium-invitation?lang=zh) ｜ [Small/Medium 普惠活动](https://docs.volcengine.com/docs/ark/agent-plan-personal-universal-promotion?lang=zh) ｜ [指定模型抵扣系数折扣](https://docs.volcengine.com/docs/ark/agent-plan-personal-model-discount?lang=zh) ｜ [连续包季/包年活动](https://docs.volcengine.com/docs/ark/agent-plan-personal-annual-quarterly?lang=zh) ｜ [火山方舟产品页](https://www.volcengine.com/product/ark) ｜ [火山方舟控制台直达](https://console.volcengine.com/ark/region:cn-beijing/overview) ｜ [新用户免费推理试用](https://docs.volcengine.com/docs/ark/free-inference-quota?lang=zh) ｜ [模型服务价格](https://docs.volcengine.com/docs/ark/model-pricing?lang=zh) ｜ [安心体验模式](https://docs.volcengine.com/docs/ark/free-tokens-only-mode?lang=zh) ｜ [协作奖励计划（有数据授权条件）](https://ark.volcengine.com/region:cn-beijing/docs/collaboration-reward-program) |
| **特别说明** | 方舟（Ark）为模型接入平台，豆包为自研模型系列；支持安心体验模式防止超额扣费。已发放的 Agent Plan Small/Medium 邀请券有效至 2027-03-31。 |

### 7. 小米 MiMo

| 字段 | 详情 |
|------|------|
| **平台名称** | [小米 MiMo](https://mimo.xiaomi.com/) |
| **免费模型与额度** | • **语音合成 TTS 系列 —— 限时免费**：`mimo-v2.5-tts`、`mimo-v2.5-tts-voiceclone`（音色克隆）、`mimo-v2.5-tts-voicedesign`（音色设计）—— 官方定价页原文「限时免费」，且不消耗 Token Plan 套餐额度<br>• **缓存写入（Cache Write）—— 限时免费**（官方定价页原文）<br>• **语言模型与 ASR 均按量计费、无免费层**：`mimo-v2.6-pro` ¥0.025（缓存命中）/ ¥3.00 / ¥6.00 每百万 tokens；`mimo-v2.6-flash` ¥0.02 / ¥1.00 / ¥2.00；`mimo-v2.6-pro-ultraspeed` ¥0.25 / ¥30 / ¥60；`mimo-v2.5-asr` ¥0.5 / 小时<br>• **开源权重可自托管**：`MiMo-V2-Flash` 以 MIT 许可开源（GitHub / HuggingFace），支持 sglang 本地部署，不受 API 额度限制<br>• 网页体验：Xiaomi MiMo Studio（`aistudio.xiaomimimo.com`）可直接对话体验，无需 API Key |
| **注册福利 / 账户赠送** | 中国大陆尚未领过注册赠金的用户，注册并首次完成实名认证后自动到账 **¥5 API 体验金**。每账号限一次，自到账起 **40 天**有效，可抵扣按量计费模型 API。 |
| **额度有效期** | 注册赠金 **40 天**有效（自到账日起、先到期先扣）；TTS 系列与缓存写入为「**限时免费**」，官方未公布截止日 |
| **前置条件 / 限制** | ¥5 注册权益仅限中国大陆账号，须首次完成实名认证。仅注册不发放。充值及购买套餐按平台认证规则。 |
| **免费层限制 / 注意事项** | • **平台按量计费，语言模型没有免费层**：免费只覆盖 TTS 系列与缓存写入（均标注「限时」）；`mimo-v2.6-pro` 等主力模型按 token 计费，或改走 Token Plan 订阅（个人版 ¥39 / ¥99 / ¥329 / ¥659 每月）<br>• **「限时免费」官方未公布截止日**，随时可能转正式计费 —— 接入前先看定价页「TTS 系列」那行是否仍写「限时免费」<br>• **注册赠金 40 天过期**（先到期先扣、赠金优先于现金），只能抵按量计费 API 费用，**不能抵 Token Plan 订阅**，不可提现 / 转让 / 找零<br>• **限速**：`mimo-v2.6-pro` / `mimo-v2.6-flash` 均为 **100 RPM / 10M TPM**（单账号所有 API Key 合计）；`mimo-v2.6-pro-ultraspeed` 的限速需联系商务定制<br>• 国内账号充值 / 购买套餐需**实名认证**；海外与国内按区域返回不同 Base URL 与 Key、**额度不互通**；`mimo-v2.5-pro` / `mimo-v2.5` 已于 **2026-10-21 10:00（UTC+8）正式下线**，原模型名称已失效 |
| **邀请 / 特惠活动** | Refer & Earn 长期活动：注册激励仅中国大陆账号且前 30 次绑定；首笔付费 Token Plan 订阅在绑定 30 天内完成可按符合条件的档位获赠金和折扣。另有 MiMo Claw 限时特惠 ¥14.9 / 月。 |
| **邀请 / 拉新奖励** | 官方 6 位邀请码：前 30 次绑定，双方各得 ¥10 API 体验金（限中国大陆注册账号，40 天有效），超 30 次仍可绑定但不再发注册赠金。好友绑定后 30 天内完成首笔 Token Plan 套餐实付享 9 折，邀请人得实付金额 10% 赠金（Standard/Pro 年付及 Max 月付/年付为 20%，不受 30 笔上限）；此前已获得至少 1 个月免费 Token Plan 的好友不享该首单优惠及付费赠金。赠金不可抵 Token Plan 套餐。海外邀请赠金以相应地区官方条款为准。 |
| **实时巡检证据** | • ¥0.5 /小时<br>• 超 30 次后绑定的被邀请人仍享 Token Plan 套餐首单 9 折<br>• 到账：为确保奖励准确发放，付费赠金将在好友首单完成 3 天后到账（若好友在 3 天内退款，相应赠金不再发放） |
| **官方直达** | [官方主页](https://mimo.xiaomi.com/) ｜ [开放平台 / 控制台](https://mimo.mi.com/platform/) ｜ [新客注册专享](https://mimo.mi.com/docs/zh-CN/quick-start/promotions/new%20user) ｜ [模型与定价总览](https://mimo.mi.com/) ｜ [按量计费定价（中文）](https://mimo.mi.com/docs/zh-CN/price/pay-as-you-go) ｜ [Token Plan 订阅定价](https://mimo.mi.com/docs/zh-CN/price/token-plan) ｜ [API 文档中心](https://mimo.mi.com/docs/welcome) ｜ [开源权重 GitHub](https://github.com/XiaomiMiMo) |
| **特别说明** | API 兼容 OpenAI（`https://api.xiaomimimo.com/v1`）与 Anthropic（`https://api.xiaomimimo.com/anthropic`）两种协议；Token Plan 使用独立 Base URL 与 `tp-` 前缀 Key。 |

### 8. 腾讯混元 (TokenHub)

| 字段 | 详情 |
|------|------|
| **平台名称** | [腾讯混元 (TokenHub)](https://hunyuan.tencent.com/) |
| **免费模型与额度** | • 已领取的语言模型体验包 100 万 Tokens，自领取起 1 年有效，主账号共享。<br>• 已领取的多模态理解模型体验包 100 万 Tokens，自领取起 1 年有效，主账号共享。 |
| **注册福利 / 账户赠送** |  |
| **额度有效期** | 已领取的语言和多模态理解模型额度自领取起有效 1 年。 |
| **前置条件 / 限制** | 腾讯云注册、实名认证并开通 TokenHub；具体付款方式要求以账户为准。 |
| **免费层限制 / 注意事项** | • 主账号共享额度，每个模型仅可领取一次。<br>• 默认未开后付费时额度耗尽停止调用。 |
| **邀请 / 特惠活动** |  |
| **实时巡检证据** | • 2. 进入 模型广场 页面，单击右上角新用户福利免费体验。<br>• 所有语言模型均提供 100 万 Tokens 的免费体验额度，有效期 1 年。<br>• 免费额度不可转让、不可叠加、不可兑换现金。 |
| **官方直达** | [新人免费体验包官方文档](https://cloud.tencent.com/document/product/1823/130053) ｜ [TokenHub 快速入门](https://cloud.tencent.com/document/product/1823/130058) ｜ [计费方式](https://cloud.tencent.com/document/product/1823/130054) |
| **特别说明** | 兼容 OpenAI 格式 API；免费体验额度按官方最新文档和控制台为准。 |

### 9. 文心 ERNIE (百度千帆)

| 字段 | 详情 |
|------|------|
| **平台名称** | [文心 ERNIE (百度千帆)](https://cloud.baidu.com/product/qianfan.html) |
| **免费模型与额度** | • **17 个指定预置模型**（含 `ERNIE-4.5-Turbo` 系列、`ERNIE-X1-Turbo-32K`、`DeepSeek-R1/V3/V3.1`、`Kimi-K2-Instruct`、`Qwen3/Qwen3-Coder`、`bge-large` 等） —— 首次开通自动发放，**每个模型赠送 100 万 tokens，有效期 3 个月**（仅限在线推理，不支持批量推理）<br>• 旧 ERNIE-Speed/Lite/Tiny 永久免费模型**已下架**，平台当前无永久免费模型 |
| **注册福利 / 账户赠送** | 完成实名认证另送 **20 元代金券**（有效期 1 个月）；模型免费 tokens 见左栏（官方免费额度文档 cloud.baidu.com/doc/qianfan/s/Imi2rpirg） |
| **额度有效期** | 模型免费额度 **3 个月**；代金券 **1 个月** |
| **前置条件 / 限制** | 百度智能云注册并完成实名认证 |
| **免费层限制 / 注意事项** | • **17 个模型各 100 万 tokens / 3 个月**，额度按模型独立计算；仅支持抵扣预置模型服务在线推理，不支持批量推理<br>• 旧 ERNIE-Speed / Lite / Tiny **永久免费模型已下架**，平台当前无永久免费层，额度用尽需开通付费 |
| **邀请 / 特惠活动** | 不定期发放算力代金券，以控制台活动页为准。 |
| **实时巡检证据** | • 1、通过千帆控制台模型广场进入模型版本详情页可以查看免费额度剩余量以及剩余可用时间。<br>• 微信公众号（订阅号、服务号） |
| **官方直达** | [千帆免费额度官方文档](https://cloud.baidu.com/doc/qianfan/s/Imi2rpirg) ｜ [API Key / 控制台直达](https://console.bce.baidu.com/qianfan/overview) ｜ [千帆产品页](https://cloud.baidu.com/product/qianfan.html) ｜ [千帆控制台](https://console.bce.baidu.com/qianfan/) |
| **特别说明** | 免费额度直接扣减，剩余量可在控制台计费中心查看；额度用尽后需开通付费。 |

### 10. 商汤 日日新 (SenseNova)

| 字段 | 详情 |
|------|------|
| **平台名称** | [商汤 日日新 (SenseNova)](https://www.sensenova.cn/) |
| **免费模型与额度** | • **公测期用量免费抵扣，覆盖自研 + 第三方旗舰**（均按积分扣减）：`sensenova-6.8-flash`、`sensenova-6.8-flash-lite`、`sensenova-u1.5-lite` / `u1.5-fast`（图像创作）、`deepseek-v4-flash`（0731）、`deepseek-flash`（V4.1 Flash 1017）、`glm-5.2`、`kimi-k3` —— 单账号最多 **20 个 API Key**<br>• 接入方式：OpenAI 兼容，Base URL `https://token.sensenova.cn/v1`；控制台创建 `sk-` 开头密钥 |
| **注册福利 / 账户赠送** | **Token Plan 公测期免费（¥0/月，限时放量）**：通用积分池滚动 **5 小时 120,000 积分 + 每周 1,200,000 积分**；Flash-Lite 专属池 5 小时 60,000 + 每周 600,000（官方文档 2026-10-27 调整原文）；无独立注册赠金 |
| **额度有效期** | 公测期滚动有效（5 小时 / 周双层窗口）；公测结束后付费档位上线，规则以官方公告为准 |
| **前置条件 / 限制** | 注册并完成手机号验证，控制台创建 API Key（`sk-` 开头） |
| **免费层限制 / 注意事项** | • 免费仅限 **Token Plan 公测期**：通用池 5 小时 120,000 / 周 1,200,000 积分，官方明确「当前额度和活动规则属于公测期权益」，后续调整会提前通知——**公测结束后可能取消或改价**<br>• 按积分而非 token 计量，不同模型积分单价不同；5 小时 + 周双层窗口，余额/扣减记录在 TokenPlan 账户页查看<br>• 单账号最多 20 个 API Key；需完成手机号验证<br>• **第三方模型实测容易 429**：官方把 429 定义为 `quota_exceeded_error`（速率 / 额度超限，建议指数退避重试），但未公布各模型 RPM；实际使用中非 `sensenova-6.8-flash` 的模型（DeepSeek / GLM / Kimi）更容易触发——批量与高并发优先用自研模型，并自建退避重试 |
| **邀请 / 特惠活动** | 公测阶段 Token Plan 免费；正式商用定价以官方后续公告为准。 |
| **实时巡检证据** | • 公测期完全免费开放，付费档位即将上线<br>• 买了套餐，在哪里申请发票？+ |
| **官方直达** | [Token Plan 官方页](https://www.sensenova.cn/token-plan) ｜ [API 文档（积分规则 / 模型总览）](https://platform.sensenova.cn/docs) ｜ [官方主页](https://www.sensenova.cn/) ｜ [大装置控制台](https://console.sensecore.cn/) |
| **特别说明** | 按积分而非直接 token 计费，不同模型积分单价不同；不同模型从同一个通用积分池扣减。 |

### 11. 科大讯飞星火 (Spark API)

| 字段 | 详情 |
|------|------|
| **平台名称** | [科大讯飞星火 (Spark API)](https://xinghuo.xfyun.cn/) |
| **免费模型与额度** | • **Spark-X2.5-1.7B** —— 官方定价标明“免费”，1.7B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”<br>• **Spark-X2.6-4B** —— 官方定价标明“限时免费”，4B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取” |
| **注册福利 / 账户赠送** | **无独立注册赠金**；Spark-X2.5-1.7B 标明“免费”，Spark-X2.6-4B 标明“限时免费”，产品页支持“免费领取” |
| **额度有效期** | Lite 免费额度以产品页领取规则为准（官方文档无“永久”字样） |
| **前置条件 / 限制** | 讯飞开放平台注册并实名认证 |
| **免费层限制 / 注意事项** | • 免费额度需在产品页手动点击“免费领取”后使用，非注册自动到账<br>• Spark-X2.6-4B 标注为“限时免费”，存在活动到期转收费风险<br>• 旗舰模型 Spark-X2.6、Spark-X2.5 及 Spark-X2-Flash 为付费调用 |
| **邀请 / 特惠活动** | 面向教育、政企与开发者提供专项适配；支持语音/多模态混合调用。 |
| **实时巡检证据** | • 限时免费 |
| **官方直达** | [星火 API 产品页（免费额度领取）](https://xinghuo.xfyun.cn/sparkapi) ｜ [HTTP 调用文档（模型版本说明）](https://www.xfyun.cn/doc/spark/HTTP%E8%B0%83%E7%94%A8%E6%96%87%E6%A1%A3.html) ｜ [控制台](https://console.xfyun.cn/) |
| **特别说明** | 旧档案“Lite 1–3 QPS”“X2-VL”“V2.0/V3.5”等名称/数字在现行文档中无记载（V3.5 即 Max 的 model 参数 generalv3.5）。 |

### 12. 讯飞星辰

| 字段 | 详情 |
|------|------|
| **平台名称** | [讯飞星辰](https://maas.xfyun.cn/) |
| **免费模型与额度** | • Spark-X2.6 —— 本次活动页仅确认 ¥2.9 购买 1 亿 Tokens 尝鲜包（付费），原注册免费 10 亿 Tokens 能否继续领取待核。 |
| **注册福利 / 账户赠送** | 本次官方年终活动页的新用户引导改为 **¥2.9 购买 Spark-X2.6 1 亿 Tokens**；原先注册可领 10 亿 Tokens 的公开条款不再列出。目前不能确认该免费权益仍可新领，也不能据此断言其他渠道或已领额度已取消。 |
| **额度有效期** | 原注册免费权益的领取资格、截止日及已发额度有效期均待核；现行 ¥2.9 尝鲜包属于付费活动，具体到账及使用期限以控制台条款为准。 |
| **前置条件 / 限制** | 讯飞账号（手机号/微信）注册 + 个人实名认证 |
| **免费层限制 / 注意事项** | • 活动页的 MaaS 注册引导已改成 ¥2.9 的 1 亿 Tokens 尝鲜包，不能当成免费 API；已领取额度的状态未得到本次公开证据确认。<br>• 官方 Token Plan 文档只覆盖**付费订阅套餐**：按积分统一计量、不同模型消耗不同积分，且按时段系数浮动（工作日 08:00-22:00 为 1.0 倍，其余时段 0.8 倍）；不能据此推断免费权益<br>• 活动页的 AStudio 个人版新用户免费 1000 积分属于不同产品，不计为 MaaS 免费模型 API 额度。 |
| **邀请 / 特惠活动** | 年终活动页现列 Spark-X2.6 1 亿 Tokens 的 ¥2.9 尝鲜包，使用后按量计费；实付满额礼包与 Token Plan 折扣亦有付费条件。 |
| **实时巡检证据** | • 6折，1200元<br>• 新用户免费领1000积分<br>• # 8.2 套餐升级与叠加 |
| **官方直达** | [官方活动注册权益](https://static.xfyun.cn/activities/promotion#promotion-register) ｜ [MaaS 活动领取入口](https://maas.xfyun.cn/overview) ｜ [模型广场](https://maas.xfyun.cn/modelSquare) ｜ [Token Plan 使用文档（付费套餐积分规则 / 计费公式）](https://www.xfyun.cn/doc/spark/TokenPlan.html) |
| **特别说明** | 与「科大讯飞星火 (Spark API)」是两个平台：星火 API 在 xinghuo.xfyun.cn，星辰 MaaS 在 maas.xfyun.cn，模型广场为聚合式；官方 Token Plan 文档（www.xfyun.cn/doc/spark/TokenPlan.html）可核实的是付费套餐积分规则与计费公式，模型清单需登录模型广场查看 |

### 13. 美团 LongCat

| 字段 | 详情 |
|------|------|
| **平台名称** | [美团 LongCat](https://longcat.chat/platform/) |
| **免费模型与额度** | • LongCat 开放平台 —— 模型 API 采用按量计费或购买 Token 资源包；控制台另有活动额度 |
| **注册福利 / 账户赠送** | 公开 FAQ 与更新日志未确认新账户自动获赠或定期刷新额度。定价入口会跳转到美团登录，当前账户福利需在登录后核对。 |
| **额度有效期** | 公开文档的 30 日有效期适用于购买的 Token 资源包；到账赠额按账户显示 |
| **前置条件 / 限制** | 注册并登录开放平台（定价与资源包页需登录查看） |
| **免费层限制 / 注意事项** | • 官方更新日志中的每日体验额度属于旧 LongCat-2.0-Preview 内测，不能沿用于现行 LongCat-2.5。<br>• 开放平台协议提到免费额度，以产品页公示为准。公开 FAQ 未说明所有新账号的到账条件或重置周期。 |
| **邀请 / 特惠活动** | 公开文档仅确认按量计费和 Token 资源包规则；账号邀请活动须登录核对，不据此确认免费赠额。 |
| **邀请 / 拉新奖励** | 邀请入口须登录美团账号，公开页面未能核实当前金额、适用条件或有效期。 |
| **实时巡检证据** | • 最小退款金额为 ¥0.01。<br>• 充入余额长期有效、无过期时间，随用随扣。若账户同时存在赠送额度，赠送额度优先于充值余额扣减。<br>• A： API 充值是充值余额后按实际调用量实时扣费；Token 资源包是一次性购买固定 Token 额度，购买后 30 天内有效，叠加在现有额度之上，适合短期内有大量 Token 需求的场景。 |
| **官方直达** | [官方 FAQ](https://longcat.chat/platform/docs/zh/FAQ.html) ｜ [按量计费](https://longcat.chat/platform/docs/zh/api-pay-as-you-go) ｜ [Token 资源包](https://longcat.chat/platform/docs/zh/token-pack) ｜ [邀请活动（需登录）](https://longcat.chat/platform/referral) ｜ [开放平台协议](https://longcat.chat/platform/private/zh/) |
| **特别说明** | 兼容 OpenAI 接口格式；缓存命中（Cache Hit）部分按更低费率计费。 |

### 14. 硅基流动 (SiliconFlow)

| 字段 | 详情 |
|------|------|
| **平台名称** | [硅基流动 (SiliconFlow)](https://www.siliconflow.cn/) |
| **免费模型与额度** | • `PaddleOCR-VL-1.5`（OCR）、`Hunyuan-MT-7B`（翻译）、`GLM-Z1-9B-0414`（对话）—— 当前官方定价页标注免费；`Xing4.1-Preview` 为付费（输入 ¥0.30、输出 ¥1.20、缓存 ¥0.015/百万 tokens）。<br>• 向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）<br>• 图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall` —— 免费。XingChenASR 系列多款按 ¥0.000168/秒计费，其他语音模型以价目表为准。<br>• 付费旗舰（符合条件的代金券可抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等 |
| **注册福利 / 账户赠送** |  |
| **额度有效期** | 指定免费模型以价目表为准；已获得的推荐官活动代金券自获得日起 180 天有效，领取截止日不等于券失效日。 |
| **前置条件 / 限制** | 国内站手机号注册并完成实名认证（个人可用支持的证件和支付宝扫码人脸识别）；指定免费模型不收取调用费用。 |
| **免费层限制 / 注意事项** | • **0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。<br>• 免费模型清单随定价调整，接入前核对当前价目表和生命周期公告。官方公告明示 `XingChenAGI/Xing4.0-29B` 于 2026-12-04 下线，`XingChenAGI/XingChenGSR-V1.0` 于 2026-12-25 下线；旧 FAQ 免费示例不能证明当前可调用。各模型实际限流以平台模型详情为准。<br>• 已开启动态限流的模型不再沿用 L0–L5 固定权益，未接入模型保持按等级限流；2027-01-08 计划下线 DeepSeek-R1、DeepSeek-V3、DeepSeek-V3.1-Terminus（含 Pro 版本）。<br>• 2027-01-08 起不再保留 Pro/ 版：Pro/moonshotai/Kimi-K2.6、Pro/deepseek-ai/DeepSeek-V3.2、Pro/BAAI/bge-m3、Pro/BAAI/bge-reranker-v2-m3、Pro/Qwen/Qwen2.5-7B-Instruct 旧请求自动指向相应非 Pro 版并按对应模型计费；Pro/moonshotai/Kimi-K2.5 名称彻底失效，需改用标准版名称。当前免费清单未因该公告改变，届时仍应核对价目表。 |
| **邀请 / 特惠活动** |  |
| **实时巡检证据** | • 2.1 免费模型Rate Limits<br>• 2025 年 11 月 30 日前已使用的赠送余额，统一转化为一张已用尽代金券：<br>• 【模型服务调整】DeepSeek-R1、DeepSeek-V3、DeepSeek-V3.1-Terminus 系列模型将下线 |
| **官方直达** | [官方主页](https://www.siliconflow.cn/) ｜ [定价 / 免费模型清单](https://www.siliconflow.cn/pricing) ｜ [API Key 申请直达](https://cloud.siliconflow.cn/account/ak) ｜ [国内站财务说明](https://docs.siliconflow.cn/docs/userguide/faqs/misc_finance) ｜ [国内站限流规则](https://docs.siliconflow.cn/docs/userguide/faqs/rate-limit-and-upgradation) ｜ [推荐官活动官方公告](https://www.siliconflow.cn/developer-talk/od7wj9rr23p95uhihmhrombp) |
| **特别说明** | 免费模型清单随平台调整，以定价页「免费」标签为准；旗舰模型按 token 计费，可用代金券抵扣。 国内 siliconflow.cn 站：2026-12-09 20:00 前创建的旧版 API Key 需在 2027-01-01 前完成轮转，未轮转旧 Key 将失效；国际站及 tokenplus.cn 不受本次公告影响。 |

### 15. 蚂蚁数科 Ling

| 字段 | 详情 |
|------|------|
| **平台名称** | [蚂蚁数科 Ling](https://maas.antdigital.com/) |
| **免费模型与额度** | • Agent 新客 Credits 可按套餐规则抵扣其支持的文本/代码等模型调用，具体可用模型及消耗以控制台为准；不等于模型永久免费。<br>• lingsante-3.1-flash —— 限时免费（截至北京时间 2027-01-04 10:00，随后按量计费）。 |
| **注册福利 / 账户赠送** | Token Plan for Agent 官方定价卡：**新客 ¥0 领 1,000 Credits，新客限 1 次**。文本、代码、图像、视频、语音及向量等套餐内模型共用，不是每个模型单独赠送。 |
| **额度有效期** | 新客赠额有效期以领取后控制台为准。LingSante-3.1-Flash 免费期截至北京时间 2027-01-04 10:00。 |
| **前置条件 / 限制** | 注册、登录后领取免费版；新客限一次。实名、绑卡或具体支付验证要求须以账户开通流程为准，尚未证实免绑卡。 |
| **免费层限制 / 注意事项** | • 官方定价卡的约 2,000 次对话、48 张高清图或 10 秒视频是分别消耗同一份 1,000 Credits 的估算，不能叠加；实际消耗与模型和输入输出等有关。<br>• Token Plan for Agent、旧 Prompt 计量的 Token Plan 与按量付费是不同计费方式。必须使用 Agent 套餐专属 API Key；通用按量付费 Key 不抵扣套餐。Agent Credits 用尽后是否硬停尚未明确公示，不保证自动停费。旧 Prompt 套餐 FAQ 则明确：若开通按量付费，调用非套餐模型或耗尽周期额度仍可能计费。<br>• 另一 Token Plan 官方文档列出 ¥0/月、100 次模型调用/5 小时、每周上限 1,000 次的免费版；现时新客开通资格尚未在控制台核实，不计为已验证常设免费权益。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 输入命中 ¥0.1<br>• 可以，支持叠加购买多个额度叠加包，额度累加合并使用。<br>• 💰Ling 及 Ming 部分模型限时折扣将于 2027 年 1 月 1 日 10:00 结束，届时恢复刊例价。 |
| **官方直达** | [官方套餐价格与免费领取](https://maas.antdigital.com/pricing) ｜ [Token Plan for Agent（Credits、可用模型）](https://maas.antdigital.com/dt-maas-docs/token-plan-agent) ｜ [Token Plan（Prompt 计量）](https://maas.antdigital.com/dt-maas-docs/token-plan) ｜ [API Key 类型与获取](https://maas.antdigital.com/dt-maas-docs/console/api-key) ｜ [OpenAI 兼容接入示例](https://maas.antdigital.com/dt-maas-docs/agent-guides/opencode) ｜ [按量 API 定价](https://maas.antdigital.com/dt-maas-docs/billing) ｜ [LingSante-3.1-Flash 退出免费期公告](https://maas.antdigital.com/dt-maas-docs/updates/lingsante-3-1-flash-free-ending) ｜ [官方产品动态](https://maas.antdigital.com/dt-maas-docs/updates) |
| **特别说明** | DTMaaS 提供自研 Ling 与聚合推理服务；OpenAI Chat Completions 兼容。官方公开页面尚未核实邀请奖励数额、领取窗口及有效期，不采用第三方邀请码。 |

### 16. StreamLake (快手万擎)

| 字段 | 详情 |
|------|------|
| **平台名称** | [StreamLake (快手万擎)](https://www.streamlake.com/) |
| **免费模型与额度** | • **基础模型推理** —— 注册开通后分批获得免费调用次数（不可抵扣 Batch 批量推理；具体次数以活动说明为准）<br>• 在架模型：自研 `KAT-Coder-Pro-V2.5`/`KAT-Coder-Air-V2.5`（均为 256K 上下文/80K 输出）及托管 DeepSeek-V4-Flash/Pro、GLM-5.x、MiniMax-M2.x、Kimi-K2.x、MiMo-V2-Pro、Qwen3、Keye-VL 等；KAT-Coder V1 已下线，“快意 KwaiYii”已不在模型列表 |
| **注册福利 / 账户赠送** | 免费资源包**分批发放**（初识礼包/探索礼包/首金礼包）：官方免费资源包文档原文“注册并开通服务，即可分批获得一定额度的免费调用模型推理服务的次数”“免费额度仅限基础模型推理使用”“具体发放额度以活动说明为准” |
| **额度有效期** | 各资源包有效期以活动说明为准（官方文档无“永久免费”表述） |
| **前置条件 / 限制** | 注册并完成实名认证后开通 StreamLake 服务。 |
| **免费层限制 / 注意事项** | • 免费额度**分批发放**（初识礼包 / 探索礼包 / 首金礼包），各资源包有效期以活动说明为准 —— 官方文档**无「永久免费」表述**<br>• 免费额度**仅限基础模型推理**，且**不可抵扣 Batch 批量推理**调用<br>• 具体发放额度官方文档未写明（原文「以活动说明为准」）；「Air 永久免费」「Pro 送 2000 万 tokens / 30 天」无官方依据，不予采信 |
| **邀请 / 特惠活动** | 免费额度不可抵扣批量推理（Batch）调用；快手旗下代码与推理模型平台。 |
| **实时巡检证据** | • 2 .免费额度无法抵扣批量推理调用产生的 token。<br>• 活动期间，可能会获得多个免费额度资源包，如「初识礼包」「探索礼包」「首金礼包」等，系统会按照如下优先级进行抵扣：失效时间 > 生效时间 |
| **官方直达** | [官方主页](https://www.streamlake.com/) ｜ [免费资源包说明](https://www.streamlake.com/document/WANQING/mdsor5767ob7s796sp6) ｜ [模型列表文档](https://www.streamlake.com/document/WANQING/mdrax1ixkgpgh1ms1na) |
| **特别说明** | “Air 永久免费”“Pro 送 2000 万 tokens/30 天”无官方依据（原活动说明页已 404），不予采信。 免费额度耗尽后继续调用可能后付费，先核对开通的计费项和余额。 |

### 17. 云知声 Token Hub

| 字段 | 详情 |
|------|------|
| **平台名称** | [云知声 Token Hub](https://maas.unisound.com/) |
| **免费模型与额度** | • U2-Flash、U2-Med 按积分计量；U2-Flash 输入系数 1、缓存命中 0.2、输出 2，再除以 10000；U2-Med 系数分别为 2、0.5、7。<br>• 套餐周期内赠送 U2-RadiMed 475,000 tokens、U2-ASR 8 小时、U2-TTS 40,000 字符、U2-OCR 与 U2-OCR-Med 各 7,375,000 tokens。 |
| **注册福利 / 账户赠送** | U Plan Free 档免费领取：每周 2,500 积分与每 5 小时 500 积分，按模型系数扣减；具体套餐有效期及再次免费领取资格以账户订阅概要为准。 |
| **额度有效期** | 套餐有效期间，每 7 天刷新周积分，首次消费起 5 小时刷新动态窗口；不跨窗口结转，赠送模型权益在当前套餐周期内用完即止。 |
| **前置条件 / 限制** | 注册并完成实名认证（无需企业审核） |
| **免费层限制 / 注意事项** | • U Plan 领取或订阅成功后，需通过「控制台 > 订阅管理 > U Plan」获取套餐专属 API Key（随套餐自动分配，每账户唯一一把）<br>• 套餐专属 Key 用于套餐额度，与按量计费 API Key 不可互换，且仅在套餐有效期内可用<br>• 当前套餐有效期与再次免费领取资格未公开确认，不视为无条件永久续期。 |
| **邀请 / 特惠活动** | 页面顶部横幅标注：U Plan 正式上线，Free 档免费领，套餐升级限时 7 折，低至 41.3 元/月；U2-Flash、U2-Med 超耐用，ASR、TTS、OCR 模型权益免费送。 |
| **实时巡检证据** | • U2-ASR 赠送额度<br>• 暂不支持退款：请注意，订阅服务一经购买即生效，不支持退款。套餐内额度未用完亦不予退费，请您根据自身使用需求审慎选购合适的订阅方案。<br>• U Plan 正式上线！Free 档免费领，套餐升级限时7折，低至41.3元/月！U2-Flash、U2-Med 超耐用，ASR、TTS、OCR 模型权益免费送！ |
| **官方直达** | [U Plan 免费权益与额度](https://maas.unisound.com/docs/token-plan/overview) ｜ [快速入门（注册及 API Key）](https://maas.unisound.com/docs/guide/quickstart) ｜ [平台文档总览](https://maas.unisound.com/docs/guide/overview) ｜ [Token Hub 主页](https://maas.unisound.com/) |
| **特别说明** | 开放平台已统一为 maas.unisound.com（Token Hub）。 |

### 18. 摩尔线程 MUSA Coding Plan

| 字段 | 详情 |
|------|------|
| **平台名称** | [摩尔线程 MUSA Coding Plan](https://code.mthreads.com/) |
| **免费模型与额度** | • `GLM-4.7`（代码场景，运行于摩尔线程 MUSA GPU 集群）—— 官网 Free Trial 标注 **¥0 免费试用、有效期 30 天**，每日限量 **100 名**开发者；核对时页面按钮显示“体验爆满，扩容中”（可能暂时无法开通） |
| **注册福利 / 账户赠送** | Free Trial 即左栏 30 天免费试用（每日限量 100 名），无独立注册赠金 |
| **额度有效期** | 试用期 **30 天** |
| **前置条件 / 限制** | 手机号注册开发者账号，每日名额有限 |
| **免费层限制 / 注意事项** | • 推广期间限量领取，一账号限领一次；30 天从领取成功起算，试用期内每 5 小时有用量上限。 |
| **邀请 / 特惠活动** | 基于摩尔线程夸娥（KUAE）集群与 MUSA 软件栈的国产 GPU 推理服务。 |
| **实时巡检证据** | • 国产算力+国产模型，限时 30 天免费体验。<br>• 限时免费<br>• Claude Pro 套餐的 3倍 用量 |
| **官方直达** | [Coding Plan 官网](https://code.mthreads.com/) ｜ [套餐概览](https://docs.mthreads.com/kuaecloud/kuaecloud-doc-online/coding_plan/plan_overview/) |
| **特别说明** | 能否开通以 code.mthreads.com 页面实时状态为准。 |

### 19. 复旦 MOSS (MOSI)

| 字段 | 详情 |
|------|------|
| **平台名称** | [复旦 MOSS (MOSI)](https://platform.moss.cn/) |
| **免费模型与额度** | • 未核实当前可用的免费模型。<br>• 已付费：MOSS-VL-1.0（输入 ¥1、输出 ¥6/百万 tokens），MOSS-VL-Realtime-1.0（¥0.04/分钟）；MOSS-Live-1.1 语音/视听活跃 ¥0.25/¥0.40、待机 ¥0.05/¥0.08 每分钟；Nex-N2.6 输入 ¥0.80、缓存读 ¥0.23、输出 ¥2.80/百万 tokens。 MOSS-MOVA-1.1 已标价（480p ¥0.05/秒、768p ¥0.10/秒）。 |
| **注册福利 / 账户赠送** | 未见账户级注册赠金；当前免费额度未核实。 |
| **额度有效期** | MOSS-MOVA-1.1 已于公告所述 12 月 28 日 15:00 开始计费，模型页现明确列出 480p ¥0.05/秒、768p ¥0.10/秒；不作为当前免费权益。 |
| **前置条件 / 限制** | 注册 MOSS 开放平台账号并创建 API Key（`sk-` 开头），控制台获取；调用带 `Authorization: Bearer <key>` |
| **免费层限制 / 注意事项** | • MOSS-MOVA-1.1 使用视频生成协议，不适用 Chat Completions；VL 与 Live 使用各自 Responses/实时协议。<br>• Nex-N2.6 是付费推理模型，需留足输出 token 预算。<br>• MOSS-MOVA-1.1 已开始计费，模型页明确列出 480p ¥0.05/秒（1 积分/秒）、768p ¥0.10/秒（2 积分/秒）；不再视为免费。<br>• MOSS-VL-Realtime-1.0 计划于 2027-01-04 下线；官方未公布具体时刻或时区，提前安排迁移。 |
| **邀请 / 特惠活动** |  |
| **实时巡检证据** | • ¥0.23 / 百万 Tokens4.60 积分 / 百万 Tokens输出<br>• RPM 70 次、RPD 30,000 次；同一用户调用除 MOSS-Live-1.0 和 Nex-N2.6 外的所有模型接口时共享。 |
| **官方直达** | [模型列表（官方全文，含计费标准）](https://platform.moss.cn/docs/models) ｜ [Nex-N2.6 计费公告与价格](https://platform.moss.cn/docs/models/nex-n2.6) ｜ [MOSS-MOVA-1.1 模型详情](https://platform.moss.cn/docs/models/moss-mova-1.1) ｜ [官方价目表](https://platform.moss.cn/pricing) ｜ [MOSS 开放平台](https://platform.moss.cn/) ｜ [快速开始（API Key 与接入示例）](https://platform.moss.cn/docs/getting-started/quickstart) ｜ [请求限制](https://platform.moss.cn/docs/errors-and-limits/limits) |
| **特别说明** | 控制台为 platform.moss.cn；HTTP API origin 已迁移至 https://api.moss.cn，OpenAI 兼容 base_url 为 https://api.moss.cn/v1，旧地址在兼容期内仍可使用，建议尽早切换。 |

### 20. 七牛云 Conatus

| 字段 | 详情 |
|------|------|
| **平台名称** | [七牛云 Conatus](https://www.qiniu.com/ai) |
| **免费模型与额度** | • **qiniu/conatus-free** —— 聚合多种顶级模型的统一入口（活动期对外只展示这一模型标识）；1M 上下文 / 128K 最大输出；支持工具调用、深度思考、图像理解、结构化输出（限时活动截至 2027-01-31）<br>• `nvidia/nemotron-3-ultra-550b-a55b0-free` —— 独立免费版本，配额和限速以平台实际配置为准，仅非生产用途，不承诺稳定性。 |
| **注册福利 / 账户赠送** | Conatus 活动截至 2027-01-31：已实名认证用户每日 1 亿 Token，任意一笔大于 100 元且已到账的充值（多笔不累计）后每日 10 亿 Token，每日 00:00 重置，当日未用不结转，按输入+输出 Token 计量（缓存命中输入也计入），不扣减账户余额/资源包/订阅额度/积分。独立 Nemotron 免费版本未公布固定截止日或额度数字；不能套用 Conatus 的活动上限。 |
| **额度有效期** | Conatus 活动截至 2027-01-31，结束后停止调用，不自动转付费。Nemotron 免费版本未公布固定到期日。 |
| **前置条件 / 限制** | 七牛云账号登录并实名认证。Conatus 大额活动档另有充值条件（活动截止 2027-01-31）。 |
| **免费层限制 / 注意事项** | • Conatus 活动期额度按账号发放，每日 00:00 重置，不结转。<br>• Conatus 活动期用尽后拒绝请求，不自动扣费，活动结束后停止调用。<br>• Nemotron 免费版本不是 Conatus 额度，不能用于生产，独立限速以平台配置为准。 |
| **邀请 / 特惠活动** | Conatus 1024 程序员节限时活动截至 2027-01-31。 |
| **实时巡检证据** | • 充值指任意一笔大于 100 元且已到账的充值，多笔不累计；每日 00:00 重置，未使用额度不结转<br>• 新用户专享300 万 Token<br>• 闲时特惠DeepSeek-V4/V4.1 和 GLM-5.3 闲时调用低至 1.2 折起 |
| **官方直达** | [Conatus Free 活动页（额度与规则全文）](https://www.qiniu.com/ai/free-models/conatus-2026) ｜ [七牛云 AI 大模型页](https://www.qiniu.com/ai) ｜ [控制台（额度查询 / API Key）](https://portal.qiniu.com/) |
| **特别说明** | 主页另列注册 300 万 Token 和企业认证再领 1200 万 Token，未公开具体适用模型、到账及有效期；与 Conatus 每日活动额度分开，不按已验证模型权益统计。 |

### 21. PPIO 派欧云 (分布式大模型算力)

| 字段 | 详情 |
|------|------|
| **平台名称** | [PPIO 派欧云 (分布式大模型算力)](https://ppio.com/) |
| **免费模型与额度** | • **无免费模型层**，全部按量付费：DeepSeek V4 Pro/Flash/Vision Exp、V3.2、DeepSeek OCR 2；Qwen3.8 Max/Flash、Qwen3.7 Max、Qwen3 Coder Next；GLM 5.3/5.2/5.1；Kimi K3/K2.7 Code/K2.6；MiniMax-M3/M2.7；小米 MiMo V2.5/Pro；Fusion 融合模型（Beta）。**清单中已无 Llama** |
| **注册福利 / 账户赠送** | 未核实普遍适用的注册赠额或免费模型；部分官方合作教程宣传渠道专属代金券，但公示的领取页与教程金额不同，暂不列为可领取额度。 |
| **额度有效期** | 合作渠道活动的领取期限、券有效期及抵扣范围尚未核实。 |
| **前置条件 / 限制** | 手机号或支持账号注册；未实名认证调用限 1 RPM，购买资源与部署受限，按量付费。 |
| **邀请 / 特惠活动** | 提供付费 Token Plan。OpenDesign、Nod、Kilo Code、OMP、Strix、Zed 六份官方接入指南宣传渠道专属 50 元券，注册页仅展示通用受邀 5 元文案；实际到账、叠加、期限与范围待核。Trae 接入教程另称邀请码可领 15 元，现行资格待核。 |
| **实时巡检证据** | • 新用户受邀注册，立得 ¥5 免费额度<br>• 请您务必在 **2025年12月26日公告发布后至停服日前** 将业务迁移至推荐替代模型，新模型在推理能力、上下文理解及稳定性上均有显著优化。停服后原 API 调用将返回错误代码，为避免业务中断，请立即联系专属客户经理或提交工单处理技术迁…<br>• 覆盖主流旗舰模型，含 DeepSeek、GLM、Qwen、Kimi、MiniMax 等厂商，符合折扣标准的新模型上线后会纳入套餐，无需额外开通。 |
| **官方直达** | [Kilo Code 官方接入指南（渠道券待核）](https://ppio.com/docs/third-party/kilo-code.md) ｜ [OpenDesign 官方接入指南（渠道券待核）](https://ppio.com/docs/third-party/open-design.md) ｜ [Nod 官方接入指南（渠道券待核）](https://ppio.com/docs/third-party/nod-use.md) ｜ [大模型 API 定价与模型清单](https://ppio.com/ai-computing/llm-api) ｜ [官方公告（活动记录）](https://ppio.com/docs/announcement/announcement.md) ｜ [Token Plan](https://ppio.com/token-plan) |
| **特别说明** | 分布式 GPU 云，OpenAI 兼容接口，国内多节点加速。官方已公告将在北京时间 2027-01-19 10:00 下线 `qwen/qwen3.5-397b-a17b`、`qwen/qwen3.6-35b-a3b`，分别建议迁移至 `qwen/qwen3.8-flash`、`qwen/qwen4-35b-a3b`；不代表所有模型下线或免费资格变化。 |

### 22. 中国电信 (天翼云 / 息壤智算)

| 字段 | 详情 |
|------|------|
| **平台名称** | [中国电信 (天翼云 / 息壤智算)](https://www.ctyun.cn/) |
| **免费模型与额度** | • 星辰 TokenHub 支持免费量包的模型 —— 以控制台当前可领列表为准；旧版体验与升级赠额为不同权益。 |
| **注册福利 / 账户赠送** | 星辰 TokenHub 部分模型可一次领取免费量包；同模型已领过体验量包不能重复领取；具体模型额度、有效期以控制台为准。旧最高 2,000 元云体验金的当前领取条件未复核。 |
| **额度有效期** | 一次领取；具体到期以量包为准。 |
| **前置条件 / 限制** | 实名天翼云账号并开通相应服务；企业/个人可领取资格以控制台为准。 |
| **免费层限制 / 注意事项** | • 量包耗尽或到期后存在按量扣费风险；如控制台支持，选择自动关停相应服务。 |
| **邀请 / 特惠活动** | Token Plan 订阅：轻享版 **9.9 元/月含 1000 万 tokens**（限 DeepSeek V3.2）、畅享版 29.9 元/4000 万、尊享版 49.9 元/8000 万。 |
| **实时巡检证据** | • 50万免费tokens<br>• 如您无法参与免费试用活动，可能是以下情况导致：（1）您已试用或购买过相应类型的天翼云产品（2）您名下同一用户账号（同一用户指：在天翼云注册、登录、使用过程中的实名认证信息、手机号、邮箱、设备或地址如果一样，则视为同一用户）已经参与过活动，…<br>• 涵盖免费试用、产品优惠等多重福利，全方位助您降本增效，让您的业务运营更加经济、高效！ |
| **官方直达** | [试用中心（2000 元体验金）](https://www.ctyun.cn/act/trial/central) ｜ [星辰大模型专区](https://www.ctyun.cn/act/AI/zhuanxiang) ｜ [Tele-AI 官方文档站](https://www.teleai.com.cn/docOverview) |
| **特别说明** | 旧档案“2500 万 tokens”说法有误：现行官方页畅享版 29.9 元/月对应 4000 万 tokens（2500 万已不在页面出现），均为付费套餐而非免费额度；免费入口仅 50 万 tokens 领取与试用中心体验金。 |

### 23. 中国移动 九天 (MoMA)

| 字段 | 详情 |
|------|------|
| **平台名称** | [中国移动 九天 (MoMA)](https://ecloud.10086.cn/) |
| **免费模型与额度** | • 集团公告列出 MoMA 接入多家厂商。各模型的免费范围与额度条件需登录九天控制台核对。 |
| **注册福利 / 账户赠送** | 中国移动集团公告曾披露新认证用户可领取 2,500 万 Token；官方门户当前未登录无法核实实际领取、适用模型、有效期，暂不列已证实可领额度。 |
| **额度有效期** | 需登录控制台核实 |
| **前置条件 / 限制** | 注册中国移动/移动云账号并完成实名认证 |
| **邀请 / 特惠活动** | 面向行业开发者的赋能计划以官方公告为准。 |
| **官方直达** | [中国移动 MoMA 产品公告](https://www1.10086.cn/aboutus/news/groupnews/index_detail_55572.html) ｜ [九天人工智能平台门户](https://jiutian.10086.cn/portal/) ｜ [九天帮助中心](https://jiutian.10086.cn/portal/common-helpcenter) ｜ [移动云](https://ecloud.10086.cn/portal) |
| **特别说明** | 中国移动物联网设备智能体的试用 Token 面向另一个产品，无法据此确认九天 MoMA 的 API 权益。 |

### 24. 360 智脑

| 字段 | 详情 |
|------|------|
| **平台名称** | [360 智脑](https://ai.360.com/open/) |
| **免费模型与额度** | • **无公开免费模型层**：平台转为聚合模式，模型广场共 103 款模型（含第三方模型），均按量计费，未设立永久免费模型层（以定价页为准） |
| **注册福利 / 账户赠送** | 官方文档称新注册用户有一次性 50 元体验金，可用于文档翻译等指定服务；到账、适用范围和有效期以账户为准。 |
| **额度有效期** | 体验金以控制台到账信息为准；Mem360 为限时免费 |
| **前置条件 / 限制** | 360 账号注册并完成实名认证 |
| **免费层限制 / 注意事项** | • 50 元体验金与 Mem360 限免是不同权益；体验金只按官方说明及控制台所列范围抵扣。 |
| **邀请 / 特惠活动** | 集成 360 搜索增强能力；模型与价格以 /open/models 页面实时列表为准。 |
| **实时巡检证据** | • 输入价格：¥0.05 / 张 |
| **官方直达** | [模型目录](https://ai.360.com/open/zh/models) ｜ [文档翻译试用金](https://ai.360.com/docs/8256484m0) ｜ [Mem360 产品说明](https://ai.360.com/docs/8257429m0) |
| **特别说明** | 自研模型与第三方托管模型同页计费，注意区分。 |

### 25. ModelScope 魔搭社区

| 字段 | 详情 |
|------|------|
| **平台名称** | [ModelScope 魔搭社区](https://modelscope.cn) |
| **免费模型与额度** | • API-Inference 共享池在架模型按魔粒按次计费（轻量约 0.5 魔粒/次、主流 1、旗舰 2） |
| **注册福利 / 账户赠送** | 每日登录免费领取 200 积分（魔粒）；绑定阿里云账号 +50 魔粒/日（短期、每日最多 1 次）；收藏/喜欢 +2 魔粒/次（短期、每日最多 10 次）；验证邮箱、编辑个人介绍、配置个人主页各 +50 魔粒（长期、首次发放）；发布 AIGC 作品 +10 魔粒/次（每日最多 10 次）、发布 AIGC 模型 +10 魔粒/次（每日最多 5 次）；影响力激励 20–50 魔粒/次。 |
| **额度有效期** | 魔粒分短期（生效时长 24 小时）与长期（生效时长 90 天），过期时间自发放时刻起算；使用时效期内发放与此前攒下的魔粒等价，系统自动优先扣减最临近过期的。API-Inference 按次扣减魔粒（平均）：轻量 0.5 魔粒/次、主流 1 魔粒/次、旗舰 2 魔粒/次。 |
| **前置条件 / 限制** | 需绑定阿里云账号并完成实名 |
| **免费层限制 / 注意事项** | • 旧口径「每天 2000 次免费调用」已作废（2026-08 魔粒制上线），第三方文档仍在流传——勿按 2000 次/天排期<br>• 魔粒是按次消耗的积分：每日登录奖励当日（短期魔粒 24 小时）有效、不累计；勿按固定调用次数或累计余额排期，余额随每次调用下降<br>• 必须绑定阿里云账号并实名，否则 API 返回 401（please bind your alibaba cloud account before use）<br>• 官方警告：勿用于需要高并发与 SLA 保障的线上任务；并发为动态限流，无公开 RPM/TPM 数字（以控制台为准）<br>• 老模型会从 API-Inference 下架；魔粒余额与 AIGC 生图、模型训练共用<br>• 系统原因导致的推理/训练失败全额返还魔粒；用户主动取消：训练仍扣、推理返还<br>• 国际站入口 https://api-inference.modelscope.ai/ ，token 页 https://modelscope.ai/my/myaccesstoken<br>• 收录依据：ModelScope 平台自身提供 API-Inference 推理服务（官方文档称免费推理由阿里云提供算力支持），服务对象是平台托管的开源模型——非转售上游闭源模型 API 的中转站 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • ModelScope旨在打造下一代开源的模型即服务共享平台，为泛AI开发者提供灵活、易用、低成本的一站式模型服务产品，让模型应用更简单！ ModelScope社区于 2022 年 11 月初正式发布，是一个模型开源社区及创新平台，由阿里巴…<br>• 注意：账号注册后需绑定阿里云账号，并且通过实名认证后才可使用API-Inference。 |
| **官方直达** | [魔粒计费文档](https://modelscope.cn/docs/magicube/intro) ｜ [魔粒公告](https://modelscope.cn/headlines/detail/342) |

### 26. 阶跃星辰 StepFun

| 字段 | 详情 |
|------|------|
| **平台名称** | [阶跃星辰 StepFun](https://platform.stepfun.com) |
| **免费模型与额度** | • StepAudio 3 及公开模型按现行定价计费；未核实通用免费模型档。 |
| **注册福利 / 账户赠送** | 开放平台列明公开模型按实际用量计费。公开定价和账单说明未公示普遍新客赠额。Builder Program 需单独申请。 |
| **额度有效期** | 无已确认的普遍适用免费额度。 |
| **前置条件 / 限制** | 注册 platform.stepfun.com 账号，个人账户需完成实名认证 |
| **免费层限制 / 注意事项** | • 原限免只覆盖指定模型，2026-11-23 中午起的官方新价表计费。<br>• Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费。<br>• 个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、2,000,000 TPM；随充值档位提升，容量不足时官方可能临时调整。<br>• DeepSeek V4.1 Flash 按低谷/高峰时段分别计费；高峰为北京时间工作日 09:00–12:00、14:00–18:00（不含中国法定节假日），其余为低谷。<br>• 收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型，并提供 DeepSeek V4.1 Flash 的付费托管推理。<br>• StepAudio 3 Realtime、Chat、Gen、Music 的四个 -preview ID 公告于北京时间 2026-12-31 失效，迁移到正式 ID；step-router-v1 已于 12 月 22 日 12:00 在 Step Plan 停止服务。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 10.00 元／个音色<br>• 原推荐替代模型 step-2x-large 也已下线，参见图像模型下线公告<br>• 【价格说明】：自北京时间 2026 年 11 月 23 日中午 12:00:00 起，StepAudio 3 系列模型及相关服务已按下表价格正式计费，限时免费政策已结束。同时，受上游算力资源成本上涨影响，为持续保障服务稳定性与推理质量，我… |
| **官方直达** | [定价详情](https://platform.stepfun.com/docs/zh/guides/pricing/details) ｜ [实名要求与限速](https://platform.stepfun.com/docs/zh/guides/pricing/rate-limits) ｜ [官方账单说明](https://platform.stepfun.com/docs/zh/guides/organization/billing) ｜ [Builder Program](https://platform.stepfun.com/builder-program) |

---

## Part 2：国际主流大模型与极速推理服务（免费层与调用配额）

> 以下平台包含官方提供的**永久免费层（Free Tier）**、**试用密钥（Trial Key）**或**注册赠送体验金**，部分海外模型支持免绑卡直接调用。

---

### 27. Anthropic Claude

| 字段 | 详情 |
|------|------|
| **平台名称** | [Anthropic Claude](https://claude.com/) |
| **免费模型与额度** | • **API 无免费模型层**；Claude 模型 API 按量付费。<br>• 网页端 Claude 免费版不提供免费 API，也不等同 Claude Code 免费使用。 |
| **注册福利 / 账户赠送** | Claude API 没有免费档、自助试用或新用户免费额度；起步需购买 $5 Credits，合格付费订阅附送 API credits，企业评估联系销售。网页端 Claude Free 不等于 API 免费。 |
| **额度有效期** | 网页免费版有用量限制；API 无新用户赠额。 |
| **前置条件 / 限制** | 网页端注册账号即可；API 需绑定付款方式；**免费版不含 Claude Code**（官方原文 “Claude Code is included in all paid plans”） |
| **免费层限制 / 注意事项** | • API 没有自助免费试用；Claude 网页 Free 与付费订阅 API credits 分开。 |
| **邀请 / 特惠活动** | Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 为 $100/月（含每月 $100 API 额度，5x Pro 额度）；新增 Ultra 计划 $200/月（含每月 $200 API 额度，10x Pro 周额度，认证账号无 5 小时限制）；Team 计划含最高 $500/月池化 API 额度；Batch 5 折、提示缓存读低至 0.1x。教育计划（Education plan）面向高校机构整体采购，向学生、教职员工提供折扣访问与专用 API credits；额度金额、获取条款未公开。 |
| **实时巡检证据** | • 专业版计划为您提供免费计划中的所有内容，并且具有更多用途和 Claude 的更多功能。其中包括 Claude Code，以及用于组织聊天和文档的项目……<br>• 供学生学习的专用 API 学分和教育功能<br>• 是的，我们的销售团队可以通过批量折扣和承诺支出折扣为您的组织定制 Claude Enterprise 和 Claude API 定价。我们不发布折扣... |
| **官方直达** | [官方主页](https://claude.com/) ｜ [定价中心](https://claude.com/pricing) ｜ [模型文档](https://platform.claude.com/docs/en/models/overview) ｜ [API 定价 FAQ](https://platform.claude.com/docs/en/about-claude/pricing) |
| **特别说明** | 官方当前列出 Fable 5.2 ($8/$40)、Opus 5.6 ($4/$20)、Sonnet 5.6 ($2/$10) 每百万 token 输入/输出；Haiku 5.5 按上下文分段定价。US-only 推理输入/输出加价 1.1 倍。 |

### 28. OpenAI

| 字段 | 详情 |
|------|------|
| **平台名称** | [OpenAI](https://openai.com/) |
| **免费模型与额度** | • **API 无免费模型层**：标准短上下文（每百万 token 输入/输出）：GPT-6.3 Astra $8/$40、GPT-6.2 Sol $2/$10、GPT-6.1 Terra $1/$5、GPT-6 Luna $0.10/$0.50。超过 272,000 输入 tokens 的请求按对应 Long 费率计费；Batch/Flex、Fast 与背景任务另有不同费率。 |
| **注册福利 / 账户赠送** | **API 无公开固定赠送额度**：官方快速开始文档仅提供一次免费测试请求（原文 “Congrats on running a free test API request!”），随后引导充值（“Add credits to keep building”）；旧“$5 测试积分”在现行文档已不再出现。网页端 ChatGPT 提供免费版（可用模型以官方说明为准） |
| **额度有效期** | 免费测试请求为注册后一次性体验；额度政策以官方定价页为准 |
| **前置条件 / 限制** | 注册 OpenAI 账号并绑定海外付款方式；按组织层级划分 RPM / TPM 配额 |
| **邀请 / 特惠活动** | 符合条件的 ChatGPT Pro 和 Business 付费订阅可关联 API 组织领取当期赠额，随续订发放，有效期至本账期结束。Batch、提示缓存等按 API 定价规则。 |
| **实时巡检证据** | • - **无需 API 付款方式：** 您可以通过有效的免费积分使用 API。<br>• - 拥有至少 7 天有效的付费 ChatGPT Pro 或 Business 订阅。免费试用和免费订阅不符合条件。<br>• 1. 使用拥有合格订阅的帐户登录 [**ChatGPT**](https://chatgpt.com/)。 |
| **官方直达** | [官方主页](https://openai.com/) ｜ [API 定价](https://developers.openai.com/api/docs/pricing) ｜ [模型列表](https://developers.openai.com/api/docs/models) ｜ [快速开始](https://developers.openai.com/api/docs/quickstart) ｜ [ChatGPT 订阅附送 API 额度](https://developers.openai.com/api/docs/guides/chatgpt-api-credits) |
| **特别说明** | 旧“$5 测试积分”说法在现行官方文档中已不再出现；“数据共享折扣”亦未见公开表述。 |

### 29. Google Gemini (Google AI Studio)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Google Gemini (Google AI Studio)](https://aistudio.google.com/welcome) |
| **免费模型与额度** | • `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准<br>• `Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）<br>• `gemini-live-1` —— **免费层可用**（Live Interactions API / `BidiGenerateContent`）：免费层共享并发会话上限 5；具体项目限额以 AI Studio 为准。<br>• `gemini-live-duplex-1` —— **免费层可用**（v1beta Live Interactions API，WebRTC / WebSocket）；不适用于持续在线场景，按项目实际并发会话和 token 限额使用。<br>• `gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set<br>• `gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set<br>• `gemini-transcribe-1` —— **免费层可用**（Interactions API 与 `generateContent`）：30 RPM / 100,000 TPM / 300 RPD；不支持 Batch、Flex、Priority<br>• `gemini-transcribe-live-1` —— **免费层可用**（Gemini Live API / Live Transcribe）：**TPM 50,000**，RPM / RPD 官方标注 Not set<br>• `Gemini 4 Carbon`、`Gemini 4 Neon`、`Gemini 4 Argon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported）<br>• `Lyria 4`（`lyria-4`）—— **无免费层**（rate-limits 页 Free 档 RPM / TPM / RPD 均为 Not supported） |
| **注册福利 / 账户赠送** | 符合免费资格的 Google AI Studio 账号可使用常设免费层，无需绑卡；部分免费项目或账号需手机设备验证。2026 年 3 月起 $300 Google Cloud 试用金不能支付 Gemini API / AI Studio 费用；付费层需关联结算账户。 |
| **额度有效期** | 每日请求额度（RPD）按项目在太平洋时间午夜重置（12 月为北京时间 16:00） |
| **前置条件 / 限制** | Google 账号即可申请 API Key，免费层免绑卡；部分免费项目或账号需手机扫码验证，免费层数据可能用于产品改进。 |
| **免费层限制 / 注意事项** | • **不是所有模型都有免费层**：Flash 级部分模型 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Carbon/Argon/Neon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash`、Nano Banana 图像系列**无免费层**，调错模型会直接付费或报错<br>• **隐私代价**：免费层输入/输出数据可能被用于改进 Google 产品；敏感数据不要走免费层<br>• 免费层限速官方已不再公开固定数值，以 AI Studio 内 Rate Limit 页为准；RPD 按太平洋时间午夜重置<br>• $300 Google Cloud 试用金**不能**用于 Gemini API / AI Studio（2026 年 3 月起）；付费层需关联结算账户 |
| **邀请 / 特惠活动** | 付费层 Prepay 标准最低充值通常 $5（或本币等值金额），首次可能更高；与 Google Gemini Enterprise Agent Platform（原 Vertex AI）深度集成。Contributor Tier 仅邀请制：参与模型的 Standard token 费率优惠 50%，换取 Google 可使用提示和回复改进产品；不是免费额度。 |
| **实时巡检证据** | • 会话并停止计费。 Genie 4 不支持免费套餐、批量 API、<br>• 您将获得 300 美元的[欢迎积分](https://docs.cloud.google.com/billing/docs/in-product-billing-setup#welcome-credits)。<br>• 方法来计算令牌的数量。请参阅[令牌指南](https://aistudio.google.com/docs/tokens) 了解有关令牌的更多信息。 |
| **官方直达** | [API Key 申请直达 (AI Studio)](https://aistudio.google.com/apikey) ｜ [OpenAI 兼容端点快速入门](https://aistudio.google.com/docs/openai) ｜ [AI Studio 官网](https://aistudio.google.com/welcome) ｜ [API 定价文档](https://aistudio.google.com/docs/pricing) ｜ [计费与免费层说明](https://aistudio.google.com/docs/billing) ｜ [速率限制说明](https://aistudio.google.com/docs/rate-limits) ｜ [Gemini 2.5 Flash 迁移](https://aistudio.google.com/docs/whats-new-gemini-3.6#migrate-to-gemini-3-5-flash-lite) |
| **特别说明** | 自 2026 年 12 月 1 日起，发往 `gemini-2.5-flash` 的 API 请求自动转到 `gemini-3.5-flash-lite`，并适用后者的费率。**2026 年 3 月起，$300 Google Cloud 试用金不能用于支付 Gemini API / AI Studio 费用**。旧“Gemini 1.5 Flash/Pro、Gemma 2、15 RPM/1500 RPD”等型号与数字均已换代或下架。 新账号或项目实际免费资格以控制台为准；额外项目或账户异常可能要求设备验证，无法完成时不能将免费定价等同实际可用。 Google Search grounding（Gemini 3 及更新型号）付费层每月共享 5,000 次搜索查询，超额 $14/千次搜索查询；默认每日上限为每项目 1,500 次带 grounding 的 API 请求，太平洋时间午夜重置。一次 API 请求可能含多个搜索查询，计费口径与限流口径不同。 |

<a id="80-cursor-现-grok-build"></a>

### 30. xAI Grok

| 字段 | 详情 |
|------|------|
| **平台名称** | [xAI Grok](https://grok.com/) |
| **免费模型与额度** | • **API 无免费模型层**：`grok-5-beta`（576K 上下文，Beta 期间五折，每百万 tokens 输入/缓存/输出 $1/$0.10/$3；提示 tokens ≥256K 时 $2/$0.20/$6，官方未说明折扣截止）；Grok 4.7（500K 上下文，低于 200K 提示 tokens 时输入/缓存/输出 $2/$0.50/$6 每百万 tokens；达到长上下文阈值按 $4/$1/$12）及 4.6、4.5、4.3 均按量付费。Grok Build 专属 4.7 Fast 不属于公开 API，旧 grok-build-0.1 已于 2026-11-19 退役。<br>• Grok Build 核心功能限量使用；Free 档非通用模型 API 免费额度。 |
| **注册福利 / 账户赠送** | **Grok API 无公开独立免费额度**：开发者 API 按量充值。**Grok Build Free（原 Cursor）** $0/月，含有限 agent 请求及 Grok Chat，不含 Grok API；统一付费订阅列有 API access，不能视为注册免费额度。 |
| **额度有效期** | Grok Build Free 为现行常设免费档，具体限额与重置规则以账户页为准。开发者 API 以实际充值与计费记录为准。 |
| **前置条件 / 限制** | 开发者 API 需注册 xAI 控制台并充值；Grok Build 通过 Grok 账号使用，旧 Cursor 订阅管理见官方帮助页。 |
| **免费层限制 / 注意事项** | • Grok Build 免费使用不是开放模型 API，不能据此把 Grok API 列为免费或免绑卡。<br>• 第三方模型的使用与费用按对应付费套餐规则另行核对。 |
| **邀请 / 特惠活动** | 统一订阅 Plus $8/月、Premium $30/月、Super $100/月、Ultra $200/月；Premium 及以上第三方模型另行收费。开发者 API 计费以实际 API 账户与官方价表为准。 |
| **实时巡检证据** | • 在 console.x.ai 注册一个帐户，然后加载积分以开始使用 API。<br>• Grok 5 Beta（促销价格：测试期间标价优惠 50%；显示折扣率。）测试期间 API 访问仅限于选定的企业团队。球队没有...<br>• 每个付费计划都包含 Grok Build 模型（Grok 4.7、Grok 4.6、Grok 4.5 和 Composer 2.5）的每周使用池，在 Grok Build 和 Grok 之间共享。另外运行这些模型...... |
| **官方直达** | [Grok Build 产品页](https://grok.com/product/build) ｜ [统一订阅定价](https://grok.com/pricing) ｜ [API 定价](https://docs.grok.com/developers/pricing) ｜ [开发者控制台](https://console.x.ai/home) ｜ [API 快速开始](https://docs.grok.com/developers/quickstart) ｜ [套餐与旧账号说明](https://grok.com/help/account-and-billing/pricing) |
| **特别说明** | Cursor 已于 2026-11-30 更名为 Grok Build。既有 Cursor 订阅和统一订阅权益不应混用，Free 不含公开模型 API；旧“$25 免费额度/30 天”无据。 |

### 31. Mistral AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Mistral AI](https://mistral.ai/) |
| **免费模型与额度** | • Mistral Moderation 2 与 Labs 实验模型 —— 部分端点在 API 价表标为零价；访问 API 需先开通计费<br>• Vibe 和 Studio —— Free mode 提供月度体验额度，范围以对应产品条款为准 |
| **注册福利 / 账户赠送** | Free mode 有月度 Vibe / Studio 体验预算；API 调用需开通计费。Moderation 2 与 Labs 的个别零价端点按价表使用。 |
| **额度有效期** | Vibe / Studio Free mode 的体验额度按月；API 端点价格和 Labs 可用性以实时文档为准 |
| **前置条件 / 限制** | 邮箱注册并验证手机号 |
| **免费层限制 / 注意事项** | • Free mode 不含 API 权限；创建 API Key 及调用 API 需开通计费<br>• Labs 端点面向实验，模型可能调整或退役；Moderation 2 的零价只适用于该端点 |
| **邀请 / 特惠活动** | 开放权重模型可下载；提供企业私有化部署；2026-09 宣布完成 €3B 融资。 |
| **实时巡检证据** | • 是的，您可以在任何地方自行托管我们的模型。开放权重模型（例如 Mistral 7B）是 Apache 2.0 许可用于研究/个人使用；<br>• 是的，Mistral Enterprise 计划包括自定义 SLA、专门支持和私有部署。联系我们了解更多详情。 |
| **官方直达** | [API Key 控制台直达](https://console.mistral.ai/api-keys/) ｜ [官方主页](https://mistral.ai/) ｜ [API 定价](https://docs.mistral.ai/inference/pricing) ｜ [模型文档](https://docs.mistral.ai/models) ｜ [新闻动态](https://mistral.ai/news/) |
| **特别说明** | 旧“€5 赠金 / 1 RPS 免费层 / open-mistral-7b / Mixtral / Pixtral-12B”在现行官方页面无据或已列入 deprecated/retired 表。 |

### 32. Groq Cloud (LPU 推理)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Groq Cloud (LPU 推理)](https://groq.com/) |
| **免费模型与额度** | • `openai/gpt-oss-120b`、`openai/gpt-oss-20b` —— 免费层 **10 RPM / 100 RPD / 8K TPM / 200K TPD**<br>• `qwen/qwen3.8-27b` —— 免费层 **10 RPM / 100 RPD / 8K TPM / 200K TPD**<br>• `openai/gpt-oss-safeguard-20b` —— 免费层 **3 RPM / 100 RPD / 2K TPM / 200K TPD**（限额明显更低）<br>• `meta-llama/llama-prompt-guard-2-22m`、`meta-llama/llama-prompt-guard-2-86m` —— 免费层 **10 RPM / 100 RPD / 15K TPM / 500K TPD**<br>• `canopylabs/orpheus-v1-english`、`canopylabs/orpheus-arabic-saudi`（TTS） —— 免费层 **10 RPM / 100 RPD / 1.2K TPM / 3.6K TPD**<br>• `whisper-large-v3`、`whisper-large-v3-turbo`（STT） —— 免费层 **10 RPM / 100 RPD / 1.8K ASH / 7.2K ASD**<br>• 免费层为组织级计量、缓存命中 token 不计入限速；更高限额 / Batch / Flex 需升级 Developer plan；旧 Llama-3.1-8b / Llama-3.3-70b 未出现在免费层速率表中 |
| **注册福利 / 账户赠送** | **Free Plan 免费层长期存在**（官方速率文档），邮箱注册即得 API Key、免信用卡；更高限额 / Batch / Flex 需升级付费 Developer plan |
| **额度有效期** | 限额按分钟与按天滚动重置 |
| **前置条件 / 限制** | 邮箱注册即可获取 API Key，免信用卡 |
| **免费层限制 / 注意事项** | • 免费层只覆盖 gpt-oss / Qwen / 部分工具模型（gpt-oss 为 10 RPM / 100 RPD / 8K TPM，组织级计量）；**旧 Llama-3.1-8b、Llama-3.3-70b 已转 Enterprise 付费**，按旧清单调用会扣费<br>• Batch、Flex、更高限额需付费 Developer plan；缓存命中的 token 不计入限速 |
| **邀请 / 特惠活动** | **定价页已下线**：`groq.com/pricing` 现跳官方首页（2026-11-03 复核），付费档位与单价改在控制台查看；自研 LPU 硬件推理速度快。 |
| **实时巡检证据** | • 示例：假设您的 RPM = 50，TPM = 200K。如果您在一分钟内仅使用 100 个令牌发送 50 个请求，即使您没有看到，您也会达到限制... |
| **官方直达** | [API Key 控制台直达](https://console.groq.com/keys) ｜ [快速开始文档](https://console.groq.com/docs/quickstart) ｜ [官方主页](https://groq.com/) ｜ [速率限制文档](https://console.groq.com/docs/rate-limits) ｜ [模型清单](https://console.groq.com/docs/models) ｜ [控制台限额页（登录后可见本组织额度）](https://console.groq.com/settings/limits) |
| **特别说明** | 旧“30 RPM / 14,400 RPD / 6,000 TPM 统一限额”及 Mixtral-8x7B、Gemma-2-9B 模型均已过时/下架。 |

### 33. Hugging Face (Inference Providers)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Hugging Face (Inference Providers)](https://huggingface.co/) |
| **免费模型与额度** | • 无免费模型 —— 官方已取消 Free Users 的每月免费额度，调用 Inference Providers 需充值或开通 PRO |
| **注册福利 / 账户赠送** | 免费用户**无免费额度**（已取消原每月 $0.10 免费试用额度），需购买额度或升级为 PRO 用户；PRO 会员 **$9/月**含每月 **$2** 通用推理额度 |
| **额度有效期** | PRO 会员额度**按月发放**；免费用户无额度 |
| **前置条件 / 限制** | 注册 Hugging Face 账号并生成 Access Token；需充值或升级 PRO |
| **免费层限制 / 注意事项** | • 官方已正式取消免费用户的每月 $0.10 额度，未付费免费账号无法免费调用 Inference Providers API<br>• PRO 用户每月含 $2 通用额度，可用于 Inference Providers、Inference Endpoints、Spaces 硬件等 |
| **邀请 / 特惠活动** | PRO 会员 **$9/月**，含每月 **$2** 通用推理额度。 |
| **实时巡检证据** | • 当您通过 Hugging Face 发送请求时，您的每月积分会自动应用。对于团队或企业组织，积分由所有成员共享。<br>• 8× ZeroGPU 配额和最高队列优先级 |
| **官方直达** | [官方主页](https://huggingface.co/) ｜ [Inference Providers 定价](https://huggingface.co/docs/inference-providers/pricing) ｜ [会员定价](https://huggingface.co/pricing) |
| **特别说明** | 高并发生产场景建议使用 Dedicated Endpoints。 |

### 34. OpenRouter (模型统一网关)

| 字段 | 详情 |
|------|------|
| **平台名称** | [OpenRouter (模型统一网关)](https://openrouter.ai/) |
| **免费模型与额度** | • 免费推理可用 **`openrouter/free` 或目录内的 `:free` 模型**。平台免费模型限速 **20 RPM**；每日 **50 次**（累计购买不足 $10 credits）或 **1,000 次**（累计购买达 $10 credits 阈值；官方称实际从阈值下浮 1 credit、即 9 credits 起即按 1,000 次档计）。失败请求同样计入每日上限。<br>• `openrouter/free` 从符合请求能力要求的可用免费模型中随机选择。需要指定模型时，从当前目录选独立的 `:free` 条目。 |
| **注册福利 / 账户赠送** | 免费模型**无需充值**即可调用，邮箱或 GitHub 登录创建 API Key、免信用卡；免费模型 **20 RPM、每日 50 次**，累计购买满 10 credits（表格阈值）后日限升至 1,000 次；官方说明为吸收凑整与充值手续费，实际自阈值下浮 1 credit（即 9 credits）起就按更高日限计 |
| **额度有效期** | 免费请求额度按日刷新，具体模型随上游供给调整 |
| **前置条件 / 限制** | 邮箱或 GitHub 登录创建 API Key，免信用卡 |
| **免费层限制 / 注意事项** | • 免费路由的实际模型随请求和上游供给变化，上游限流或容量不足时可能返回 429。<br>• 自行配置付费模型作为回退时，实际命中付费模型会按量计费。<br>• 账户余额为负时，免费模型调用也会被限制。<br>• 只有所有候选模型端点均免费且不使用付费插件的请求才跳过预算检查；付费网页搜索等辅助服务可能另计费，即使模型调用失败也不代表工具免费。 |
| **邀请 / 特惠活动** | 一个 API Key 统一切换全球多家模型厂商；购满 10 credits 可将免费模型日限提升至 1,000 次。 |
| **实时巡检证据** | • 帐户余额，您在整个帐户中的可用积分。如果您的帐户信用余额为负，您可能会看到 402 错误，包括免费模型。添加学分到 p…<br>• 我们在企业计划中提供 OpenRouter 费用折扣。 We do not discount inference.<br>• 不需要。推理按每个计划的提供商标价计费。 OpenRouter 的费用是在您购买积分时收取的，标准版为 5.5%，商业版为 8%，个人购买时不收取… |
| **官方直达** | [API Key 申请直达](https://openrouter.ai/keys) ｜ [官方主页](https://openrouter.ai/) ｜ [速率限制文档](https://openrouter.ai/docs/api_reference/limits) ｜ [Free Models Router](https://openrouter.ai/openrouter/free) ｜ [免费模型列表](https://openrouter.ai/models?max_price=0) |
| **特别说明** | 旧举的 llama-3.3-70b / gemini-2.0-flash-exp / deepseek-r1 / qwen-2.5-72b :free ID 均已下架。 |

### 35. Cloudflare Workers AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/) |
| **免费模型与额度** | • 目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-70b-fp8`、`@cf/openai/gpt-oss-120b/20b`、`@cf/qwen/qwen3.8-27b` 等；部分模型（例如 `@cf/zai-org/glm-5.3`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`）**需 Workers Paid 或预付 AI Gateway credits**<br>• 下列模型需 Workers Paid 或预付 AI Gateway credits，不能仅凭免费账户使用：`@cf/moonshotai/kimi-k2.6`、`@cf/moonshotai/kimi-k2.7-code`、`@cf/zai-org/glm-5.2`、`@cf/zai-org/glm-5.3`、`@cf/zai-org/glm-5.3-flash`、`@cf/deepseek-ai/deepseek-v4-flash-0731`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`、`@cf/deepseek-ai/deepseek-v4.1-flash-1214`、`@cf/deepseek-ai/deepseek-v4-pro-0813`、`@cf/thinkingmachines/inkling-2-small`。 |
| **注册福利 / 账户赠送** | 注册 Cloudflare 账号即可使用、免绑卡；超额后开通 Workers Paid 按 **$0.011 / 1,000 Neurons** 计费（官方定价页原文） |
| **额度有效期** | **每日 UTC 0 点重置** |
| **前置条件 / 限制** | 注册 Cloudflare 账号即可使用，免绑卡 |
| **免费层限制 / 注意事项** | • 免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid<br>• 限速按任务类型划分：Text Generation 模型默认限速 300 请求/分钟；System One 模型（clef、clairic 系列）限速 500 请求/分钟；要求付费计费方式的模型按账户、按模型限速，Workers Paid 为 20 请求/分钟，预付 AI Gateway credits 为 50 请求/分钟<br>• 免费层主要面向 Workers 平台内调用；Neurons 换算随模型不同 |
| **邀请 / 特惠活动** | 与 Cloudflare Workers、Vectorize 向量库、AI Gateway 边缘集成。 |
| **实时巡检证据** | • 1 Workers Free 计划包括有限的 Workers KV 使用。日常的<br>• 每分钟 720 个请求 |
| **官方直达** | [Workers AI 文档](https://developers.cloudflare.com/workers-ai/) ｜ [模型目录](https://developers.cloudflare.com/workers-ai/models/) ｜ [定价说明](https://developers.cloudflare.com/workers-ai/platform/pricing/) ｜ [配额与限制](https://developers.cloudflare.com/workers-ai/platform/limits/) |
| **特别说明** | 超额后开通 Workers Paid 按 **$0.011 / 1,000 Neurons** 计费（官方定价页原文）。 Gemma 4 26B 示例：输入每百万 9,091 Neurons，输出每百万 27,273 Neurons；单独计算约 110 万输入或 36.7 万输出 tokens/日，实际混合消耗共享每日 10,000 Neurons。 |

### 36. Cohere

| 字段 | 详情 |
|------|------|
| **平台名称** | [Cohere](https://cohere.com/) |
| **免费模型与额度** | • `Command A+`、`Command A Reasoning`、`Command A Translate`、`Command A Vision`、`Command A`、`Command R+`、`Command R`、`Command R7B`、`North Mini Code` —— 免费评估密钥 **每月 1,000 次调用免费**，Chat 端点 评估速率 **20 req/min**<br>• `Embed` —— 文本 评估速率 **2,000 inputs/min**，图像 `Embed (Images)` 评估速率 **5 inputs/min**，`EmbedJob` **5 req/min**<br>• `Rerank` —— 评估速率 **10 req/min**<br>• `Audio Transcriptions` —— 评估速率 **20 req/min、每月 1,000 次**<br>• `Parse` / `Default` —— 评估速率 **500 req/min**；`Tokenize` —— 评估速率 **100 req/min** |
| **注册福利 / 账户赠送** | 免费评估密钥每月最多 1,000 次 API 调用，仅供非商业开发测试。邮箱注册，免信用卡。 |
| **额度有效期** | 按月重置；无公开固定结束日期。 |
| **前置条件 / 限制** | 邮箱注册即可，免信用卡；仅供非商业开发测试。 |
| **免费层限制 / 注意事项** | • 免费评估密钥仅供非商业开发测试；不允许生产或商业用途。<br>• 每月总计最多 1,000 次 API 调用；Chat 20 RPM、Rerank 10 RPM、Embed 2,000 inputs/min（图像 5 inputs/min）、Audio Transcriptions 20 req/min。 |
| **邀请 / 特惠活动** | Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 20 req/min、Parse 500 req/min。另提供免费 Evaluation Key（与生产级限速相同，需联系 sales@cohere.com 申请）；生产 key 按量计费 |
| **实时巡检证据** | • 试用密钥是免费的，但使用次数有限。<br>• 试用密钥（以及较新的 Chat 模型变体上的产品密钥）每月仅限 1,000 次 API 调用。<br>• 如果您有任何疑问或想要讨论提高速率限制的问题，请联系 support@cohere.com。 |
| **官方直达** | [API Key 控制台直达](https://dashboard.cohere.com/api-keys) ｜ [官方主页](https://cohere.com/) ｜ [定价页](https://cohere.com/pricing) ｜ [速率限制文档](https://docs.cohere.com/docs/rate-limits) |
| **特别说明** | 官方自助免费密钥名称为 Trial Key；另外的 Evaluation Key（需官方批准、生产级速率）以及按量计费 Production Key 是不同产品。 |

### 37. NVIDIA NIM (API Catalog)

| 字段 | 详情 |
|------|------|
| **平台名称** | [NVIDIA NIM (API Catalog)](https://build.nvidia.com/) |
| **免费模型与额度** | • [官方 Free Endpoint 动态目录](https://build.nvidia.com/models?filters=nimType%3Anim_type_preview)（2026-12-24 核对显示 28 个，包含多种模态而非全部对话模型），例如 kimi-k3.1-pro、minimax-m3.1-flash、Nemotron 3.5 Super、Step 5 Preview；模型与限速以目录及账户为准。<br>• **免费端点按用户量共享容量**：高峰期排队、响应明显变慢（官方未承诺可用性），适合试用与轻量调用，不建议压生产流量 |
| **注册福利 / 账户赠送** | NVIDIA Developer Program 常设免费 NIM 端点，仅供开发、测试和评估。 |
| **额度有效期** | 按免费开发者计划及端点条款使用，未公布固定结束日期。 |
| **前置条件 / 限制** | 注册 NVIDIA 开发者账号 |
| **免费层限制 / 注意事项** | • 多数模型此前公开限速约 **40 RPM、不按 token 计费**；仅供开发、测试和评估，官方条款不许生产使用<br>• 模型目录变动频繁（旧 nemotron-4-340b、llama-3.1-405b 已撤出）；生产用量需走各模型厂商或 NIM 自建 |
| **邀请 / 特惠活动** | 支持一键导出 NIM Docker 容器镜像本地部署；NVIDIA AI Enterprise 90 天评估是独立企业试用，另见官方条款。 |
| **实时巡检证据** | • 免费套餐的运行有速率限制 - 大多数型号每分钟最多 40 个请求 (RPM)，并且没有按令牌计费。您的个人速率限制显示在破折号的右上角......<br>• 创建并验证您的帐户以解锁对 NVIDIA NIM API 的完全访问权限。 |
| **官方直达** | [体验中心](https://build.nvidia.com/) ｜ [免费端点目录（Free Endpoint 筛选）](https://build.nvidia.com/models?filters=nimType%3Anim_type_preview) ｜ [API 模型目录](https://docs.api.nvidia.com/nim/reference/llm-apis) ｜ [开发者与 Enterprise 评估区别](https://docs.api.nvidia.com/nim/docs/product) ｜ [官方账户验证问题说明](https://forums.developer.nvidia.com/t/account-access-verification-update/360900) ｜ [账户验证支持](https://forums.developer.nvidia.com/t/resolving-account-access-issues/345920) ｜ [开发者条款](https://developer.nvidia.com/legal/terms) |
| **特别说明** | “1,000 credits / 90 天”等旧数字在现行公开页面查不到；免费层 40 RPM 为官网当前公示；旧 nemotron-4-340b、llama-3.1-405b 已不在现行目录。 NVIDIA 官方论坛已确认账号验证存在困难，近期仍有中国大陆 +86 手机号无法通过验证、无法创建 API Key 的反馈；不代表所有地区或账号均不可用，暂不列首选。 |

### 38. Meta Llama (开源权重)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Meta Llama (开源权重)](https://ai.meta.com/) |
| **免费模型与额度** | • **`Llama 4 Scout`**（17B 激活/109B 总参，10M 上下文）与 **`Llama 4 Maverick`**（17B 激活/400B 总参，原生多模态，2025-04-05 发布）—— **开源权重免版税授权**（Llama 4 Community License 原文 “royalty-free”），可自行部署或经 Groq/Cerebras/Cloudflare/Together/DeepInfra 等托管平台免费/低价调用；Llama 3.x 系列仍可用 |
| **注册福利 / 账户赠送** | 权重本身**免费免版税**（自托管零授权费）；许可限制：上自然月活跃用户超过 **7 亿（700 million MAU）** 的实体需另行向 Meta 申请授权 Meta 托管 Model API 提供 Muse 系列，按量付费，未核实通用免费层。 |
| **额度有效期** | 永久有效（遵守许可条款） |
| **前置条件 / 限制** | 遵守 Llama 4 社区许可；上自然月活跃用户超过 **7 亿（700 million MAU）** 的实体需另行向 Meta 申请授权 Model API 另需符合官方账号地区资格和付款条件。 |
| **邀请 / 特惠活动** | 主流推理平台（Groq、Cerebras、Cloudflare、Together、DeepInfra 等）均托管 Llama 4。 |
| **实时巡检证据** | • LLAMA 4 社区许可协议 |
| **官方直达** | [Meta AI 开发者站](https://dev.meta.ai/) ｜ [Llama 4 许可协议](https://github.com/meta-llama/llama-models/blob/main/models/llama4/LICENSE) ｜ [Hugging Face 组织](https://huggingface.co/meta-llama) |
| **特别说明** | Llama 4 等开放权重自托管与 Meta 托管 Muse Model API 不同；Muse Spark Open/Glimmer 开放权重不代表官方托管免费。 |

### 39. Cerebras Inference (晶圆级推理)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Cerebras Inference (晶圆级推理)](https://www.cerebras.ai/) |
| **免费模型与额度** | • **`inkling-2-small`** —— Free Trial 层限额 **15 RPM / 30K uncached TPM（150K total TPM）/ 1M TPH / 1M TPD**；单请求限 2 张图片、10 MiB 请求载荷（评估可用至 2027 年 1 月 13 日）<br>• **`gpt-oss-120b`** —— Free Trial 层限额 **5 RPM / 30K uncached TPM（90K total TPM）/ 1M TPH / 1M TPD**<br>• **`qwen-3.8-27b`** —— Free Trial 层限额 **300 RPM / 150K uncached TPM（临时提升至 750K total TPM）/ 无小时与每日限制**；单请求限 2 张图片、10 MiB 请求载荷<br>• Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时） |
| **注册福利 / 账户赠送** | **Free Trial 赠金制**：注册后得 **$5 免费额度**（添加验证付款方式后发放），**30 天有效**（官方定价页 “Get started with $5 in free credits”） |
| **额度有效期** | **30 天** |
| **前置条件 / 限制** | 注册账号；$5 赠金需添加验证付款方式 |
| **邀请 / 特惠活动** | Developer (Pay as You Go) 层：inkling-2-small 为 500 RPM / 100K uncached TPM（500K total TPM）；gpt-oss-120b 为 1K RPM / 500K uncached TPM（1.5M total TPM）；qwen-3.8-27b 为 300 RPM / 150K uncached TPM（临时提升至 750K total TPM），无小时与每日 Token 限制。 |
| **实时巡检证据** | • 为复杂的实时智能体构建的美国顶级开放权重模型，现在在 Cerebras 上，6x 比 GPU 更快。<br>• 当您使用 5 美元的免费试用积分时，这些限制适用。<br>• 任何指标都可以触发速率限制，以先到者为准。例如，您的速率限制为 50 RPM 和 200K TPM。如果您仅用 100 tok 一分钟提交 50 个请求…… |
| **官方直达** | [官方主页](https://www.cerebras.ai/) ｜ [速率限制文档](https://inference-docs.cerebras.ai/support/rate-limits) ｜ [模型清单](https://inference-docs.cerebras.ai/models/overview) ｜ [定价中心](https://www.cerebras.ai/pricing) |
| **特别说明** | 旧“永久免费 Developer Tier / 30 RPM / 60K TPM / Llama 3.1/3.3”均已过时；Llama 模型已不在公共目录。 |

### 40. Together AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Together AI](https://www.together.ai/) |
| **免费模型与额度** | • `Prism-ML/Ternary-Bonsai-27B`（Ternary Bonsai 27B）—— Serverless 定价输入、输出均为 Free；仍需达到组织首充 $15 门槛，不能视为免付款免费 API。<br>• `together/Tev1-4B-experimental` 已于 2026-12-09 从 Serverless 下线，且不支持按需专用端点，旧免费输出价格不再适用。<br>• **平台调用限制**：首次充值至少 $15 后方能解除 Limited 档；免费赠额不计入门槛。 |
| **注册福利 / 账户赠送** | **无免费试用 / 无赠送**：官方计费文档明确“Together AI doesn’t currently offer free trials. To use the platform, you must purchase at least $15 of credits. Free credits on your balance don’t count toward this minimum.”——首次充值最低额为 $15（后续充值最低 $5），赠额不计入充值门槛；预付余额不过期（“prepaid balance credits in your Together AI account do not currently have an expiration date”） |
| **额度有效期** | 预付余额不过期；无免费额度 |
| **前置条件 / 限制** | 注册账号并完成组织首次最低 $15 充值（后续充值最低 $5） |
| **邀请 / 特惠活动** | 无 |
| **实时巡检证据** | • 您有积分，但平台仍处于锁定状态：免费积分不会提升有限等级。购买价值至少 15 美元的积分。<br>• 如果您不确定要使用哪种视觉模型，请从 Qwen3.5 9B (Qwen/Qwen3.5-9B) 开始。有关特定于模型的速率限制，请参阅速率限制。 |
| **官方直达** | [API Key 设置直达](https://api.together.ai/settings/api-keys) ｜ [官方主页](https://www.together.ai/) ｜ [计费文档](https://docs.together.ai/docs/administration/credits) ｜ [定价页面](https://www.together.ai/pricing) |
| **特别说明** | 旧“注册送 $5（3 个月）”说法与官方计费文档矛盾。 Spot 型号 deepseek-ai/DeepSeek-V4.1-Flash-1214-spot 现价每百万 tokens 输入 $0.075、缓存 $0.0015、输出 $0.30；不同于标准按量 SKU。 |

### 41. Fireworks AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Fireworks AI](https://fireworks.ai/) |
| **免费模型与额度** | • `Inkling 2 Small` —— 训练限时免费（截止 2027-01-07）<br>• `GLM-5.3-Flash` —— 训练限时免费（截止 2027-01-07） |
| **注册福利 / 账户赠送** | 无已核实的免费推理额度。 |
| **额度有效期** | 免费训练活动截止 2027-01-07。 |
| **前置条件 / 限制** | 常规服务采用预付费积分制，使用时扣减额度。官方定价页已移除免费训练「免信用卡」的说明。 |
| **免费层限制 / 注意事项** | • 活动覆盖 Inkling 2 Small 与 GLM-5.3-Flash 的训练。推理调用按 Serverless 规则另计费。 |
| **邀请 / 特惠活动** | Inkling 2 Small 与 GLM-5.3-Flash 免费训练活动截止 2027-01-07。Batch 批处理推理按 Serverless 定价的 5 折计费。 |
| **实时巡检证据** | • 免费训练 Inkling 2 Small 和 GLM-5.3-Flash<br>• 缓存是自动的，无需设置，也无需写入费用。默认情况下，缓存输入账单可享受 50% 的折扣，部分型号可享受更大的折扣。<br>• 默认情况下，空闲部署在一小时后缩减为零。区域限制部署的价格为 1.5x。预留 GPU，通常为一年，以保证容量，更高...... |
| **官方直达** | [API Key 控制台直达](https://app.fireworks.ai/settings/users/api-keys) ｜ [官方主页](https://fireworks.ai/) ｜ [定价说明](https://fireworks.ai/pricing) ｜ [Serverless 计费文档](https://docs.fireworks.ai/serverless/pricing) ｜ [Inkling 2 Small 与 GLM-5.3-Flash 免费训练公告](https://fireworks.ai/blog/train-inkling-2-small-and-glm-5.3-flash-for-free) |
| **特别说明** | 现行 serverless 价目表中已无 Llama 聊天模型单列（未列名模型按尺寸档位计费）。 新列 Standard 费率（输入/缓存/输出，美元/百万 tokens）：Kimi K3.2 Flash $0.30/$0.006/$1.20；Muse Spark Open Ultra-fast (Preview) $3.125/$0.375/$10.625；NVIDIA Nemotron 3.5 Super VL $0.20/$0.04/$0.50。标准 Muse Spark Open 仅美国容量且免 50% US-only 附加费，Ultra-fast Preview 不限于美国容量。 Kimi K3.2 Flash 的 Flex 缓存输入限时为 $0.00/百万 tokens（至 2027-01-31），之后恢复为 $0.003/百万 tokens；仅适用 Flex，不适用 Standard 或 Spot。Flex 输入 $0.15、输出 $0.60/百万 tokens 仍按量付费，不等于免费推理。 |

### 42. DeepInfra

| 字段 | 详情 |
|------|------|
| **平台名称** | [DeepInfra](https://deepinfra.com/) |
| **免费模型与额度** | • **无免费模型层**，官方现行价目表中的代表模型（美元/百万 tokens，输入/输出）包括 DeepSeek-V4.1-Flash（$0.14/$0.42）、DeepSeek-V4.1-Flash-1214（$0.098/$0.294）、DeepSeek-V4-Pro（$1.30/$2.60）、DeepSeek-V4-Flash（$0.09/$0.18；0731 版本为 $0.06/$0.18），实际调用需绑卡或预付。 |
| **注册福利 / 账户赠送** | **无注册赠送额度**：官方定价页与文档均未标注（官方原文 “You have to add a card or pre-pay or you won't be able to use our services.”）；DeepStart 初创扶持为申请制、金额未公开 |
| **额度有效期** | 以官方定价页为准 |
| **前置条件 / 限制** | 支持 GitHub/Google/邮箱/SSO 登录（登录免卡，实际调用需加卡或预付） |
| **邀请 / 特惠活动** | Batch 8 折；DeepStart 初创项目需提交公司/融资信息申请，金额未公开。Qwen4-35B-A3B 当前定价页显示 20% off（每百万 tokens：输入 $0.048、缓存输入 $0.0024、输出 $0.288），未公示优惠结束日，仍按量付费。 |
| **实时巡检证据** | • 我们的系统将根据您的需求自动将模型扩展到更多硬件。每个帐户从每个公共模型 200 个并发请求开始，您可以请求更高的…… |
| **官方直达** | [API Key 控制台直达](https://deepinfra.com/dash/keys) ｜ [官方主页](https://deepinfra.com/) ｜ [模型价格表](https://deepinfra.com/pricing) ｜ [开发者文档](https://docs.deepinfra.com/) |
| **特别说明** | 旧“注册送 $1.80”说法在现行官方页面无据；接口兼容 OpenAI。当前定价页 gemini-3.7-flash 输入 $1.50、输出 $7.50/百万 tokens，均按量付费。 |

### 43. Nebius (Token Factory / AI Cloud)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Nebius (Token Factory / AI Cloud)](https://nebius.com/) |
| **免费模型与额度** | • **无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云按需 B300 $9.50/h、B200 $8.50/h、H200 $5.40/h、H100 $4.50/h 等 |
| **注册福利 / 账户赠送** | **无自动赠送额度**：常规注册无免费额度（常规首充最低门槛为 $25）；免费额度仅通过官方活动 **promo code** 发放。持有 **$25 或以上** promo code 可直接激活账单且**无需绑卡**；低于 $25 的 promo code 则需绑卡并首充 $5 转入余额 |
| **额度有效期** | promo code 有效期以活动规则为准 |
| **前置条件 / 限制** | 注册 Nebius 账户；若持有 ≥$25 的 promo code 无需绑卡即可激活，常规使用或持有 <$25 promo code 需绑卡 |
| **邀请 / 特惠活动** | Startup program / Research grants 可申请（无公开金额）。 |
| **实时巡检证据** | • 应用促销代码即可获得 Nebius AI Cloud 资源的免费积分。<br>• 低于 25 美元：您需要添加银行卡以支付 5 美元的首付款。您的促销积分将添加到您的余额中。 |
| **官方直达** | [官方主页](https://nebius.com/) ｜ [价格说明](https://nebius.com/prices) ｜ [Promo code 文档](https://docs.nebius.com/signup-billing/payments/promo-codes) ｜ [Token Factory](https://tokenfactory.nebius.com/) |
| **特别说明** | 旧“注册送 $25 启动金”系对绑卡扣款转余额的误读。 |

### 44. Stability AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Stability AI](https://stability.ai/) |
| **免费模型与额度** | • `Stable Audio 3.0` —— 8 积分，使用 fine_tunes 中的每个 Signature Model 另加 2 积分<br>• Signature Models 数据集 profiling 与 checkpoint finalizing —— 免费 |
| **注册福利 / 账户赠送** | 新账号赠送 **25 积分**（官方 API 定价页原文：**“Get started with 25 free credits”**，可在账户页查看余额，用完即止）；开源权重自托管为零成本长期路径 |
| **额度有效期** | 赠送积分用完即止（以账户页显示为准） |
| **前置条件 / 限制** | API 需注册平台账号；开源权重自行下载部署 |
| **免费层限制 / 注意事项** | • 25 积分按图像生成次数消耗，通常只够少量出图，用完即止、不重置<br>• 真正长期免费的路径是**开源权重自托管**：Community License 仅限年营收 < 100 万美元的组织/个人（含商用），超过需企业授权 |
| **邀请 / 特惠活动** | **Stability AI Community License**：年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需申请企业授权。 |
| **实时巡检证据** | • 开始使用 25 个免费积分。检查您的积分余额并在您的帐户页面上购买额外的积分。<br>• Stability AI 社区许可证允许收入低于 100 万美元（或本地……）的个人或组织对核心模型进行研究、非商业和商业用途。 |
| **官方直达** | [API 定价（25 free credits 说明）](https://docs.stability.ai/pricing) ｜ [社区许可协议](https://stability.ai/license) ｜ [Stable Image 模型页](https://stability.ai/stable-image) |
| **特别说明** | 图像/视频生成模型厂商；25 积分为注册赠送，开源部署为零成本长期路径。 |

### 45. AI21 Labs

| 字段 | 详情 |
|------|------|
| **平台名称** | [AI21 Labs](https://www.ai21.com/) |
| **免费模型与额度** | • **无可核实的 Studio 免费推理端点**；Jamba API 已下线。 |
| **注册福利 / 账户赠送** | 现行平台的公开免费额度尚未核实。 |
| **额度有效期** | 无已核实的免费推理权益。 |
| **前置条件 / 限制** | — |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 从免费试用开始，无需信用卡，然后根据使用情况付费。 |
| **官方直达** | [官方主页](https://www.ai21.com/) ｜ [定价页面](https://www.ai21.com/pricing/) ｜ [Jamba 与 Maestro API 下线公告](https://docs.ai21.com/august-deprecation-notice) |
| **特别说明** | Jamba、Maestro API 和 File library 已下线。旧价格页仍显示旧模型与免卡试用，不能验证当前可调用性。 |

### 46. Jina AI (Reader / Embeddings / Reranker)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Jina AI (Reader / Embeddings / Reranker)](https://jina.ai/) |
| **免费模型与额度** | • **Reader API**（r.jina.ai 网页转 Markdown）—— 免 key **20 RPM**、免费 key **500 RPM**<br>• `jina-embeddings-v5`、`jina-reranker-v3.5` —— 共享新用户 Key 的一次性 **10M tokens** 免费额度，限非商用<br>• jina-embeddings-v4 —— 官方说明基于 Qwen2.5-VL 的研究许可，通过 API 免费提供，仅限研究和非商用，吞吐受限，不适合生产；未承诺无限量或永久。 |
| **注册福利 / 账户赠送** | 新用户在 jina.ai/api-key 官网亲自创建 API Key，符合条件含一次性 **10M tokens 免费额度**，限非商用；机器人、脚本、AI Agent 或控制台创建的 Key 不赠额，达到当日免费 Key 上限时新 Key 也无额度；用尽后可购买 token 包。 |
| **额度有效期** | 注册赠额用完即止；Reader 网页转 Markdown 另有免 Key 用量（20 RPM） |
| **前置条件 / 限制** | 通过 jina.ai/api-key 亲自创建 Key；仅人工创建且当日免费 Key 名额未用尽时含赠额，dashboard、机器人和脚本/AI agent 创建的 Key 不赠额；Reader 的免 Key 入口独立。 |
| **免费层限制 / 注意事项** | • Embeddings / Reranker 使用新用户一次性赠额；各端点请求和 token 速率上限见官方文档<br>• 免费赠额仅限非商用；用尽后可购买 token 包。Reader 可免 Key 使用，限 20 RPM |
| **邀请 / 特惠活动** | Reader 加 r.jina.ai 前缀即可提取任意网页清洁文本/Markdown。 |
| **实时巡检证据** | • 带有 10M 代币的免费 API 密钥<br>• 一个 API 密钥涵盖所有 Jina 搜索基础产品。免费密钥附带 **10M 免费代币**。<br>• 有关我们的培训流程、数据源和评估的详细信息，请参阅 arXiv 上的技术报告。 jina-embeddings-v5 文本模型经过两种训练…… |
| **官方直达** | [API 定价](https://jina.ai/api-dashboard/pricing/) ｜ [Reader](https://jina.ai/reader/) ｜ [Embeddings](https://jina.ai/embeddings/) ｜ [Reranker](https://jina.ai/reranker/) |
| **特别说明** | 旧“100 万 tokens”说法已过时（现为 10M）；v3/v2 模型已被 v5/v3.5 取代。 |

### 47. Morph Labs

| 字段 | 详情 |
|------|------|
| **平台名称** | [Morph Labs](https://www.morphllm.com/) |
| **免费模型与额度** | • 现行公开定价列出的托管开源模型（OpenAI 兼容，均为 1M 上下文）：`morph-kimik31`（Kimi K3.1 Pro）、`morph-glm54`（GLM-5.4）、`morph-glm53flash`（GLM-5.3-Flash）、`morph-dsv41flash-1214`（DeepSeek V4.1 Flash 1214）、`morph-ergo`（Amazon Ergo；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-qwen4-35b-a3b`（Qwen4 35B A3B）；标注 Gated 的变体须另行申请。旧每月 200 次免费请求当前适用范围未核实。付费 Ultra **$200/月** 的不限量范围明确为 Kimi K3.1 和 DeepSeek V4.1 Flash，不代表全模型不限量。<br>• 专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，100K 上下文，Pro 为 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Prism `prism-text`（AI 文本检测，$0.042 输入/1M，300 词窗口）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；按每音频小时 45,000 输入 token 计费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；同一音频 token 计量规则） —— 均按价目表单独计价，无独立每月免费算力额度。 |
| **注册福利 / 账户赠送** | 现行公开定价按量充值 $10 起，首次充值赠 $5。旧每月 200 次免费请求的当前可用性与适用范围待核实。 |
| **额度有效期** | 首充赠额有效期以账号实际条款为准；旧免费层是否仍按月重置待核。 |
| **前置条件 / 限制** | 邮箱注册获取 API Key |
| **免费层限制 / 注意事项** | • 旧每月 200 次免费请求的现行范围与资格尚未核实，暂不推荐为免费层<br>• $10 是付费充值起步价，新用户首次充值额外赠 $5；旧随 WarpGrep/Glance 工具附带每月 $10 免费算力额度的说法与官方定价页不符。<br>• Ultra $200/月不限量只适用于 Kimi K3.1 与 DeepSeek V4.1 Flash，不能视作全模型不限量；受审批限制的变体仍须审核。 |
| **邀请 / 特惠活动** | 面向 AI 编程与智能体场景优化推理延迟，兼容 OpenAI SDK；新用户首次充值送 $5（First top-up +$5 free）；另有面向初创公司的 **Startup Credits**（Up to $1K in API credits for startups）。 |
| **实时巡检证据** | • Kimi K3.1 是 Fable 级别，服务速度为 100 tok/s。 GLM-5.4 在针对代理进行调整的内核上与 1M 上下文一起运行，以及开放权重阵容：Qwen4、Amazon Ergo 和 DeepSeek。<br>• 降低 LLM API 成本的实用指南。五个杠杆：模型路由（节省 40-70%）、上下文压缩（减少 50-70% 令牌）、提示优化、缓存（缓存 90%...<br>• 人工智能编码的实际成本是：令牌浪费、代理循环、上下文膨胀、订阅堆叠。 Claude、GPT-5、Gemini 的真实定价数据，以及如何削减 40-70% 的支出。 |
| **官方直达** | [官方定价页](https://www.morphllm.com/pricing) ｜ [官方主页](https://www.morphllm.com/) |
| **特别说明** | 首充赠额属于付费前置优惠；不把旧免费层当作当前可用资格。 |

### 48. Relace

| 字段 | 详情 |
|------|------|
| **平台名称** | [Relace](https://relace.ai/) |
| **免费模型与额度** | • DeepSeek V4.1 Flash —— 按 token 计费、未标注免费额度：输入 $0.10 / 缓存输入 $0.002 / 输出 $0.40（每百万 token）<br>• Kimi K3.1 Pro —— 按 token 计费、未标注免费额度：输入 $1.50 / 缓存输入 $0.15 / 输出 $7.50（每百万 token）<br>• GLM 5.3 —— 按 token 计费、未标注免费额度：输入 $0.75 / 缓存输入 $0.075 / 输出 $2.40（每百万 token） |
| **注册福利 / 账户赠送** | 官方定价页原文：**“All models are billed per token, pay as you go, with no subscription or minimum.”** 页面已不再出现免费套餐（free tier）、Playground 免费测试或任何免费额度表述，全部模型按每百万 token 计费。 |
| **额度有效期** | 不适用（无免费额度，按每次请求的 token 用量实时计费） |
| **前置条件 / 限制** | 在 app.relace.ai 注册并获取 API Key（按 token 付费）；大批量可邮件联系 volume pricing。 |
| **免费层限制 / 注意事项** | • 定价页已无 free tier 表述，明确为“按 token 付费、无订阅或最低消费”<br>• 现行定价页仅列 DeepSeek V4.1 Flash、Kimi K3.1 Pro、GLM 5.3；先前列出的其他模型不再出现在当前表中，不能单据此推断 API 已下线。<br>• 官方称会频繁调价，以请求时 API 返回的价格为准<br>• 同一批模型也可通过 OpenRouter 使用 |
| **邀请 / 特惠活动** | 为编码 Agent 提供低延迟代码变换与检索基础设施，OpenAI 兼容接口。 |
| **实时巡检证据** | • 相同的模型可通过 OpenRouter 获得。要直接使用它们，请在 app.relace.ai 注册并获取 API 密钥。可提供批量定价；电子邮件 eborgnia@relace.ai。<br>• 所有型号均按代币计费，即用即付，无订阅或最低限额。价格以每百万代币美元为单位。 |
| **官方直达** | [定价页（含 free tier 说明）](https://relace.ai/pricing) ｜ [官方主页](https://relace.ai/) |
| **特别说明** | 免费套餐在本页已无任何痕迹，疑似取消；当前为纯按 token 计费的基础设施定价，另提供 OpenRouter 作为接入渠道。 |

### 49. Poolside

| 字段 | 详情 |
|------|------|
| **平台名称** | [Poolside](https://poolside.ai/) |
| **免费模型与额度** | • 代码模型 **`Laguna S 2.1`**（118B 总参/8B 激活，1M 上下文）、**`Laguna XS 2.1`**（33B/3B 激活，256K）—— **限时免费调用**；端点 inference.poolside.ai/v1（OpenAI 兼容），权重在 Hugging Face 发布 |
| **注册福利 / 账户赠送** | 已从申请制转为**开放注册**，官方标注 **“Free to use for a limited time”**（限时免费，截止时间未公布，以官方后续公告为准） |
| **额度有效期** | 限时免费期内有效（以官方后续公告为准） |
| **前置条件 / 限制** | 官网注册获取 API Key |
| **免费层限制 / 注意事项** | • **限时免费且官方未公布截止日**（原文 “Free to use for a limited time”）——随时可能转收费，接入前先看官方公告<br>• 免费的是 Laguna S 2.1 / XS 2.1 两款代码模型；也可经 OpenRouter 的 :free 实例调用 |
| **邀请 / 特惠活动** | 面向软件工程的代码生成/改写模型，支持长上下文仓库级理解。 |
| **实时巡检证据** | • 开始使用Laguna。限时免费使用。 |
| **官方直达** | [模型页](https://poolside.ai/models) ｜ [官方主页](https://poolside.ai/) |
| **特别说明** | 限时免费结束后的定价以 poolside.ai/models 页面公告为准。 |

### 50. Mancer

| 字段 | 详情 |
|------|------|
| **平台名称** | [Mancer](https://mancer.tech/) |
| **免费模型与额度** | • `MythoLite` (LLaMA 2 13B) —— **0 元免费调用**（上下文 2560 tokens，单次输出上限 150 tokens）<br>• 其余模型按 Token 计费 —— 包括 `MythoMax`、`Magnum 72B v4`、`Qwen3.8 27B`、`DeepSeek V4 Flash`、`GLM 4.7`、`GPT OSS 120B` 等 |
| **注册福利 / 账户赠送** | 注册赠金数额未在官方页公示（历史“$1”说法无法复核，不予采信）；免费模型长期可用，付费额度以账户标注为准 |
| **额度有效期** | 免费模型长期可用；付费额度以账户标注为准 |
| **前置条件 / 限制** | 邮箱注册；按 token 消耗计费 |
| **免费层限制 / 注意事项** | • 当前模型列表中仅 `MythoLite` 标注为 **FREE**，其余角色扮演及通用模型（如 MythoMax、Magnum 72B 等）均需消耗积分计费<br>• 若退款导致账户积分变为负数，官方明确仍可继续调用免费模型 |
| **邀请 / 特惠活动** | OpenAI 兼容接口，主打角色扮演/创意写作（RP）场景的无审查模型托管。 |
| **实时巡检证据** | • 有些模型是免费的，而大多数模型都有“每个代币”的信用成本。您可以在仪表板上查看最近查询的令牌计数和信用成本（需要登录）。<br>• 企业帐户可让您注册自动使用计费。每周一次，系统会自动向您收取截至该点之前所用积分的费用。 |
| **官方直达** | [模型页（FREE 标注）](https://mancer.tech/models) ｜ [API 开发者文档](https://mancer.tech/docs-api/) ｜ [定价页](https://mancer.tech/pricing) ｜ [官方主页](https://mancer.tech/) |
| **特别说明** | 免费模型清单以 mancer.tech/models 页面 FREE 标签为准。 |

### 51. Anyscale

| 字段 | 详情 |
|------|------|
| **平台名称** | [Anyscale](https://www.anyscale.com/) |
| **免费模型与额度** | • **无独立免费模型层**：额度用于抵扣 Ray on Anyscale 的 GPU / CPU 算力消耗（VM / K8s 部署），按量计费 |
| **注册福利 / 账户赠送** | 主页标示最高可获 **$500 Credits**（原文："Get started with up to $500 credit"）；定价页注册即送 **$100 Anyscale Credits**（原文："Get started with $100 credit"）；另有 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；项目模板一键启动额度分别为 **Multimodal AI 工作流 $3、LLM 训练与推理 $5、微调 PI0.5 VLA $5**（原文："Launch project with $3"、"Launch project with $5"） |
| **额度有效期** | 官方 pricing 页**未载明** $100 额度的有效期 |
| **前置条件 / 限制** | 注册 Anyscale 账号，**需工作邮箱（work email）**；pricing 页未公示绑卡要求 |
| **邀请 / 特惠活动** | 提供 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；Committed contracts 批量折扣需商务接触。 |
| **官方直达** | [Pricing（$100 额度说明）](https://www.anyscale.com/pricing) ｜ [官方主页](https://www.anyscale.com/) |
| **特别说明** | 本质是托管 Ray 算力平台而非 LLM 免费层，$100 属于算力试用金；无永久免费层。**注意稳定性风险**：官方 2026-07-30 公告已签署被 **Nscale** 收购的最终协议，额度与产品后续政策可能变动。 |

### 52. Munito AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Munito AI](https://munito.ai/) |
| **免费模型与额度** | • deepseek-ai/deepseek-v4.1-flash-1214 —— Free 档每日 100 万 tokens；单次输入输出合计最多 256,000 tokens；模型文档当前为 2.5 RPM、输入 250K TPM、输出 2K TPM。<br>• deepseek-ai/deepseek-v4.1-flash-1017 —— 当前限额页仍列每日 100 万 tokens，已标弃用，旧 ID、别名、替换模型不重复计额。2026-12-22 公告曾列 GLM-5.3-Flash 同为每日 100 万 tokens，现行明确限额名单和模型目录已不再列该型号，实际可用状态及额度待核。其他适用聊天模型文档列每日 400 万，上线与资格以现行目录为准。<br>• OCR：`lightonai/lightonocr-3-4b`、`munito/ocr-auto`，Free 档每组织每模型每分钟 1 页，闲置容量充足时各最高 4 页/分钟；单文档超过 4 页返回 429，无每日页数上限。 |
| **注册福利 / 账户赠送** | Free 档经手机号验证后在闲置容量上推理；DeepSeek-V4.1-Flash-1214 每组织每日 100 万 tokens（含输入、缓存读取及输出）。 |
| **额度有效期** | 常设 Free 档每日 UTC 00:00 重置，零余额可继续使用免费档；官方未公布固定截止日。 |
| **前置条件 / 限制** | 注册并验证手机号；无需充值即可使用 Free 档，实际注册地区及可用容量以官方为准。 |
| **免费层限制 / 注意事项** | • 专属免费用量是组织级、按模型计量；Free 档以低优先级闲置容量提供服务，限流或过载可返回 429 / 503。<br>• 指定模型没有免费档；余额为零仍可继续 Free 档。<br>• 手机号验证支持的地区和账号开通以控制台为准；不可将文档标价或弃用模型按独立免费额度合计。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • DeepSeek-V4.1-Flash-1017 Abliterated 没有免费套餐。在免费套餐中，请求会收到 403 错误码，代码为paid_tier_required。<br>• API 速率限制，429 和 503 · Munito AI |
| **官方直达** | [定价与 Free 档](https://docs.munito.ai/pricing) ｜ [免费限额](https://docs.munito.ai/rate-limits) ｜ [更新与替换公告](https://docs.munito.ai/changelog) ｜ [公司主体](https://legal.munito.ai/notice) |
| **特别说明** | 充值与自动补款另行计费；仅打算使用免费档时勿开启自动充值。 |

### 53. InceptionLabs

| 字段 | 详情 |
|------|------|
| **平台名称** | [InceptionLabs](https://www.inceptionlabs.ai/) |
| **免费模型与额度** |  |
| **注册福利 / 账户赠送** |  |
| **额度有效期** |  |
| **前置条件 / 限制** | 注册 Inception Platform 账号；**免费额度阶段无需信用卡** |
| **免费层限制 / 注意事项** | • Mercury API 正在逐步关停（wind-down），服务保持完全可用至 2026 年 12 月 28 日，之后将无法再访问服务或平台数据<br>• 1 亿 tokens 未说明是否按月重置，按一次性到账规划用量<br>• 免费额度对应 Mercury 系列模型；超出后需到 Billing 添加付款方式按量计费（Mercury 3 优惠价：输入 $0.10 / 输出 $0.35 每百万 tokens） |
| **邀请 / 特惠活动** |  |
| **实时巡检证据** | • 每个 1M 代币输出 0 美元<br>• 每个新帐户都包含 1 亿个免费代币 - 无需支付详细信息。 |
| **官方直达** | [文档 Quick Start（免费额度说明）](https://docs.inceptionlabs.ai/get-started) ｜ [官方主页](https://www.inceptionlabs.ai/) |
| **特别说明** | 第三方情报库所称「1000 万 tokens」少了一个数量级，实际为 **1 亿**。**免费额度写在文档站**（`docs.inceptionlabs.ai/get-started`），根站 `/pricing` 路径 404——只查官网首页会误判为「无免费层」。 |

### 54. Inference.net

| 字段 | 详情 |
|------|------|
| **平台名称** | [Inference.net](https://inference.net/) |
| **免费模型与额度** | • 未核实无需付费的免费推理模型；Inference Pass 是付费订阅。 |
| **注册福利 / 账户赠送** | 控制台有 Credits banner 且团队符合资格时，经手机号验证可免费领取 $5（不购买、不可重复、额度不设到期）；每手机号仅一次。另有首次符合资格付款赠 $5，需先付费。 |
| **额度有效期** | 手机号验证赠额一次性、不设到期；不得当作普遍新客权益或周期刷新。 |
| **前置条件 / 限制** | 注册账号，只有出现 Credits banner 且团队符合资格才可领手机号验证赠额；其他账户须充值或订阅。 |
| **免费层限制 / 注意事项** | • 用户资格与手机验证码实际可用性以控制台为准；余额为零且无其他可用额度时返回 402。 |
| **邀请 / 特惠活动** | 首次符合资格的付款赠 $5；Inference Pass Starter $20/月、Pro $100/月、Fleet $200/月，均为付费订阅。 |
| **实时巡检证据** | • 跨 24 个托管模型和前沿模型的每月推理订阅。专为 Claude Code、OpenCode、Codex 和 Cursor 构建。 |
| **官方直达** | [官方定价](https://inference.net/subscription/) ｜ [API 快速开始](https://inference.net/docs/api/quickstart/) ｜ [数据保留政策](https://inference.net/docs/data-retention/) ｜ [官方主页](https://inference.net/) |
| **特别说明** | 平台已从早期的 Gateway 观测平台转型为托管 Serverless LLM API 平台。提供 OpenAI 兼容端点（`/v1/chat/completions`、`/v1/responses`）以及 Anthropic 原生端点（`/v1/messages`），支持 Prompt Caching，默认开启零数据留存（ZDR）。 广告支持模型涉及向广告合作伙伴分享请求与响应，不等同免费推理。 GLM-5.3 按量价目（每百万 token）为 $0.352 输入 / $0.093 缓存 / $2.06 输出；Kimi K3.1 Pro 为 $1.48 / $0.148 / $7.44。 DeepSeek V4.1 Flash 1214 当前价目（每百万 tokens）：$0.147 输入、$0.007 缓存、$0.161 输出。 |

### 55. NCompass

| 字段 | 详情 |
|------|------|
| **平台名称** | [NCompass](https://ncompass.tech/) |
| **免费模型与额度** | • 无 LLM 模型服务；第三方情报库所称「$100 免费额度 / 低延迟推理平台」**不予采信** |
| **注册福利 / 账户赠送** | **业务已转型，不再是 LLM 推理平台**：官方站现定位为 "GPU performance engineering for opencode"（面向 opencode 工具的 GPU 性能优化），无 LLM API 与免费额度 |
| **额度有效期** | 不适用 |
| **前置条件 / 限制** | 不适用 |
| **邀请 / 特惠活动** | 无。 |
| **官方直达** | [官方站](https://ncompass.tech/) |
| **特别说明** | 复核判定为已转型（非停服），与免费额度无关；条目保留以便下次巡检复核。 |

### 56. Mara

| 字段 | 详情 |
|------|------|
| **平台名称** | [Mara](https://www.mara.com/) |
| **免费模型与额度** | • 未能从当前可访问的官方页面核实可用的 MARA 模型 API 免费权益 |
| **注册福利 / 账户赠送** | 原 MARA Inference Dashboard 已跳转到集团官网，旧套餐入口也不再显示套餐。历史 $5 文案无法验证目前仍可领取。 |
| **额度有效期** | 历史试用的现行领取条件和有效期未确认 |
| **前置条件 / 限制** | 不适用 |
| **邀请 / 特惠活动** | 无。 |
| **官方直达** | [原 Inference Dashboard](https://cloud.mara.com/) ｜ [MARA 季报](https://ir.mara.com/sec-filings/all-sec-filings/content/0001507605-26-000028/mara-20260930.htm) |
| **特别说明** | MARA 季报确认旗下 Exaion 提供面向企业的私有云和推理基础设施，未披露旧开发者控制台赠额。 |

### 57. Regolo.ai (欧盟托管推理)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Regolo.ai (欧盟托管推理)](https://regolo.ai) |
| **免费模型与额度** | • Core Chat 全模型 —— 试用期内 `glm5.2`、`qwen3.8-27b`、`qwen3.5-122b`、`qwen3.5-9b`、`mistral-small-4-119b` 等（价表 Subscription 列均标 Included），**每日 100 万 tokens** |
| **注册福利 / 账户赠送** | **30 天免费试用：每日 100 万 tokens 上限，可用全部 Core Chat 模型**；官方明确 No credit card required、no commitment |
| **额度有效期** | 试用期 **30 天自开通起算**；每日 100 万 tokens 按日重置；官方未公布报名截止日，不能视为长期免费档 |
| **前置条件 / 限制** | 注册账号即开试用，免信用卡；是否需要企业邮箱、有无地区限制官方页面未说明 |
| **免费层限制 / 注意事项** | • 30 天后若不订阅则无法继续以试用条件调用；Core 档 €39.00/月（前 3 个月 70% 折扣），另有 0 月费按量 Pay-as-you-go<br>• 试用档带 Stricter rate limits 与 Fair usage throttling——「每日 100 万 tokens」不等于可高速跑满<br>• 站方自述 European AI Inference API Provider、zero-retention（GDPR 口径）；属供应商自述，未经独立核实 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 开始 30 天免费试用<br>• Core（每天最多 20M 代币）最适合初创公司、研究人员和 PoC 项目，前 3 个月可享受 70% 的折扣。<br>• 决策模型按每百万个输入代币定价。仅针对输入令牌计费，不包含在订阅计划中。 |
| **官方直达** | [定价与试用页](https://regolo.ai/pricing) |

### 58. Novita AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Novita AI](https://novita.ai) |
| **免费模型与额度** | • 未核实当前公开可免费调用的模型；Ling 3.0 Flash Fin 的旧模型价表条目已不可在现行公开价表确认。 |
| **注册福利 / 账户赠送** | Apodex 1.1 Mini 曾上线限免，现行目录未确认仍可免费调用。LLM API 按使用量计费；符合资格的账号可依活动条款用试用额度抵扣，具体以账号可用额度为准。 |
| **额度有效期** | 历史上线活动；当前免费资格未确认 |
| **前置条件 / 限制** | 注册账号并创建 API Key；以模型目录和账户计费条件为准 |
| **免费层限制 / 注意事项** | • Apodex 的历史零价和 Ling 的限免徽章均不足以证明有可用免费额度。调用前核对现行模型目录及账户额度。<br>• Sandbox 免费额度只适用于 Sandbox，Agent 发出的模型请求另行计费。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • Novita LLM API 推断是基于使用情况的。如果您的帐户有符合条件的试用积分，则可以根据优惠条款进行使用。在测试前检查可用信用。萨…<br>• 我已经为我自己的项目使用 Novita 的 API 编写了教程。添加推荐链接需要五分钟，仪表板会准确显示哪些帖子带来了注册。<br>• 我提出了一个微调演示并获得了构建它的学分。完成的存储库现在会从 GitHub 发送稳定的推荐。 |
| **官方直达** | [模型 API 定价表](https://novita.ai/pricing) ｜ [现行模型目录](https://novita.ai/models) ｜ [Apodex 上线促销说明](https://blogs.novita.ai/apodex-1-1-mini-on-novita-ai-api-quickstart-pricing/) |
| **特别说明** | 当前 Ling 3.3 Flash API 每百万 tokens 输入 $0.35、缓存读取 $0.035、输出 $1.40；属按量计费，符合资格的账号可按活动条款使用试用额抵扣，并非免费模型。 |

### 59. Parallel Web API (数据 / 搜索 API)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Parallel Web API (数据 / 搜索 API)](https://parallel.ai) |
| **免费模型与额度** | • Launch — 免费 MCP 网页搜索，非模型推理；按个人使用的可变限速。<br>• Build Web 数据与搜索 API — 共享每月 $5 额度，最多抵扣 5,000 次 Search 请求或 5,000 个 Extract URL；混用按实际单价扣减。 |
| **注册福利 / 账户赠送** | Launch：通过 Parallel MCP 免费使用个人 AI 工具的网页搜索，无需账号，限速随实际使用调整。Build（Pay-as-you-go）：符合条件的绑卡组织每月自动获 $5 免费额度，按各 API 单价抵扣；注册最高另赠 $80，另有最高 $250 startup credits。 |
| **额度有效期** | 每月发放 $5；未用余额月底清零 |
| **前置条件 / 限制** | Launch 免费 MCP 网页搜索无需账号。Build 月度 $5 需绑卡，每张卡仅能为一个组织开通；Marketplace 和后付费组织不符合月度赠额资格。 |
| **免费层限制 / 注意事项** | • 月度额度用尽后，超额用量按标准费率扣卡<br>• Build 档 Search/Extract 限速 600 次/分钟，Decisions API 600 次/分钟，Task API 2,000 次/分钟；Scale 付费档 Search/Extract 限速 3,000 次/分钟（Search 的 Turbo 模式除外）<br>• Task API 起步 $5 / 1,000 次成功运行，Responses API 起步 $10 / 1,000 次成功请求<br>• 注册赠金与 startup credits 以官方定价页为准 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 符合条件的初创公司可以从 Parallel 获得高达 250 美元的免费积分<br>• 从本周开始，每个拥有信用卡的合格并行组织每月都会收到 5 美元的免费积分。积分会自动应用，并且可以跨段落使用......<br>• 规模每月积分在每个付费月末到期。年度积分在 12 个月内提取。企业项目按合同设定。 |
| **官方直达** | [定价页](https://parallel.ai/pricing) ｜ [月度免费额度说明](https://parallel.ai/blog/free-tier-parallel) ｜ [控制台](https://platform.parallel.ai/) |

### 60. SambaNova Cloud

| 字段 | 详情 |
|------|------|
| **平台名称** | [SambaNova Cloud](https://cloud.sambanova.ai) |
| **免费模型与额度** | • **未核实到可免付费调用的模型层**：Free 计划可访问 Production 模型，但官方要求添加付款方式并购买 credits 后发起首次请求 |
| **注册福利 / 账户赠送** | 未核实到当前有效的注册赠金；页面脚本中的 $5 配置不能证明实际发放，不予采信。 |
| **额度有效期** | 未核实到赠金及其有效期；不采用脚本中的 3650 天配置。 |
| **前置条件 / 限制** | 注册账号；官方 Plans 页要求添加付款方式并购买 credits 后发起首次请求 |
| **免费层限制 / 注意事项** | • Free 是计划名称，不代表模型调用免费；Plans 页明确要求添加付款方式并购买 credits<br>• 页面脚本含赠金配置与模板文案，但不足以证明当前注册权益；调用前以实际账单和账户权益为准<br>• Preview 模型仅 Developer/Enterprise 计划可见，Free 计划只有 Production 模型<br>• 收录依据：SambaNova 自有 RDU 推理硬件与 Cloud 推理设施，非转售上游模型 API 的中转站 |
| **邀请 / 特惠活动** | — |
| **官方直达** | [Plans 页](https://cloud.sambanova.ai/plans) |

### 61. Typhoon (OpenTyphoon)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Typhoon (OpenTyphoon)](https://opentyphoon.ai) |
| **免费模型与额度** | • `typhoon-v2.5-30b-a3b-instruct`、`typhoon-v2.1-12b-instruct` —— 免费，各 5 RPS / 200 RPM<br>• `typhoon-ocr` —— 免费，2 RPS / 20 RPM<br>• `typhoon-asr-realtime` —— 免费，100 RPM（官方未列 RPS 数值） |
| **注册福利 / 账户赠送** | 官方提供常设免费的 research showcase API：文本模型 5 RPS / 200 RPM，仅供研究评估。 |
| **额度有效期** | research showcase 当前免费；beta 服务，官方未承诺永久可用或 SLA。 |
| **前置条件 / 限制** | 在 Typhoon Playground 注册并创建 API Key |
| **免费层限制 / 注意事项** | • 免费 research showcase，由 SCB 10X 开发维护；处于 beta，按现状提供，无正式支持或 SLA<br>• 官方收集 API 使用数据以改进模型和 API，并称不向第三方分享；发送敏感内容前请先核对数据使用条款<br>• 按模型执行 RPS / RPM 限流，超限返回 429；生产级服务建议使用官方合作平台 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • Typhoon API 是一个研究展示，可免费使用。<br>• "message": "超出速率限制。请在 2024-01-01T12:00:00Z 后重试", |
| **官方直达** | [官方文档](https://docs.opentyphoon.ai/en/) ｜ [免费政策与数据使用](https://docs.opentyphoon.ai/en/faq/) ｜ [模型限速](https://docs.opentyphoon.ai/en/rate-limits/) |

---

## Part 3：云原生算力与 Serverless 部署平台（免费体验与算力额度）

> 以下平台提供**每月循环赠送的 GPU 免费算力**、**大额公有云试用抵扣金**或**大模型 Serverless 托管额度**。

---

### 62. 无问芯穹 Infini AI (GenStudio)

| 字段 | 详情 |
|------|------|
| **平台名称** | [无问芯穹 Infini AI (GenStudio)](https://www.infinigence-ai.com/) |
| **免费模型与额度** | • GenStudio 网页体验中心，以及文档列出的嵌入/重排接口 —— 当前暂不计费<br>• 预置大语言模型的常规在线推理 API —— 按 token 量计费，不设试用额度 |
| **注册福利 / 账户赠送** | 官方计费文档明确 **GenStudio 不设试用额度**（无注册赠送 token）；免费项见左栏，API 推理按量付费 |
| **额度有效期** | 官方将所列网页体验及嵌入/重排用量列在免费与暂不计费场景；收费变更以官方公告为准 |
| **前置条件 / 限制** | 手机号注册；API 推理需充值 |
| **免费层限制 / 注意事项** | • 暂不计费限于官方计费文档所列用法；常规大语言模型 API 无同类额度<br>• 原「基础服务」已下线，当前服务等级与限额以控制台服务列表为准。 |
| **邀请 / 特惠活动** | 跨国产 GPU（昇腾、沐曦、天数智芯、摩尔线程等）统一调度的推理云。 |
| **实时巡检证据** | • 金额计算单位为元，精度为小数点后 6 位（如 ¥0.000765）。<br>• 租户可在 GenStudio 服务列表页面查看全部模型价格（区分输入与输出价格）。如租户享受折扣，此处展示折后价。<br>• 直接拒绝：无槽位空闲时，多余请求直接拒绝（错误代码：429 concurrency exceeded）。此模式下，您的费用仅为并发槽位的月度订阅费，不产生额外 Token 消耗费用。 |
| **官方直达** | [计费说明文档](https://docs.infini-ai.com/gen-studio/api/usage-and-billing/billing.html) ｜ [模型列表文档](https://docs.infini-ai.com/gen-studio/models/) ｜ [GenStudio 定价页](https://cloud.infini-ai.com/pricing) |
| **特别说明** | 不要轻信“注册送 200 万 token”等旧说法，官方文档已明确无试用额度。 |

### 63. Amazon Bedrock (AWS Free Tier)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Amazon Bedrock (AWS Free Tier)](https://aws.amazon.com/bedrock/) |
| **免费模型与额度** | • Bedrock 托管 GPT-5.6 系列、Anthropic Claude 最新代、Llama 4、Amazon Nova、Qwen3 等 —— 调用可使用账户额度抵扣，**各模型具体免费额度以 Bedrock 定价页标注为准**；另含 **90 款服务 6 个月免费 + 30+ 款永久免费（Always Free）** |
| **注册福利 / 账户赠送** | 新 AWS Free Plan 新账号获 $100 云抵扣金，完成探索任务最多再得 $100，最长 6 个月；通常无需付款方式，风控可能要求验证。不是长期免费 LLM 层。 |
| **额度有效期** | 探索额度 **6 个月**；Always Free 永久 |
| **前置条件 / 限制** | 新版 AWS Free Plan 多数新用户无需信用卡，部分风控要求支付方式；Bedrock 模型需账户权限，部分第三方模型涉及 Marketplace 订阅或地区限制。 |
| **邀请 / 特惠活动** | **AWS Activate** 初创计划最高可申请 **$200,000** 抵扣。 |
| **实时巡检证据** | • 当您创建新的 AWS 免费套餐账户时，您将立即获得 100 美元的服务抵扣金。当您探索关键服务时，最多可以多获取 100 美元服务抵扣金。在6个月内构建、拆解内容和进行试验，免费套餐不收取任何费用和意外账单，最高可达200美元。该账户会在…<br>• 通过有限的免费试用来试用选定的付费计划服务。您的试用从您激活服务时开始，任何符合条件的服务抵扣金都将自动应用于试用限额以外的用量。<br>• GPT-5.6 Sol 将按促销价格提供，直至 2026 年 11 月 30 日。从 2026 年 12 月 1 日起，GPT-5.6 Sol 的定价将恢复至非促销费率。 |
| **官方直达** | [AWS Free Tier 官方页](https://aws.amazon.com/free/) ｜ [Bedrock 定价](https://aws.amazon.com/bedrock/pricing/) ｜ [Bedrock 文档](https://docs.aws.amazon.com/bedrock/) |
| **特别说明** | 与 AWS 生态（IAM、Lambda、S3）集成；免费套餐政策以 aws.amazon.com/free 实时页面为准。 Anthropic 首次调用可能需提交用途；以所选账户、模型与区域实际部署资格为准。 |

### 64. Azure OpenAI / Azure AI Foundry

| 字段 | 详情 |
|------|------|
| **平台名称** | [Azure OpenAI / Azure AI Foundry](https://azure.microsoft.com/en-us/products/ai/) |
| **免费模型与额度** | • AI Foundry 托管 GPT-5.6 Sol/Terra/Luna 等 OpenAI 最新模型及开源模型 —— 可用 **$200 赠金**抵扣调用（模型清单以 Foundry 模型页为准）；另含 **20+ 款服务 12 个月免费 + 65+ 款永久免费**服务 |
| **注册福利 / 账户赠送** | 注册送 **$200 额度（30 天有效）**（官方免费账号页，需信用卡/身份验证）；**Microsoft for Startups Founders Hub** 最高 **$150,000** Azure 额度 |
| **额度有效期** | $200 赠金 **30 天**；12 个月免费层按服务规则 |
| **前置条件 / 限制** | 注册 Azure 账号（需信用卡/身份验证）；OpenAI 服务需在 Foundry 中申请接入 |
| **邀请 / 特惠活动** | **Microsoft for Startups Founders Hub** 最高 **$150,000** Azure 额度。 |
| **实时巡检证据** | • 200 万字符免费套餐<br>• 如果您注册 Azure 免费帐户并在 30 天结束之前转向按量付费定价，您不会失去信用。当您采取随用随付方式时，您所获得的任何信用...<br>• Batch API：语言模型现在也可在 Batch API 中用于全球部署和三个区域，可在 24 小时内返回完成结果，并在 Globa 上享受 50% 的折扣…… |
| **官方直达** | [Azure 免费账号页](https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account) ｜ [Azure AI 产品页](https://azure.microsoft.com/en-us/products/ai/) ｜ [Foundry 模型文档](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure) |
| **特别说明** | 企业级合规与数据隔离。$200/30 天是通用 Azure 试用金；具体 Foundry 模型能否部署及抵扣取决于订阅级别、地区和账户权限，Tier 0 速率限制不是赠送 token。 |

### 65. Google Gemini Enterprise Agent Platform

| 字段 | 详情 |
|------|------|
| **平台名称** | [Google Gemini Enterprise Agent Platform](https://cloud.google.com/gemini/platform) |
| **免费模型与额度** | • Gemini platform 托管模型按各模型价表计费；Google Cloud 通用 Free Tier 与 Gemini Developer API 的免费层分别遵循各自规则 |
| **注册福利 / 账户赠送** | Google Cloud 的 $300 / 90 天通用试用金仍适用于符合条件的云服务。自 2026-11-16 起新开试用或升级为付费账户时，该赠金不能支付 Gemini platform（原 Vertex AI / Gemini Enterprise Agent Platform）；生成式 AI 托管合作模型也不适用该赠金。 |
| **额度有效期** | 通用试用金 90 天；Gemini platform 适用资格以 Google Cloud 试用条款及开通日期为准 |
| **前置条件 / 限制** | Google 账号 + 开通 Cloud Billing（需信用卡验证） |
| **免费层限制 / 注意事项** | • 自 2026-11-16 起新开试用或升级的账号无法用 $300 赠金抵扣 Gemini platform；云上其他 Always Free 产品额度不代表托管模型推理额度。 |
| **邀请 / 特惠活动** | **Gemini Enterprise Plus 版 30 天免费试用**（在一个平台上管理、部署并安全守护所有 AI 智能体）；**Google for Startups Cloud Program**：标准 **$200,000**，AI 初创公司最高 **$350,000**。 |
| **实时巡检证据** | • 20 多种产品提供免费层级<br>• 您可以免费试用 GKE 的全部产品功能 90 天。<br>• 当使用预留容量或 Spot 容量时，结算会涉及两个 SKU：带有“vertex-ai-online-prediction”标签的 GCE SKU 和 Gemini Platform Management Fee SKU。这样一来，您就可以… |
| **官方直达** | [Google Cloud 免费试用与抵扣限制](https://docs.cloud.google.com/free/docs/free-cloud-features) ｜ [Gemini platform 定价](https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing) |
| **特别说明** | Google Cloud 通用赠金、Gemini platform 托管 API 与 Gemini Developer API 分别按各自条款计费。 |

### 66. Oracle OCI Generative AI

| 字段 | 详情 |
|------|------|
| **平台名称** | [Oracle OCI Generative AI](https://www.oracle.com/artificial-intelligence/generative-ai/) |
| **免费模型与额度** | • OCI 托管 Cohere Command A 系列、Gemini 2.5、Llama 4 Maverick/Scout、gpt-oss、Grok 4.3/4.20 等 —— 可用 **$300 云额度**抵扣（以预训练模型文档页清单为准） |
| **注册福利 / 账户赠送** | **$300 云额度（30 天有效）** + **Always Free** 永久免费资源（官方免费层文档，需信用卡做身份验证） |
| **额度有效期** | $300 额度 **30 天**；Always Free 永久 |
| **前置条件 / 限制** | 注册 Oracle Cloud 账号（需信用卡做身份验证） |
| **邀请 / 特惠活动** | 提供专用 AI 集群（Dedicated AI Clusters）与 RDMA 网络。 |
| **实时巡检证据** | • 如果您参加 Oracle Cloud 免费试用，您可以存储无限数据，并且可以免费使用 20 GB（您使用前 20 GB 不会扣除您的初始...<br>• 对于有资格获得 Always Free 资源的付费或免费试用帐户，可使用相同的 200 GB Always Free 卷资源和 5 个 Always Free 卷备份资源...<br>• 购买足够数量的 Oracle Universal Credits 可让您享受批量折扣。如果您在合同结束前耗尽了所有积分，您仍然可以获得... |
| **官方直达** | [OCI 预训练模型文档](https://docs.oracle.com/en-us/iaas/Content/generative-ai/pretrained-models.htm) ｜ [Always Free 资源说明](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) ｜ [OCI 定价](https://www.oracle.com/cloud/pricing/) |
| **特别说明** | $300/30 日通用试用金仅限合格新用户及适用服务；生成式 AI 模型能否部署或抵扣须核对实际账户、区域和产品资格，Always Free 资源清单不含通用 LLM API。 |

### 67. IBM watsonx.ai (Free Toolbox)

| 字段 | 详情 |
|------|------|
| **平台名称** | [IBM watsonx.ai (Free Toolbox)](https://www.ibm.com/products/watsonx) |
| **免费模型与额度** | • Runtime Lite 基础模型 API —— 每月 300,000 tokens（输入输出合计）、2 RPS、20 CUH、100 文档页，仅评估。 |
| **注册福利 / 账户赠送** | Runtime Lite 每月最多 300,000 tokens 免费评估（输入输出合计），另有 20 CUH 和 100 文档页上限。 |
| **额度有效期** | Lite 每月重置；闲置 30 天可能删除服务实例。 |
| **前置条件 / 限制** | 普通新 IBM Cloud 账号需信用卡验证；开通 watsonx.ai Runtime Lite 后使用 IAM token 调用。 |
| **免费层限制 / 注意事项** | • 仅适合评估。<br>• 具体模型和速率以实际账户为准。 |
| **邀请 / 特惠活动** | Granite 开源模型免许可费，面向受监管行业提供治理与版权保障。 |
| **实时巡检证据** | • 免费试用 watsonx.ai 或继续您的发现之旅。 |
| **官方直达** | [watsonx.ai 产品页](https://www.ibm.com/products/watsonx) ｜ [watsonx.ai 定价](https://www.ibm.com/products/watsonx-ai/pricing) ｜ [官方试用指引](https://www.ibm.com/products/watsonx/get-started) |
| **特别说明** | 普通新 IBM Cloud 账号的通用 30 天试用与 Lite 月度免费是不同权益。 |

### 68. Baseten

| 字段 | 详情 |
|------|------|
| **平台名称** | [Baseten](https://www.baseten.co/) |
| **免费模型与额度** | • 模型部署和 Model APIs 按定价使用；公开页面未确认新账号自动获赠 |
| **注册福利 / 账户赠送** | 旧版定价提过新账号体验额度，现行公开定价页未复现该条款。访问控制台会转到登录页，未核实新账号是否自动到账。 |
| **额度有效期** | Startup Program 获批赠额自发放起 6 个月有效。普通账户试用期限未从现行官方资料确认。 |
| **前置条件 / 限制** | 注册账号；Startup Program 需申请审核 |
| **免费层限制 / 注意事项** | • 创新计划或个别试用额度按各自申请规则；公开页未确认所有新用户都能领取。 |
| **邀请 / 特惠活动** | Startup Program 需申请；获批后专用部署或训练最高 $25,000，Model APIs 最高 $2,500。 |
| **实时巡检证据** | • 如果您被接受加入该计划，您将可以直接访问 Baseten 的平台并获得免费积分。专用部署或培训高达 25,000 美元，……高达 2,500 美元<br>• ModelGLM-限时5.320折 |
| **官方直达** | [现行定价](https://www.baseten.co/pricing/) ｜ [Startup Program](https://www.baseten.co/talk-to-us/startup-program/) ｜ [Startup Program 到期条款](https://www.baseten.co/startup-program-legal-disclaimers/) |
| **特别说明** | 以注册后控制台和官方活动条款为准。 |

### 69. Modal (Serverless AI 云平台)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Modal (Serverless AI 云平台)](https://modal.com/) |
| **免费模型与额度** | • 通用 Serverless GPU/CPU 平台，可自行部署应用、LLM 推理及其他容器化工作负载 —— Starter 每月 $30 compute 额度，可用于 Functions 和 Sandboxes 的 CPU、内存、GPU 使用；Model APIs 不包含在内，token 从首次请求起计费 |
| **注册福利 / 账户赠送** | Starter 无月费，每月包含 $30 compute（GPU、CPU、内存）额度；不适用于 Model APIs，模型 API 从首次请求起按 token 计费。 |
| **额度有效期** | **每月重置** |
| **前置条件 / 限制** | GitHub/Google/SSO 注册；GPU 使用需有效付款方式，$30/月算力仅抵扣 Functions/Sandboxes。 |
| **免费层限制 / 注意事项** | • $30 是**算力额度而非现成模型 API**：要自己写函数 / 部署 vLLM，模型权重、镜像与代码都要自备；对只想拿 key 调模型的新手门槛高<br>• 额度**按月刷新**，当月用不完不累积；GPU 单价高，A100 类机型 $30 只够很少的时长 |
| **邀请 / 特惠活动** | 按秒计费、可缩容到零，适合个人开发者托管私有推理端点。 |
| **实时巡检证据** | • 研究生、实验室和研究人员可以在 Modal 上获得高达 $10k 的免费计算积分。<br>• 在几秒钟内扩展到 100 万个并发沙箱工程 |
| **官方直达** | [开发文档直达](https://modal.com/docs) ｜ [定价页（$30/月免费额度）](https://modal.com/pricing) ｜ [官方主页](https://modal.com/) |
| **特别说明** | 免费额度可抵扣适用 GPU/CPU 资源，超出后按量计费；Model APIs 自首次请求起按 token 收费。 Model APIs 价目现列 Kimi K3.2 Flash（每百万 tokens：$0.30 输入、$0.006 缓存、$1.20 输出）。 |

### 70. Modular (原 BentoCloud/BentoML)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Modular (原 BentoCloud/BentoML)](https://www.modular.com/) |
| **免费模型与额度** | • 共享端点 Tier 1 —— 按输入输出 token 扣除 credits，余额零时返回 401；具体模型价格以控制台为准。<br>• Self-Hosted Community Edition —— 自带兼容 GPU 免费自托管。 |
| **注册福利 / 账户赠送** | 新组织自动获 Free credits，可免卡调用共享推理端点；额度数字、有效期及续期未公开，不保证长期刷新。 |
| **额度有效期** | 新组织赠额的有效期及重复领取规则未公布；社区版自托管免费许可。 |
| **前置条件 / 限制** | 以工作邮箱注册 Modular Cloud，创建 API Key；充值才需要绑卡。 |
| **免费层限制 / 注意事项** | • 免费共享端点消耗赠送 credits，不是免费无限调用；不可据此推断月度发放；独享端点需企业计划。 |
| **邀请 / 特惠活动** | BentoML/MAX 开源生态，Python 代码一键打包为生产推理服务。 |
| **实时巡检证据** | • 了解Modular云速率限制何时适用以及如何提高组织的限制 |
| **官方直达** | [Modular 定价页](https://www.modular.com/pricing) ｜ [Modular 官网](https://www.modular.com/) ｜ [BentoML（开源框架）](https://www.bentoml.com/) |
| **特别说明** | 品牌与平台已迁移至 modular.com；bentoml.com 保留开源框架文档。 |

### 71. DigitalOcean Inference Engine

| 字段 | 详情 |
|------|------|
| **平台名称** | [DigitalOcean Inference Engine](https://www.digitalocean.com/) |
| **免费模型与额度** | • **无 LLM 免费层**：$5 为通用云试用金，可抵扣 Droplets / GPU / Inference Engine 等任意服务<br>• 产品名已由 **GenAI Inference 改为 Inference Engine**（旧路径 `/products/genai-inference` 全线 404） |
| **注册福利 / 账户赠送** | 新账号 **$5 试用金 / 90 天有效**（官方文档原文：$5 credit，"expire 90 days after signup"）——**全站通用额度，非 LLM 专属** |
| **额度有效期** | **90 天**（自注册起） |
| **前置条件 / 限制** | 注册账号并**必须添加有效付款方式**后才能创建 Droplets 等资源（官方文档原文："must add a valid payment method"） |
| **邀请 / 特惠活动** | 面向初创企业另有扶持计划（额度区间未在官方页复核）。 |
| **实时巡检证据** | • 仅在您使用免费积分后或积分到期后，才会向您的卡收费。例如，如果您收到 90 天的 5 美元积分，那么这 5 美元......<br>• 注册积分将在注册后 90 天过期。<br>• 通过慷慨的传输配额和仅为 0.01 美元/GiB 的出站超额，保持较低的带宽成本。 |
| **官方直达** | [Signup Credit 文档（$5 / 90 天）](https://docs.digitalocean.com/platform/billing/signup-credit/) ｜ [Pricing](https://www.digitalocean.com/pricing) ｜ [Inference Engine 产品页](https://www.digitalocean.com/products/inference-engine) |
| **特别说明** | 第三方情报库所称「$200 / 60 天」**已过期，不予采信**；现行官方口径为 **$5 / 90 天且需绑卡**。**不属于 LLM 免费层**，收录意义在于给需要 GPU 的实验留一个低门槛入口。 |

### 72. Akamai Cloud (原 Linode)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Akamai Cloud (原 Linode)](https://www.akamai.com/cloud) |
| **免费模型与额度** | • **无模型级免费层**——$100 为账户级云服务抵扣额度（Compute / Object Storage / Block Storage / NodeBalancers），不是 LLM token 额度 |
| **注册福利 / 账户赠送** | **新客 US$100 云服务抵扣额度，60 天窗口**；可用于 Compute 套餐、Object Storage、Block Storage、NodeBalancers（GPU 套餐不参与本促销） |
| **额度有效期** | 额度自激活起 **60 天**后失效，未用额度不自动续期；属常设新客促销，官方未公布统一领取截止日 |
| **前置条件 / 限制** | 新客户 + 有效支付方式（Visa/Mastercard/PayPal）；支持 Google/GitHub 单点登录或邮箱注册 |
| **免费层限制 / 注意事项** | • **需绑卡**（Visa/Mastercard/PayPal）：超额部分计入绑卡账单；试用窗口结束后仍在运行的服务继续按标准价扣费——先用完额度再删实例<br>• GPU 套餐不可用本额度；额度不可用于 Marketplace 与第三方服务<br>• 仅限新客户 |
| **邀请 / 特惠活动** | 常设新客 $100/60 天试用促销，官方未公布统一截止日。 |
| **实时巡检证据** | • 企业级 K8s 集群：免收控制平面费用。一键部署与扩容，实现 0 成本、高可靠的大规模容器编排。<br>• 仅限新客户使用。信用额度自激活之日起 60 天后失效<br>• 要激活推荐计划并获取推荐链接，请在 Akamai 云服务上花费至少 25 美元（不包括任何促销积分）。激活后，您可以看到您的... |
| **官方直达** | [试用活动页（官方域，中文）](https://www.akamai.com/zh/lp/akamai-cloud-computing-freetrial) ｜ [邀请注册赠额说明](https://techdocs.akamai.com/cloud-computing/docs/referral-program) ｜ [北美定价页（FAQ 含 $100/60 天口径）](https://www.akamai.com/cloud/pricing/north-america) ｜ [注册入口](https://login.linode.com/signup) |
| **特别说明** | 官方本轮可访问的邀请计划文档确认新用户通过邀请链接注册可得 $100/60 天，须添加有效付款方式；普通试用的当前 eligibility 与 GPU 适用性未能从受限活动页复核，不等同免费模型 API。 |

### 73. Lightning AI (GPU 云 / Studio)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Lightning AI (GPU 云 / Studio)](https://lightning.ai) |
| **免费模型与额度** | • **无模型级免费层与免费 GPU 额度** —— 免费权益仅为 1 个 Default (CPU) 16 GB Studio，每 4 小时需重启一次；GPU 算力需按秒付费购买 credits |
| **注册福利 / 账户赠送** | Free 档确认有 1 个免费活跃 CPU Studio（每 4 小时需重启）、10GB 免费存储；Billing 文档提示符合资格的用户可获促销 credits，金额与续期、实际 GPU/API 用途待核。 |
| **额度有效期** | 常设免费；免费 CPU Studio 每次会话上限 4 小时需手动重启 |
| **前置条件 / 限制** | 注册账号即可，Free 档明写 No credit card、No commitments；注册环节含手机号验证 |
| **免费层限制 / 注意事项** | • 官网已全面下线「起步赠送 30 credits / 50 免费 GPU 小时」政策，免费档不再赠送任何初始 credits<br>• 免费 CPU Studio 限制单会话 4 小时，超时需重启<br>• 若需并发运行多个 Studio 或挂载 GPU，必须自行充值购买 credits |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 是的！免费套餐是真正免费的！您可以免费运行 1 个 Studio。<br>• 最多 2 个并发 GPU |
| **官方直达** | [定价页（含 Free 档与价目表）](https://lightning.ai/pricing) |
| **特别说明** | 不将旧 30 credits 或 GPU 小时数当作新用户普遍免费权益；当前公开价表未确认普遍免费 GPU 或模型 API 额度。 |

### 74. Kernel (托管云浏览器)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Kernel (托管云浏览器)](https://www.kernel.sh/) |
| **免费模型与额度** | • **无免费模型层**——免费的是云浏览器用量额度（每月 $5），浏览器时长/算力按用量计费 |
| **注册福利 / 账户赠送** | free $0/月 + 用量费：**每月 $5 免费额度**、5 并发浏览器、live view、stealth mode（含验证码求解与 Kernel 托管住宅代理）、managed auth（3 connections）、session replays（1 天）、文件上传/下载、vaults & payments（3 vaults） |
| **额度有效期** | 每月 $5 额度；官方 FAQ 另写 “Your first $5 in usage is free” |
| **前置条件 / 限制** | 免绑卡注册（FAQ：“You can sign up without a credit card”） |
| **免费层限制 / 注意事项** | • $5 额度用尽即产生费用<br>• 免费代理额度有限：hobbyist 含 5GB 免费代理、start-up 含 20GB 免费代理，free 计划仅含 stealth mode 附带的托管住宅代理；企业版代理价格由订单约定<br>• hobbyist $30/月起才升到 $10/月额度与 10 并发 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 每月 5 美元免费积分<br>• 没有。您无需信用卡即可注册并立即开始，没有任何附加条件。您的前 5 美元使用是免费的。<br>• 5 个并发浏览器 |
| **官方直达** | [定价页](https://www.kernel.sh/pricing) ｜ [注册入口](https://dashboard.onkernel.com/sign-up) |

### 75. Zilliz Cloud (托管 Milvus 向量库)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Zilliz Cloud (托管 Milvus 向量库)](https://zilliz.com) |
| **免费模型与额度** | • **无免费模型层**——免费的是托管向量库资源（5GB 存储 + 2.5M vCU/月 + 5 collections） |
| **注册福利 / 账户赠送** | 独立 Free Cluster：5GB 存储、每月 2.5M vCU、最多 5 collections、每组织 1 个。非 Serverless 按量档，非 LLM 模型 API。 |
| **额度有效期** | 官方写 per month included；未标结束日期 |
| **前置条件 / 限制** | Google/GitHub 或邮箱注册；工作邮箱合格用户另有 $100/30 日试用金，个人邮箱不享有；Free Cluster 免卡。 |
| **免费层限制 / 注意事项** | • vCU 是计算单元，向量检索密集时消耗快<br>• 5GB/250 万 vCU 是 Serverless 档口径，Dedicated 档另算 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 开始 30 天免费试用<br>• 非常适合需要即时搜索结果和高并发流量的实时应用程序。 |
| **官方直达** | [定价页](https://zilliz.com/pricing) ｜ [注册入口](https://cloud.zilliz.com/signup) |
| **特别说明** | 额外云试用金和 Free Cluster 独立；Serverless/Dedicated 试用结束可能冻结。 |

---

## Part 4：AI 编程与 Agent 工具（内置模型免费额度）

> 以下是**内置大模型免费额度**的 AI IDE / 应用构建 Agent 产品：不发 API Key，在工具内白嫖强模型——每天/每月定时领额度，适合「就想在编辑器里用」的场景。

---

### 76. Qoder (Agentic Coding Platform · 国际版)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Qoder (Agentic Coding Platform · 国际版)](https://qoder.com/) |
| **免费模型与额度** | • 基础模型 —— Free 档受每日及每月消息条数限制，含有限补全与 NES，也支持 BYOK<br>• 高级（premium）模型 —— 需消耗 Credits；符合资格的新用户可试用 Pro 14 天，含 300 Credits |
| **注册福利 / 账户赠送** | 符合资格的新用户可领取一次 **14 天 Pro 试用，含 300 Credits**。自 2026-11-19 起，**每日 100 Credits 活动仅向 Pro 试用和个人付费用户开放**，每天 10:00 开窗，需手动领取，每份奖励自领取起 30 天内有效。 |
| **额度有效期** | Pro 试用期 14 天（赠 300 Credits）；试用期内领取的每日 100 Credits 自领取日 30 天内有效（未过期结转后续天，试用到期后已领取的仍可继续使用至 30 天期满）；订阅方案的 Credits 仅当前订阅周期有效 |
| **前置条件 / 限制** | 注册 Qoder 账号（GitHub / Google 等 OAuth）；14 天 Pro 试用资格需审核（桌面端/IDE/CLI 等首次登录自动发放，移动端需在首登弹窗领取） |
| **免费层限制 / 注意事项** | • 2026-11-19 起 Free 免费用户无法再领取每日 100 Credits，该福利仅限 Pro 试用期与个人付费订阅（Lite/Pro/Pro+/Ultra）用户<br>• 每日奖励必须在当前窗口内手动领取，错过不补发；已领取的 30 天内有效、跨日结转<br>• Pro 试用每位用户限领一次，跨设备登录不重复发放<br>• Pro/Pro+/Ultra 的月度 Credits 仅订阅周期内有效，降级或取消后未使用的额度作废 |
| **邀请 / 特惠活动** | 每日 100 Credits 领取活动面向 Pro 试用和个人付费用户，截止时间待官方公布。 |
| **实时巡检证据** | • 您可以随时升级到 Pro、Pro+ 或 Ultra 以获得更多积分。如果您已经使用付费计划，您还可以购买额外的积分包来补充您的使用量。如果…<br>• 如果您主要使用代码完成和轻型代理协助，则 Pro 计划非常适合您的日常开发。<br>• |配额 |有限用户消息的基本模型。                                                               |策划模型每月 1,000 积分 | 2,000 信用点... |
| **官方直达** | [定价与额度文档（含免费层表）](https://docs.qoder.com/account/pricing) ｜ [每日 100 Credits 活动页](https://docs.qoder.com/events/100credits) ｜ [官网](https://qoder.com/) |
| **特别说明** | 证据取自**国际版**文档 `docs.qoder.com`（正文明言「Qoder International」）；国内版（原通义灵码系）额度政策可能不同，未复核不予推断 |

### 77. 腾讯云 WorkBuddy Code (原 CodeBuddy)

| 字段 | 详情 |
|------|------|
| **平台名称** | [腾讯云 WorkBuddy Code (原 CodeBuddy)](https://www.codebuddy.cn/) |
| **免费模型与额度** | • Free 使用指定模型；国内外模型目录独立，限时扩展以订阅页为准。<br>• 代码补全基础 5,000 次/月、定时任务 3 个；临时无限补全和 99 任务不保证长期。 |
| **注册福利 / 账户赠送** | 国内体验版每月 500 积分，代码补全 5,000 次/月、自动任务 3 个（限时增强以官网为准）。国际版 Free 每月 100 基础积分；客户端手动签到每日 25，月内累计 3/7/14 天分别额外 50/50/100，当月清零。旧每日活跃奖励不再发放，250 新人积分是否仍有待核。 |
| **额度有效期** | 国内和国际基础积分按月发放；国际手动签到积分当月有效，次月 1 日清零。 |
| **前置条件 / 限制** | 国内支持微信、手机号及适用邮箱登录；国际版按 WorkBuddy 国际账号登录，地区账号体系分别适用。 |
| **免费层限制 / 注意事项** | • 旧每日活跃奖励 30 已被新签到替代；需客户端手动操作，不支持自动签到。<br>• 国际 Free 只开放指定模型；工具额度不是模型 API。 |
| **邀请 / 特惠活动** | 付费档连续包年 5.6 折；标准版 ¥70/月（原 ¥99）、高级版 ¥140（原 ¥199）限免期价格以页面为准 |
| **实时巡检证据** | • Hy4 preview 邀您免费体验！<br>• 每月赠送2,000积分<br>• 限时免费 |
| **官方直达** | [国内站定价页（体验版 0 元）](https://www.codebuddy.cn/pricing/) ｜ [国际版定价页（Free $0 + 250 欢迎积分）](https://www.codebuddy.ai/pricing) ｜ [WorkBuddy 国际版注册下载指引（含积分说明）](https://www.tencentcloud.com/techpedia/144275) ｜ [WorkBuddy 官网](https://workbuddy.com/) |
| **特别说明** | 国内站 WorkBuddy Code 是 CodeBuddy 升级品牌；体验版限时免费权益以国内订阅页为准，国际版权益需单独查看。 |

### 78. Trae (字节跳动 AI IDE · 中国版为主)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Trae (字节跳动 AI IDE · 中国版为主)](https://www.trae.cn/) |
| **免费模型与额度** | • Auto mode —— 仅支持 Auto 模式调度，含有限一次性用量（one-time allowance）及 5,000 次/月代码补全，并发云端任务 2 个 |
| **注册福利 / 账户赠送** | 国际版 Free 档 $0：**仅支持 Auto 模式（Auto mode only）**，包含**有限的一次性使用额度**（one-time allowance，不按月重置）以及**每月 5,000 次代码补全**（5000 / month Autocompletion），支持 **2 个云端任务并发执行**（Standard 队列）。付费档为 Pro（$20/月，$20 额度/月 + 无限补全）、Pro+（$60/月）、Ultra（$200/月）。中国版免费用户每月登录领 500 积分（当月有效），新账号另有一次性 1,000 积分，31 天有效；每日签到奖励属限时活动。 |
| **额度有效期** | 国际版 Free 档的基本 AI 用量是一次性额度，用完不按月刷新（doesn't reset monthly）；代码补全额度为 5,000 次/月；付费档额度在每个订阅周期开始时刷新 |
| **前置条件 / 限制** | 中国版个人账号并入豆包/飞书账号体系，手机号验证码登录，旧抖音登录方式不再支持；国际账号独立。 |
| **免费层限制 / 注意事项** | • 国际版 Free 档无法自由选择全部模型（Auto + all models 为 Pro 及以上专属），仅限 Auto mode<br>• Free 用户的 AI 用量额度是一次性的，不会按月刷新重置<br>• Free 档代码补全上限为 5,000 次/月，标准排队优先级（Standard queue） |
| **邀请 / 特惠活动** | 国际版定价调整为 Pro $20/月、Pro+ $60/月、Ultra $200/月，年付省 17%。 |
| **实时巡检证据** | • 使用量是您的计划中包含的以美元计价的余额，在您发出 AI 请求时消耗。对于付费计划，它会在每个订阅期开始时刷新。免费…<br>• Trae 中最多 10 个并发云任务 |
| **官方直达** | [中国版定价页（免费版 500 积分/月）](https://www.trae.cn/pricing) ｜ [国际版定价页（巡检源）](https://www.trae.ai/pricing) ｜ [中国版官网](https://www.trae.cn/) |
| **特别说明** | 国际版定价页公开索引确认 Free 为一次性用量、每月 5,000 次补全及 2 个云端并发；中国版定价独立，本次官方中文页确认每月 500 积分。 |

### 79. 通义灵码 / Qoder CN (阿里云)

| 字段 | 详情 |
|------|------|
| **平台名称** | [通义灵码 / Qoder CN (阿里云)](https://lingma.aliyun.com/) |
| **免费模型与额度** | • 个人体验版 —— 有限体验额度，含 14 天 Pro 试用及 300 Credits<br>• 个人社区版 —— 月度有限补全只对存量用户适用 |
| **注册福利 / 账户赠送** | Qoder CN 个人体验版含有限补全与 14 天试用 300 Credits；试用积分耗尽后仍可使用受日/月限制的免费基础模型。旧社区版存量资格为独立规则。 |
| **额度有效期** | 新用户 Pro 试用 14 天、300 Credits 一次性提供；旧社区版月度补全是存量权益 |
| **前置条件 / 限制** | 中国版阿里云主账号及手机号绑定；子账号无个人赠送 Credits。 |
| **免费层限制 / 注意事项** | • 灵码已并入 Qoder CN 品牌（全家桶 credits 体系）：个人专业版 Pro ¥59/月 2,000 Credits<br>• VSC 插件停止演进；团队版 / Enterprise 覆盖端与个人版不同，以计费文档为准 |
| **邀请 / 特惠活动** | 公告《Qoder CN（原灵码）计费模式和价格调整》见 developer.aliyun.com/article/1757168 |
| **实时巡检证据** | • 59 元/月；637.20 元/年（原价 708 元，优惠 10%）<br>• 限时免费 59 元 / 月<br>• 【限时特价】：专业版月付首购 29.9 元，高级版首购 Credits 翻倍 |
| **官方直达** | [计费说明（个人体验版 Free）](https://help.aliyun.com/zh/lingma/billing-description) ｜ [计费模式调整公告](https://developer.aliyun.com/article/1757168) |
| **特别说明** | 与已收录的 qoder（国际版 docs.qoder.com）同族但**额度政策各自独立**，本条目只覆盖国内版；国际版情报见 Qoder 条目 |

### 80. 文心快码 Comate (百度智能云)

| 字段 | 详情 |
|------|------|
| **平台名称** | [文心快码 Comate (百度智能云)](https://comate.baidu.com/) |
| **免费模型与额度** | • 智能补全 —— 个人标准版免费不限次<br>• 模型额度 —— 首次赠 5000 积分（7天有效期）；Auto-Free 模式在额度用尽后兜底（限付费档） |
| **注册福利 / 账户赠送** | **个人标准版单价免费**：官方定价文档原文「智能补全 免费」+ 模型额度「赠7天有效期5000积分（首次）」；付费档额度耗尽后可自动切换「免费Auto-Free模式」（专业版 150k tokens/h、旗舰版 500k tokens/h） |
| **额度有效期** | 智能补全长期免费；首次赠送的 5000 积分有效期为 7 天 |
| **前置条件 / 限制** | 百度智能云账号（个人实名认证） |
| **免费层限制 / 注意事项** | • 站内有《关于个人版订阅权益调整的公告》，免费权益口径可能变动，注册前以定价文档为准<br>• comate.baidu.com 定价页为前端渲染，正文取证以 cloud.baidu.com 文档页为准 |
| **邀请 / 特惠活动** | 站内另有《「首约会员」新用户专享活动》公告（细节见百度智能云公告页）；官网不定期开展折扣活动，实际价格以官网实时显示为准（定价文档原话） |
| **实时巡检证据** | • 150元智能体请求包<br>• 企业智能体代金券：企业智能体代金券全企业范围内可用，额度消耗优先级：赠送的智能体代金券>企业会员的智能体代金券（订阅周期内按月有效）>单独购买的智能体代金券（永久有效）。<br>• 请您在购买本服务和支付费用前仔细阅读并理解用户服务协议和相关的收费规则、政策。如您不同意，请您停止支付行为。如果您实际进行了付费行为，则代表您同意本协议与相关收费规则，您无权转让本服务或要求百度退款；但如果因百度产品技术原因，导致您购买时… |
| **官方直达** | [产品定价文档（个人版免费层）](https://cloud.baidu.com/doc/COMATE/s/rlnvnio4a) ｜ [官网](https://comate.baidu.com/) |
| **特别说明** | 企业版另有「智能补全 永久有效」档（企业专属版），与个人版条目分开计 |

### 81. GitHub Copilot Free

| 字段 | 详情 |
|------|------|
| **平台名称** | [GitHub Copilot Free](https://github.com/features/copilot) |
| **免费模型与额度** | • 代码补全 —— 2,000 次/月<br>• Copilot Chat / Agent：仅 Auto 自动选择模型，AI Credits 有限，官方未公布统一数额。<br>• Copilot CLI 与 Copilot app 包含在计划内。 |
| **注册福利 / 账户赠送** | Copilot Free 每月 2,000 次代码补全，有限 GitHub AI Credits 和 Agent 用量；仅 Auto 自动选模型，实际额度以账户为准。 |
| **额度有效期** | 按月重置 |
| **前置条件 / 限制** | GitHub 个人账号；无组织/企业 Copilot 权限才适用免费计划，开通资格以账户为准。 |
| **免费层限制 / 注意事项** | • 不保证特定可手选模型；工具用量不等于独立 LLM API Key。 |
| **邀请 / 特惠活动** | **已验证学生可免费使用 Copilot Student；已验证教师及热门开源项目维护者可能有资格免费获得 Copilot Pro**。付费 Pro / Pro+ / Max / Business / Enterprise 档解锁更多额度与模型。 |
| **实时巡检证据** | • GitHub Copilot 免费用户每月只能完成 2,000 次，并且可以访问入门级模型。如果您使用的是免费套餐，您可以通过 Copilot 服务升级到专业版……<br>• Copilot Free 和 Copilot Student 都有 AI 学分津贴。<br>• GitHub AI 积分是您在 GitHub Copilot 中支付 AI 使用费用的方式。每个计划均包含每月津贴：1 个 AI 积分 = 0.01 美元。 |
| **官方直达** | [定价页（含 Free 层 FAQ）](https://github.com/features/copilot/plans) ｜ [套餐文档（含学生/教师/OSS 维护者免费资格）](https://docs.github.com/en/copilot/get-started/plans) |
| **特别说明** | docs.github.com/copilot/get-started/plans 有同源数字表述（“2000 completions per month on Copilot Free”），可互为备份 |

### 82. Kiro (AWS 背景 Agentic IDE)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Kiro (AWS 背景 Agentic IDE)](https://kiro.dev/) |
| **免费模型与额度** | • 开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits<br>• Claude Sonnet 4.5 —— Free 档限量可用<br>• Claude Haiku 4.5 —— Free 档可用，0.4x<br>• Auto、Claude Sonnet 4.0 —— 官方模型表 Free 列标记可用，受每月 50 Credits 及平台限制。 |
| **注册福利 / 账户赠送** | Kiro Free 每月 **50 Credits**；可用模型以官方模型表的 Free 列为准 |
| **额度有效期** | Free 档 $0/月、credits 按月计；页面 JSON-LD 标注 “Kiro Free” price 0 |
| **前置条件 / 限制** | 社交账号或 AWS Builder ID 登录（升级付费档时首次登录发放试用） |
| **免费层限制 / 注意事项** | • 原文注明 “Access is subject to rate limits”；部分模型并非所有国家/地区可用<br>• Kimi K3 从 Pro 起可用，仅限美国推理区域<br>• Pro $20/月 1,000 credits、Pro+ $40/月；加购 credits $0.04/credit<br>• GPT 6 Luna、GPT 6.2 Astra、Claude Fable 5.1/5.2 仅限符合条件的企业组织；Kiro Web 面向 Pro、Pro+、Pro Max、Power 用户。 |
| **邀请 / 特惠活动** | 首次升级 Pro 可获得当月剩余时间免订阅费和 500 试用 Credits；试用 Credits 有效期 12 个月；与 Kiro Free 每月 50 Credits 分开计算。 |
| **实时巡检证据** | • ClaudeSonnet 4.5 和ClaudeHaiku 4.5，以及开放重量模型<br>• 免费试用：首次升级到专业版时，您可以免费获得当月剩余时间，并可在 12 个月内使用 500 个试用积分。<br>• 管理员可以创建 Kiro 积分池，以 20 美元/席位/月的价格购买积分池席位，并向积分池分配 2 个或更多席位。每个座位可增加 500 个积分…… |
| **官方直达** | [定价页（Kiro Free）](https://kiro.dev/pricing) ｜ [官方模型档位表](https://kiro.dev/docs/models/) ｜ [官网](https://kiro.dev/) |
| **特别说明** | Kiro Free 每月 50 Credits；首次升级权益适用条件以定价页为准。 |

### 83. Zed (编辑器 · AI 托管额度)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Zed (编辑器 · AI 托管额度)](https://zed.dev/) |
| **免费模型与额度** | • 编辑预测（edit predictions）—— Personal 档无免费次数；Pro / Business 为 Unlimited，Pro 免费试用期内不限次<br>• BYOK / 外部 Agent（Claude Agent、Codex CLI 等）—— 免费编辑器内不限次使用<br>• Zed 托管模型（含 GPT-6 Luna）—— Personal 档无免费额度，仅 Pro 试用期含 $5 用量 |
| **注册福利 / 账户赠送** | **Personal 档 $0 forever**：定价页原文 “The next-generation code editor. Free forever.” + “Unlimited use with your API keys or external agents like Claude Agent, Codex CLI, and more”——该档**不含** Zed 托管模型用量，也**不含**编辑预测额度（“Unlimited edit predictions” 属 Pro 与 Business 档）。新用户可走 Pro 14 天试用：$5 GPT-6 Luna 用量 + 不限次 accepted edit predictions，无需信用卡 |
| **额度有效期** | 免费档不限时；Pro 试用为 14 天或 $5 GPT-6 Luna 用量耗尽即止（“The trial ends when you use the $5 balance or 14 days pass”） |
| **前置条件 / 限制** | Zed 账号，无需付款方式 |
| **免费层限制 / 注意事项** | • Personal 免费档只免编辑器本体，既无托管模型 tokens，也无编辑预测额度<br>• Pro $10/月 含 $5 tokens + Unlimited edit predictions，超出后按 API list price +10% 计费（“Once you use up your included monthly credits, you’ll be billed for additional token usage at API list price +10%.”） |
| **邀请 / 特惠活动** | Pro 14 天免费试用：$5 GPT-6 Luna 用量 + 不限次 accepted edit predictions，无需信用卡；$5 余额与 Delta 共享 |
| **实时巡检证据** | • GPT-6 Luna 是免费试用期间唯一可用的托管模型。<br>• 一旦您用完包含的每月积分，您将需要支付 API 标价 +10% 的额外令牌使用费用。 |
| **官方直达** | [定价页（Personal 免费档）](https://zed.dev/pricing) ｜ [官网](https://zed.dev/) |
| **特别说明** | 「Free forever」指标题档定价长期 $0，非全部 AI 功能免费；试用条款里的 GPT-6 Luna 为当前托管模型名 |

### 84. Arcade (Agent 工具调用层)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Arcade (Agent 工具调用层)](https://www.arcade.dev) |
| **免费模型与额度** | • **无免费模型层**——免费的是 Agent 工具调用配额（每月 2,000 次 tool calls），不是模型 token 额度；模型调用走用户自己的 Key |
| **注册福利 / 账户赠送** | Free $0/月：**每月 2,000 次 tool calls**（$0 platform fee, no credit card required），带社区支持（Discord/GitHub） |
| **额度有效期** | 免费档按月发放；官方定价页未标注结束日期 |
| **前置条件 / 限制** | 注册 app.arcade.dev 账号即可，免绑卡 |
| **免费层限制 / 注意事项** | • 这是 Agent 工具调用配额，**不是模型 token 额度**，不能当免费对话模型来源 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 为您的代理实际所做的事情付费，而不是按席位付费。免费开始使用。<br>• $0平台费，无需信用卡 |
| **官方直达** | [定价页](https://www.arcade.dev/pricing) ｜ [注册入口](https://app.arcade.dev/register) |
| **特别说明** | 2026-12-16 曾暂停新注册，12-19 已恢复；旧托管 OAuth 集成可能需重授权。个人 API Key 将于 2027-03-02 停用，应迁移项目 Key；工具调用额度不等于 LLM 推理。 |

### 85. CrewAI (多 Agent 编排)

| 字段 | 详情 |
|------|------|
| **平台名称** | [CrewAI (多 Agent 编排)](https://www.crewai.com) |
| **免费模型与额度** | • **无免费模型层**——免费的是编排执行次数（每月 50 次 workflow executions），模型 token 另算 |
| **注册福利 / 账户赠送** | Basic 免费：$0、**每月 50 次 workflow executions**，含可视化编辑器与 AI copilot、GitHub 集成 |
| **额度有效期** | 按月发放；官方定价页未标注免费档结束日期 |
| **前置条件 / 限制** | 注册 app.crewai.com 账号即可 |
| **免费层限制 / 注意事项** | • 每月 50 次是**编排执行次数**，模型 token 另算；不是模型腿<br>• 对比表里 Basic 与 Enterprise 之间不留中间档 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • ClaudeGPTDeepSeek V3 · 开放重量级 |
| **官方直达** | [定价页](https://crewai.com/pricing) ｜ [控制台](https://app.crewai.com/) |

### 86. Dify (云版 Sandbox)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Dify (云版 Sandbox)](https://dify.ai) |
| **免费模型与额度** | • 基础模型 —— 200 AI credits 一次性额度；按模型类型消耗（用量因模型而异）；用尽后可使用自己的 API Key，按提供商费率计费 |
| **注册福利 / 账户赠送** | Sandbox 免费：**200 AI credits total（basic models，一次性）**、**500 app runs / month**、5 Apps、1 Member、50 知识库文档、50 MB 知识库向量存储、1,000 次总量触发事件（不重置） |
| **额度有效期** | **Sandbox 的 200 条不带「/ month」**（同页 Professional 写 5,000 message credits / month、Team 写 10,000 / month）——按官方措辞是一次性体验额度，不是月度额度 |
| **前置条件 / 限制** | 注册 cloud.dify.ai 账号即可 |
| **免费层限制 / 注意事项** | • 200 条不带 / month，别按月领的理解它<br>• 知识库命中测试有限速：一分钟内连续 10 次 hit test 会临时限制该工作区后续动作 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 5 GB 知识库矢量存储高质量索引存储矢量，以便您的知识库可以按含义查找内容。这个配额衡量的是这些向量使用的空间，而不是... |
| **官方直达** | [定价页](https://dify.ai/pricing) ｜ [云版控制台](https://cloud.dify.ai/) |

### 87. Nango (第三方集成 / API 连接)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Nango (第三方集成 / API 连接)](https://nango.dev) |
| **免费模型与额度** | • **无免费模型层**——免费的是集成与 API 连接用量（10 个 connections、10k tool calls/月、20k webhooks/月、20k proxy requests/月、10 小时计算/月、10GB 数据传输/月），与模型额度无关 |
| **注册福利 / 账户赠送** | Free $0/月：10 个 connections、10k tool calls/月、20k webhooks/月、20k proxy requests/月、10 小时计算/月、10GB 数据传输/月；每月重置，超出需升级 |
| **额度有效期** | 按月发放；官方定价页未标注结束日期 |
| **前置条件 / 限制** | 注册 app.nango.dev 账号即可 |
| **免费层限制 / 注意事项** | • 免费档的 10 小时计算是**集成同步算力**，不是模型 token<br>• Pay-as-you-go 档为 $50/月，含每月 $50 credits<br>• Startup program（限时、需资格审核）：YC 批次或合作 VC portfolio 可获 $10,000 usage credits；融资 $1M–$10M 的 VC-backed 初创为 $5,000；所有 offer 均含六个月 credits 与免费 Growth add-on（Growth add-on 单独订阅为 $450/月） |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 即用即付包括每月 50 美元的积分。使用量从第一个单位开始计费，没有免费套餐。<br>• 我们为每个计划添加新的 API。索取一份，或直接向我们的开源存储库做出贡献。 |
| **官方直达** | [定价页](https://nango.dev/pricing) ｜ [注册入口](https://app.nango.dev/signup) |

### 88. Portkey (Prisma AIRS AI Gateway)

| 字段 | 详情 |
|------|------|
| **平台名称** | [Portkey (Prisma AIRS AI Gateway)](https://portkey.ai) |
| **免费模型与额度** | • Portkey 是网关；上游模型费用由模型服务商单独计量 |
| **注册福利 / 账户赠送** | 官方 FAQ 仍列托管网关每月 10,000 次免费请求；开源 Gateway 免费自托管。 |
| **额度有效期** | 托管网关按月计；以官方文档及账户显示为准 |
| **前置条件 / 限制** | 官方 FAQ 为当前公开依据；控制台未能核实实际开通权益。 |
| **免费层限制 / 注意事项** | • 免费请求数属于网关；上游模型由供应商单独计费。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 在托管版本中，Portkey 提供免费计划，每月有 10k 请求。我们还提供具有更多要求和附加功能的付费计划。<br>• Portkey 构建在可扩展的基础架构上，每分钟可以处理数百万个请求，并发性非常高。目前，我们每天服务超过 25M 请求，成功率为 99.99%…… |
| **官方直达** | [官方套餐 FAQ](https://portkey.ai/docs/introduction/what-is-portkey) ｜ [控制台](https://app.portkey.ai/) |
| **特别说明** | 旧公开 FAQ 列 Free 网关每月 10,000 请求；新 Prisma AIRS 接入文档含 Strata Cloud Manager 账户条件，普通新账号是否可开通现行 Free 待核。上游模型额度独立。 |

### 89. v0 by Vercel (生成式前端)

| 字段 | 详情 |
|------|------|
| **平台名称** | [v0 by Vercel (生成式前端)](https://v0.app) |
| **免费模型与额度** | • v0 生成：按账户 credits 消耗。免费团队成员合计每天最多 7 条；每人跨所有免费团队及个人账户合计每天最多 7 条，任一上限达到即暂停，两个上限均于 UTC 00:00 重置。不可折算为每月保证 210 次。 |
| **注册福利 / 账户赠送** | 新用户 Free 当前一次性 $5 赠额；存量 Free 保留 $5/月。每日最多 7 条消息只是上限，额度用完即暂停。 |
| **额度有效期** | 新用户赠额不续期；已有 Free 账户按月 $5，具体到期日看账单。 |
| **前置条件 / 限制** | 注册 Vercel/v0 账号即可；官方定价页未写需要邀请或企业资质，是否需绑卡官方未说明 |
| **免费层限制 / 注意事项** | • 免费账户的每日条数是限制，不保证有足够 credits；付费计划每日 $2 登录赠额不适用于 Free。<br>• 部署产物的流量与函数按 Vercel 独立计费。 |
| **邀请 / 特惠活动** | — |
| **实时巡检证据** | • 在免费计划中，每日消息限制以两种方式适用：免费团队的成员每天共享 7 条消息，并且每个人每天最多可以在其所有...中发送 7 条消息。<br>• 根据一次性免费积分优惠注册的新用户，每个个人或团队帐户中的每位用户可获得一次 5 美元的奖励。现有免费用户保留每月 5 美元的津贴。该项目…<br>• 在付费计划中，未使用的每月积分将转入下一个计费周期，并在 65 天后过期。看看当您转向免费后会发生什么。 |
| **官方直达** | [定价页](https://v0.app/pricing) |

<!-- LLM-INTEL:END -->

## 快速开始

环境要求：Python 3.10+，依赖见 [`requirements.txt`](requirements.txt)（本地可选装 `playwright install chromium` 启用浏览器兜底，未装时自动降级纯 HTTP 抓取）。

```bash
pip install -r requirements.txt
# 可选（启用 JS 页面 / 403 兜底）：playwright install chromium
python crawler_llm_intel.py
# Windows 终端若遇编码报错，PowerShell 执行：$env:PYTHONIOENCODING="utf-8"

# 运行本地回归测试套件：
python -m unittest discover
```

设置 `OPENAI_API_KEY` 后自动优先使用 `gpt-6-luna`，不可用时回退 Gemini，下次巡检重新尝试 Luna。到 [Google AI Studio](https://aistudio.google.com/apikey) 申请免费 API Key 并设置环境变量 `GEMINI_API_KEY`（兼容 `GOOGLE_API_KEY`），默认模型为 `gemini-3.1-flash-lite`，可通过 `AI_REVIEW_MODEL` 覆盖。

<details>
<summary>展开常用命令行参数</summary>

| 参数 | 说明 |
|---|---|
| `--only <vendor_id>` | 只巡检指定厂商，调试用，不覆盖全局 README |
| `--no-news` / `--no-browser` | 跳过博客与 RSS 归档 / 禁用浏览器兜底 |
| `--ai-review` / `--ai-titles` | 变化时调用模型做事实核查 / 润色新收录文章标题 |
| `--render-only` / `--guide-render` | 不联网重排静态视图（feeds、JSON）或攻略块与速览 SVG |
| `--rebuild-only` / `--backfill-dates` | 从磁盘归档重建动态产物 / 从文章页元数据回填缺失发布日期 |
| `--review-export` / `--review-apply` | 本地 AI 核查通道（不依赖远端 API Key，走同一套证据闸门） |
| `--force-sources` / `--stale-review-days <天>` | 忽略失败源冷却强制抓取 / 设置例行复查周期（默认 45 天） |
| `--feeds-base <前缀>` / `--delay <秒>` / `--timeout <秒>` | 覆盖自建 RSS 地址前缀 / 设置请求间隔（默认 0.3）与超时（默认 20） |

</details>

## 仓库结构

| 文件或目录 | 角色 |
|---|---|
| `llm-intel.yaml`、`provider_profiles.py` | **输入**：厂商清单、巡检 URL 与人工维护档案 |
| `crawler_llm_intel.py`、`ai_review.py`、`fulltext.py` | **引擎**：页面抓取、正文抽取清洗、证据闸门 AI 核查与全套产物渲染 |
| `profile_overrides.json`、`llm-intel-state.json`、`llm-intel-changelog.md` | **核查产物**：AI 补丁（含原文证据）、页面快照与复查日期、额度变更日志 |
| `README.md` | **文档产物**：`LLM-GUIDE` 与 `LLM-INTEL` 两段自动生成，其余人工章节巡检原样保留 |
| `llm-news/`、`llm-news-feeds.md`、`.opml` | **动态归档**：各厂商文章归档（中文标题在此冻结沿用）、最新动态总表与 OPML 清单 |
| `docs/feeds/` | **订阅与数据接口**：中英 RSS XML、全量索引 `articles.json`、额度镜像 `quotas.json`、变化流、发布雷达与周报 / 月报索引 `digests.json` |
| `docs/digests/` | **周报 / 月报语料**：按 ISO 周与自然月生成，每期一份 Markdown，可直接复制外发 |
| `docs/digest.html` | **周报 / 月报浏览页**：人工维护、读 `feeds/digests.json` 与 `digests/*.md`，支持往期切换与复制 Markdown |
| `docs/index.html` | **在线情报台**：零构建单文件浏览页，动态拉取 `docs/feeds/*.json` 并缓存在本地；文章行给出中 / EN 两个深链 |
| `CONTRIBUTING.md`、`vendor_watchlist.md`、`tests/` | **维护与测试**：贡献细则、待考察厂商线索池与回归测试守卫 |
| `ops/dispatch-worker/` | **准点触发**：每天准点触发巡检的 Cloudflare Worker（可选） |

## 更新机制

- **定时自动巡检**：[巡检工作流](.github/workflows/refresh-intel.yml)每天北京时间 `06:19` 运行，抓取并校验 `ci_suite()` 后原子提交至 `main`；PR 与推送由 [CI 工作流](.github/workflows/ci.yml)校验。
- **变化触发核查与逐字证据闸门**：官方页事实文本变化（或超过 `--stale-review-days` 默认 45 天例行复查）时调用 LLM 核查，补丁必须附带页面原文逐字证据才会写入 `profile_overrides.json` 并追加至 `llm-intel-changelog.md`；无 Key 时可用 `--review-export` 与 `--review-apply` 交给云端或本地 Agent 核查。
- **免费层回退与冷却保护**：核查、标题和策展使用 Gemini 时默认按 `gemini-3.1-flash-lite → gemini-3.8-flash → gemini-3.7-flash → gemini-3.6-flash → gemini-3.5-flash → gemini-2.5-flash → gemini-3.5-flash-lite → gemini-2.5-flash-lite` 顺序在 429 指数退避后回退，日额度耗尽立即止损并保留旧快照；连续失败源与核查失败厂商均按指数冷却。
- **模型 API**：仓库 **Settings → Secrets and variables → Actions → Variables** 只需配置 `REFRESH_AI_API_ENABLED`。默认关闭，采集、英文正文归档、基础标题机翻、质检和渲染照常，正文留给已授权的云端或本地 Agent 精译。
- 设为 `true` 后，CI 才会使用已配置且可用的模型 API：Luna 整篇翻译正文（不按固定长度拆分）；可用的模型做事实核查、标题润色及周月报精选；Gemini 为文章评分。缺少凭据、接口未开放或翻译失败时，正文留在待译队列，不自动转 Google 机翻。手动执行和自动重跑均沿用同一个设置。
- **人工回退**：不认可某次 `chore(ai):` 巡检提交可直接 `git revert`，或删除 `profile_overrides.json` 中对应厂商键恢复 `provider_profiles.py` 基线。
- **自建部署与完整细则**：Fork 配置 Actions Secret、`docs/` 托管 GitHub Pages 等说明见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 新增与修正厂商

欢迎 PR，具体流程与档案字段规范见 [CONTRIBUTING.md](CONTRIBUTING.md)：在 `llm-intel.yaml` 添加巡检页面并在 `provider_profiles.py` 补全档案后，用 `--only <vendor_id>` 与 `python -m unittest discover` 验证即可。

## 许可证

[MIT](LICENSE)。本仓库仅索引官方公开信息，不提供任何 API Key；免费政策可能随时调整，实际权益以厂商官方页面与控制台为准。

---

## 关于 365 开源计划

[365 开源计划](https://github.com/rockbenben/365opensource) 的第 **#038** 个项目——一个人 + AI，一年 300+ 个开源项目。

[提交你的需求 →](https://365.aishort.top/) · [Discord](https://discord.gg/PZTQfJ4GjX) · [Telegram](https://t.me/aishort_top)
