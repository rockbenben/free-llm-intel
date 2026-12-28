# 情报变更日志

> **产物**（逐日追加）：AI 核查每日采纳的免费额度事实变化，带前值 → 后值，最新在前。
> 保留完整事实历史，周报和月报引用不随 RSS 展示上限裁剪；人工修订请直接改本文件（格式合法的改动会随重写保留）。

## 2026-12-28
### Jina AI（`jina_ai`）
- 摘要：1000万免费 Token 限官网人工创建 Key，机器人、脚本、AI Agent、控制台创建及达到每日免费 Key 上限均不发放
- `free_quota`：新用户 API Key 含一次性 **10M tokens 免费额度**（官方定价页），免费赠额限非商用；额度用尽后可购买 token 包 → 新用户在 jina.ai/api-key 官网亲自创建 API Key，符合条件含一次性 **10M tokens 免费额度**，限非商用；机器人、脚本、AI Agent 或控制台创建的 Key 不赠额，达到当日免费 Key 上限时新 Key 也无额度；用尽后可购买 token 包。
- `preconditions`：GitHub 账号登录获取 API Key，免绑定信用卡 → 通过 jina.ai/api-key 亲自创建 Key；仅人工创建且当日免费 Key 名额未用尽时含赠额，dashboard、机器人和脚本/AI agent 创建的 Key 不赠额；Reader 的免 Key 入口独立。
### 火山引擎 (火山方舟 / 豆包)（`volcengine_doubao`）
- 摘要：新 Agent Plan 邀请活动为付费套餐优惠，不增加免费 API 额度；旧 Coding Plan 活动已结束。
- `invite_reward`：Coding Plan 旧活动链接失效，当前奖励未核实 → Agent Plan Small/Medium：活动截止 2026-12-31，实名邀请者可在好友首次有效支付后获首单实付金额 5% 的套餐抵扣券，新客首单 9.5 折（仅抵扣这两个套餐，不是免费 API 额度）。
### 通义千问 (阿里云)（`aliyun_qwen`）
- 摘要：阿里云云大使产品返佣机制独立于千问 AI 平台的免费额度，不能跨产品套用。
- `invite_reward`：旧云大使入口不可达，旧返利比例不予采信 → 阿里云云大使按符合条件的付费产品返佣，2026 年 5 月起不再按等级确定返利；具体产品与比例见每月官方规则。不能将其认作千问 AI 平台免费额度。
### Kimi (月之暗面)（`moonshot_kimi`）
- 摘要：官方帮助中心明确首充测试券自发放日起三个月有效，适用范围仅 K3/K3.1 Pro。
- `validity`：券面有效期未载明 → 自代金券发放日起 3 个月，到期失效。
### Fireworks AI（`fireworks_ai`）
- 摘要：补齐当期官方训练活动及明确截止日期，不包含推理。
- `validity`：Inkling 2 Small 与 GLM-5.3-Flash 免费训练活动截至 1 月 7 日 → 免费训练活动截止 2027-01-07。
### PPIO 派欧云 (分布式大模型算力)（`ppio`）
- 摘要：逐篇核对官方文档索引中的 52 篇指南：6 个合作渠道宣传 50 元券，领取页均只显示通用 5 元；1 篇 Trae 教程宣传 15 元邀请码券，当前资格待核。
- `promotions`：Token Plan；未核实公开注册赠金 → 提供付费 Token Plan。OpenDesign、Nod、Kilo Code、OMP、Strix、Zed 六份官方接入指南宣传渠道专属 50 元券，注册页仅展示通用受邀 5 元文案；实际到账、叠加、期限与范围待核。Trae 接入教程另称邀请码可领 15 元，现行资格待核。
### Morph Labs（`morph_labs`）
- 摘要：现行公开定价明确首充赠额，但已不能确认原每月免费 200 次的适用资格；不推断取消。
- `free_quota`：免费层 **每月 200 次请求**，邮箱注册取 Key、按月重置；付费按量充值 **$10 起**，新用户首次充值额外送 **$5**。并无随工具附带的每月 $10 免费算力额度。 → 现行公开定价按量充值 $10 起，首次充值赠 $5。旧每月 200 次免费请求的当前可用性与适用范围待核实。

## 2026-12-27
### Cloudflare Workers AI（`cloudflare_workers_ai`）
- 摘要：明确 Workers AI 需要付费计费方式的前沿模型范围，免费共享额度不变。
- `free_models`：目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-70b-fp8`、`@cf/openai/gpt-oss-120b/20b`、`@cf/qwen/qwen3.8-27b` 等；部分模型（例如 `@cf/zai-org/glm-5.3`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`）**需 Workers Paid 或预付 AI Gateway credits** → 目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-70b-fp8`、`@cf/openai/gpt-oss-120b/20b`、`@cf/qwen/qwen3.8-27b` 等；部分模型（例如 `@cf/zai-org/glm-5.3`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`）**需 Workers Paid 或预付 AI Gateway credits**、下列模型需 Workers Paid 或预付 AI Gateway credits，不能仅凭免费账户使用：`@cf/moonshotai/kimi-k2.6`、`@cf/moonshotai/kimi-k2.7-code`、`@cf/zai-org/glm-5.2`、`@cf/zai-org/glm-5.3`、`@cf/zai-org/glm-5.3-flash`、`@cf/deepseek-ai/deepseek-v4-flash-0731`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`、`@cf/deepseek-ai/deepseek-v4.1-flash-1214`、`@cf/deepseek-ai/deepseek-v4-pro-0813`、`@cf/thinkingmachines/inkling-2-small`。
### Cohere（`cohere`）
- 摘要：Trial Key 的 Audio Transcriptions 官方限速为 20 req/min、每月 1,000 次，不再为 5 req/min。
- `free_models`：`Command A+`、`Command A Reasoning`、`Command A Translate`、`Command A Vision`、`Command A`、`Command R+`、`Command R`、`Command R7B`、`North Mini Code` —— Trial Key **每月 1,000 次调用免费**，Chat 端点 Trial 速率 **20 req/min**、`Embed` —— 文本 Trial 速率 **2,000 inputs/min**，图像 `Embed (Images)` Trial 速率 **5 inputs/min**，`EmbedJob` **5 req/min**、`Rerank` —— Trial 速率 **10 req/min**、`Audio Transcriptions` —— Trial 速率 **5 req/min**、`Parse` / `Default` —— Trial 速率 **500 req/min**；`Tokenize` —— Trial 速率 **100 req/min** → `Command A+`、`Command A Reasoning`、`Command A Translate`、`Command A Vision`、`Command A`、`Command R+`、`Command R`、`Command R7B`、`North Mini Code` —— Trial Key **每月 1,000 次调用免费**，Chat 端点 Trial 速率 **20 req/min**、`Embed` —— 文本 Trial 速率 **2,000 inputs/min**，图像 `Embed (Images)` Trial 速率 **5 inputs/min**，`EmbedJob` **5 req/min**、`Rerank` —— Trial 速率 **10 req/min**、`Audio Transcriptions` —— Trial 速率 **20 req/min、每月 1,000 次**、`Parse` / `Default` —— Trial 速率 **500 req/min**；`Tokenize` —— Trial 速率 **100 req/min**
- `tier_caveats`：**Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用需升级生产 key（按量计费）、Trial Key（以及新 Chat 模型变体的 Prod key）每月总计限制 **1,000 次 API 调用**、Trial 速率限制：Chat 各模型 20 req/min，Rerank 10 req/min，Embed 2,000 inputs/min（图像 5 inputs/min），Audio Transcriptions 5 req/min、官方另外提供免费的 **Evaluation Key**，具备与 Production Key 相同的速率限制，但需联系 sales@cohere.com 申请由官方授予 → **Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用需升级生产 key（按量计费）、Trial Key（以及新 Chat 模型变体的 Prod key）每月总计限制 **1,000 次 API 调用**、Trial 速率限制：Chat 各模型 20 req/min，Rerank 10 req/min，Embed 2,000 inputs/min（图像 5 inputs/min），Audio Transcriptions 20 req/min、官方另外提供免费的 **Evaluation Key**，具备与 Production Key 相同的速率限制，但需联系 sales@cohere.com 申请由官方授予
- `promotions`：Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 5 req/min、Parse 500 req/min。另提供免费 Evaluation Key（与生产级限速相同，需联系 sales@cohere.com 申请）；生产 key 按量计费 → Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 20 req/min、Parse 500 req/min。另提供免费 Evaluation Key（与生产级限速相同，需联系 sales@cohere.com 申请）；生产 key 按量计费
- `notes`：文档表格端点名称为 Embed 与 Rerank（未区分 4 或 3.5/4 命名），且包含 Audio Transcriptions (5 req/min)、Parse (500 req/min) 等接口。 → 文档表格端点名称为 Embed 与 Rerank（未区分 4 或 3.5/4 命名），且包含 Audio Transcriptions (20 req/min)、Parse (500 req/min) 等接口。
### GitHub Copilot（`github_copilot`）
- 摘要：已验证学生专属 Copilot Student；教师和热门开源维护者仍可能免费获得 Copilot Pro。
- `promotions`：**已验证的学生、教师与热门开源项目维护者可有资格免费获得 Copilot Pro**（套餐文档原文：Verified teachers, and maintainers of popular open source projects may be eligible for free access to Copilot Pro）；付费 Pro / Pro+ / Business / Enterprise 档解锁更多请求与旗舰模型 → **已验证学生可免费使用 Copilot Student；已验证教师及热门开源项目维护者可能有资格免费获得 Copilot Pro**。付费 Pro / Pro+ / Max / Business / Enterprise 档解锁更多额度与模型。
### Google Gemini（`google_gemini`）
- 摘要：新增 Contributor Tier 邀请制标准推理折扣，并非免费额度。
- `promotions`：付费层预付 $5 起；与 Google Gemini Enterprise Agent Platform（原 Vertex AI）深度集成。 → 付费层预付 $5 起；与 Google Gemini Enterprise Agent Platform（原 Vertex AI）深度集成。 Contributor Tier 仅邀请制：参与模型的 Standard token 费率优惠 50%，换取 Google 可使用提示和回复改进产品；不是免费额度。
### Infini AI / GenStudio（`infini_ai`）
- 摘要：GenStudio 基础服务已下线；现有免费网页体验、嵌入/重排与付费推理的区分不变。
- `tier_caveats`：暂不计费限于官方计费文档所列用法；常规大语言模型 API 无同类额度 → 暂不计费限于官方计费文档所列用法；常规大语言模型 API 无同类额度、原「基础服务」已下线，当前服务等级与限额以控制台服务列表为准。
### Jina AI（`jina_ai`）
- 摘要：官方明确 embeddings-v4 因研究许可证免费提供 API，仅限研究及非商用，吞吐受限，不适合生产。
- `free_models`：**Reader API**（r.jina.ai 网页转 Markdown）—— 免 key **20 RPM**、免费 key **500 RPM**、`jina-embeddings-v5`、`jina-reranker-v3.5` —— 共享新用户 Key 的一次性 **10M tokens** 免费额度，限非商用 → **Reader API**（r.jina.ai 网页转 Markdown）—— 免 key **20 RPM**、免费 key **500 RPM**、`jina-embeddings-v5`、`jina-reranker-v3.5` —— 共享新用户 Key 的一次性 **10M tokens** 免费额度，限非商用、jina-embeddings-v4 —— 官方说明基于 Qwen2.5-VL 的研究许可，通过 API 免费提供，仅限研究和非商用，吞吐受限，不适合生产；未承诺无限量或永久。
### Kiro（`kiro`）
- 摘要：Free 模型表补全 Auto、Claude Sonnet 4.0；新旗舰企业审批模型及 Kiro Web 不属于 Free。
- `free_models`：开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits、Claude Sonnet 4.5 —— Free 档限量可用、Claude Haiku 4.5 —— Free 档可用，0.4x → 开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits、Claude Sonnet 4.5 —— Free 档限量可用、Claude Haiku 4.5 —— Free 档可用，0.4x、Auto、Claude Sonnet 4.0 —— 官方模型表 Free 列标记可用，受每月 50 Credits 及平台限制。
- `tier_caveats`：原文注明 “Access is subject to rate limits”；部分模型并非所有国家/地区可用、Kimi K3 从 Pro 起可用，仅限美国推理区域、Pro $20/月 1,000 credits、Pro+ $40/月；加购 credits $0.04/credit → 原文注明 “Access is subject to rate limits”；部分模型并非所有国家/地区可用、Kimi K3 从 Pro 起可用，仅限美国推理区域、Pro $20/月 1,000 credits、Pro+ $40/月；加购 credits $0.04/credit、GPT 6 Luna、GPT 6.2 Astra、Claude Fable 5.1/5.2 仅限符合条件的企业组织；Kiro Web 面向 Pro、Pro+、Pro Max、Power 用户。
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：硅基流动国内站旧 Key 轮转截止 2027-01-01；DeepSeek-R1/V3/V3.1-Terminus 系列公告 2027-01-08 下线；动态限流按模型分批。
- `tier_caveats`：**0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。、免费模型清单随定价调整，接入前核对当前价目表和生命周期公告。官方公告明示 `XingChenAGI/Xing4.0-29B` 于 2026-12-04 下线，`XingChenAGI/XingChenGSR-V1.0` 于 2026-12-25 下线；旧 FAQ 免费示例不能证明当前可调用。各模型实际限流以平台模型详情为准。 → **0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。、免费模型清单随定价调整，接入前核对当前价目表和生命周期公告。官方公告明示 `XingChenAGI/Xing4.0-29B` 于 2026-12-04 下线，`XingChenAGI/XingChenGSR-V1.0` 于 2026-12-25 下线；旧 FAQ 免费示例不能证明当前可调用。各模型实际限流以平台模型详情为准。、已开启动态限流的模型不再沿用 L0–L5 固定权益，未接入模型保持按等级限流；2027-01-08 计划下线 DeepSeek-R1、DeepSeek-V3、DeepSeek-V3.1-Terminus（含 Pro 版本）。
- `notes`：免费模型清单随平台调整，以定价页「免费」标签为准；旗舰模型按 token 计费，可用代金券抵扣。 → 免费模型清单随平台调整，以定价页「免费」标签为准；旗舰模型按 token 计费，可用代金券抵扣。 国内 siliconflow.cn 站：2026-12-09 20:00 前创建的旧版 API Key 需在 2027-01-01 前完成轮转，未轮转旧 Key 将失效；国际站及 tokenplus.cn 不受本次公告影响。
### 阶跃星辰 StepFun（`stepfun`）
- 摘要：StepAudio 3 四个 preview ID 公告 12 月 31 日失效；Step Plan 的 step-router-v1 已于 12 月 22 日下线。
- `tier_caveats`：原限免只覆盖指定模型，2026-11-23 中午起的官方新价表计费。、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费。、个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、2,000,000 TPM；随充值档位提升，容量不足时官方可能临时调整。、DeepSeek V4.1 Flash 按低谷/高峰时段分别计费；高峰为北京时间工作日 09:00–12:00、14:00–18:00（不含中国法定节假日），其余为低谷。、收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型，并提供 DeepSeek V4.1 Flash 的付费托管推理。 → 原限免只覆盖指定模型，2026-11-23 中午起的官方新价表计费。、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费。、个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、2,000,000 TPM；随充值档位提升，容量不足时官方可能临时调整。、DeepSeek V4.1 Flash 按低谷/高峰时段分别计费；高峰为北京时间工作日 09:00–12:00、14:00–18:00（不含中国法定节假日），其余为低谷。、收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型，并提供 DeepSeek V4.1 Flash 的付费托管推理。、StepAudio 3 Realtime、Chat、Gen、Music 的四个 -preview ID 公告于北京时间 2026-12-31 失效，迁移到正式 ID；step-router-v1 已于 12 月 22 日 12:00 在 Step Plan 停止服务。
### 小米 MiMo（`xiaomi_mimo`）
- 摘要：邀请活动 ¥10 绑定赠金仅限中国大陆注册账号，前 30 次绑定；付费首单返利按 30 日窗口及不同订阅档位，纠正旧海外 $2 和额度上限说法。
- `invite_reward`：官方 6 位邀请码：**填码双方各得 API 体验金**（国内 ¥10 / 海外 $2，注册后自动填入，40 天有效）+ 首单 **9 折**；邀请人在好友首笔付费订阅后额外得 **10% 返利**（年付 / Max 为 20%，上限 30 单，订单完成 3 天后到账）。返利只能抵 API 调用费、**不可抵 Token Plan**。 → 官方 6 位邀请码：前 30 次绑定，双方各得 ¥10 API 体验金（限中国大陆注册账号，40 天有效），超 30 次仍可绑定但不再发注册赠金。好友绑定后 30 天内完成首笔 Token Plan 套餐实付享 9 折，邀请人得实付金额 10% 赠金（Standard/Pro 年付及 Max 月付/年付为 20%，不受 30 笔上限）；此前已获得至少 1 个月免费 Token Plan 的好友不享该首单优惠及付费赠金。赠金不可抵 Token Plan 套餐。海外邀请赠金以相应地区官方条款为准。
- `promotions`：Refer & Earn 长期活动（官方 2026-08-13 更新）：好友经邀请码注册并完成首笔 **Token Plan** 付费订阅后，邀请人得实付金额 **10%** 返利（Standard / Pro 年付与 Max 订阅为 **20%**，无 30 单上限），好友首单 **9 折**；另有 MiMo Claw 限时特惠 ¥14.9 / 月。 → Refer & Earn 长期活动：注册激励仅中国大陆账号且前 30 次绑定；首笔付费 Token Plan 订阅在绑定 30 天内完成可按符合条件的档位获赠金和折扣。另有 MiMo Claw 限时特惠 ¥14.9 / 月。

## 2026-12-26
### 讯飞星辰 MaaS（`iflytek_maas`）
- 摘要：星辰活动页新增 2.9 元购买 1 亿 Tokens 入口，另仍明确新用户注册领 10 亿 Spark-X2.6 Tokens；两类权益分列。
- `promotions`：年终活动的注册权益列出 10 亿 Tokens。实付满额礼包与 Token Plan 折扣另有付费条件。 → 年终活动的注册权益仍列出新用户免费领 10 亿 Spark-X2.6 Tokens；另列 1 亿 Tokens 的 ¥2.9 抢购入口，实付满额礼包与 Token Plan 折扣亦有付费条件。
- `tier_caveats`：公开活动页和 MaaS 首页都列出 10 亿 Tokens。领取到账、个人资格与有效期未在未登录页面显示。、官方 Token Plan 文档只覆盖**付费订阅套餐**：按积分统一计量、不同模型消耗不同积分，且按时段系数浮动（工作日 08:00-22:00 为 1.0 倍，其余时段 0.8 倍）；不能据此推断免费权益 → 公开活动页和 MaaS 首页都列出 10 亿 Tokens。领取到账、个人资格与有效期未在未登录页面显示。、官方 Token Plan 文档只覆盖**付费订阅套餐**：按积分统一计量、不同模型消耗不同积分，且按时段系数浮动（工作日 08:00-22:00 为 1.0 倍，其余时段 0.8 倍）；不能据此推断免费权益、活动页另有 Spark-X2.6 1 亿 Tokens 的 ¥2.9 抢购入口，与同页明示的注册领 10 亿 Tokens 不同；不可将付费抢购当成免费额度，也不据此推断注册权益已取消。
### Inference.net（`inference_net`）
- 摘要：Inference Pass 高速额度用完后托管模型仍可走标准队列；另可选按量超额，仍属付费订阅而非免费权益。
- `validity`：不适用；付费 Starter 按月重置，Pro/Fleet 按周重置。 → 不适用（无已核实免费推理权益）；付费 Starter 高速额度按月重置，Pro/Fleet 按周重置。
- `tier_caveats`：（原无此项） → 用尽付费订阅高速额度后托管模型仍可进入标准队列，不自动硬停；可在设置中另启按量超额。合作方模型的标准队列适用范围未确认。、首次符合资格的付款赠 $5 不是无付款门槛的免费额度。
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS-MOVA-1.1 官方公告 12 月 28 日 15:00 开始计费；API 主地址已更换为 api.moss.cn，旧地址仅兼容期保留。
- `validity`：MOSS-MOVA-1.1 于 12 月 22 日上线并限时免费；暂未公示截止日期。VL 和 Live 1.1 限免已结束。 → MOSS-MOVA-1.1 自 12 月 22 日上线限时免费，官方公告将于 2026-12-28 15:00 开始计费。VL 和 Live 1.1 限免已结束。
- `free_models`：**限时免费**：MOSS-MOVA-1.1（音视频生成，POST /v1/videos/generations），官方当前列 0 积分。、已付费：MOSS-VL-1.0（输入 ¥1、输出 ¥6/百万 tokens），MOSS-VL-Realtime-1.0（¥0.04/分钟）；MOSS-Live-1.1 语音/视听活跃 ¥0.25/¥0.40、待机 ¥0.05/¥0.08 每分钟；Nex-N2.6 输入 ¥0.80、缓存读 ¥0.23、输出 ¥2.80/百万 tokens。 → **限时免费（至 12 月 28 日 15:00 开始计费）**：MOSS-MOVA-1.1（音视频生成，POST /v1/videos/generations），当前列 0 积分。、已付费：MOSS-VL-1.0（输入 ¥1、输出 ¥6/百万 tokens），MOSS-VL-Realtime-1.0（¥0.04/分钟）；MOSS-Live-1.1 语音/视听活跃 ¥0.25/¥0.40、待机 ¥0.05/¥0.08 每分钟；Nex-N2.6 输入 ¥0.80、缓存读 ¥0.23、输出 ¥2.80/百万 tokens。
- `notes`：控制台迁移至 platform.moss.cn；HTTP API origin 仍为 https://api.mosi.cn，OpenAI SDK base_url 为 https://api.mosi.cn/v1。 → 控制台为 platform.moss.cn；HTTP API origin 已迁移至 https://api.moss.cn，OpenAI 兼容 base_url 为 https://api.moss.cn/v1，旧地址在兼容期内仍可使用，建议尽早切换。
- `openai_compat`：{"api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.mosi.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`", "summary": "Nex-N2.6 为多模态语言模型，采用标准价格按 Token 计费"} → {"api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.moss.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`", "summary": "Nex-N2.6 为多模态语言模型，采用标准价格按 Token 计费"}
- `promotions`：MOSS-MOVA-1.1 发布后限时免费。 → MOSS-MOVA-1.1 当前限时免费，2026-12-28 15:00 开始计费。
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：Xing4.1-Preview 已列付费价格，XingChenGSR V1.0 本次未复核到免费标价；保留有官方证据的免费模型和 14 元赠券。
- `free_models`：对话 `Xing4.1-Preview`、`Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall`、`XingChenGSR V1.0` —— **0 元免费**（`XingChenASR V3.2`、`XingChenASR V3.2-Ultra`、`XingChenASR-Diarize-V3.0` 为 ¥0.000168/秒收费，`Xing-Audio4.0-ASR-Preview`、`Qwen3-ASR-1.7B`、`CosyVoice2-0.5B` 等按量收费）、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等 → 对话 `Xing4.0-29B`（官方 FAQ 免费示例）、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 官方列为免费；`Xing4.1-Preview` 已标价输入 ¥0.30、输出 ¥1.20/百万 tokens、缓存 ¥0.015/百万 tokens。、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall` —— 免费。`XingChenGSR V1.0` 未在本次公开价格表复核到免费标价，不列为已确认免费模型；XingChenASR 系列多款按 ¥0.000168/秒收费，其他语音模型按价目表计费。、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等
- `tier_caveats`：**0 元只覆盖指定开源模型 / 向量 / 重排 / 画图 / 识别语音**（Xing4.1-Preview、PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall、XingChenGSR V1.0 等）；XingChenASR 系列大部转为收费，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，需使用 14 元代金券抵扣、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台固定限速指标 → **0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台固定限速指标
- `openai_compat`：{"api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn/v1", "models": "`Xing4.1-Preview`, `PaddleOCR-VL-1.5`, `bge-m3`, `Kolors`", "summary": "众多 0 元模型 + 注册送 14 元券"} → {"api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn/v1", "models": "`THUDM/GLM-Z1-9B-0414`, `PaddlePaddle/PaddleOCR-VL-1.5`, `BAAI/bge-m3`, `Kolors`", "summary": "众多 0 元模型 + 注册送 14 元券"}
### Together AI（`together_ai`）
- 摘要：当前公开价表未能复核原列两款模型的零价权益；官方充值文档仍要求首次至少 15 美元，免费赠额不解除 Limited 档。
- `free_models`：`Ternary Bonsai 27B` —— 输入与输出均定价为 **Free**（需充值门槛）、`Tev1 4B Experimental` —— 输出免费（Free），输入收取 **$0.042/1M tokens**（需充值门槛）、**平台调用限制**：官方计费文档明确平台不提供免费试用，使用前组织必须完成最低 $15 充值，且需保持正余额才能调用 API。 → 本次公开定价页未复核到原所列 Ternary Bonsai 27B / Tev1 4B Experimental 的有效零价模型权益，不将旧价格作为当前可用免费模型。、**平台调用限制**：组织首次充值至少 $15 后方能解除 Limited 档；免费赠额不计入门槛。
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：官方生命周期公告确认 Xing4.0-29B（12 月 4 日）和 XingChenGSR-V1.0（12 月 25 日）已下线，撤销旧 FAQ 免费示例，保留现行定价为零的模型。
- `free_models`：对话 `Xing4.0-29B`（官方 FAQ 免费示例）、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 官方列为免费；`Xing4.1-Preview` 已标价输入 ¥0.30、输出 ¥1.20/百万 tokens、缓存 ¥0.015/百万 tokens。、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall` —— 免费。`XingChenGSR V1.0` 未在本次公开价格表复核到免费标价，不列为已确认免费模型；XingChenASR 系列多款按 ¥0.000168/秒收费，其他语音模型按价目表计费。、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等 → `PaddleOCR-VL-1.5`（OCR）、`Hunyuan-MT-7B`（翻译）、`GLM-Z1-9B-0414`（对话）—— 当前官方定价页标注免费；`Xing4.1-Preview` 为付费（输入 ¥0.30、输出 ¥1.20、缓存 ¥0.015/百万 tokens）。、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall` —— 免费。XingChenASR 系列多款按 ¥0.000168/秒计费，其他语音模型以价目表为准。、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等
- `tier_caveats`：**0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台固定限速指标 → **0 元只覆盖指定对话/翻译、向量/重排、画图/OCR/语音模型**（PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall 等）；Xing4.1-Preview 与 XingChenASR 系列多款已标价，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰按量计费，可用赠券抵扣。、免费模型清单随定价调整，接入前核对当前价目表和生命周期公告。官方公告明示 `XingChenAGI/Xing4.0-29B` 于 2026-12-04 下线，`XingChenAGI/XingChenGSR-V1.0` 于 2026-12-25 下线；旧 FAQ 免费示例不能证明当前可调用。各模型实际限流以平台模型详情为准。
### Together AI（`together_ai`）
- 摘要：官方模型目录确认 Ternary Bonsai 27B 输入和输出价格为 0，但首充 $15 门槛仍在；Tev1-4B-experimental 自 12 月 9 日下线。
- `free_models`：本次公开定价页未复核到原所列 Ternary Bonsai 27B / Tev1 4B Experimental 的有效零价模型权益，不将旧价格作为当前可用免费模型。、**平台调用限制**：组织首次充值至少 $15 后方能解除 Limited 档；免费赠额不计入门槛。 → `Prism-ML/Ternary-Bonsai-27B`（Ternary Bonsai 27B）—— Serverless 定价输入、输出均为 Free；仍需达到组织首充 $15 门槛，不能视为免付款免费 API。、`together/Tev1-4B-experimental` 已于 2026-12-09 从 Serverless 下线，且不支持按需专用端点，旧免费输出价格不再适用。、**平台调用限制**：首次充值至少 $15 后方能解除 Limited 档；免费赠额不计入门槛。

## 2026-12-25
### DeepInfra（`deepinfra`）
- 摘要：修正 DeepSeek-V4-Flash 普通版输入价为 $0.09/百万 tokens（输出 $0.18）；0731 版本仍为 $0.06/$0.18，当前 V4.1 Flash 也按量计费。无免费模型层。
- `free_models`：**无免费模型层**，代表模型 DeepSeek-V4-Pro（$1.30/$2.60）、DeepSeek-V4-Flash（$0.06/$0.18）、DeepSeek-R1-0528、Qwen3-Max、Qwen3-Coder-480B、Llama-4-Maverick/Scout、Llama-3.3-70B-Turbo、语音 Voxtral 系列均需绑卡或预付后调用 → **无免费模型层**，官方现行价目表中的代表模型（美元/百万 tokens，输入/输出）包括 DeepSeek-V4.1-Flash（$0.14/$0.42）、DeepSeek-V4.1-Flash-1214（$0.098/$0.294）、DeepSeek-V4-Pro（$1.30/$2.60）、DeepSeek-V4-Flash（$0.09/$0.18；0731 版本为 $0.06/$0.18），实际调用需绑卡或预付。
### Novita AI（`novita_ai`）
- 摘要：现行价表不再列出 Ling 3.0 Flash Fin 旧价格，公开 FAQ 明确 LLM 按使用量收费，试用额度取决于账户资格。
- `free_quota`：Apodex 1.1 Mini 曾上线限免。现行模型目录未列出，原详情入口返回 404，无法确认仍可免费调用。 → Apodex 1.1 Mini 曾上线限免，现行目录未确认仍可免费调用。LLM API 按使用量计费；符合资格的账号可依活动条款用试用额度抵扣，具体以账号可用额度为准。
- `free_models`：Ling 3.0 Flash Fin —— 现行官方价表列有输入 $0.075、缓存读 $0.015、输出 $0.22 / 百万 tokens；旧模型详情地址已失效，未核实免费豁免条款。 → 未核实当前公开可免费调用的模型；Ling 3.0 Flash Fin 的旧模型价表条目已不可在现行公开价表确认。
- `tier_caveats`：Apodex 的历史零价和 Ling 的限免徽章均不足以证明有可用免费额度。调用前核对实际价格。 → Apodex 的历史零价和 Ling 的限免徽章均不足以证明有可用免费额度。调用前核对现行模型目录及账户额度。、Sandbox 免费额度只适用于 Sandbox，Agent 发出的模型请求另行计费。
### OpenRouter（`openrouter`）
- 摘要：明确免费模型请求如使用付费插件（如网页搜索）仍受预算限制，辅助服务可能计费；免费模型限额维持不变。
- `tier_caveats`：免费路由的实际模型随请求和上游供给变化，上游限流或容量不足时可能返回 429。、自行配置付费模型作为回退时，实际命中付费模型会按量计费。、账户余额为负时，免费模型调用也会被限制。 → 免费路由的实际模型随请求和上游供给变化，上游限流或容量不足时可能返回 429。、自行配置付费模型作为回退时，实际命中付费模型会按量计费。、账户余额为负时，免费模型调用也会被限制。、只有所有候选模型端点均免费且不使用付费插件的请求才跳过预算检查；付费网页搜索等辅助服务可能另计费，即使模型调用失败也不代表工具免费。
### Parallel Web API（`parallel_ai`）
- 摘要：明确 Launch 免费 MCP 无需账号与 Build 绑卡赠额为不同服务入口，维持 API 月赠 $5 条款。
- `free_quota`：Build（Pay-as-you-go）：符合条件的绑卡组织每月自动获一笔 **$5 免费额度**，按各 API 单价抵扣；注册最高另赠 **$80**，另有最高 **$250 startup credits** → Launch：通过 Parallel MCP 免费使用个人 AI 工具的网页搜索，无需账号，限速随实际使用调整。Build（Pay-as-you-go）：符合条件的绑卡组织每月自动获 $5 免费额度，按各 API 单价抵扣；注册最高另赠 $80，另有最高 $250 startup credits。
- `free_models`：Web 数据与搜索 API —— 共享每月 $5 额度。按最低单价计算，最多抵扣 5,000 次 Search 请求或 5,000 个 Extract URL；混用各 API 时按实际单价扣减 → Launch — 免费 MCP 网页搜索，非模型推理；按个人使用的可变限速。、Build Web 数据与搜索 API — 共享每月 $5 额度，最多抵扣 5,000 次 Search 请求或 5,000 个 Extract URL；混用按实际单价扣减。
- `preconditions`：月度 $5 需绑卡，每张卡仅能为一个组织开通；Marketplace 和后付费组织不符合月度赠额资格 → Launch 免费 MCP 网页搜索无需账号。Build 月度 $5 需绑卡，每张卡仅能为一个组织开通；Marketplace 和后付费组织不符合月度赠额资格。
### 阶跃星辰 StepFun（`stepfun`）
- 摘要：个人 V0 按量 API 的 TPM 上调到 200 万；公开价表新增 DeepSeek V4.1 Flash 峰谷计价，均非免费权益。
- `tier_caveats`：原限免只覆盖指定模型，本次生效后的价格按 2026-11-23 中午起的官方价表。、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费、个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、500,000 TPM；随充值档位提升，容量不足时官方可能临时调整、收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型（自研模型厂商），无转售闭源模型 API 的业务 → 原限免只覆盖指定模型，2026-11-23 中午起的官方新价表计费。、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费。、个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、2,000,000 TPM；随充值档位提升，容量不足时官方可能临时调整。、DeepSeek V4.1 Flash 按低谷/高峰时段分别计费；高峰为北京时间工作日 09:00–12:00、14:00–18:00（不含中国法定节假日），其余为低谷。、收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型，并提供 DeepSeek V4.1 Flash 的付费托管推理。
### Morph Labs（`morph_labs`）
- 摘要：公开目录更新为 GLM-5.4、DeepSeek V4.1 Flash 1214、Qwen4 及现行需审批变体，新增 Prism 检测；Ultra $200/月不限量范围仅 Kimi K3.1 和 DeepSeek V4.1 Flash。每月 200 次免费请求及 $10 起充、首充赠 $5 保持不变。
- `free_quota`：免费层 **每月 200 次请求**（官方定价页 “200 req free every month”），邮箱注册取 Key、按月重置；付费为按量充值 **$10 起**（From $10），新用户 **首次充值额外送 $5**（First top-up +$5 free）——并无随工具附带的每月 $10 免费算力额度 → 免费层 **每月 200 次请求**，邮箱注册取 Key、按月重置；付费按量充值 **$10 起**，新用户首次充值额外送 **$5**。并无随工具附带的每月 $10 免费算力额度。
- `free_models`：托管开源模型（OpenAI 兼容）：`morph-ergo`（Amazon Ergo，1.1T MoE、55B 激活、1M 上下文，推理不可关闭；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-ergo-abliterated`（Amazon Ergo Abliterated，共享 B300 集群上的 rank-2 LoRA；$2.00 输入 / $0.06 缓存 / $6.00 输出每 1M，Abliterated 需审批）、`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量**（“Unlimited. $200/mo.”）、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度 → 现行公开定价列出的托管开源模型（OpenAI 兼容，均为 1M 上下文）：`morph-kimik31`（Kimi K3.1 Pro）、`morph-glm54`（GLM-5.4）、`morph-glm53flash`（GLM-5.3-Flash）、`morph-dsv41flash-1214`（DeepSeek V4.1 Flash 1214）、`morph-ergo`（Amazon Ergo；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-qwen4-35b-a3b`（Qwen4 35B A3B）；标注 Gated 的变体须另行申请。定价页另标每月 200 次免费请求，具体适用模型及工具以账户条件为准。付费 Ultra **$200/月** 的不限量范围明确为 Kimi K3.1 和 DeepSeek V4.1 Flash，不代表全模型不限量。、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，100K 上下文，Pro 为 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Prism `prism-text`（AI 文本检测，$0.042 输入/1M，300 词窗口）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；按每音频小时 45,000 输入 token 计费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；同一音频 token 计量规则） —— 均按价目表单独计价，无独立每月免费算力额度。
- `tier_caveats`：免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够、$10 是**付费充值的起步价**（From $10），仅新用户**首次充值额外送 $5**（First top-up +$5 free）；旧“随 WarpGrep/Glance 工具附带每月 $10 免费算力额度”的说法与官方定价页不符 → 免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够、$10 是付费充值起步价，新用户首次充值额外赠 $5；旧随 WarpGrep/Glance 工具附带每月 $10 免费算力额度的说法与官方定价页不符。、Ultra $200/月不限量只适用于 Kimi K3.1 与 DeepSeek V4.1 Flash，不能视作全模型不限量；受审批限制的变体仍须审核。

## 2026-12-23
### 腾讯混元 (TokenHub)（`tencent_hunyuan`）
- 摘要：本次核查：TokenHub 官方新人体验包迁移，语言与多模态理解主账号共享 100 万 Tokens，领取活动截止 2026-12-31。
- `free_quota`：首次开通免费赠送生文/多模态 **共 100 万 tokens**（8 款模型共享消耗）+ 文本嵌入模型 **100 万 tokens**，有效期均 **1 年**；默认资源包耗尽后不自动转入后付费 → TokenHub 新人免费体验包活动截至 2026-12-31；每个主账号一次，语言模型与多模态理解模型均列有 100 万 Tokens 免费体验额度，主账号共享。
- `validity`：免费资源包有效期 **1 年**（官方文档原文） → 语言和多模态理解模型额度自领取起 1 年；领取活动截至 2026-12-31。
- `free_models`：`Hunyuan-a13b` / `Hunyuan-role-latest` / `Hunyuan-translation` / `Hunyuan-translation-lite` / `Tencent HY Vision 1.5 Instruct` / `Hunyuan-turbos-vision` / `Hunyuan-t1-vision` / `Hunyuan-turbos-vision-video` —— 首次开通赠送 **共 100 万 tokens，共享消耗，有效期 1 年**；接口默认限制 **5 并发**、`Hunyuan-embedding` —— 赠送 **100 万 tokens，有效期 1 年**、旗舰/其他模型：`Hy4 preview`、`Hy3` 等或额度耗尽后按 token 后付费 → 全部语言模型 100 万 Tokens 免费体验额度，有效期 1 年；主账号共享，以控制台为准。、全部多模态理解模型 100 万 Tokens 免费体验额度，有效期 1 年；视觉生成另见分项额度。
- `tier_caveats`：免费额度分两类：8 款生文/视觉/翻译模型**合并共享** 100 万 tokens，以及 `Hunyuan-embedding` 独立 100 万 tokens，有效期均为 1 年、默认情况下，免费资源包耗尽或到期后**不会自动转入后付费**，未主动开通后付费将报错中断、混元生文接口默认限制 **5 个并发**，由主子账号共享 → 主账号共享额度，每个模型仅可领取一次。、默认未开后付费时额度耗尽停止调用。
- `preconditions`：腾讯云注册并完成实名认证 → 腾讯云注册、实名认证并开通 TokenHub；具体付款方式要求以账户为准。
- `promotions`：兼容 OpenAI 格式 API；模型接入统一在 TokenHub 调度台管理。 → 活动截至 2026-12-31，支持模型广场、开通管理领取或首次调用自动领取。
### Anthropic Claude（`anthropic`）
- 摘要：本次核查：现行 Claude API 定价 FAQ 明确无免费档、自助试用或新用户免费 credits。
- `free_quota`：官方 API 定价 FAQ 确认新用户有测试赠额，公开页未标金额和期限；网页端 Claude Free 与订阅附送权益分别适用。 → Claude API 没有免费档、自助试用或新用户免费额度；起步需购买 $5 Credits，合格付费订阅附送 API credits，企业评估联系销售。网页端 Claude Free 不等于 API 免费。
- `validity`：网页免费版额度受每 5 小时与每周双重限制（Limited usage every 5 hours and every week）；API 测试额度以账户到账为准 → 网页免费版有用量限制；API 无新用户赠额。
- `free_models`：**API 无免费模型层**：当前代际 `Claude Fable 5.1`、`Claude Opus 5.5`、`Claude Sonnet 5.5`、`Claude Haiku 4.5`（上下文最高 1M，随模型而异）均按量付费，`Sonnet 5`/`Opus 5`/`Fable 5` 等已移入 legacy models；新用户少量测试 credits 可抵扣、网页端 Claude 免费版（Free plan）—— 支持 `Sonnet` 与 `Haiku`（不支持 `Opus` 与 `Fable`），额度按 **5 小时滚动窗口**重置，上下文最高可达 1M（因模型而异）；**不含 Claude Code**（官方原文 “Claude Code is included in all paid plans”） → **API 无免费模型层**；Claude 模型 API 按量付费。、网页端 Claude 免费版不提供免费 API，也不等同 Claude Code 免费使用。
- `tier_caveats`：API 赠额供新用户测试；Claude 网页 Free 的刷新周期与 API 账户额度分开。 → API 没有自助免费试用；Claude 网页 Free 与付费订阅 API credits 分开。
### Groq Cloud (LPU 推理)（`groq`）
- 摘要：本次核查：Groq 官方免费速率表已调整，GPT-OSS/Qwen 主力模型降至 10 RPM / 100 RPD（实际组织限额以控制台为准）。
- `free_models`：`openai/gpt-oss-120b`、`openai/gpt-oss-20b` —— 免费层 **30 RPM / 1,000 RPD / 8K TPM / 200K TPD**、`qwen/qwen3.8-27b` —— 免费层 **30 RPM / 1,000 RPD / 8K TPM / 200K TPD**、`openai/gpt-oss-safeguard-20b` —— 免费层 **3 RPM / 1,000 RPD / 2K TPM / 200K TPD**（限额明显更低）、`meta-llama/llama-prompt-guard-2-22m`、`meta-llama/llama-prompt-guard-2-86m` —— 免费层 **30 RPM / 14.4K RPD / 15K TPM / 500K TPD**、`canopylabs/orpheus-v1-english`、`canopylabs/orpheus-arabic-saudi`（TTS） —— 免费层 **10 RPM / 100 RPD / 1.2K TPM / 3.6K TPD**、`whisper-large-v3`、`whisper-large-v3-turbo`（STT） —— 免费层 **20 RPM / 2,000 RPD / 7.2K ASH / 28.8K ASD**、免费层为组织级计量、缓存命中 token 不计入限速；更高限额 / Batch / Flex 需升级 Developer plan；旧 Llama-3.1-8b / Llama-3.3-70b 未出现在免费层速率表中 → `openai/gpt-oss-120b`、`openai/gpt-oss-20b` —— 免费层 **10 RPM / 100 RPD / 8K TPM / 200K TPD**、`qwen/qwen3.8-27b` —— 免费层 **10 RPM / 100 RPD / 8K TPM / 200K TPD**、`openai/gpt-oss-safeguard-20b` —— 免费层 **3 RPM / 100 RPD / 2K TPM / 200K TPD**（限额明显更低）、`meta-llama/llama-prompt-guard-2-22m`、`meta-llama/llama-prompt-guard-2-86m` —— 免费层 **10 RPM / 100 RPD / 15K TPM / 500K TPD**、`canopylabs/orpheus-v1-english`、`canopylabs/orpheus-arabic-saudi`（TTS） —— 免费层 **10 RPM / 100 RPD / 1.2K TPM / 3.6K TPD**、`whisper-large-v3`、`whisper-large-v3-turbo`（STT） —— 免费层 **10 RPM / 100 RPD / 1.8K ASH / 7.2K ASD**、免费层为组织级计量、缓存命中 token 不计入限速；更高限额 / Batch / Flex 需升级 Developer plan；旧 Llama-3.1-8b / Llama-3.3-70b 未出现在免费层速率表中
- `tier_caveats`：免费层只覆盖 gpt-oss / Qwen / 部分工具模型（gpt-oss 为 30 RPM / 1,000 RPD / 8K TPM，组织级计量）；**旧 Llama-3.1-8b、Llama-3.3-70b 已转 Enterprise 付费**，按旧清单调用会扣费、Batch、Flex、更高限额需付费 Developer plan；缓存命中的 token 不计入限速 → 免费层只覆盖 gpt-oss / Qwen / 部分工具模型（gpt-oss 为 10 RPM / 100 RPD / 8K TPM，组织级计量）；**旧 Llama-3.1-8b、Llama-3.3-70b 已转 Enterprise 付费**，按旧清单调用会扣费、Batch、Flex、更高限额需付费 Developer plan；缓存命中的 token 不计入限速
### AI21 Labs（`ai21_labs`）
- 摘要：本次核查：旧 Jamba API 已于 2026-08-09 下线；旧定价页试用宣传不能证明新平台可调用免费 API。
- `free_quota`：$10 免费试用额度 → 旧定价页仍显示 $10/7 天试用，但对应 Jamba API 已下线；新平台免费额度未核实。
- `validity`：7 天有效 → 旧 Jamba API 2026-08-09 下线；新平台权益待核。
- `free_models`：`Jamba Mini` —— $10 试用额度（7 天有效），标准费率 $0.2/1M 输入、$0.4/1M 输出、`Jamba Large` —— $10 试用额度（7 天有效），标准费率 $2/1M 输入、$8/1M 输出 → **无可核实的 Studio 免费推理端点**；Jamba API 已下线。
### Inference.net（`inference_net`）
- 摘要：本次核查：Inference Pass 属付费订阅，当前官方 DeepSeek V4.1 Flash 1214 使用量预估下调，未核实无需付款的免费权益。
- `free_quota`：新增按月订阅 Inference Pass：Starter $20/月，约 12,000 次 DeepSeek V4.1 Flash 1214 turns/月；Pro $100/月，约 14,000 次/周；Fleet $200/月，约 28,000 次/周。Starter 每月重置，Pro 和 Fleet 每周重置。页面未证明存在无需付费即可领取的免费额度。 → 未核实无需付费即可领取的免费推理额度。首次符合资格的付款赠 $5，属于付费优惠。
- `validity`：100 万请求为档内包含额度（是否按月重置官方页未载明） → 不适用；付费 Starter 按月重置，Pro/Fleet 按周重置。
- `free_models`：**Starter（$20/月）** —— DeepSeek V4.1 Flash 1214 约 12,000 次/月；GLM-5.3 约 1,400 次/月；Kimi K3.1 Pro 约 910 次/月；Kimi K3.1 Pro Cyber 约 310 次/月；Claude Opus 5.5 约 250 次/月；GPT-6.3 Astra 约 120 次/月、**Pro（$100/月）** —— DeepSeek V4.1 Flash 1214 约 14,000 次/周；GLM-5.3 约 1,600 次/周；Kimi K3.1 Pro 约 1,000 次/周；Kimi K3.1 Pro Cyber 约 350 次/周；Claude Opus 5.5 约 290 次/周；GPT-6.3 Astra 约 140 次/周、**Fleet（$200/月）** —— DeepSeek V4.1 Flash 1214 约 28,000 次/周；GLM-5.3 约 3,200 次/周；Kimi K3.1 Pro 约 2,100 次/周；Kimi K3.1 Pro Cyber 约 710 次/周；Claude Opus 5.5 约 590 次/周；GPT-6.3 Astra 约 290 次/周 → 未核实无需付费的免费推理模型；Inference Pass 是付费订阅。
- `preconditions`：注册账号，**仅支持 GitHub / Google OAuth**（`inference.net/register`） → 注册账号并按量付费或购买订阅；具体付款方式以官网为准。
- `promotions`：首充活动：首次符合资格的付款可获赠 $5 迎新赠金（Get $5 welcome credit on your first eligible payment）；无免费档额外活动。 → 首次符合资格的付款赠 $5；Inference Pass Starter $20/月、Pro $100/月、Fleet $200/月，均为付费订阅。

## 2026-12-20
### Modal（`modal`）
- 摘要：官方页面确认 Starter 每月 $30 仅用于算力，不适用于 Model APIs；模型 API 从首次请求起计费。
- `free_quota`：**每月 $30 免费算力额度**，按月刷新、无需预付（官方定价页），支持 GitHub/Google/SSO 注册 → Starter 无月费，每月包含 $30 compute（GPU、CPU、内存）额度；不适用于 Model APIs，模型 API 从首次请求起按 token 计费。
- `free_models`：通用 Serverless GPU/CPU 平台，可自行部署 vLLM、LLM 推理、Whisper、FLUX 等任意模型/函数 —— 调用消耗 **每月 $30 免费额度**，可抵扣 GPU/CPU 使用，超出后按量计费 → 通用 Serverless GPU/CPU 平台，可自行部署应用、LLM 推理及其他容器化工作负载 —— Starter 每月 $30 compute 额度，可用于 Functions 和 Sandboxes 的 CPU、内存、GPU 使用；Model APIs 不包含在内，token 从首次请求起计费

## 2026-12-19
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：新用户免费额度明确仅适用于华北 2（北京），其他地域调用按目标地域计费。
- `free_quota`：新用户完成实名认证并首次开通千问AI平台后，大部分模型会自动获得独立的免费额度（通常每模型 100 万 Token），具体以权益页面显示为准；新模型上线仍会发放额度；部分模型额度下架后新用户不再获得，老用户可用至到期或耗尽 → 新用户完成实名认证并首次开通千问AI平台后，仅北京地域的部分模型会自动获得独立免费额度；其他地域调用按目标地域价格计费。
### Kiro（`kiro`）
- 摘要：Kiro Free 新增 Claude Haiku 4.5；模型表确认其与 Claude Sonnet 4.5 同属 Free 可用模型。
- `free_models`：开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits、Claude Sonnet 4.5 —— Free 档限量可用 → 开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits、Claude Sonnet 4.5 —— Free 档限量可用、Claude Haiku 4.5 —— Free 档可用，0.4x

## 2026-12-18
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS-VL 系列限时免费活动新增明确结束时间，将于 12 月 21 日 15:00 恢复计费。
- `validity`：MOSS-MOVA-1.1 于 12 月 22 日 15:00 上线并限时免费；MOSS-Live 1.1 限免预计至 12 月 21 日 15:00；MOSS-VL-1.0 和 MOSS-VL-Realtime-1.0 仍为限时 0 积分，页面未注明截止时间。 → MOSS-VL 系列模型将于 12 月 21 日 15:00 恢复计费；MOSS-MOVA-1.1 于 12 月 22 日 15:00 上线并限时免费；MOSS-Live 1.1 预计限免至 12 月 21 日 15:00。
- `free_models`：**限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime` 或 WebRTC，¥0/分钟＝0 积分/分钟；预计限免至 12 月 21 日 15:00）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、`MOSS-MOVA-1.1`（文生与首尾帧音视频同步生成，限时免费）、**Nex-N2.6 API 计费（已恢复原价）**：输入（未命中缓存）¥0.80/百万 Tokens＝16 积分、输入（命中缓存）¥0.23/百万 Tokens＝4.60 积分、输出 ¥2.80/百万 Tokens＝56 积分，实际按积分结算、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview、MOSS-TTS-2.0-Pro-Preview（均为 ¥0.20/万字符＝4 积分/万字符），MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥2/万字符＝40 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥2/小时＝40 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.20/张＝4 积分，高分辨率 ¥0.30/张＝6 积分） → **限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime` 或 WebRTC，¥0 / 分钟＝0 积分 / 分钟；预计限免至 12 月 21 日 15:00）、`moss-vl-1.0`（Beta，限时免费 0 积分，预计于 12 月 21 日 15:00 恢复计费；文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，限时免费 0 积分，预计于 12 月 21 日 15:00 恢复计费；连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、`MOSS-MOVA-1.1`（文生与首尾帧音视频同步生成，限时免费）
### Inference.net（`inference_net`）
- 摘要：Inference Pass 各档额度及对应模型估算次数下调，Fleet 每周 DeepSeek 额度由约 38,000 次降至约 28,000 次。
- `free_quota`：新增按月订阅 Inference Pass：Starter $20/月，约 12,000 次 DeepSeek V4.1 Flash 1214 turns/月；Pro $100/月，约 14,000 次/周；Fleet $200/月，约 38,000 次/周。Starter 每月重置，Pro 和 Fleet 每周重置。页面未证明存在无需付费即可领取的免费额度。 → 新增按月订阅 Inference Pass：Starter $20/月，约 12,000 次 DeepSeek V4.1 Flash 1214 turns/月；Pro $100/月，约 14,000 次/周；Fleet $200/月，约 28,000 次/周。Starter 每月重置，Pro 和 Fleet 每周重置。页面未证明存在无需付费即可领取的免费额度。
- `free_models`：**Starter（$20/月）** —— DeepSeek V4.1 Flash 1214 约 12,000 次/月；GLM-5.3 约 2,400 次/月；Kimi K3.1 Pro 约 1,300 次/月；Kimi K3.1 Pro Cyber 约 480 次/月；Claude Opus 5.5 约 250 次/月；GPT-6.3 Astra 约 120 次/月、**Pro（$100/月）** —— DeepSeek V4.1 Flash 1214 约 14,000 次/周；GLM-5.3 约 2,800 次/周；Kimi K3.1 Pro 约 1,500 次/周；Kimi K3.1 Pro Cyber 约 550 次/周；Claude Opus 5.5 约 290 次/周；GPT-6.3 Astra 约 140 次/周、**Fleet（$200/月）** —— DeepSeek V4.1 Flash 1214 约 38,000 次/周；GLM-5.3 约 7,600 次/周；Kimi K3.1 Pro 约 4,100 次/周；Kimi K3.1 Pro Cyber 约 1,500 次/周；Claude Opus 5.5 约 590 次/周；GPT-6.3 Astra 约 290 次/周 → **Starter（$20/月）** —— DeepSeek V4.1 Flash 1214 约 12,000 次/月；GLM-5.3 约 1,400 次/月；Kimi K3.1 Pro 约 910 次/月；Kimi K3.1 Pro Cyber 约 310 次/月；Claude Opus 5.5 约 250 次/月；GPT-6.3 Astra 约 120 次/月、**Pro（$100/月）** —— DeepSeek V4.1 Flash 1214 约 14,000 次/周；GLM-5.3 约 1,600 次/周；Kimi K3.1 Pro 约 1,000 次/周；Kimi K3.1 Pro Cyber 约 350 次/周；Claude Opus 5.5 约 290 次/周；GPT-6.3 Astra 约 140 次/周、**Fleet（$200/月）** —— DeepSeek V4.1 Flash 1214 约 28,000 次/周；GLM-5.3 约 3,200 次/周；Kimi K3.1 Pro 约 2,100 次/周；Kimi K3.1 Pro Cyber 约 710 次/周；Claude Opus 5.5 约 590 次/周；GPT-6.3 Astra 约 290 次/周
### Dify（`dify`）
- 摘要：Sandbox 新增每月 500 次应用运行额度，并明确 200 AI credits 为基础模型的一次性额度；另新增 50 MB 向量存储和 1,000 次总量触发事件额度。
- `free_quota`：Sandbox 免费：**200 message credits**、5 Apps、1 Member、50 知识库文档、50MB 知识库存储 → Sandbox 免费：**200 AI credits total（basic models，一次性）**、**500 app runs / month**、5 Apps、1 Member、50 知识库文档、50 MB 知识库向量存储、1,000 次总量触发事件（不重置）
- `free_models`：Sandbox message credits —— 200 条一次性体验额度，按模型类型消耗（不同模型消耗速率不同）；用尽后可切自己的 API Key 继续 → 基础模型 —— 200 AI credits 一次性额度；按模型类型消耗（用量因模型而异）；用尽后可使用自己的 API Key，按提供商费率计费

## 2026-12-17
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：新增 MOSS-MOVA-1.1 限时免费活动，并明确 MOSS-Live 1.1 的限免预计于 12 月 21 日 15:00 结束。
- `validity`：三款模型限时 0 积分（MOSS-Live-1.1、MOSS-VL-1.0、MOSS-VL-Realtime-1.0），官方未公布限免截止日；原 API 限时 6 折优惠已结束并恢复原价计费 → MOSS-MOVA-1.1 于 12 月 22 日 15:00 上线并限时免费；MOSS-Live 1.1 限免预计至 12 月 21 日 15:00；MOSS-VL-1.0 和 MOSS-VL-Realtime-1.0 仍为限时 0 积分，页面未注明截止时间。
- `free_models`：**限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime`，¥0/分钟＝0 积分/分钟）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费（已恢复原价）**：输入（未命中缓存）¥0.80/百万 Tokens＝16 积分、输入（命中缓存）¥0.23/百万 Tokens＝4.60 积分、输出 ¥2.80/百万 Tokens＝56 积分，实际按积分结算、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview（¥0.20/万字符＝4 积分/万字符）、MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥2/万字符＝40 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥2/小时＝40 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.20/张＝4 积分，高分辨率 ¥0.30/张＝6 积分） → **限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime` 或 WebRTC，¥0/分钟＝0 积分/分钟；预计限免至 12 月 21 日 15:00）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、`MOSS-MOVA-1.1`（文生与首尾帧音视频同步生成，限时免费）、**Nex-N2.6 API 计费（已恢复原价）**：输入（未命中缓存）¥0.80/百万 Tokens＝16 积分、输入（命中缓存）¥0.23/百万 Tokens＝4.60 积分、输出 ¥2.80/百万 Tokens＝56 积分，实际按积分结算、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview、MOSS-TTS-2.0-Pro-Preview（均为 ¥0.20/万字符＝4 积分/万字符），MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥2/万字符＝40 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥2/小时＝40 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.20/张＝4 积分，高分辨率 ¥0.30/张＝6 积分）
### Stability AI（`stability_ai`）
- 摘要：官方定价页新增 Signature Models 训练相关免费步骤，并明确 Stable Audio 3.0 使用 Signature Models 时会额外计费。
- `free_models`：`Stable Image Ultra`（8 积分/次）、`Stable Diffusion 3.5 Large`（6.5 积分）、`Stable Diffusion 3.5 Large Turbo`（4 积分）、`Stable Diffusion 3.5 Medium`（3.5 积分）、`Stable Diffusion 3.5 Flash`（2.5 积分）、`Stable Image Core`（3 积分）、`SDXL 1.0`（0.9 积分起）—— 可用新账号 **25 免费积分**抵扣（1 积分 = $0.01）、`Stable Audio 3.0`（8 积分）、`Stable Audio 2.5`（8 积分）—— 音频生成同样按积分计费，可抵扣免费积分、`Stable Fast 3D`（10 积分）、`Stable Point Aware 3D`（4 积分）—— 3D 生成服务，按积分计费、上采样、编辑、控制类服务按次扣积分（如 Fast Upscaler 2 积分、Creative Upscaler 60 积分、Erase Object/Inpaint 各 5 积分）—— 均消耗同一积分余额、**开源模型权重免费下载**：Community License 覆盖 Stable Audio 3.0、Stable Diffusion 3.5 Suite、SDXL Turbo、Stable Fast 3D；年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需企业授权；仅用于研究且不涉及商业用途时不受营收限制 → `Stable Audio 3.0` —— 8 积分，使用 fine_tunes 中的每个 Signature Model 另加 2 积分、Signature Models 数据集 profiling 与 checkpoint finalizing —— 免费
### Inference.net（`inference_net`）
- 摘要：新增 20 美元/月起的付费 Inference Pass：Starter 的订阅内用量按月重置，Pro 和 Fleet 按周重置；订阅内用量不属于免费额度。
- `free_quota`：无免费额度：全面转向按量计费（Pay-as-you-go）及月度订阅（Inference Pass $20/月起），未提供常设免费层或免充值试用赠额。 → 新增按月订阅 Inference Pass：Starter $20/月，约 12,000 次 DeepSeek V4.1 Flash 1214 turns/月；Pro $100/月，约 14,000 次/周；Fleet $200/月，约 38,000 次/周。Starter 每月重置，Pro 和 Fleet 每周重置。页面未证明存在无需付费即可领取的免费额度。
- `free_models`：**无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅月度方案 Inference Pass（$20/月起）调用 → **Starter（$20/月）** —— DeepSeek V4.1 Flash 1214 约 12,000 次/月；GLM-5.3 约 2,400 次/月；Kimi K3.1 Pro 约 1,300 次/月；Kimi K3.1 Pro Cyber 约 480 次/月；Claude Opus 5.5 约 250 次/月；GPT-6.3 Astra 约 120 次/月、**Pro（$100/月）** —— DeepSeek V4.1 Flash 1214 约 14,000 次/周；GLM-5.3 约 2,800 次/周；Kimi K3.1 Pro 约 1,500 次/周；Kimi K3.1 Pro Cyber 约 550 次/周；Claude Opus 5.5 约 290 次/周；GPT-6.3 Astra 约 140 次/周、**Fleet（$200/月）** —— DeepSeek V4.1 Flash 1214 约 38,000 次/周；GLM-5.3 约 7,600 次/周；Kimi K3.1 Pro 约 4,100 次/周；Kimi K3.1 Pro Cyber 约 1,500 次/周；Claude Opus 5.5 约 590 次/周；GPT-6.3 Astra 约 290 次/周
### Nango（`nango`）
- 摘要：Free 档新增每月 10k 次工具调用、20k 个 webhook 和 20k 次代理请求额度，原有额度及每月重置规则仍在。
- `free_quota`：Free $0/月：10 个 connections、**10 hours 计算/月**、10GB 数据传输/月、不限 environments → Free $0/月：10 个 connections、10k tool calls/月、20k webhooks/月、20k proxy requests/月、10 小时计算/月、10GB 数据传输/月；每月重置，超出需升级
- `free_models`：**无免费模型层**——免费的是集成同步算力（10 小时计算/月 + 10GB 传输/月），与模型额度无关 → **无免费模型层**——免费的是集成与 API 连接用量（10 个 connections、10k tool calls/月、20k webhooks/月、20k proxy requests/月、10 小时计算/月、10GB 数据传输/月），与模型额度无关

## 2026-12-16
### Google Gemini（`google_gemini`）
- 摘要：官方 rate-limits 页新增 `Lyria 4`（`lyria-4`）速率表，其免费层 RPM / TPM / RPD 均为 Not supported，免费模型清单需补充该模型无免费层；其余免费层与费率事实未变。
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set、`gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set、`gemini-transcribe-1` —— **免费层可用**（Interactions API 与 `generateContent`）：30 RPM / 100,000 TPM / 300 RPD；不支持 Batch、Flex、Priority、`gemini-transcribe-live-1` —— **免费层可用**（Gemini Live API / Live Transcribe）：**TPM 50,000**，RPM / RPD 官方标注 Not set、`Gemini 4 Carbon`、`Gemini 4 Neon`、`Gemini 4 Argon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported） → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set、`gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set、`gemini-transcribe-1` —— **免费层可用**（Interactions API 与 `generateContent`）：30 RPM / 100,000 TPM / 300 RPD；不支持 Batch、Flex、Priority、`gemini-transcribe-live-1` —— **免费层可用**（Gemini Live API / Live Transcribe）：**TPM 50,000**，RPM / RPD 官方标注 Not set、`Gemini 4 Carbon`、`Gemini 4 Neon`、`Gemini 4 Argon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported）、`Lyria 4`（`lyria-4`）—— **无免费层**（rate-limits 页 Free 档 RPM / TPM / RPD 均为 Not supported）
### DeepSeek（`deepseek`）
- 摘要：DeepSeek-V4.1-Flash-1017 已升级为 DeepSeek-V4.1-Flash-1214，调用方式保持不变；旧模型名仍可调用，但请求也会由该新版本提供服务，并按 Flash 价格计费。
- `free_models`：**无免费模型层**，全量模型按量计费：`deepseek-flash`（DeepSeek-V4.1-Flash-1017，支持图像理解与思考模式）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813）；上下文 1M（最大输出 384K）、峰谷定价（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8 高峰/4 空闲、缓存命中输入 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中输入 0.30/0.15、旧模型名 `deepseek-v4-flash`、`deepseek-v4-flash-vision-exp` 对应模型已下线，调用自动由 DeepSeek-V4.1-Flash-1017 提供服务并按 Flash 计费 → **无免费模型层**，全量模型按量计费：`deepseek-flash`（DeepSeek-V4.1-Flash-1214，支持图像理解与思考模式）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813）；上下文 1M（最大输出 384K）、峰谷定价（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8 高峰/4 空闲、缓存命中输入 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中输入 0.30/0.15、旧模型名 `deepseek-v4-flash`、`deepseek-v4-flash-vision-exp` 仍可调用，但对应模型已下线，请求由 DeepSeek-V4.1-Flash-1214 提供服务并按 Flash 计费
### 月之暗面 Kimi（`moonshot_kimi`）
- 摘要：15 元代金券的领取门槛由「注册并完成实名认证」改为「完成首次充值后领取」，赠券不再是完成认证即可得，而是付费后的首充福利。
- `free_quota`：实名认证赠送 **15 元代金券**（官方问答明确：“国内新用户注册并完成认证后获赠的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed”）；有效期官方未载明，以券面标注为准 → 国内用户**完成首次充值后可领取 15 元代金券**（官方问答明确：“国内用户完成首次充值后领取的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed”）；有效期官方未载明，以券面标注为准。个人充值仍需先完成个人认证。
- `free_models`：`kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型，**可用 15 元代金券抵扣**；不可用于高速版 `Kimi K3.1 Pro Highspeed`、`kimi-k2.7-code`、`kimi-k2.6`（256K）—— 付费模型；官方提示将于 2026 年 10 月 31 日起停止向新注册用户开放，计划 12 月底下线、旧 `moonshot-v1` 全系列与 `kimi-k2.5` 已下线 → `kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型，**完成首次充值后领取的 15 元代金券可用其抵扣**；不可用于高速版 `Kimi K3.1 Pro Highspeed`、`kimi-k2.7-code`、`kimi-k2.6`（262,144 tokens 上下文）—— 付费模型；官方提示将于 2026 年 10 月 31 日起停止向新注册用户开放，计划 12 月底下线、旧 `moonshot-v1` 全系列与 `kimi-k2.5` 已下线
- `tier_caveats`：送的是 **15 元代金券而非免费模型**；可抵扣 `kimi-k3.1-pro` 与 `kimi-k3`，但**不可用于高速版 Kimi K3.1 Pro Highspeed**、K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线、代金券有效期官方文档未载明，以券面标注为准 → 送的是 **15 元代金券而非免费模型**，且需**完成首次充值后领取**（不再是完成实名认证即送）、代金券可抵扣 `kimi-k3.1-pro` 与 `kimi-k3`，但**不可用于高速版 Kimi K3.1 Pro Highspeed**、K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线、代金券有效期官方文档未载明，以券面标注为准
- `preconditions`：国内注册并完成实名认证 → 国内用户，完成实名认证并完成首次充值后领取
- `promotions`：官方问答明确：**国内新用户注册并完成认证后获赠的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed**。 → 首充福利：官方问答明确：**国内用户完成首次充值后领取的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed**。

## 2026-12-14
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS API 限时 6 折优惠结束恢复原价，Nex-N2.6 及各音频/图像模型计费标准上调；三款模型（MOSS-Live-1.1、MOSS-VL-1.0、MOSS-VL-Realtime-1.0）仍保持限时免费 0 积分。
- `validity`：三款模型限时 0 积分（MOSS-Live-1.1、MOSS-VL-1.0、MOSS-VL-Realtime-1.0），官方未公布限免截止日；API 限时 6 折优惠预计于 12 月 14 日恢复原价计费 → 三款模型限时 0 积分（MOSS-Live-1.1、MOSS-VL-1.0、MOSS-VL-Realtime-1.0），官方未公布限免截止日；原 API 限时 6 折优惠已结束并恢复原价计费
- `free_models`：**限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime`，¥0/分钟＝0 积分/分钟）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：输入（未命中缓存）¥0.48/百万 Tokens＝9.60 积分、输入（命中缓存）¥0.138/百万 Tokens＝2.76 积分、输出 ¥1.68/百万 Tokens＝33.60 积分，实际按积分结算（限时 6 折优惠预计于 12 月 14 日恢复原价）、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview（¥0.20/万字符＝4 积分/万字符）、MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥1.20/万字符＝24 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥1.20/小时＝24 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分） → **限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime`，¥0/分钟＝0 积分/分钟）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费（已恢复原价）**：输入（未命中缓存）¥0.80/百万 Tokens＝16 积分、输入（命中缓存）¥0.23/百万 Tokens＝4.60 积分、输出 ¥2.80/百万 Tokens＝56 积分，实际按积分结算、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview（¥0.20/万字符＝4 积分/万字符）、MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥2/万字符＝40 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥2/小时＝40 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.20/张＝4 积分，高分辨率 ¥0.30/张＝6 积分）
- `tier_caveats`：同一用户调用除 MOSS-Live-1.0 和 Nex-N2.6 外的所有模型接口时共享 RPM 70 次、RPD 30,000 次限制、`moss-vl-1.0` 走 Responses API，`moss-live-1.1` 与 `moss-vl-realtime-1.0` 走 WebSocket `/v1/realtime`，不能直接填入常规 Chat Completions 客户端、MOSS-Live-1.1 与两款 MOSS-VL 视觉模型的限免无公开截止日。TTS、音色设计、转写和文生图按积分计费，限时 6 折优惠预计于 12 月 14 日结束、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文 → 同一用户调用除 MOSS-Live-1.0 和 Nex-N2.6 外的所有模型接口时共享 RPM 70 次、RPD 30,000 次限制、`moss-vl-1.0` 走 Responses API，`moss-live-1.1` 与 `moss-vl-realtime-1.0` 走 WebSocket `/v1/realtime`，不能直接填入常规 Chat Completions 客户端、MOSS-Live-1.1 与两款 MOSS-VL 视觉模型的限免无公开截止日。TTS、音色设计、转写和文生图按积分计费、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文
- `promotions`：MOSS API 限时 6 折优惠即将结束，预计于 12 月 14 日恢复原价计费。 → MOSS-Live 1.1 于 12 月 9 日 12:00 上线，支持主动视觉、待机唤醒与应用侧主动播报，限时免费。
- `openai_compat`：{"summary": "Nex-N2.6 自 2026-11-25 21:00（北京时间）起计费（限时六折）", "api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.mosi.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`"} → {"summary": "Nex-N2.6 为多模态语言模型，采用标准价格按 Token 计费", "api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.mosi.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`"}
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：天翼 AI 旗下 XingChenASR 系列语音识别模型（V3.2、V3.2-Ultra、Diarize-V3.0）转为按秒收费（¥0.000168/s），免费语音模型仅保留 SenseVoiceSmall 与 XingChenGSR V1.0；天翼 AI 对话模型定价表显示为 Xing4.1-Preview 免费。
- `free_models`：对话 `Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall`、`XingChenASR V3.2`、`XingChenASR V3.2-Ultra`、`XingChenASR-Diarize-V3.0`、`XingChenGSR V1.0` —— **0 元免费**（`Xing-Audio4.0-ASR-Preview`、`Qwen3-ASR-1.7B`、`CosyVoice2-0.5B`、`MOSS-TTSD-v0.5` 按量收费）、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等 → 对话 `Xing4.1-Preview`、`Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall`、`XingChenGSR V1.0` —— **0 元免费**（`XingChenASR V3.2`、`XingChenASR V3.2-Ultra`、`XingChenASR-Diarize-V3.0` 为 ¥0.000168/秒收费，`Xing-Audio4.0-ASR-Preview`、`Qwen3-ASR-1.7B`、`CosyVoice2-0.5B` 等按量收费）、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等
- `tier_caveats`：**0 元只覆盖指定开源模型 / 向量 / 重排 / 画图 / 识别语音**（Xing4.0-29B、PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoice 等）；DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，需使用 14 元代金券抵扣、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台固定限速指标 → **0 元只覆盖指定开源模型 / 向量 / 重排 / 画图 / 识别语音**（Xing4.1-Preview、PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoiceSmall、XingChenGSR V1.0 等）；XingChenASR 系列大部转为收费，DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，需使用 14 元代金券抵扣、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台固定限速指标
- `openai_compat`：{"api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn/v1", "models": "`Xing4.0-29B`, `PaddleOCR-VL-1.5`, `bge-m3`, `Kolors`", "summary": "众多 0 元模型 + 注册送 14 元券"} → {"api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn/v1", "models": "`Xing4.1-Preview`, `PaddleOCR-VL-1.5`, `bge-m3`, `Kolors`", "summary": "众多 0 元模型 + 注册送 14 元券"}

## 2026-12-12
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：官方免费额度页的「已下架免费额度」列表已包含档案中作为示例的 qwen-max、qwen3.7-max、qwen-plus 等，因此需更新 free_models 示例并说明下架状态。
- `free_models`：`qwen-max` / `qwen3.7-max` 等大语言模型、多模态、向量、语音、视觉模型 —— 大部分模型**独立享有 100 万 Token** 免费额度，**有效期 90 天**，快照版本与最新版本额度独立计算，仅抵扣实时推理 → `qwen3.8-max` 等文本与代码、多模态、图像、视频、音频、向量、重排模型 —— 大部分模型**独立享有 100 万 Token** 免费额度，有效期 **90 天**（开通时已发布的模型自账号开通日起算，开通后新上线的模型自发布日起算），快照版本与不带日期的最新版本额度独立计算，仅抵扣实时推理、`qwen-max`、`qwen3.7-max`、`qwen-plus` 等已下架免费额度的模型 —— 新用户**不再获得**该模型免费额度，已发放给老用户的额度仍可继续使用至到期或耗尽，具体以权益页面显示为准
### Cloudflare Workers AI（`cloudflare_workers_ai`）
- 摘要：新增 System One 系列模型（clef 与 clairic 系列）独立限速 500 RPM
- `tier_caveats`：免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid、Text Generation 模型默认限速 300 请求/分钟；要求付费计费方式的模型按账户、按模型限速，Workers Paid 为 20 请求/分钟，预付 AI Gateway credits 为 50 请求/分钟、免费层主要面向 Workers 平台内调用；Neurons 换算随模型不同 → 免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid、限速按任务类型划分：Text Generation 模型默认限速 300 请求/分钟；System One 模型（clef、clairic 系列）限速 500 请求/分钟；要求付费计费方式的模型按账户、按模型限速，Workers Paid 为 20 请求/分钟，预付 AI Gateway credits 为 50 请求/分钟、免费层主要面向 Workers 平台内调用；Neurons 换算随模型不同
### Cerebras（`cerebras`）
- 摘要：新增上线 Inkling 2 Small 模型（评估可用至 2027 年 1 月 13 日），Free Trial 层支持 15 RPM / 30K uncached TPM，单请求限 2 张图片。
- `free_models`：**`gpt-oss-120b`** —— Free Trial 层限额 **5 RPM / 30K uncached TPM（90K total TPM）/ 1M TPH / 1M TPD**、**`qwen-3.8-27b`** —— Free Trial 层限额 **300 RPM / 150K uncached TPM（临时提升至 750K total TPM）/ 无小时与每日限制**；单请求限 2 张图片、10 MiB 请求载荷、Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时） → **`inkling-2-small`** —— Free Trial 层限额 **15 RPM / 30K uncached TPM（150K total TPM）/ 1M TPH / 1M TPD**；单请求限 2 张图片、10 MiB 请求载荷（评估可用至 2027 年 1 月 13 日）、**`gpt-oss-120b`** —— Free Trial 层限额 **5 RPM / 30K uncached TPM（90K total TPM）/ 1M TPH / 1M TPD**、**`qwen-3.8-27b`** —— Free Trial 层限额 **300 RPM / 150K uncached TPM（临时提升至 750K total TPM）/ 无小时与每日限制**；单请求限 2 张图片、10 MiB 请求载荷、Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时）
- `promotions`：Developer (Pay as You Go) 层：gpt-oss-120b 为 1K RPM / 500K uncached TPM（1.5M total TPM）；qwen-3.8-27b 为 300 RPM / 150K uncached TPM（临时提升至 750K total TPM），无小时与每日 Token 限制。 → Developer (Pay as You Go) 层：inkling-2-small 为 500 RPM / 100K uncached TPM（500K total TPM）；gpt-oss-120b 为 1K RPM / 500K uncached TPM（1.5M total TPM）；qwen-3.8-27b 为 300 RPM / 150K uncached TPM（临时提升至 750K total TPM），无小时与每日 Token 限制。
### Inference.net（`inference_net`）
- 摘要：订阅方案更新为 Inference Pass（$20/月起），原 $9/月方案下线；新增首笔付款赠送 $5 迎新额度的促销活动，平台依然无免充值免费额度。
- `free_quota`：无免费额度：全面转向按量计费（Pay-as-you-go）及月度订阅（$9/月起含 $10 额度），未提供免费层或新用户试用赠额。 → 无免费额度：全面转向按量计费（Pay-as-you-go）及月度订阅（Inference Pass $20/月起），未提供常设免费层或免充值试用赠额。
- `free_models`：**无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅月度方案（$9/月起）调用 → **无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅月度方案 Inference Pass（$20/月起）调用
- `promotions`：Growth 档含 $50 一次性开户赠金；免费档本身无额外活动。 → 首充活动：首次符合资格的付款可获赠 $5 迎新赠金（Get $5 welcome credit on your first eligible payment）；无免费档额外活动。
### 科大讯飞星火（`iflytek_spark`）
- 摘要：Spark-X2.5-4B 迭代升级为 Spark-X2.6-4B 并维持限时免费与1M上下文，旗舰模型更新为 Spark-X2.6。
- `free_quota`：**无独立注册赠金**；Spark-X2.5-1.7B 标明“免费”，Spark-X2.5-4B 标明“限时免费”，Spark Lite 等模型在产品页支持“免费领取” → **无独立注册赠金**；Spark-X2.5-1.7B 标明“免费”，Spark-X2.6-4B 标明“限时免费”，产品页支持“免费领取”
- `free_models`：**Spark-X2.5-1.7B** —— 官方定价标明“免费”，1.7B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”、**Spark-X2.5-4B** —— 官方定价标明“限时免费”，4B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”、**Spark Lite** —— 官方提供产品页“免费领取”入口（文本生成多语言8k） → **Spark-X2.5-1.7B** —— 官方定价标明“免费”，1.7B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”、**Spark-X2.6-4B** —— 官方定价标明“限时免费”，4B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”
- `tier_caveats`：免费额度需在产品页手动点击“免费领取”后使用，非注册自动到账、Spark-X2.5-4B 标注为“限时免费”，存在活动到期转收费风险、旗舰模型 Spark-X2.5、Spark X2 及 Spark-X2-Flash 为付费调用 → 免费额度需在产品页手动点击“免费领取”后使用，非注册自动到账、Spark-X2.6-4B 标注为“限时免费”，存在活动到期转收费风险、旗舰模型 Spark-X2.6、Spark-X2.5 及 Spark-X2-Flash 为付费调用
### InceptionLabs（`inception_labs`）
- 摘要：官方宣布 Mercury API 正在逐步关停，服务保持完全可用至 2026 年 12 月 28 日，此后将无法访问服务及平台数据。
- `validity`：官方文档未载明免费额度的有效期 → Mercury API 正在逐步关停下线，服务保持完全可用至 2026 年 12 月 28 日，该日期后将无法访问服务及数据
- `tier_caveats`：1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量、免费额度对应 Mercury 系列模型；超出后需到 Billing 添加付款方式按量计费（Mercury 3 上线 50% 折扣价：输入 $0.10 / 输出 $0.35 每百万 tokens） → Mercury API 正在逐步关停（wind-down），服务保持完全可用至 2026 年 12 月 28 日，之后将无法再访问服务或平台数据、1 亿 tokens 未说明是否按月重置，按一次性到账规划用量、免费额度对应 Mercury 系列模型；超出后需到 Billing 添加付款方式按量计费（Mercury 3 优惠价：输入 $0.10 / 输出 $0.35 每百万 tokens）

## 2026-12-11
### Google Gemini（`google_gemini`）
- 摘要：限速页新增 Gemini Transcribe 1 与 Gemini Transcribe Live 1 的免费层限速，免费模型清单需补充这两款。
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set、`gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set、`Gemini 4 Carbon`、`Gemini 4 Argon`、`Gemini 4 Neon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported） → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set、`gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set、`gemini-transcribe-1` —— **免费层可用**（Interactions API 与 `generateContent`）：30 RPM / 100,000 TPM / 300 RPD；不支持 Batch、Flex、Priority、`gemini-transcribe-live-1` —— **免费层可用**（Gemini Live API / Live Transcribe）：**TPM 50,000**，RPM / RPD 官方标注 Not set、`Gemini 4 Carbon`、`Gemini 4 Neon`、`Gemini 4 Argon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported）

## 2026-12-10
### Fireworks AI（`fireworks_ai`）
- 摘要：官方定价页移除了免费训练「无需信用卡」的表述，更新计费与前置条件说明
- `free_models`：`Inkling 2 Small` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练，免绑信用卡、`GLM-5.3-Flash` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练，免绑信用卡 → `Inkling 2 Small` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练、`GLM-5.3-Flash` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练
- `preconditions`：参加免费训练无需绑定信用卡。常规 Serverless 推理需添加付款方式并预充值。 → 常规服务采用预付费积分制，使用时扣减额度。官方定价页已移除免费训练「免信用卡」的说明。
### Anyscale（`anyscale`）
- 摘要：官网首页注册赠额宣传调整为最高 $500 Credits（对应 KubeRay 专项额度），原 pricing 页的 KubeRay Connect 免费试用横幅已下线。
- `free_quota`：注册即送 **$100 Anyscale Credits**（官方 pricing 页原文："Get started with $100 credit"）；另有 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；项目模板一键启动附带额度分别为 **Multimodal AI 工作流 $3、LLM 训练与推理 $5、微调 PI0.5 VLA $5**（原文："Launch project with $3"、"Launch project with $5"） → 主页标示最高可获 **$500 Credits**（原文："Get started with up to $500 credit"）；定价页注册即送 **$100 Anyscale Credits**（原文："Get started with $100 credit"）；另有 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；项目模板一键启动额度分别为 **Multimodal AI 工作流 $3、LLM 训练与推理 $5、微调 PI0.5 VLA $5**（原文："Launch project with $3"、"Launch project with $5"）
- `promotions`：**KubeRay Connect 免费试用**（原文："KubeRay Connect now available with free trial"），并配套 **$500 Credits for KubeRay**；另有初创企业扶持计划及 Committed contracts 批量折扣（需商务接触）。 → 提供 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；Committed contracts 批量折扣需商务接触；此前页面的 KubeRay Connect 试用横幅已撤下。
### Inference.net（`inference_net`）
- 摘要：订阅方案调整为 Operator（$9/月含 $10 额度）与 Studio（$49/月含 $60 额度），依然全付费无免费额度。
- `free_quota`：无免费额度：全面转向按量计费（Pay-as-you-go）及 Inference Pass 订阅（$20/月起），未提供免费层或新用户试用赠额。 → 无免费额度：全面转向按量计费（Pay-as-you-go）及月度订阅（$9/月起含 $10 额度），未提供免费层或新用户试用赠额。
- `free_models`：**无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅 Inference Pass（$20/月起）调用 → **无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅月度方案（$9/月起）调用
### Lightning AI（`lightning_ai`）
- 摘要：官网移除了起步赠送的 30 credits / 50 GPU hours 说明，免费档仅保留 1 个需每 4 小时重启的免费 CPU Studio
- `free_quota`：Free $0 档：**起步最多 30 credits**（官方口径 “30 free credits gets you ~50 GPU hours on interruptible machines”）；1 个免费常驻 Studio（24/7 运行、每 4 小时需重启一次）；最多 2 席、2 张并发 GPU、50GB 持久存储、32 核 CPU Studio → Free $0 档：**无赠送算力 credits**；提供 1 个免费活跃 CPU Studio（Default CPU 16GB 免费，24/7 运行、每 4 小时需重启一次）；最多 2 席、50GB 持久存储、10GB 免费存储
- `validity`：credits 为一次性起步额度，官方未公布其有效期与免费档结束日期；额度用尽后按秒计费 → 常设免费；免费 CPU Studio 每次会话上限 4 小时需手动重启
- `free_models`：**无模型级免费层**——免费的是 GPU 算力：30 credits 起步额度，官方折算约 50 GPU 小时（interruptible 机器）、免费常驻 Studio —— 24/7 运行但**每 4 小时需重启一次**；Pro 及以上才不限会话时长 → **无模型级免费层与免费 GPU 额度** —— 免费权益仅为 1 个 Default (CPU) 16 GB Studio，每 4 小时需重启一次；GPU 算力需按秒付费购买 credits
- `tier_caveats`：**外部清单常写「约 80 免费 GPU 小时」——照抄即错**：官方定价页带数值的 GPU hours 共 5 处、值全为 50（“Get up to 50 free GPU hours” / FAQ “~50 GPU hours” 等），全页「80」与「GPU hours」共现 0 次、免费 Studio 每 4 小时重启，长任务会被打断、「等于多少小时」随卡型差一个数量级（T4 $0.55–0.88/h、A100 $2.19/h、H100 $5.45/h），任何小时数都是折算而非官方面值 → 官网已全面下线「起步赠送 30 credits / 50 免费 GPU 小时」政策，免费档不再赠送任何初始 credits、免费 CPU Studio 限制单会话 4 小时，超时需重启、若需并发运行多个 Studio 或挂载 GPU，必须自行充值购买 credits
- `notes`：2026-11-07 核实：公众号卡片标题写 80 小时、正文写 75 小时，均与官方页（50）不符，本档案按官方口径收录。 → 官网定价页已移除「30 credits / 50 GPU hours」及绑卡赠额说明，新版 Free 档仅支持 1 个 4 小时会话限制的免费 CPU Studio。
### AI21 Labs（`ai21_labs`）
- 摘要：官方定价页显示提供 7 天内有效的 $10 免费试用额度，无需信用卡，可用于 Jamba Mini 与 Jamba Large 模型。
- `free_quota`：原 AI21 Studio 的 $10／7 天 Jamba API 试用已失效。 → $10 免费试用额度
- `validity`：对应的 Jamba API 已于 2026 年 8 月 9 日下线 → 7 天有效
- `free_models`：**无可核实的 Studio 免费模型层**。AI21 已下线其托管的 Jamba API。 → `Jamba Mini` —— $10 试用额度（7 天有效），标准费率 $0.2/1M 输入、$0.4/1M 输出、`Jamba Large` —— $10 试用额度（7 天有效），标准费率 $2/1M 输入、$8/1M 输出
- `notes`：AI21 Maestro API 和 File Library 同日下线。官方定价页仍提到免卡试用，但未说明可用端点及额度。 → 注册无需绑定信用卡。
### Stability AI（`stability_ai`）
- 摘要：Pricing 页面所列的可用服务已从纯图像扩展到音频、3D、上采样和编辑；SD3.5 Flash 等新模型上架，开源许可名单也明确列出 Stable Audio 3.0 等模型；新账号仍赠送 25 积分。
- `free_models`：`Stable Diffusion 3.5 Large/Turbo/Medium` 及 Stable Image 系列（API）—— 调用可使用新账号 **25 免费积分**抵扣、**开源模型权重免费下载**：Community License 下年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需申请企业授权 → `Stable Image Ultra`（8 积分/次）、`Stable Diffusion 3.5 Large`（6.5 积分）、`Stable Diffusion 3.5 Large Turbo`（4 积分）、`Stable Diffusion 3.5 Medium`（3.5 积分）、`Stable Diffusion 3.5 Flash`（2.5 积分）、`Stable Image Core`（3 积分）、`SDXL 1.0`（0.9 积分起）—— 可用新账号 **25 免费积分**抵扣（1 积分 = $0.01）、`Stable Audio 3.0`（8 积分）、`Stable Audio 2.5`（8 积分）—— 音频生成同样按积分计费，可抵扣免费积分、`Stable Fast 3D`（10 积分）、`Stable Point Aware 3D`（4 积分）—— 3D 生成服务，按积分计费、上采样、编辑、控制类服务按次扣积分（如 Fast Upscaler 2 积分、Creative Upscaler 60 积分、Erase Object/Inpaint 各 5 积分）—— 均消耗同一积分余额、**开源模型权重免费下载**：Community License 覆盖 Stable Audio 3.0、Stable Diffusion 3.5 Suite、SDXL Turbo、Stable Fast 3D；年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需企业授权；仅用于研究且不涉及商业用途时不受营收限制

## 2026-12-09
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：新增 MOSS-Live-1.1 实时音视频对话模型限时免费（0 积分/分钟），公布 6 折优惠预计 12 月 14 日恢复原价，并明确跨模型共享 RPM 70、RPD 30,000 限流指标。
- `validity`：两款 MOSS-VL 视觉模型限时 0 积分，官方未公布截止日 → 三款模型限时 0 积分（MOSS-Live-1.1、MOSS-VL-1.0、MOSS-VL-Realtime-1.0），官方未公布限免截止日；API 限时 6 折优惠预计于 12 月 14 日恢复原价计费
- `free_models`：**限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费；价格页目前列为六折价：输入（未命中缓存）¥0.48/百万 Tokens＝9.60 积分、输入（命中缓存）¥0.138/百万 Tokens＝2.76 积分、输出 ¥1.68/百万 Tokens＝33.60 积分，实际按积分结算。、**实时交互 MOSS-Live-1.0（六折）**：语音通话 ¥0.15/分钟＝3 积分/分钟（原价 ¥0.25/分钟）；视频通话 ¥0.24/分钟＝4.80 积分/分钟（原价 ¥0.40/分钟），WebSocket `/v1/realtime`、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分） → **限时免费 0 积分**：`moss-live-1.1`（实时音视频对话模型，支持边听边说、主动视觉与待机唤醒，WebSocket `/v1/realtime`，¥0/分钟＝0 积分/分钟）、`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：输入（未命中缓存）¥0.48/百万 Tokens＝9.60 积分、输入（命中缓存）¥0.138/百万 Tokens＝2.76 积分、输出 ¥1.68/百万 Tokens＝33.60 积分，实际按积分结算（限时 6 折优惠预计于 12 月 14 日恢复原价）、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview（¥0.20/万字符＝4 积分/万字符）、MOSS-TTS-1.5-Flash / MOSS-TTS-1.0-Pro / MOSS-TTSD-1.0（¥1.20/万字符＝24 积分/万字符）；音色设计 MOSS-Voice-Design-2.0（¥0.20/万字符＝4 积分/万字符）；转写 MOSS-Transcribe-Diarize-Pro（¥1.20/小时＝24 积分/小时）；文生图 MOSS-Image-Base-1.0 / MOSS-Image-SFT-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分）
- `tier_caveats`：官方未公开统一 RPM/TPM/RPD 数值，实际限速以控制台及服务端错误码为准；`moss-vl-1.0` 走 Responses API，实时模型走 WebSocket，不能直接填入 Chat Completions 客户端、两款视觉模型的限免无公开截止日。实时音视频交互（语音与视频通话分档计价）、TTS、转写和文生图按积分计费。、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文、2026-11-12 实测模型列表出现 `tob-kimi-k3`（owned_by kimi），但该次测试账号调用返回 403 `forbidden`；这只说明该账号无权调用，其他账号的开放条件以官方授权为准，勿把「列表里可见」当成「能用」、2026-11-12 的 API 实测响应未见计费字段；HTTP 200 本身不能证明免费，接入时须同时核对官方价格与控制台扣减记录 → 同一用户调用除 MOSS-Live-1.0 和 Nex-N2.6 外的所有模型接口时共享 RPM 70 次、RPD 30,000 次限制、`moss-vl-1.0` 走 Responses API，`moss-live-1.1` 与 `moss-vl-realtime-1.0` 走 WebSocket `/v1/realtime`，不能直接填入常规 Chat Completions 客户端、MOSS-Live-1.1 与两款 MOSS-VL 视觉模型的限免无公开截止日。TTS、音色设计、转写和文生图按积分计费，限时 6 折优惠预计于 12 月 14 日结束、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文
- `promotions`：官方为 Nex-N2.6、实时交互、语音生成、音频转写和文生图列出限时六折价。 → MOSS API 限时 6 折优惠即将结束，预计于 12 月 14 日恢复原价计费。
### Fireworks AI（`fireworks_ai`）
- 摘要：限时免费训练活动由 Muse Glimmer 30B 变更为 Inkling 2 Small 与 GLM-5.3-Flash，活动截至 1 月 7 日，免绑信用卡。
- `validity`：Muse Glimmer 30B 免费训练活动截至 2026 年 12 月 7 日 → Inkling 2 Small 与 GLM-5.3-Flash 免费训练活动截至 1 月 7 日
- `free_models`：`Muse Glimmer 30B` —— SFT（监督微调）、DPO（直接偏好优化）和 RL（强化学习）训练限时免费 → `Inkling 2 Small` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练，免绑信用卡、`GLM-5.3-Flash` —— 训练限时免费，支持通过 Coding Agent 或 Serverless Training API 训练，免绑信用卡
- `tier_caveats`：活动覆盖 Muse Glimmer 30B 的训练。推理（含评测调用）另计费。 → 活动覆盖 Inkling 2 Small 与 GLM-5.3-Flash 的训练。推理调用按 Serverless 规则另计费。
### Inference.net（`inference_net`）
- 摘要：Inference.net 业务全面转型为 Serverless LLM API 平台，采用按量付费与 Inference Pass 订阅制（$20/月起），页面无任何免费额度或免费模型。
- `free_quota`：**$0 免费档给的是观测额度，不是推理额度**：含 **100 万 Gateway 请求**（指 LLM 流量的 tracing/trace 上报）、**30 req/min**、**1 seat**、**14 天数据留存**；官方 ToS 原文「To use non-free aspects of the Service, you must provide ... at least one (1) current, valid payment card」——免费档不需信用卡 → 无免费额度：全面转向按量计费（Pay-as-you-go）及 Inference Pass 订阅（$20/月起），未提供免费层或新用户试用赠额。
- `free_models`：**无免费推理模型**：100 万请求是 Gateway 的观测/追踪请求配额（Tracing spans），不是模型调用次数、要跑推理需先付费购买 **Deploy**（专用 GPU 部署自己的模型），再通过 `api.inference.net/v1` 调用；官方示例的 model 字段是 `acme-corp/my-model` 这类**自部署模型路径**、付费档 Growth 为 $250/月，含 **$50 one-time opening credit**（一次性，**不属于免费档**） → **无免费推理模型**：平台接入 70+ 开源与前沿模型，全部实行按量付费或需订阅 Inference Pass（$20/月起）调用
- `notes`：第三方情报库所称「$1/月重置额度」无官方页支撑，**不予采信**。**重要：这是可观测性平台而非免费推理平台**——`api.inference.net/v1/models` 无鉴权即返回完整模型目录（含 claude 系列，标注 upstream 单价），说明模型目录公开可读，但推理本身仍需付费部署。**OpenAI 兼容 base URL 为 `https://api.inference.net/v1`**（官方 docs 示例确认）。 → 平台已从早期的 Gateway 观测平台转型为托管 Serverless LLM API 平台。提供 OpenAI 兼容端点（`/v1/chat/completions`、`/v1/responses`）以及 Anthropic 原生端点（`/v1/messages`），支持 Prompt Caching，默认开启零数据留存（ZDR）。

## 2026-12-06
### Morph Labs（`morph_labs`）
- 摘要：首页新增 Amazon Ergo Abliterated 托管模型 morph-ergo-abliterated（$2.00 输入 / $0.06 缓存 / $6.00 输出每 1M，需审批），并在首页下线了 DeepSeek V4.1 Flash 的详细说明；免费额度与限速的定价页本次被 Vercel 安全校验拦截，无法核实，因此未改动。
- `free_models`：托管开源模型（OpenAI 兼容）：`morph-ergo`（Amazon Ergo，1.1T MoE、55B 激活、1M 上下文，推理不可关闭；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度 → 托管开源模型（OpenAI 兼容）：`morph-ergo`（Amazon Ergo，1.1T MoE、55B 激活、1M 上下文，推理不可关闭；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-ergo-abliterated`（Amazon Ergo Abliterated，共享 B300 集群上的 rank-2 LoRA；$2.00 输入 / $0.06 缓存 / $6.00 输出每 1M，Abliterated 需审批）、`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量**（“Unlimited. $200/mo.”）、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度
### Zed（`zed`）
- 摘要：Personal 免费档不再含 2,000 次编辑预测：官方定价页现只承诺编辑器永久免费 + 自带 Key / 外接 Agent 不限次，编辑预测为 Pro/Business 权益（试用期内不限次）。
- `free_quota`：**Personal 档 $0 forever**：定价页原文 “The next-generation code editor. Free forever. 2,000 accepted edit predictions Unlimited use with your API keys or external agents…”——内置模型免费额度为 **2,000 次被采纳的编辑预测**；自带 Key / 外接 Agent（Claude Agent、Codex CLI 等）不限次 → **Personal 档 $0 forever**：定价页原文 “The next-generation code editor. Free forever.” + “Unlimited use with your API keys or external agents like Claude Agent, Codex CLI, and more”——该档**不含** Zed 托管模型用量，也**不含**编辑预测额度（“Unlimited edit predictions” 属 Pro 与 Business 档）。新用户可走 Pro 14 天试用：$5 GPT-6 Luna 用量 + 不限次 accepted edit predictions，无需信用卡
- `free_models`：编辑预测（accepted edit predictions）—— 免费 2,000 次、BYOK / 外部 Agent —— 免费编辑器内不限次使用 → 编辑预测（edit predictions）—— Personal 档无免费次数；Pro / Business 为 Unlimited，Pro 免费试用期内不限次、BYOK / 外部 Agent（Claude Agent、Codex CLI 等）—— 免费编辑器内不限次使用、Zed 托管模型（含 GPT-6 Luna）—— Personal 档无免费额度，仅 Pro 试用期含 $5 用量
- `tier_caveats`：内置对话/Agent 用量不在免费层内，只有编辑预测额度免费、Pro $10/月 档含更多托管用量，数字以定价页为准 → Personal 免费档只免编辑器本体，既无托管模型 tokens，也无编辑预测额度、Pro $10/月 含 $5 tokens + Unlimited edit predictions，超出后按 API list price +10% 计费（“Once you use up your included monthly credits, you’ll be billed for additional token usage at API list price +10%.”）
- `promotions`：Pro 14 天免费试用（送 $5 用量，无需信用卡） → Pro 14 天免费试用：$5 GPT-6 Luna 用量 + 不限次 accepted edit predictions，无需信用卡；$5 余额与 Delta 共享

## 2026-12-05
### Cohere（`cohere`）
- 摘要：文档正式明确三类 API Key：注册默认分配的 Trial Key 免费但受限（每月 1,000 次）；另设免费的 Evaluation Key，享有与 Production Key 相同的速率限制，需联系销售申请
- `promotions`：Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 5 req/min、Parse 500 req/min；生产 key 按量计费 → Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 5 req/min、Parse 500 req/min。另提供免费 Evaluation Key（与生产级限速相同，需联系 sales@cohere.com 申请）；生产 key 按量计费
- `tier_caveats`：**Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用需升级生产 key（按量计费）、Trial Key（以及新 Chat 模型变体的 Prod key）每月总计限制 **1,000 次 API 调用**、Trial 速率限制：Chat 各模型 20 req/min，Rerank 10 req/min，Embed 2,000 inputs/min（图像 5 inputs/min），Audio Transcriptions 5 req/min → **Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用需升级生产 key（按量计费）、Trial Key（以及新 Chat 模型变体的 Prod key）每月总计限制 **1,000 次 API 调用**、Trial 速率限制：Chat 各模型 20 req/min，Rerank 10 req/min，Embed 2,000 inputs/min（图像 5 inputs/min），Audio Transcriptions 5 req/min、官方另外提供免费的 **Evaluation Key**，具备与 Production Key 相同的速率限制，但需联系 sales@cohere.com 申请由官方授予

## 2026-12-04
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS-Live-1.0 实时交互模型已按语音通话和视频通话分档计费：语音通话 ¥0.15/分钟（3 积分/分钟），视频通话 ¥0.24/分钟（4.80 积分/分钟），均为六折价。
- `free_models`：**限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费。官方六折价每百万 token 为输入 ¥0.48（缓存命中 ¥0.138）、输出 ¥1.68，实际按积分结算。、**其他付费模型**：实时交互 MOSS-Live-1.0 当前标价 ¥0.15/分钟＝3 积分/分钟，官方公告自 12 月 4 日 12:00（北京时间）起区分语音／视频计费（分档价格以届时模型页为准）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分） → **限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费；价格页目前列为六折价：输入（未命中缓存）¥0.48/百万 Tokens＝9.60 积分、输入（命中缓存）¥0.138/百万 Tokens＝2.76 积分、输出 ¥1.68/百万 Tokens＝33.60 积分，实际按积分结算。、**实时交互 MOSS-Live-1.0（六折）**：语音通话 ¥0.15/分钟＝3 积分/分钟（原价 ¥0.25/分钟）；视频通话 ¥0.24/分钟＝4.80 积分/分钟（原价 ¥0.40/分钟），WebSocket `/v1/realtime`、**其他付费模型**：TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分）
- `tier_caveats`：官方未公开统一 RPM/TPM/RPD 数值，实际限速以控制台及服务端错误码为准；`moss-vl-1.0` 走 Responses API，实时模型走 WebSocket，不能直接填入 Chat Completions 客户端、两款视觉模型的限免无公开截止日。实时音视频交互、TTS、转写和文生图按积分计费。、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文、2026-11-12 实测模型列表出现 `tob-kimi-k3`（owned_by kimi），但该次测试账号调用返回 403 `forbidden`；这只说明该账号无权调用，其他账号的开放条件以官方授权为准，勿把「列表里可见」当成「能用」、2026-11-12 的 API 实测响应未见计费字段；HTTP 200 本身不能证明免费，接入时须同时核对官方价格与控制台扣减记录 → 官方未公开统一 RPM/TPM/RPD 数值，实际限速以控制台及服务端错误码为准；`moss-vl-1.0` 走 Responses API，实时模型走 WebSocket，不能直接填入 Chat Completions 客户端、两款视觉模型的限免无公开截止日。实时音视频交互（语音与视频通话分档计价）、TTS、转写和文生图按积分计费。、`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文、2026-11-12 实测模型列表出现 `tob-kimi-k3`（owned_by kimi），但该次测试账号调用返回 403 `forbidden`；这只说明该账号无权调用，其他账号的开放条件以官方授权为准，勿把「列表里可见」当成「能用」、2026-11-12 的 API 实测响应未见计费字段；HTTP 200 本身不能证明免费，接入时须同时核对官方价格与控制台扣减记录
- `notes`：HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`。Nex-N2.6 的计费公告与价格见官方模型详情页。官方公告：MOSS-Live API 于 12 月 4 日 12:00（北京时间）起区分语音／视频计费，届时实时交互成本口径将变化。 → HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`。Nex-N2.6 的计费公告与价格见官方模型详情页。MOSS-Live-1.0 现已按语音通话（¥0.15/分钟＝3 积分/分钟）与视频通话（¥0.24/分钟＝4.80 积分/分钟）分档计费，均为六折价。
### Cohere（`cohere`）
- 摘要：更新端点速率与免费模型范围，新增 Audio Transcriptions、Embed (Images)、Parse 等接口限速，修正端点层级命名与限速描述
- `free_models`：`Command A+`、Command A Reasoning/Translate/Vision、Command A、Command R/R+、Command R7B、North Mini Code —— Trial Key **每月 1,000 次调用免费**，Trial 速率 Chat **20 RPM**、`Embed 4` Small/Medium —— Trial 速率 **2,000 inputs/min**；`Rerank 3.5`/`Rerank 4` Fast/Pro —— Trial 速率 **10 RPM**（旧“40 RPM”说法有误，裸 Embed/Rerank 已换代） → `Command A+`、`Command A Reasoning`、`Command A Translate`、`Command A Vision`、`Command A`、`Command R+`、`Command R`、`Command R7B`、`North Mini Code` —— Trial Key **每月 1,000 次调用免费**，Chat 端点 Trial 速率 **20 req/min**、`Embed` —— 文本 Trial 速率 **2,000 inputs/min**，图像 `Embed (Images)` Trial 速率 **5 inputs/min**，`EmbedJob` **5 req/min**、`Rerank` —— Trial 速率 **10 req/min**、`Audio Transcriptions` —— Trial 速率 **5 req/min**、`Parse` / `Default` —— Trial 速率 **500 req/min**；`Tokenize` —— Trial 速率 **100 req/min**
- `tier_caveats`：**Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用必须升级按量付费 key、每月 1,000 次调用；Chat 限速 20 RPM、Embed 2,000 inputs/min、Rerank 10 RPM → **Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用需升级生产 key（按量计费）、Trial Key（以及新 Chat 模型变体的 Prod key）每月总计限制 **1,000 次 API 调用**、Trial 速率限制：Chat 各模型 20 req/min，Rerank 10 req/min，Embed 2,000 inputs/min（图像 5 inputs/min），Audio Transcriptions 5 req/min
- `promotions`：Trial 速率：Chat **20 RPM**、Embed 2,000 inputs/min、Rerank 10 RPM；生产 key 按量计费。 → Trial 速率：Chat 20 req/min、Embed 2,000 inputs/min（Images 5 inputs/min）、Rerank 10 req/min、Audio Transcriptions 5 req/min、Parse 500 req/min；生产 key 按量计费
- `notes`：旧“40 RPM”说法有误（Chat 实为 20 RPM）；裸 “Embed/Rerank” 已换代为 Embed 4 / Rerank 3.5–4。 → 文档表格端点名称为 Embed 与 Rerank（未区分 4 或 3.5/4 命名），且包含 Audio Transcriptions (5 req/min)、Parse (500 req/min) 等接口。
### Nebius（`nebius`）
- 摘要：更新 Promo Code 激活规则：≥$25 优惠码激活账单无需绑卡；低于 $25 或绑卡时首付改为扣款 $5 转入余额。
- `free_quota`：**无自动赠送额度**：绑卡时扣款 **$25 并转为账户余额**（最低首付，**非赠送**；官方注册文档原文）；免费额度仅通过不定期 **promo code** 活动发放（官方原文 “You can receive a promo code from Nebius as part of a special offer”） → **无自动赠送额度**：常规注册无免费额度（常规首充最低门槛为 $25）；免费额度仅通过官方活动 **promo code** 发放。持有 **$25 或以上** promo code 可直接激活账单且**无需绑卡**；低于 $25 的 promo code 则需绑卡并首充 $5 转入余额
- `preconditions`：注册 Nebius 账户并绑卡（$25 扣款转余额） → 注册 Nebius 账户；若持有 ≥$25 的 promo code 无需绑卡即可激活，常规使用或持有 <$25 promo code 需绑卡

## 2026-12-03
### Google Gemini（`google_gemini`）
- 摘要：限速文档新增 `gemini-4-live` 与 `gemini-4-live-translate` 两个模型，它们都在免费层提供 TPM 额度（分别为 65,000 和 20,000），免费可用模型的范围因此扩大；本次调价只涉及付费层价格，不影响免费层事实。
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`Gemini 4 Carbon`、`Gemini 4 Argon`、`Gemini 4 Neon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported） → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，多数模型官方不公开逐模型限额，调用前以 AI Studio 的 Rate Limit 页为准、`Gemini Decision 1` —— **免费层可用**：200 RPM / 50,000 TPM / 10,000 RPD（Decisions API；不支持 Batch API）、`gemini-4-live` —— **免费层可用**（Gemini Live API）：**TPM 65,000**，RPM / RPD 官方标注 Not set、`gemini-4-live-translate` —— **免费层可用**（Gemini Live API / Live Translate）：**TPM 20,000**，RPM / RPD 官方标注 Not set、`Gemini 4 Carbon`、`Gemini 4 Argon`、`Gemini 4 Neon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`) 与 Nano Banana 图像系列 —— **无免费层**（Free tier 明确标注 Not available / Not supported）
### OpenRouter（`openrouter`）
- 摘要：限速文档补全了高日限的触发门槛：表格阈值为 $10 credits，官方称实际从阈值下浮 1 credit（9 credits）起即按每日 1,000 次档计算。
- `free_quota`：免费模型**无需充值**即可调用，邮箱或 GitHub 登录创建 API Key、免信用卡；购满 10 credits 可将免费模型日限从 50 次提升至 1,000 次 → 免费模型**无需充值**即可调用，邮箱或 GitHub 登录创建 API Key、免信用卡；免费模型 **20 RPM、每日 50 次**，累计购买满 10 credits（表格阈值）后日限升至 1,000 次；官方说明为吸收凑整与充值手续费，实际自阈值下浮 1 credit（即 9 credits）起就按更高日限计
- `free_models`：免费推理可用 **`openrouter/free` 或目录内的 `:free` 模型**。平台免费模型限速 **20 RPM**；每日 **50 次**（累计购买不足 $10 credits）或 **1,000 次**（累计购买至少 $10 credits）。失败请求同样计入每日上限。、`openrouter/free` 从符合请求能力要求的可用免费模型中随机选择。需要指定模型时，从当前目录选独立的 `:free` 条目。 → 免费推理可用 **`openrouter/free` 或目录内的 `:free` 模型**。平台免费模型限速 **20 RPM**；每日 **50 次**（累计购买不足 $10 credits）或 **1,000 次**（累计购买达 $10 credits 阈值；官方称实际从阈值下浮 1 credit、即 9 credits 起即按 1,000 次档计）。失败请求同样计入每日上限。、`openrouter/free` 从符合请求能力要求的可用免费模型中随机选择。需要指定模型时，从当前目录选独立的 `:free` 条目。
### Morph Labs（`morph_labs`）
- 摘要：官网首页新增托管开源模型 Amazon Ergo（`morph-ergo`，1.1T MoE / 55B 激活 / 1M 上下文，$1.00 输入、$0.03 缓存、$3.00 输出每 1M）；免费层 200 次/月与充值规则本次未能从定价页核实，维持原档案。
- `free_models`：托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度 → 托管开源模型（OpenAI 兼容）：`morph-ergo`（Amazon Ergo，1.1T MoE、55B 激活、1M 上下文，推理不可关闭；$1.00 输入 / $0.03 缓存 / $3.00 输出每 1M）、`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度

## 2026-12-01
### Kiro（`kiro`）
- 摘要：Kiro Free 每月 50 credits、可用开源权重模型 + Claude Sonnet 4.5 的规则未变，但官方页面列出的开源权重模型阵容已更新为 Kimi K3、DeepSeek 3.2、MiniMax M2.5、GLM-5、Qwen3 Coder Next（原档案为 MiniMax M2.1 等）。
- `free_models`：开源权重模型 —— Qwen3 Coder Next、DeepSeek 3.2、MiniMax M2.1 等（Free 档可用）、Claude Sonnet 4.5 —— Free 档限量可用 → Kimi K3、DeepSeek 3.2、MiniMax M2.5、GLM-5、Qwen3 Coder Next 等开源权重模型 —— Free 档可用，原文仅注明 “with limits”，未给出具体次数或速率、Claude Sonnet 4.5 —— Free 档限量可用（原文 “with limits”）
### Parallel Web API（`parallel_ai`）
- 摘要：只有 Scale 付费档的 Search/Extract 限速从 1,500 次/分钟提高到 3,000 次/分钟；Build 档每月 5,000 次免费请求、$5 月度和最高 $80 注册赠金均未变。
- `tier_caveats`：免费额度只覆盖请求量、不计 token 深度：Build 档 Search/Extract 限速 600 次/分钟，Decisions API 600 次/分钟，Task API 2,000 次/分钟（Scale 档 Search/Extract 提至 1,500 次/分钟，不含 Turbo）、用量单价按档位上浮：Task API 起步 $5 / 1k 次成功运行、Responses API 起步 $10 / 1k 次成功请求，官方称 starting price，深度研究场景消耗很快、$80 注册赠金与 $250 startup credits 随时可能调整，以官方定价页为准 → 免费额度只覆盖请求量、不计 token 深度：Build 档的 Search/Extract 限速为 600 次/分钟，Decisions API 为 600 次/分钟，Task API 为 2,000 次/分钟；Scale 付费档的 Search/Extract 限速提高到 3,000 次/分钟，其中 Turbo 模式 Search 不含在 Search 提额内，Extract API 也按 3,000 次/分钟计算、用量单价按档位上调：Task API 起步 $5 / 1k 次成功运行，Responses API 起步 $10 / 1k 次成功请求，官方称 starting price，深度研究场景消耗很快、$80 注册赠金与 $250 startup credits 随时可能调整，以官方定价页为准
### 智谱 AI GLM（`zhipu_glm`）
- 摘要：官方定价页与特惠专区重新公示新用户注册专享「2000万免费Tokens资源包」及「120次图像和视频资源包」。
- `free_quota`：新用户资源包**以注册后控制台到账为准**：历史官方页曾写「注册得 2000 万 Tokens」，但**现行定价页与特惠区已不再公示该数额**（2026-11-03 复核，只看到 7 折付费资源包与邀请奖励）；免费模型本身不需要资源包 → 新用户注册专享：赠送 **2000 万免费 Tokens 资源包**与 **120 次图像和视频资源包**（定价页及特惠区已恢复官方公示）；`glm-4.7-flash` 与 `glm-4.6v-flash` 等基础模型本身长期 0 元免费调用，无需消耗资源包
- `tier_caveats`：**版本代差**：0 元只覆盖 4.x 代，最新一代 5.x（GLM-5.3 / GLM-5.3-Flash）全部收费；想要最新模型只能付费（新用户资源包是否到账以控制台为准）、**限速按模型独立设置且数值不公开**：官方速率限制文档未给统一 RPM/TPM 数值，需登录控制台「速率限制」页查看本账户额度；触发限流返回错误码 1302、平台过载返回 1305；可申请提并发（10 个工作日审核）、**旧模型会下线**：GLM-4.5-Flash 已于 2026-01-30 下线（自动路由至 4.7-Flash）；调用方不应把免费 model id 写死，需关注官方下线公告、新用户资源包（历史说法「2000 万 Tokens + 120 次图像/视频」）**现行定价页已不再公示**，以注册后控制台到账为准；免费模型本身不消耗资源包 → **版本代差**：0 元只覆盖 4.x 代，最新一代 5.x（GLM-5.3 / GLM-5.3-Flash）全部收费；想要最新模型只能付费或使用新用户赠额、**限速按模型独立设置且数值不公开**：官方速率限制文档未给统一 RPM/TPM 数值，需登录控制台「速率限制」页查看本账户额度；触发限流返回错误码 1302、平台过载返回 1305；可申请提并发、**旧模型会下线**：GLM-4.5-Flash 已于 2026-01-30 下线（自动路由至 4.7-Flash）；调用方不应把免费 model id 写死，需关注官方下线公告、新用户注册专享赠送 2000 万 Tokens + 120 次图像和视频资源包；免费模型本身为永久 0 元，不消耗资源包

## 2026-11-30
### Morph Labs（`morph_labs`）
- 摘要：官方定价页新增语音转文字专用 API：`morph-transcribe` 与 `morph-transcribe-live`（按音频小时折算 45,000 输入 token 计费、输出免费）；免费层每月 200 次请求、$10 起充值和首充送 $5 均未变。
- `free_models`：托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash` / `morph-dsv41flash-1017` / `morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90/$1.90 每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20/$0.50 每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次） —— 均按量单独计价，无独立的每月免费算力额度 → 托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash`、`morph-dsv41flash-1017`、`morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90 输入 / $1.90 输出每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20 输入 / $0.50 输出每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次）、语音转文字 `morph-transcribe`（$4.00 输入 / $0.00 输出每 1M，1 小时音频；音频按输入 token 计费，每音频小时 45,000 token，输出免费）、实时流式 `morph-transcribe-live`（$4.40 输入 / $0.00 输出每 1M，实时；音频按输入 token 计费，每音频小时 45,000 token） —— 均按量单独计价，无独立的每月免费算力额度

## 2026-11-29
### Cerebras（`cerebras`）
- 摘要：更新 Free Trial 和 PAYG 层的模型限速详情，区分 gpt-oss-120b 与 qwen-3.8-27b 的具体速率与图片限制
- `free_models`：公共端点当前仅 **`gpt-oss-120b`**（约 3000 tok/s）与 **`qwen-3.8-27b`** —— 免费层限额 **5 RPM / 30K uncached TPM（90K total）/ 1M Tokens 每天**、Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时）；Developer (PAYG) 层 gpt-oss-120b 1K RPM / 1M TPM → **`gpt-oss-120b`** —— Free Trial 层限额 **5 RPM / 30K uncached TPM（90K total TPM）/ 1M TPH / 1M TPD**、**`qwen-3.8-27b`** —— Free Trial 层限额 **300 RPM / 150K uncached TPM（临时提升至 750K total TPM）/ 无小时与每日限制**；单请求限 2 张图片、10 MiB 请求载荷、Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时）
- `promotions`：Developer (PAYG) 层 gpt-oss-120b 1K RPM / 1M TPM，无小时与每日限制。 → Developer (Pay as You Go) 层：gpt-oss-120b 为 1K RPM / 500K uncached TPM（1.5M total TPM）；qwen-3.8-27b 为 300 RPM / 150K uncached TPM（临时提升至 750K total TPM），无小时与每日 Token 限制。

## 2026-11-28
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：官方公告横幅由 Nex-N2.6 计费改为「MOSS-Live API 于 12 月 4 日 12:00（北京时间）起区分语音／视频计费」，实时交互模型的计费口径将有变化；两款 MOSS-VL 视觉模型仍标注限时免费 0 积分。
- `free_models`：**限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费。官方六折价每百万 token 为输入 ¥0.48（缓存命中 ¥0.138）、输出 ¥1.68，实际按积分结算。、**其他付费模型**：实时交互 MOSS-Live-1.0（¥0.15/分钟＝3 积分/分钟）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分） → **限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）、**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费。官方六折价每百万 token 为输入 ¥0.48（缓存命中 ¥0.138）、输出 ¥1.68，实际按积分结算。、**其他付费模型**：实时交互 MOSS-Live-1.0 当前标价 ¥0.15/分钟＝3 积分/分钟，官方公告自 12 月 4 日 12:00（北京时间）起区分语音／视频计费（分档价格以届时模型页为准）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分）
- `notes`：HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`。Nex-N2.6 的计费公告与价格见官方模型详情页。 → HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`。Nex-N2.6 的计费公告与价格见官方模型详情页。官方公告：MOSS-Live API 于 12 月 4 日 12:00（北京时间）起区分语音／视频计费，届时实时交互成本口径将变化。
### Kernel（`onkernel`）
- 摘要：代理不再笼统包含在用量费率中，改为按套餐给免费代理额度：hobbyist 含 5GB 免费代理，start-up 含 20GB 免费代理；free 计划包含 stealth mode 代理；并且 free 档明确写出 session replays 保留 1 天、vaults & payments 最多 3 个 vault、支持文件上传下载。
- `free_quota`：free $0/月 + 用量费：**每月 $5 免费额度**、5 并发浏览器、live view、stealth mode（含验证码求解与代理）、managed auth（3 connections）、session replay → free $0/月 + 用量费：**每月 $5 免费额度**、5 并发浏览器、live view、stealth mode（含验证码求解与 Kernel 托管住宅代理）、managed auth（3 connections）、session replays（1 天）、文件上传/下载、vaults & payments（3 vaults）
- `tier_caveats`：$5 额度用尽即产生费用、hobbyist $30/月起才升到 $10/月额度与 10 并发 → $5 额度用尽即产生费用、免费代理额度有限：hobbyist 含 5GB 免费代理、start-up 含 20GB 免费代理，free 计划仅含 stealth mode 附带的托管住宅代理；企业版代理价格由订单约定、hobbyist $30/月起才升到 $10/月额度与 10 并发
### Groq Cloud（`groq`）
- 摘要：免费层速率表模型清单变化：qwen3.6-27b 与 groq/compound(-mini) 已不在表中，Qwen 仅剩 qwen/qwen3.8-27b；新增 openai/gpt-oss-safeguard-20b，并为各模型补全 TPD（如 gpt-oss 系列 200K TPD）、Orpheus 与 Whisper 分项额度。
- `free_models`：`openai/gpt-oss-120b`、`gpt-oss-20b` —— 免费层 **30 RPM / 1,000 RPD / 8K TPM**、`qwen/qwen3.6-27b`、`qwen3.8-27b`（Preview）、`meta-llama/llama-prompt-guard-2`、`groq/compound`(-mini)、`whisper-large-v3`(-turbo)、Orpheus TTS —— 免费层可用（各模型限额见官方速率文档，按组织级计量，缓存命中 token 不计入限速）、旧 Llama-3.1-8b / Llama-3.3-70b 已转 Enterprise 付费（旧“30 RPM / 14,400 RPD / 6,000 TPM 统一限额”说法已过时） → `openai/gpt-oss-120b`、`openai/gpt-oss-20b` —— 免费层 **30 RPM / 1,000 RPD / 8K TPM / 200K TPD**、`qwen/qwen3.8-27b` —— 免费层 **30 RPM / 1,000 RPD / 8K TPM / 200K TPD**、`openai/gpt-oss-safeguard-20b` —— 免费层 **3 RPM / 1,000 RPD / 2K TPM / 200K TPD**（限额明显更低）、`meta-llama/llama-prompt-guard-2-22m`、`meta-llama/llama-prompt-guard-2-86m` —— 免费层 **30 RPM / 14.4K RPD / 15K TPM / 500K TPD**、`canopylabs/orpheus-v1-english`、`canopylabs/orpheus-arabic-saudi`（TTS） —— 免费层 **10 RPM / 100 RPD / 1.2K TPM / 3.6K TPD**、`whisper-large-v3`、`whisper-large-v3-turbo`（STT） —— 免费层 **20 RPM / 2,000 RPD / 7.2K ASH / 28.8K ASD**、免费层为组织级计量、缓存命中 token 不计入限速；更高限额 / Batch / Flex 需升级 Developer plan；旧 Llama-3.1-8b / Llama-3.3-70b 未出现在免费层速率表中
- `openai_compat`：{"summary": "30 RPM / 1,000 RPD 高速推理（免绑卡）", "api_key_label": "控制台申请", "api_key_url": "https://console.groq.com/keys", "base_url": "https://api.groq.com/openai/v1", "models": "`openai/gpt-oss-120b`, `qwen/qwen3.6-27b`"} → {"summary": "30 RPM / 1,000 RPD 高速推理（免绑卡）", "api_key_label": "控制台申请", "api_key_url": "https://console.groq.com/keys", "base_url": "https://api.groq.com/openai/v1", "models": "`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`"}

## 2026-11-27
### 七牛云 Conatus（`qiniu`）
- 摘要：Conatus 限免活动截止时间延长至 2026 年 12 月 31 日 23:59
- `validity`：2026-10-24 00:00 至 2026-11-30 23:59（北京时间）；结束后停止调用，不自动转付费、不自动切换其他模型 → 2026-10-24 00:00 至 2026-12-31 23:59（北京时间）；结束后停止调用，不自动转付费、不自动切换其他模型
- `promotions`：1024 程序员节限时活动（2026-10-24 00:00 起，至 2026-11-30 23:59） → 1024 程序员节限时活动（2026-10-24 00:00 起，至 2026-12-31 23:59）
- `openai_compat`：{"summary": "实名每日 1 亿 Token；单笔充值满 100 元后每日 10 亿（活动至 11-30）", "api_key_label": "七牛云 API Key", "api_key_url": "https://portal.qiniu.com/", "base_url": "https://api.qnaigc.com/v1", "models": "qiniu/conatus-free"} → {"summary": "实名每日 1 亿 Token；单笔充值满 100 元后每日 10 亿（活动至 12-31）", "api_key_label": "七牛云 API Key", "api_key_url": "https://portal.qiniu.com/", "base_url": "https://api.qnaigc.com/v1", "models": "qiniu/conatus-free"}
### Morph Labs（`morph_labs`）
- 摘要：开源模型列表新增 Kimi K3.1 Pro Abliterated（需申请审批），纳入统一的每月 200 次免费请求池。
- `free_models`：托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash` / `morph-dsv41flash-1017` / `morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90/$1.90 每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20/$0.50 每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次） —— 均按量单独计价，无独立的每月免费算力额度 → 托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-kimik3-abliterated`（Kimi K3.1 Pro Abliterated，1M，标注 Gated 需申请）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash` / `morph-dsv41flash-1017` / `morph-dsv41flash-abliterated`（DeepSeek V4.1 Flash，1M，其中 Abliterated 标注 Gated 需申请） —— 免费层 **每月 200 次请求**（200 req free every month，按月重置）；另有 Ultra 订阅 **$200/月不限量** Kimi K3.1 与 DeepSeek V4.1 Flash、专用 API：Fast Apply `morph-v3-fast`（$0.80 输入 / $1.20 输出每 1M，262K）、`morph-v3-large`（$0.90/$1.90 每 1M，262K）、WarpGrep `morph-warp-grep-v2`（$0.80/100K，Pro 1M）、Compact `morph-compact`（$0.20/$0.50 每 1M，1M）、System One `reflex`（$0.042 输入 / $0.002 cached 每 1M，64K）、Router `morph-router`（$0.005/次） —— 均按量单独计价，无独立的每月免费算力额度

## 2026-11-26
### OpenAI（`openai`）
- 摘要：API 定价页更新 GPT-6.2 系列模型（gpt-6.2-astra 与 gpt-6.2-sol），API 仍无免费模型层并全量按需付费
- `free_models`：**API 无免费模型层**，当前代际均按量付费：旗舰 `GPT-6 Astra`（$10/$50 每百万 token）、`GPT-5.6 Sol/Terra/Luna`；最低价 `gpt-5-nano`（$0.05/$0.40）；`text-embedding-3-small` 仍在售 → **API 无免费模型层**，当前代际均按量付费：最新代际 `gpt-6.2-astra`（$8.00/$40.00 每百万 token）、`gpt-6.2-sol`（$2.00/$10.00）；上一代 `gpt-6-astra`（$10.00/$50.00）、`gpt-6.1-sol`（$2.00/$10.00）；Flex 模式含 `gpt-6.1-terra`（$0.50/$2.50）及 `gpt-6-luna`（$0.05/$0.25）

## 2026-11-24
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：关于 Token Plan 专属 API Key 的计费说明有更新：原来说是用它调用模型会「直接按量付费」，现在改为「消耗 Token Plan 的 Credits 额度、不消耗免费额度、也不会转为按量付费」。
- `tier_caveats`：**额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部署、**扣费风险**：免费额度用尽即停（安心模式）在开通千问AI平台后默认关闭，需自行前往权益页面开启以防超额按量扣费、**Key 类型限制**：Token Plan 专属 API Key 不消耗免费额度，须使用通用 API Key → **额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部署、**扣费风险**：免费额度用尽即停（安心模式）在开通千问AI平台后默认关闭，需自行前往权益页面开启以防超额按量扣费、**Key 类型限制**：Token Plan 专属 API Key 不消耗免费额度，用它调用模型会直接消耗 Token Plan 的 Credits 额度，也不会转为按量付费；如需使用免费额度，请改用 API Keys 页面按量付费区域中的 API Key
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：官方公告 Nex-N2.6 自 11 月 25 日 21:00（北京时间）起开始计费（限时六折），nex-n2.6 不再是限免模型；仅 moss-vl-1.0 / moss-vl-realtime-1.0 仍标「限时免费 0 积分」。
- `free_quota`：官方公开文档未见账户级注册赠金说明；模型限免见「免费模型与额度」 → 官方公开文档未见账户级注册赠金说明；模型限免见「免费模型与额度」（Nex-N2.6 已于 11 月 25 日 21:00 起开始计费，不再限免）
- `validity`：限时免费，官方未公布截止日；随时可能恢复计费，以官方公告为准 → 限时免费仅剩 moss-vl-1.0 / moss-vl-realtime-1.0，官方未公布截止日；Nex-N2.6 已自 11 月 25 日 21:00（北京时间）起计费（限时六折），以官方公告为准
- `free_models`：**限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token，小 max_tokens 下正文为空（实测 max_tokens=64 时 63 个 token 全用于推理，finish_reason=length）、**限时免费 0 积分**：`moss-vl-1.0`（多模态理解，文本指令+图片/视频→文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（实时视频理解，连续图片帧+文本→增量文本，WebSocket `/v1/realtime`）、**付费（非免费，执行六折优惠）**：实时交互 MOSS-Live-1.0（¥0.15/分钟＝3 积分/分钟）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写目前仅列 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时），`moss-transcribe-1.0`（原 ¥0.48/小时＝9.60 积分/小时）已从模型列表移除，官方公告于 11 月 30 日 12:00（北京时间）下线；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分、高分辨率 ¥0.18/张＝3.60 积分） → **已开始计费（限时六折）**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 官方公告「Nex-N2.6 API 于 11 月 25 日 21:00（北京时间）开始计费，限时六折」，模型页表格仍残留「限时免费 0 积分」旧标注，以公告为准；注意它是**推理模型**，会先消耗大量 reasoning token，小 max_tokens 下正文为空（需给足 max_tokens）、**限时免费 0 积分**：`moss-vl-1.0`（Beta，多模态理解，文本指令+图片/视频→文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，实时视频理解，连续图片帧+文本→增量文本，WebSocket `/v1/realtime`）、**付费（非免费，执行六折优惠）**：实时交互 MOSS-Live-1.0（¥0.15/分钟＝3 积分/分钟）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写目前仅列 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分、高分辨率 ¥0.18/张＝3.60 积分）
- `promotions`：限时免费：nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0 标 0 积分；MOSS-Live-1.0 已于 11 月 18 日 12:00 开始计费（¥0.15/分钟），语音生成、音频转写、文生图等付费模型当前执行六折优惠。 → 限时免费：moss-vl-1.0 / moss-vl-realtime-1.0 标 0 积分；Nex-N2.6 已于 11 月 25 日 21:00（北京时间）开始计费，限时六折；MOSS-Live-1.0 已于 11 月 18 日 12:00 开始计费（¥0.15/分钟），语音生成、音频转写、文生图等付费模型当前执行六折优惠。
- `notes`：HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`；2026-11-12 文档入口 `platform.mosi.cn/docs/models` 实际重定向至 `platform.moss.cn/docs/models`。2026-11-12 已记录 nex-n2.6 调用出文且控制台未扣积分的实测；免费仅限上述模型，TTS/转写/图像各按字符、时长、张数计费。 → HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`；2026-11-12 文档入口 `platform.mosi.cn/docs/models` 实际重定向至 `platform.moss.cn/docs/models`。模型页与快速开始页仍写着 Nex-N2.6「限时免费 0 积分」，但页头公告已宣布其 11 月 25 日 21:00 起计费（限时六折），接入前请核对控制台账单；免费仅剩 moss-vl-1.0 / moss-vl-realtime-1.0，TTS/转写/图像各按字符、时长、张数计费。
- `openai_compat`：{"summary": "nex-n2.6 限时免费 0 积分（Chat Completions）；TTS/转写/文生图收费", "api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.mosi.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`"} → {"summary": "nex-n2.6 已自 11 月 25 日 21:00 起计费（限时六折）；仅 moss-vl 系列限时免费", "api_key_label": "控制台创建", "api_key_url": "https://platform.moss.cn/app/api-keys/", "base_url": "https://api.mosi.cn/v1", "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`"}
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：定价页新增一款免费对话模型 GLM-Z1-9B-0414（0 元），其余免费模型与 14 元注册额度不变；导航栏调整不构成事实变化
- `free_models`：对话 `Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**、图像 `Kolors`、语音 `SenseVoiceSmall` 与电信 `XingChenASR/GSR` 系列 —— **0 元免费**（TTS 语音合成按量收费）、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等 → 对话 `Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B`、`GLM-Z1-9B-0414` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 元免费**（Pro 版标价 ¥0.07/M tokens）、图像 `Kolors` —— 生成图片每图片免费；语音 `SenseVoiceSmall`、`XingChenASR V3.2`、`XingChenASR V3.2-Ultra`、`XingChenASR-Diarize-V3.0`、`XingChenGSR V1.0` —— **0 元免费**（`Xing-Audio4.0-ASR-Preview`、`Qwen3-ASR-1.7B`、`CosyVoice2-0.5B`、`MOSS-TTSD-v0.5` 按量收费）、付费旗舰（可用 14 元代金券抵扣）：DeepSeek-V4/V4.1 系列、GLM-5.3/5.2、Kimi-K2.7-Code、LongCat-2.0、Qwen3.x 等

## 2026-11-22
### Trae (字节跳动 AI IDE)（`trae`）
- 摘要：国际版上线明确的 Free 免费档：仅限 Auto 模式，提供一次性赠送额度（不按月重置）与每月 5,000 次代码补全，支持 2 个并发云端任务；付费档调整为 Pro ($20/月)、Pro+ ($60/月)、Ultra ($200/月)
- `free_quota`：**中国版免费版 ¥0/月：每月 500 积分、所有功能均可免费使用**（官方定价页原文），云端任务**支持 2 个同时执行**；付费档为 Lite ¥39~49/月（2,000 积分/月）、Pro ¥69~99/月（4,000 积分/月）起。国际版（trae.ai）2026-09-26 实测**可见定价卡从 Lite $3/月起、无 Free 卡**，免费情况待核实（见 notes） → 国际版 Free 档 $0：**仅支持 Auto 模式（Auto mode only）**，包含**有限的一次性使用额度**（one-time allowance，不按月重置）以及**每月 5,000 次代码补全**（5000 / month Autocompletion），支持 **2 个云端任务并发执行**（Standard 队列）。付费档为 Pro（$20/月，$20 额度/月 + 无限补全）、Pro+（$60/月）、Ultra（$200/月）。中国版仍为每月 500 积分体系
- `validity`：中国版免费积分按月发放；会员档另有「会员签到多得 1550 积分」与模型折扣（Seed-2.1 2.5 折、GLM / Deepseek-V4 5 折） → 国际版 Free 档的基本 AI 用量是一次性额度，用完不按月刷新（doesn't reset monthly）；代码补全额度为 5,000 次/月；付费档额度在每个订阅周期开始时刷新
- `free_models`：内置模型调度 —— 中国版免费版「所有功能均可免费使用」，以 500 积分/月计量、TraeCode / TraeWork —— 页面顶部导航列出的两条产品线均在免费功能范围内 → Auto mode —— 仅支持 Auto 模式调度，含有限一次性用量（one-time allowance）及 5,000 次/月代码补全，并发云端任务 2 个
- `tier_caveats`：中国版免费版并发云端任务限 2 个；高峰期优先响应是付费档权益、积分制的具体换算（每次请求扣多少分）定价页未披露，以控制台为准、国际版可见定价（Lite $3 起、Pro 首月 $0 促销）与中国版额度体系完全不同，别按中国版口径接入 → 国际版 Free 档无法自由选择全部模型（Auto + all models 为 Pro 及以上专属），仅限 Auto mode、Free 用户的 AI 用量额度是一次性的，不会按月刷新重置、Free 档代码补全上限为 5,000 次/月，标准排队优先级（Standard queue）
- `promotions`：中国版会员档「首月优惠」常驻（Lite 低至 ¥39、Pro 低至 ¥69）；国际版 2026-09-26 观察：Lite 挂 $3/月、Pro 首月 $0（原价 $10），属限时促销、以页面为准 → 国际版定价调整为 Pro $20/月、Pro+ $60/月、Ultra $200/月，年付省 17%；早先的 Lite $3 及首月 $0 促销已下线
- `notes`：巡检源用国际版 `trae.ai/pricing`（CI 可巡，SPA 走浏览器兜底）；**trae.cn 对机房 IP 一律 403**，中国版证据由国内网络复核、以本页 links 为出处。国际版页面自相矛盾待核实：可见卡区无 Free 档，但页面内嵌数据仍带 Free 方案（advanced 模型 1,000 次/月、补全 5,000、premium 快 10 + 慢 50）与「Get started for Free」描述——按「以页面可见为准」不采信为免费层 → 巡检源国际版（trae.ai/pricing）现已正式展示 Free 方案卡片与完整对比表，明确免费用户为一次性赠额；中国版（trae.cn）因机房网络限制仍需国内网络独立复核

## 2026-11-21
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：模型列表中 `moss-transcribe-1.0` 已下架，官方公告其于 11 月 30 日 12:00（北京时间）下线；免费模型（nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0）与各付费价格未变。
- `free_models`：**限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token… → **限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token…
### Mistral AI（`mistral`）
- 摘要：Vibe 订阅套餐原来标注的随附 API credits（$25.5/月、$15/月两档）已从定价页删除，改为套餐额度用尽后按 API 价另行购买 PAYG credits；免费层仍无新用户赠金或免费实验层。
- `free_quota`：**无新用户赠金 / 免费实验层**（现行 API 定价页未提及；旧“€5 赠金 / 1 RPS 免费层”无据）；Vibe Pro 订阅套餐含 $25.5/月 API credits 属付费订阅权益 → **无新用户赠金 / 免费实验层**（现行 API 定价页未提及；旧“€5 赠金 / 1 RPS 免费层”无据）；Vibe 订阅套餐**不再随附 API credits**（旧“Pro 含 $25.5/月 API credits”已不在页面出现），超出套餐额度需按 API 价另行购买 PAYG credits
### 云知声 Token Hub（`unisound_shanhai`）
- 摘要：U Plan 限时升级折扣由 5 折（低至 29.5 元/月）调整为 7 折（低至 41.3 元/月），Free 档免费权益与模型清单未变。
- `promotions`：页面顶部横幅标注：U Plan 正式上线，Free 档免费领，套餐升级限时 5 折，低至 29.5 元/月；U2-Flash、U2-Med 超耐用，ASR、TTS、OCR 模型权益免费送。 → 页面顶部横幅标注：U Plan 正式上线，Free 档免费领，套餐升级限时 7 折，低至 41.3 元/月；U2-Flash、U2-Med 超耐用，ASR、TTS、OCR 模型权益免费送。
### Nango（`nango`）
- 摘要：免费档本身未变，但官方页面新增了「Startup program」限时活动：符合资格的初创最高可获 $10,000 Nango credits，并可免费使用 Growth add-on 六个月。
- `tier_caveats`：免费档的 10 小时计算是**集成同步算力**，不是模型 token、Pay-as-you-go 档为 $50/月 → 免费档的 10 小时计算是**集成同步算力**，不是模型 token、Pay-as-you-go 档为 $50/月，含每月 $50 credits、Startup program（限时、需资格审核）：YC 批次或合作 VC portfolio 可获 $10,000 usage credits；融资 $1M–$10M …

## 2026-11-20
### Google Gemini（`google_gemini`）
- 摘要：官方明确 Gemini 4 Neon 与 Genie 4（models/genie-4）不支持免费层（Not available / Not supported）
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；多数模型官方不公开逐模型数值（具体限额在 AI Studio 内显示），调用前以 AI Studio 的 Rate Limit 页为准、`Gemin… → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；多数模型官方不公开逐模型数值（具体限额在 AI Studio 内显示），调用前以 AI Studio 的 Rate Limit 页为准、`Gemin…
- `tier_caveats`：**不是所有模型都有免费层**：Flash 级部分模型 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Argon`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`)、Nano B… → **不是所有模型都有免费层**：Flash 级部分模型 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Carbon/Argon/Neon`、`Genie 4`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash`、Nano Banan…
### DeepSeek（`deepseek`）
- 摘要：更新 Search 与 Fetch API 计费规则：模型调用触发的服务端搜索与网页抓取工具本身免收调用费，改为仅按 Token 计费，API 计费单位改为每 1,000 次成功请求 5 元
- `promotions`：实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8.0/4.0、缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中 0.30/0.15。**周边 API 计费**：搜… → 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8.0/4.0、缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中 0.30/0.15。**周边 API 计费**：S…
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS-Live-1.0 结束限时免费并开始按 ¥0.15/分钟计费；新增 MOSS-TTS-2.0-Flash-Preview 付费模型
- `free_models`：**限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token… → **限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token…
- `promotions`：限时免费：nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0 / moss-live-1.0 标 0 积分；付费模型（语音生成、音频转写、文生图）当前执行六折优惠。 → 限时免费：nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0 标 0 积分；MOSS-Live-1.0 已于 11 月 18 日 12:00 开始计费（¥0.15/分钟），语音生成、音频转写、文生图等付费模型当前执行六折优惠。
### Qoder（`qoder`）
- 摘要：自 2026-11-19 起，每日领取 100 Credits 活动不再向 Free 用户开放，仅限 Pro 试用期及个人付费用户领取；同时明确了 Pro 试用各端发放方式
- `free_quota`：**免费层 + 每日赠送**：Free 方案可用**基础模型**（用户消息条数受限）；新用户 **2 周 Pro 试用赠 300 Credits**；**自 2026-09-18 起**个人用户（免费与付费皆可）在 Qoder 桌面端**每日领取 100 Credits**（每天 10:00 开一个领取窗口，需手动领… → **免费层 + 试用期每日赠送**：Free 方案长期可用**基础模型**（受每日与每月消息条数限制，含有限补全/NES 与 BYOK）；新用户 **14 天 Pro 试用赠 300 Credits**；**自 2026-11-19 起，每日领取 100 Credits 仅限处于 Pro 试用期及个人付费订阅用户**…
- `validity`：每日 100 Credits 自领取日 30 天内有效（未过期结转后续天，非每日清零）；Pro 试用 2 周；订阅方案的 Credits 仅当前订阅周期有效（周期结束归零） → Pro 试用期 14 天（赠 300 Credits）；试用期内领取的每日 100 Credits 自领取日 30 天内有效（未过期结转后续天，试用到期后已领取的仍可继续使用至 30 天期满）；订阅方案的 Credits 仅当前订阅周期有效
- `free_models`：基础模型 —— Free 方案长期可用，消息条数受限（Free 列还含有限补全/NES 与 BYOK）、高级（premium）模型 —— 每日领 100 Credits（2026-09-18 起，官方未公布截止）+ Pro 试用 300 Credits 抵扣、限时免费活动 —— `Qwen3.8-Flash` 限免已… → 基础模型 —— Free 方案长期可用，受每日及每月消息条数限制（含有限补全/NES 与 BYOK）、高级（premium）模型 —— 需消耗 Credits：新用户 14 天 Pro 试用赠 300 Credits，试用期内每日可手动领取 100 Credits（2026-11-19 起 Free 用户不可领）、限…
- `tier_caveats`：每日奖励必须手动领取，错过不补；已领的 30 天内有效、跨日结转、Pro/Pro+/Ultra 的月度 Credits（2,000/6,000/20,000）仅订阅周期内有效、一周年 Qwen3.8-Max 免费调用活动已于 2026-09-03 截止，勿按旧 repost 清单领取 → 2026-11-19 起 Free 免费用户无法再领取每日 100 Credits，该福利仅限 Pro 试用期与个人付费订阅（Lite/Pro/Pro+/Ultra）用户、每日奖励必须在当前窗口内手动领取，错过不补发；已领取的 30 天内有效、跨日结转、Pro 试用每位用户限领一次，跨设备登录不重复发放、Pro/Pr…
- `preconditions`：注册 Qoder 账号（GitHub / Google 等 OAuth）；每日领取需在桌面端 App 操作 → 注册 Qoder 账号（GitHub / Google 等 OAuth）；14 天 Pro 试用资格需审核（桌面端/IDE/CLI 等首次登录自动发放，移动端需在首登弹窗领取）

## 2026-11-17
### Google Gemini（`google_gemini`）
- 摘要：免费层新增可用的 Gemini Decision 1 并公开其限额；同时 Gemini 4 Carbon 明确不在免费层。
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；**官方已不公开逐模型免费清单与数值**（定价页只剩 Free / Paid 两档说明，具体限额只在 AI Studio 内显示），调用前以 AI … → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；多数模型官方不公开逐模型数值（具体限额在 AI Studio 内显示），调用前以 AI Studio 的 Rate Limit 页为准、`Gemin…
### Google Gemini Enterprise Agent Platform（`gcp_vertex_ai`）
- 摘要：免费页新增「Gemini Enterprise Plus 版 30 天免费试用」这一限时活动，$300 赠金、Always Free 与 Startups 赠金数额未变，其余改动均为措辞调整。
- `free_quota`：新账号 **$300 赠金（90 天）** + **Always Free** 永久免费资源（官方免费页，需开通 Cloud Billing、信用卡验证）；**Google for Startups Cloud Program** 标准 $200,000、AI 赛道最高 **$350,000** → 新账号 **$300 赠金（90 天）** + **Always Free** 每月免费额度（AI API、Compute Engine、BigQuery 等 20 多款产品，不计入赠金）；另可 **免费试用 Gemini Enterprise Plus 版 30 天**；**Google for Startups …
- `promotions`：**Google for Startups Cloud Program**：标准 **$200,000**，AI 赛道最高 **$350,000**。 → **Gemini Enterprise Plus 版 30 天免费试用**（在一个平台上管理、部署并安全守护所有 AI 智能体）；**Google for Startups Cloud Program**：标准 **$200,000**，AI 初创公司最高 **$350,000**。
### Morph Labs（`morph_labs`）
- 摘要：免费层「每月 200 次请求」与首充送 $5 未变，但托管模型阵容已更新（Kimi K3 → Kimi K3.1、新增 GLM-5.3-Flash 与多个 DeepSeek V4.1 Flash 变体，页面不再列出 Qwen/MiniMax），并新增 $200/月不限量 Kimi K3.1 与 DeepSeek V4.1 Flash 的 Ultra 订阅。
- `free_models`：OpenAI 兼容端点（api.morphllm.com/v1）：`morph-v3-fast`、`morph-v3-large` 及托管 Kimi K3、GLM-5.3、DeepSeek V4/V4.1 Flash、Qwen、MiniMax 等开源模型 —— 免费层 **每月 200 次请求**（200 req f… → 托管开源模型（OpenAI 兼容）：`morph-kimik31`（Kimi K3.1 Pro，1M 上下文）、`morph-glm53-744b`（GLM-5.3 744B，1M）、`morph-glm53flash`（GLM-5.3-Flash，1M）、`morph-dsv41flash` / `morph-ds…
### Anyscale（`anyscale`）
- 摘要：Anyscale pricing 页新增 KubeRay 专项 $500 Credits 与 KubeRay Connect 免费试用，并把项目模板额度细化为 $3 / $5 / $5，原有 $100 注册额度仍在。
- `free_quota`：注册即送 **$100 Anyscale Credits**（官方 pricing 页原文："Get started with $100 credit"）；项目模板一键启动另含 **$5** 额度（原文："Launch project with $5"） → 注册即送 **$100 Anyscale Credits**（官方 pricing 页原文："Get started with $100 credit"）；另有 **KubeRay 专项 $500 Credits**（原文："$500 in Credits for KubeRay"）；项目模板一键启动附带额度分别为 …
- `promotions`：另有初创企业扶持计划；Committed contracts 提供批量折扣（需商务接触）。 → **KubeRay Connect 免费试用**（原文："KubeRay Connect now available with free trial"），并配套 **$500 Credits for KubeRay**；另有初创企业扶持计划及 Committed contracts 批量折扣（需商务接触）。
### Parallel Web API（`parallel_ai`）
- 摘要：免费档由「Developer」更名为「Build」（额度仍为每月 5,000 次请求 + 留卡每月 $5 + 注册最高 $80），并新增「最高 $250 startup credits」，付费档由 Business 更名为 Scale、年付赠金升至 $12,000。
- `free_quota`：Developer：每月最多 **5,000 次免费请求**（覆盖全部 API）+ **每月 $5 免费额度**（需在账户留卡才发）；注册时最高再得 **$80**（官方写 up to，分档条件未公布） → Build（Pay-as-you-go）：每月最多 **5,000 次免费请求**（覆盖全部 API）+ **每月 $5 免费额度**（需在账户留卡才发）；注册时最高再得 **$80**（官方写 up to，分档条件未公布），另列 **最高 $250 startup credits**
- `tier_caveats`：免费额度只覆盖请求量、不计 token 深度：Search/Extract 限速 600 次/分钟，但 Task/Responses/FindAll 属高价处理器（单次约 $0.1–$2.4），**深度研究场景消耗很快**、$80 注册赠金随时可能调整，以官方定价页为准 → 免费额度只覆盖请求量、不计 token 深度：Build 档 Search/Extract 限速 600 次/分钟，Decisions API 600 次/分钟，Task API 2,000 次/分钟（Scale 档 Search/Extract 提至 1,500 次/分钟，不含 Turbo）、用量单价按档位上浮：T…
- `preconditions`：需绑卡（官方写法 “with a card on file”）才能拿到每月 $5 与最高 $80 注册赠金 → 需绑卡（官方写法 “with a card on file”）才能拿到每月 $5 与最高 $80 注册赠金
### 阶跃星辰 StepFun（`stepfun`）
- 摘要：StepAudio 3 系列限时免费截止时间由北京时间 2026-11-17 11:59:59 顺延至 2026-11-23 11:59:59（12:00:00 起按新价格计费）。
- `validity`：仅适用限免政策的 StepAudio 3 模型限免至北京时间 2026-11-17 11:59:59（12:00:00 起恢复计费）。 → 仅适用限免政策的 StepAudio 3 模型限免至北京时间 2026-11-23 11:59:59（12:00:00 起恢复计费）。
- `free_models`：StepAudio 3 中适用限时免费政策的模型（具体范围以控制台为准；限免至 2026-11-17 11:59:59 北京时间，之后恢复计费） → StepAudio 3 系列中适用限时免费政策的模型 —— 限免至北京时间 2026-11-23 11:59:59，之后恢复计费（具体范围以控制台为准）
- `tier_caveats`：仅适用限免政策的模型限免至 2026-11-17 11:59:59；已收费模型继续原价计费，勿将整个系列视为免费、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费、个人账… → 仅适用限免政策的模型限免至 2026-11-23 11:59:59；已收费模型继续原价计费，勿将整个系列视为免费、Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费、个人账…
### Relace（`relace`）
- 摘要：官方定价页已改为全部模型按 token 计费（无订阅、无最低消费），不再出现免费套餐（free tier）与 compact/apply/rank/search 免费编程模型，模型阵容换成 DeepSeek V4、Kimi K3、GLM 5.3 等通用模型。
- `free_quota`：官方定价页原文：提供在线 Playground 并可**“从免费套餐（free tier）开始在您的应用中测试 Relace 模型”**（Sign Up for Free）；具体免费额度未公开数字，以注册后控制台为准 → 官方定价页原文：**“All models are billed per token, pay as you go, with no subscription or minimum.”** 页面已不再出现免费套餐（free tier）、Playground 免费测试或任何免费额度表述，全部模型按每百万 token 计…
- `free_models`：面向编程智能体的推理模型 `relace-compact`、`relace-apply-3`、`relace-rank`、`relace-search`（代码改写/检索/排序）—— **免费套餐（free tier）可用**，具体配额注册后查看 → DeepSeek V4 Pro —— **无免费额度**，按 token 计费：输入 $0.50 / 缓存输入 $0.05 / 输出 $2.00（每百万 token）、DeepSeek V4 Flash —— **无免费额度**，按 token 计费：输入 $0.07 / 缓存输入 $0.014 / 输出 $0.14…
- `validity`：以注册后控制台显示为准 → 不适用（无免费额度，按每次请求的 token 用量实时计费）
- `tier_caveats`：**免费套餐配额不公开数字**，官方定价页只写可从 free tier 开始测试，具体限额要注册后在控制台查看、免费模型是编程 Agent 专用模型（compact/apply/rank/search），不是通用对话模型 → 定价页已无 free tier 表述，明确为“按 token 付费、无订阅或最低消费”、页面所列模型为 DeepSeek V4、Kimi K3、GLM 5.3 等通用模型，不再是 compact/apply/rank/search 编程专用模型、官方称会频繁调价，以请求时 API 返回的价格为准、同一批模型也可通过 …
- `preconditions`：官网注册（免费套餐入口）；企业部署可预约 guided onboarding → 在 app.relace.ai 注册并获取 API Key（按 token 付费）；大批量可邮件联系 volume pricing。
- `notes`：免费套餐具体配额需注册后查看；定价页主打 token 计费的基础设施套餐。 → 免费套餐在本页已无任何痕迹，疑似取消；当前为纯按 token 计费的基础设施定价，另提供 OpenRouter 作为接入渠道。

## 2026-11-16
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：官方文档移除了未实名老用户自动锁定开启「用尽即停」的规则描述，统一明确用尽即停默认关闭且需手动开启。
- `tier_caveats`：**额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部… → **额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部…
### 复旦 MOSS (MOSI)（`moss`）
- 摘要：MOSS 开放平台付费模型开启六折优惠（TTS/转写/文生图单价下调），语言与视觉等 4 款模型仍维持限时免费 0 积分。
- `free_models`：**限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token… → **限时免费 0 积分**：`nex-n2.6`（snapshot `nex-n2.6-2026-11-05`，多模态语言模型，文本/图片/视频→文本，`POST /v1/chat/completions`）—— 实测 HTTP 200 真实出文；注意它是**推理模型**，会先消耗大量 reasoning token…
- `promotions`：限时免费：nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0 / moss-live-1.0 标 0 积分。MOSS-Image API 已于 2026-11-11 12:00 起计费（低至 0.2 元/张）。 → 限时免费：nex-n2.6 / moss-vl-1.0 / moss-vl-realtime-1.0 / moss-live-1.0 标 0 积分；付费模型（语音生成、音频转写、文生图）当前执行六折优惠。
### Together AI（`together_ai`）
- 摘要：Tev1 4B Experimental 的输入计费微调为 $0.042/1M tokens（输出仍免费）；官方计费文档补充说明账户中的免费赠额不计入最低 $15 的充值门槛。
- `free_quota`：**无免费试用 / 无赠送**：官方计费文档原文 “Together AI does not currently offer free trials. Access to the Together platform requires a minimum $15 credit purchase.”——首次充值最低额为 … → **无免费试用 / 无赠送**：官方计费文档明确“Together AI doesn’t currently offer free trials. To use the platform, you must purchase at least $15 of credits. Free credits on your …
- `free_models`：`Ternary Bonsai 27B` —— 输入与输出均定价为 **$0.00/1M tokens**（需充值门槛）、`Tev1 4B Experimental` —— 输出免费（Free），输入收取 **$0.04/1M tokens**（需充值门槛）、**平台调用限制**：官方计费文档明确平台不提供免费试用，… → `Ternary Bonsai 27B` —— 输入与输出均定价为 **Free**（需充值门槛）、`Tev1 4B Experimental` —— 输出免费（Free），输入收取 **$0.042/1M tokens**（需充值门槛）、**平台调用限制**：官方计费文档明确平台不提供免费试用，使用前组织必须完成最…
### 360智脑（`zhinao_360`）
- 摘要：模型广场聚合模型总数增至 103 款，各模型均有明确计费标准，依然无公开免费模型层
- `free_models`：**无公开免费模型层**：平台转为聚合模式，模型列表约 86 款（含第三方模型）；自研模型 `360zhinao-pro` 定价输入 ¥2/百万 tokens、输出 ¥5/百万 tokens（以定价页为准） → **无公开免费模型层**：平台转为聚合模式，模型广场共 103 款模型（含第三方模型），均按量计费，未设立永久免费模型层（以定价页为准）

## 2026-11-15
### DeepSeek（`deepseek`）
- 摘要：新增文件解析与 OCR 计费规则，新增语音合成（TTS）与语音识别（ASR）5 折限时折扣，更新联网搜索与抓取适用范围说明。
- `promotions`：实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**网页搜… → 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲半价）：deepseek-flash 输出 8.0/4.0、缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5、缓存命中 0.30/0.15。**周边 API 计费**：搜…

## 2026-11-09
### Morph Labs（`morph_labs`）
- 摘要：初创企业扶持额度（Startup Credits）由最高 $5K 调整为最高 $1K
- `promotions`：面向 AI 编程与智能体场景优化推理延迟，兼容 OpenAI SDK；新用户首次充值送 $5（First top-up +$5 free）；另有面向初创公司的 **Startup Credits**（Up to $5K in API credits for startups）。 → 面向 AI 编程与智能体场景优化推理延迟，兼容 OpenAI SDK；新用户首次充值送 $5（First top-up +$5 free）；另有面向初创公司的 **Startup Credits**（Up to $1K in API credits for startups）。
### GitHub Copilot（`github_copilot`）
- 摘要：GitHub Copilot 移除了 Free 层固定 50 次聊天请求的表述，更新为受限的聊天与 Agent 用量（Limited chat and agent usage）并提供 Haiku 4.5、GPT-5 mini 等入门级模型访问，代码补全维持每月 2,000 次。
- `free_quota`：**长期免费层**：官方定价页 FAQ 原文 “GitHub Copilot Free users are limited to 2000 completions and 50 chat requests (including Copilot Edits)”（每月 2,000 次补全 + 50 次聊天请求） → **长期免费层**：每月 2,000 次代码补全（2,000 completions per month），受限的聊天与 Agent 用量（Limited chat and agent usage），支持访问 Haiku 4.5、GPT-5 mini 等入门级模型（entry level models）及 Copil…
- `free_models`：代码补全 —— 2,000 次/月（免费）、Copilot Chat / Edits —— 50 次/月（免费） → 代码补全 —— 2,000 次/月、Copilot Chat / Agent Mode（Haiku 4.5、GPT-5 mini 等入门级模型） —— 受限聊天与 Agent 用量（Limited chat and agent usage）、Copilot CLI —— 免费层已包含

## 2026-11-08
### Google Gemini（`google_gemini`）
- 摘要：官方限速文档新增 Gemini Omni Flash (gemini-omni-1.2-flash) 限速表，明确标注该模型在 Free 层不受支持（Not supported）。
- `free_models`：`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；**官方已不公开逐模型免费清单与数值**（2026-11-03 复核：定价页只剩 Free / Paid 两档说明，具体限额只在 AI Studio… → `Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，按速率限额滚动（RPD 太平洋时间午夜重置）；**官方已不公开逐模型免费清单与数值**（定价页只剩 Free / Paid 两档说明，具体限额只在 AI Studio 内显示），调用前以 AI …
- `tier_caveats`：**不是所有模型都有免费层**：Flash 级 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Argon`、`Gemini 3.1 Pro Preview`、Nano Banana 图像系列**无免费层**，调错模型会直接付费、**隐私代价**：免费层输入/输出数据可能… → **不是所有模型都有免费层**：Flash 级部分模型 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Argon`、`Gemini 3.1 Pro Preview`、`Gemini Omni Flash` (`gemini-omni-1.2-flash`)、Nano B…
### 月之暗面 Kimi（`moonshot_kimi`）
- 摘要：新用户认证赠送的 15 元代金券规则调整：现已支持用于 Kimi K3.1 Pro 和 Kimi K3，但不可用于高速版 Kimi K3.1 Pro Highspeed。
- `free_quota`：实名认证赠送 **15 元代金券**（官方账号与财务文档原文：“认证成功后会为您赠送 15 元代金券，可用于支持该代金券的模型（Kimi K3.1 Pro、Kimi K3 不支持使用新用户代金券，详见下方说明）”）；有效期官方未载明，以券面标注为准 → 实名认证赠送 **15 元代金券**（官方问答明确：“国内新用户注册并完成认证后获赠的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed”）；有效期官方未载明，以券面标注为准
- `free_models`：`kimi-k2.7-code`、`kimi-k2.6`（256K）—— 付费模型，**可用 15 元代金券抵扣**；官方提示将于 2026 年 10 月 31 日起停止向新注册用户开放，计划 12 月底下线、`kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型… → `kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型，**可用 15 元代金券抵扣**；不可用于高速版 `Kimi K3.1 Pro Highspeed`、`kimi-k2.7-code`、`kimi-k2.6`（256K）—— 付费模型；官方提示将于 2026…
- `tier_caveats`：送的是 **15 元代金券而非免费模型**；`kimi-k3.1-pro` 与 `kimi-k3` 官方明确**不支持使用新用户代金券**，必须充值后解锁使用、K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线、代金券有效期官方文档未载明，以券面标注为准 → 送的是 **15 元代金券而非免费模型**；可抵扣 `kimi-k3.1-pro` 与 `kimi-k3`，但**不可用于高速版 Kimi K3.1 Pro Highspeed**、K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线、代金券有效期官方文档未载明，以券面…
- `promotions`：官方原文：**“获赠的 15 元代金券不可用于体验 Kimi K3.1 Pro 和 Kimi K3，请充值后解锁使用”**；充值返券活动在官方财务文档中无记载。 → 官方问答明确：**国内新用户注册并完成认证后获赠的 15 元代金券可用于 Kimi K3.1 Pro 和 Kimi K3，不可用于高速版 Kimi K3.1 Pro Highspeed**。
- `openai_compat`：{"summary": "实名送 15 元券（1M 长上下文）", "api_key_label": "控制台申请", "api_key_url": "https://platform.kimi.com/console/api-keys", "base_url": "https://api.moonshot.cn/v… → {"summary": "实名送 15 元券（1M 长上下文，支持 K3.1 Pro）", "api_key_label": "控制台申请", "api_key_url": "https://platform.kimi.com/console/api-keys", "base_url": "https://api.m…

## 2026-11-04
### DeepSeek（`deepseek`）
- 摘要：经 DeepSeek Harness/Claude Code/Codex 的 Server 端工具调用访问的 Search/Fetch 接口，官方标注的免费期已于北京时间 2026-11-01 00:00 结束；网页搜索与抓取按次计费，每 1,000 次成功请求 5 元。
- `promotions`：实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**限时免费活动**：用户在 DeepSeek Harness/Claude Code/Codex 中使用 DeepSeek API 时通过 Server 端工具调用访问的 Search/Fetch 接口目前未计费，将于北京时间 2026 年 11 月 1 日 00:00 起按次收取调用费用（标准价格均为每 1,000 次成功请求 5 元）。 → 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**网页搜索与抓取（Search/Fetch）按次计费**：两者是独立 API，每 1,000 次成功请求 5 元；费用直接从充值余额或赠送余额扣减，优先扣赠送余额。

## 2026-11-02
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：新用户获取免费额度要求变更为必须先完成实名认证，开通后「免费额度用尽即停」默认关闭需自行开启。
- `free_quota`：大部分模型自动获得独立免费额度（通常每模型 100 万 Token），具体以权益页面显示为准；新模型上线仍会发放额度；部分模型额度下架后新用户不再获得，老用户可用至到期或耗尽 → 新用户完成实名认证并首次开通千问AI平台后，大部分模型会自动获得独立的免费额度（通常每模型 100 万 Token），具体以权益页面显示为准；新模型上线仍会发放额度；部分模型额度下架后新用户不再获得，老用户可用至到期或耗尽
- `preconditions`：注册千问AI平台账号；如提示安全保障需前往权益页面完成认证后自动发放 → 新用户需先完成实名认证才能开通千问AI平台并获得免费额度；此前已开通但未完成实名认证的用户可继续使用已有免费额度
- `tier_caveats`：**额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部… → **额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部…
### 云知声 Token Hub（`unisound_shanhai`）
- 摘要：快速入门页下线了原实名认证赠送具体 Token 资源包的说明与 U2 Flash 限时免费横幅，改版上线 U Plan 体系并提供 Free 档免费领取。
- `free_quota`：新人礼包即左栏按模型/服务发放的额度（官方快速入门文档），实名认证后自动到账、**无需审核**；有效期官方未标注，以账户内资源包为准 → 原实名认证资源包礼包明细已下线，现变更为「U Plan」订阅体系：提供 Free 档免费领取，赠送 U2-Flash、U2-Med 及 ASR、TTS、OCR 模型权益；具体额度与有效期需查阅 U Plan 订阅概要
- `free_models`：`Unisound U2`（通用）、`U2-Med`（医疗）、`U2-OCR`、`U2-OCR-Med`（医疗 OCR）、`U2 Flash`、`U2-RadiMed`（放射医疗）—— 完成实名认证即送**各 500 万 tokens**、`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语… → `U2-Flash`、`U2-Med` —— U Plan Free 档免费领取（套餐权益）、ASR（语音识别）、TTS（语音合成）、OCR（视觉理解）模型 —— U Plan Free 档免费送模型权益
- `tier_caveats`：额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U2-OCR / U2-OCR-Med / U2 Flash / U2-RadiMed 各 500 万 tokens、ASR 5 小时、TTS 5 万字、TTS-Clone / TTS-Design 各 2 万字，互不通兑、有效期… → U Plan 领取或订阅成功后，需通过「控制台 > 订阅管理 > U Plan」获取套餐专属 API Key（随套餐自动分配，每账户唯一一把）、套餐专属 Key 用于套餐额度，与按量计费 API Key 不可互换，且仅在套餐有效期内可用
- `promotions`：平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口；官方页首横幅标注 `U2 Flash` 全新上线并限时免费无限量调用（2026.09.30-2026.10.31）；弹窗标注扫码加入交流群领取 5 亿 token。 → 页面顶部横幅标注：U Plan 正式上线，Free 档免费领，套餐升级限时 5 折，低至 29.5 元/月；U2-Flash、U2-Med 超耐用，ASR、TTS、OCR 模型权益免费送。
### 小米 MiMo（`xiaomi_mimo`）
- 摘要：MiMo-V2.5-Pro 与 MiMo-V2.5 已于 2026-10-21 10:00（UTC+8）正式下线且模型名称已失效
- `tier_caveats`：**平台按量计费，语言模型没有免费层**：免费只覆盖 TTS 系列与缓存写入（均标注「限时」）；`mimo-v2.6-pro` 等主力模型按 token 计费，或改走 Token Plan 订阅（个人版 ¥39 / ¥99 / ¥329 / ¥659 每月）、**「限时免费」官方未公布截止日**，随时可能转正式计费 … → **平台按量计费，语言模型没有免费层**：免费只覆盖 TTS 系列与缓存写入（均标注「限时」）；`mimo-v2.6-pro` 等主力模型按 token 计费，或改走 Token Plan 订阅（个人版 ¥39 / ¥99 / ¥329 / ¥659 每月）、**「限时免费」官方未公布截止日**，随时可能转正式计费 …

## 2026-11-01
### Anthropic Claude（`anthropic`）
- 摘要：官方调整高级订阅体系并细化限额：新增 Ultra 计划（$200/月，含 $200 API 额度），Max 计划固定为 $100/月（含 $100 API 额度），并明确免费版同时存在每 5 小时和每周限额。
- `validity`：网页免费版额度每 5 小时滚动重置；API 测试额度以账户到账为准 → 网页免费版额度受每 5 小时与每周双重限制（Limited usage every 5 hours and every week）；API 测试额度以账户到账为准
- `promotions`：Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 从 $100/月起，含每月 $100 至 $200 的 Claude Platform API 额度；Team 计划含最高 $500/月池化 API 额度；Batch 5 折、提示缓存读低至 0.1x。 → Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 为 $100/月（含每月 $100 API 额度，5x Pro 额度）；新增 Ultra 计划 $200/月（含每月 $200 API 额度，10x Pro 周额度，认证账号无 5 小时限制）；Team 计划含最高 $500/月池化 AP…

## 2026-10-30
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：官方移除文本类累计超 7000 万 Token 描述，新增模型额度下架机制说明，欠费规则放宽为仅停止欠费服务而不再全局封锁其他服务
- `free_quota`：大部分模型自动获得独立免费额度（通常每模型 100 万 Token），文本类模型累计超 7000 万 Token；账号开通后新上线的模型亦会自动发放额度 → 大部分模型自动获得独立免费额度（通常每模型 100 万 Token），具体以权益页面显示为准；新模型上线仍会发放额度；部分模型额度下架后新用户不再获得，老用户可用至到期或耗尽
- `notes`：账户欠费时即使其他模型有剩余免费额度也无法调用；工作台额度显示存在分钟级延迟。 → 账户欠费时，只有产生欠费的服务会被停止（即使该服务仍有免费额度也无法调用），其他服务不受影响；工作台显示的免费额度数据存在分钟级延迟。

## 2026-10-26
### 云知声 Token Hub（`unisound_shanhai`）
- 摘要：视觉模型认证礼包赠送模型由 U1-OCR、U1-OCR-Med 升级为 U2-OCR、U2-OCR-Med（额度仍为各 500 万 tokens）。
- `free_models`：`Unisound U2`（通用）、`U2-Med`（医疗）、`U1-OCR`、`U1-OCR-Med`（医疗 OCR）、`U2 Flash`、`U2-RadiMed`（放射医疗）—— 完成实名认证即送**各 500 万 tokens**、`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语… → `Unisound U2`（通用）、`U2-Med`（医疗）、`U2-OCR`、`U2-OCR-Med`（医疗 OCR）、`U2 Flash`、`U2-RadiMed`（放射医疗）—— 完成实名认证即送**各 500 万 tokens**、`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语…
- `tier_caveats`：额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U1-OCR / U1-OCR-Med / U2 Flash / U2-RadiMed 各 500 万 tokens、ASR 5 小时、TTS 5 万字、TTS-Clone / TTS-Design 各 2 万字，互不通兑、有效期… → 额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U2-OCR / U2-OCR-Med / U2 Flash / U2-RadiMed 各 500 万 tokens、ASR 5 小时、TTS 5 万字、TTS-Clone / TTS-Design 各 2 万字，互不通兑、有效期…

## 2026-10-24
### 月之暗面 Kimi（`moonshot_kimi`）
- 摘要：新上线 Kimi K3.1 Pro 且明确与 K3 均不支持使用新用户 15 元代金券；公布 K2 系列模型将于 2026 年 10 月 31 日起停止向新用户开放并计划 12 月底下线
- `free_quota`：实名认证赠送 **15 元代金券**（官方账号与支付文档原文：“认证成功后会为您赠送 15 元代金券，可用于支持该代金券的模型”）；有效期官方未载明，以券面标注为准 → 实名认证赠送 **15 元代金券**（官方账号与财务文档原文：“认证成功后会为您赠送 15 元代金券，可用于支持该代金券的模型（Kimi K3.1 Pro、Kimi K3 不支持使用新用户代金券，详见下方说明）”）；有效期官方未载明，以券面标注为准
- `free_models`：`kimi-k2.7-code`（含 highspeed 版）、`kimi-k2.6`（256K）—— 付费模型，**可用 15 元代金券抵扣**、`kimi-k3`（2.8 万亿参数、原生视觉理解、上下文 1,048,576 tokens；输入 ¥20/输出 ¥100 每百万、缓存命中 ¥2）—— 付费，且官方原文… → `kimi-k2.7-code`、`kimi-k2.6`（256K）—— 付费模型，**可用 15 元代金券抵扣**；官方提示将于 2026 年 10 月 31 日起停止向新注册用户开放，计划 12 月底下线、`kimi-k3.1-pro`、`kimi-k3`（1,048,576 tokens 上下文）—— 付费模型…
- `tier_caveats`：送的是 **15 元代金券而非免费模型**；`kimi-k3` 官方明确**不支持新用户代金券**，必须充值才能用、代金券有效期官方文档未载明，以券面标注为准；旧 moonshot-v1 全系列、kimi-k2.5 已下线 → 送的是 **15 元代金券而非免费模型**；`kimi-k3.1-pro` 与 `kimi-k3` 官方明确**不支持使用新用户代金券**，必须充值后解锁使用、K2 系列模型将于 2026 年 10 月 31 日起停止向新注册用户开放，并计划于 12 月底下线、代金券有效期官方文档未载明，以券面标注为准
- `promotions`：官方原文：**“Kimi K3 不支持使用新用户代金券”**，需充值后解锁；充值返券活动在官方财务文档中无记载。 → 官方原文：**“获赠的 15 元代金券不可用于体验 Kimi K3.1 Pro 和 Kimi K3，请充值后解锁使用”**；充值返券活动在官方财务文档中无记载。

## 2026-10-21
### Cloudflare Workers AI（`cloudflare_workers_ai`）
- 摘要：付费前沿模型名单新增 @cf/deepseek-ai/deepseek-v4.1-flash-1017，该模型不享受免费额度，需付费订阅或预付额度才能访问
- `free_models`：目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-7… → 目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-7…
- `tier_caveats`：免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid、kimi-k2.6/k2.7-code、glm-5.2/5.3/5.3-flash、d… → 免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid、kimi-k2.6/k2.7-code、glm-5.2/5.3/5.3-flash、d…

## 2026-10-20
### Together AI（`together_ai`）
- 摘要：Muse Spark Open 限时免费活动已结束，恢复为正常收费模型（输入 $1.25/1M tokens，输出 $4.25/1M tokens）
- `free_models`：`Ternary Bonsai 27B` —— 输入与输出均定价为 **$0.00/1M tokens**（需充值门槛）、`Muse Spark Open (Free for limited time)` —— **限时免费活动**，输入与输出均定价为 **$0.00**（活动有效期至 2026/10/18；需充值门… → `Ternary Bonsai 27B` —— 输入与输出均定价为 **$0.00/1M tokens**（需充值门槛）、`Tev1 4B Experimental` —— 输出免费（Free），输入收取 **$0.04/1M tokens**（需充值门槛）、**平台调用限制**：官方计费文档明确平台不提供免费试用，…
- `promotions`：限时活动：Muse Spark Open (Free for limited time) 提供 $0.00 输入/输出优惠，有效期至 2026 年 10 月 18 日（Promotion valid until 10/18/2026）。 → 无
### InceptionLabs（`inception_labs`）
- 摘要：官方主推模型升级为 Mercury 3（文档快速入门已切为 mercury-3），并上线 launch 50% 折扣定价，涵盖 Mercury 3、Mercury Voice 与 Mercury Decide。
- `free_models`：`mercury-2.5`（diffusion-based LLM，官方文档唯一具名的免费调用模型）；另含 Mercury Voice、Mercury Router、付费定价：Mercury 2.5 输入 $0.20 / 百万 tokens、输出 $0.75 / 百万 tokens；Mercury Voice 输入 … → `mercury-3` —— 官方文档 Quick Start 具名调用的最新 diffusion LLM 模型，共享新用户 **1 亿 free tokens**、`Mercury Voice`、`Mercury Decide` —— 官方产品线模型（超出免费额度后适用 Launch 50% 优惠价：Mercury…
- `tier_caveats`：1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量、免费额度对应 Mercury 系列模型；超出后按量计费（Mercury 2.5 输入 $0.20 / 输出 $0.75 每百万 tokens），需到 Billing 添加付款方式 → 1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量、免费额度对应 Mercury 系列模型；超出后需到 Billing 添加付款方式按量计费（Mercury 3 上线 50% 折扣价：输入 $0.10 / 输出 $0.35 每百万 tokens）
- `promotions`：无其他活动记载。 → Mercury 3 上线促销（50% off at launch），Mercury 3、Mercury Voice、Mercury Decide 提供半价定价优惠。
- `openai_compat`：{"summary": "新号 1 亿 free tokens，免信用卡", "api_key_label": "Dashboard 申请", "api_key_url": "https://platform.inceptionlabs.ai/dashboard/api-keys", "base_url": "htt… → {"summary": "新号 1 亿 free tokens，免信用卡", "api_key_label": "Dashboard 申请", "api_key_url": "https://platform.inceptionlabs.ai/dashboard/api-keys", "base_url": "htt…
### Mancer（`mancer`）
- 摘要：更正免费模型范围：官方模型列表中仅 MythoLite 标注为 FREE（上下文 2560、输出上限 150），MythoMax 及 Magnum 72B 均为付费模型；且官方说明账户积分负额度下仍可使用免费模型。
- `free_models`：官方模型页标注 **FREE** 的模型（如 `MythoLite`，及 MythoMax、Magnum 72B v4 等角色扮演向模型）—— **0 元免费调用**（清单以 mancer.tech/models 页面 FREE 标签为准）、付费另有 DeepSeek V4 Flash 284B、GLM 4.7 35… → `MythoLite` (LLaMA 2 13B) —— **0 元免费调用**（上下文 2560 tokens，单次输出上限 150 tokens）、其余模型按 Token 计费 —— 包括 `MythoMax`、`Magnum 72B v4`、`Qwen3.8 27B`、`DeepSeek V4 Flash`、`…
- `tier_caveats`：只有模型页标 **FREE** 的角色扮演向模型 0 元（如 MythoLite 等），其余模型按 token 计费；FREE 清单随页面调整、免费模型同样限速，具体 RPM 以模型页标注为准 → 当前模型列表中仅 `MythoLite` 标注为 **FREE**，其余角色扮演及通用模型（如 MythoMax、Magnum 72B 等）均需消耗积分计费、若退款导致账户积分变为负数，官方明确仍可继续调用免费模型
### 科大讯飞星火（`iflytek_spark`）
- 摘要：星火API新增 Spark-X2.5-1.7B 免费及 Spark-X2.5-4B 限时免费领取，均支持在产品页免费领取。
- `free_quota`：**无独立注册赠金**；唯一免费项为星火 Lite（额度需在星火产品页领取，规则以领取页为准）；进阶版本无公开赠送额度记载 → **无独立注册赠金**；Spark-X2.5-1.7B 标明“免费”，Spark-X2.5-4B 标明“限时免费”，Spark Lite 等模型在产品页支持“免费领取”
- `free_models`：**星火 Lite** —— 官方 HTTP 调用文档原文“具有更高的响应速度，**支持免费使用**”，免费额度在星火产品页领取（QPS/限速以领取页规则为准）、付费版本：Pro、Pro-128K、Max、Max-32K、**4.0 Ultra**（已升级至 X1.5 快思考模式），另有深度推理 **X2** 产品线… → **Spark-X2.5-1.7B** —— 官方定价标明“免费”，1.7B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”、**Spark-X2.5-4B** —— 官方定价标明“限时免费”，4B级端侧通用语言Dense模型（1M上下文），需在产品页点击“免费领取”、**Spark Lite*…
- `tier_caveats`：免费的只有**星火 Lite 一个模型**，且额度**必须先到星火产品页手动领取**（不是注册自动到账）；QPS / 限速以领取页规则为准、进阶版本（Pro/Max/4.0 Ultra 等）无公开免费额度 → 免费额度需在产品页手动点击“免费领取”后使用，非注册自动到账、Spark-X2.5-4B 标注为“限时免费”，存在活动到期转收费风险、旗舰模型 Spark-X2.5、Spark X2 及 Spark-X2-Flash 为付费调用
### NVIDIA NIM（`nvidia_nim`）
- 摘要：官网首页代表性免费模型更新，展示了 Nemotron 3.5 Super VL、Nemotron 3.5 Lightning、DeepSeek V4.1 Flash 等最新模型。
- `free_models`：API 目录代表模型 `nvidia/nemotron-3-ultra-550b-a55b`、`nemotron-3.5-lightning-30b`、`nemotron-3-super-120b`、`deepseek-v4-pro/flash`、`kimi-k3`、`gpt-oss-120b/20b`、`glm-5… → 官网首页代表模型 `nvidia/nemotron-3-ultra-550b-a55b`、`nvidia/nemotron-3.5-super-vl-120b-a12b`、`nvidia/nemotron-3.5-lightning-30b-a3b`、`deepseek-ai/deepseek-v4.1-flash`…

## 2026-10-18
### DeepSeek（`deepseek`）
- 摘要：deepseek-flash 底层版本更新为 DeepSeek-V4.1-Flash-1017；DeepSeek Harness/Claude Code/Codex 中访问 Search/Fetch 接口目前未计费，明确将于 2026 年 11 月 1 日起开始收费
- `free_models`：**无免费模型层**，全量模型按量计费：`deepseek-flash`（DeepSeek-V4.1-Flash，支持图像理解与思考模式）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813）；上下文 1M（最大输出 384K）、峰谷定价（元/百万 tokens，高峰为工作日 9:00–12… → **无免费模型层**，全量模型按量计费：`deepseek-flash`（DeepSeek-V4.1-Flash-1017，支持图像理解与思考模式）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813）；上下文 1M（最大输出 384K）、峰谷定价（元/百万 tokens，高峰为工作日 9:…
- `promotions`：实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**限时活… → 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**限时免…
### Together AI（`together_ai`）
- 摘要：官方定价页新增 Muse Spark Open 限时免费活动（输入/输出均为 $0.00，有效期至 2026 年 10 月 18 日），但调用仍受平台最低 $15 充值门槛约束。
- `free_models`：**无免费试用，但存在 $0 / 输出免费定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens；Tev1 4B Experimental 输出免费（Free），输入收取 $0.04/1M tokens。调用前平台访问仍需首次最低 $15 充值；其余模型均需充… → `Ternary Bonsai 27B` —— 输入与输出均定价为 **$0.00/1M tokens**（需充值门槛）、`Muse Spark Open (Free for limited time)` —— **限时免费活动**，输入与输出均定价为 **$0.00**（活动有效期至 2026/10/18；需充值门…
- `promotions`：Serverless 按量计费 + 专用 GPU 集群；支持 OpenAI SDK 兼容调用。 → 限时活动：Muse Spark Open (Free for limited time) 提供 $0.00 输入/输出优惠，有效期至 2026 年 10 月 18 日（Promotion valid until 10/18/2026）。

## 2026-10-17
### xAI Grok（`xai_grok`）
- 摘要：新增最新旗舰模型 grok-4.7 及 grok-build-0.1，API 全线模型依然需充值使用，无免费层
- `free_models`：**API 无免费模型层**：`grok-4.6`（编码模型 Grok Build）、grok-4.5、grok-4.3、grok-4.20 系列（reasoning / non-reasoning / multi-agent，上下文最高 1M）均需充值；旧 `grok-2`/`grok-beta` 已退役 → **API 无免费模型层**：最新旗舰 `grok-4.7`（支持 Grok Build 智能体编码）、`grok-build-0.1`、`grok-4.6`、`grok-4.5`、`grok-4.3`、`grok-4.20` 系列（上下文最高 1M）均按 Token 计费需充值；旧 `grok-2`/`grok-b…
### DeepSeek（`deepseek`）
- 摘要：新增网页搜索与抓取（Search & Fetch）API 定价，并上线 Claude Code 与 Codex 网页搜索两周限时免费活动
- `promotions`：实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。 → 实行**峰谷定价**（元/百万 tokens，高峰为工作日 9:00–12:00、14:00–18:00，空闲时段半价）：deepseek-flash 输出 8.0（高峰）/4.0（空闲），缓存命中 0.04/0.02；deepseek-v4-pro 输出 27.0/13.5，缓存命中 0.30/0.15。**限时活…
### Hugging Face（`huggingface`）
- 摘要：Hugging Face 取消了免费用户每月 $0.10 的 Inference Providers 免费额度，免费用户需充值或升级 PRO 才能使用 API。
- `free_quota`：Inference Providers 免费用户**每月 $0.10** 额度（官方定价文档原文，标注 “subject to change”），注册生成 Access Token 即可、免信用卡；PRO 会员 **$9/月**含每月 **$2** 通用推理额度 → 免费用户**无免费额度**（已取消原每月 $0.10 免费试用额度），需购买额度或升级为 PRO 用户；PRO 会员 **$9/月**含每月 **$2** 通用推理额度
- `validity`：免费额度**按月发放** → PRO 会员额度**按月发放**；免费用户无额度
- `free_models`：经 18 家 provider（Cerebras/Together/Fireworks/Groq/Novita 等）路由的开源模型：`openai/gpt-oss-120b`、`deepseek-ai/DeepSeek-V3/R1`、`FLUX.1-dev` 等 —— 共享免费用户 **$0.10/月** 额度（原 … → 无免费模型 —— 官方已取消 Free Users 的每月免费额度，调用 Inference Providers 需充值或开通 PRO
- `tier_caveats`：免费用户每月仅 **$0.10** 推理额度（官方标注 “subject to change”），只够极低频测试，不是长期主力额度、原 Serverless 社区免费集群 2025 年 7 月起已改为 hf-inference provider 且主要提供 CPU 推理；PRO $9/月也只含 $2 额度 → 官方已正式取消免费用户的每月 $0.10 额度，未付费免费账号无法免费调用 Inference Providers API、PRO 用户每月含 $2 通用额度，可用于 Inference Providers、Inference Endpoints、Spaces 硬件等
### OpenRouter（`openrouter`）
- 摘要：官方定价 FAQ 明确免费模型数量为 25+ 款（4 家供应商），并补充失败请求同样计入每日额度上限、账户负余额会阻断免费模型调用等规则。
- `free_models`：**`:free` 后缀模型**（实时目录约 16 个）—— **限速 20 RPM**；每日请求上限 **50 次**（累计购买不足 10 credits）或 **1,000 次**（购满 10 credits），官方 limits 文档常量 FREE_MODEL_RATE_LIMIT_RPM=20 / FREE_… → **`:free` 后缀模型**（官方标称 25+ 款免费模型，4 家免费提供商）—— **限速 20 RPM**；每日请求上限 **50 次**（未购满 $10）或 **1,000 次**（账户累计购买至少 $10 credits），失败请求同样计入每日上限、当前 :free 实例：`google/gemma-4-…
- `tier_caveats`：**只有带 `:free` 后缀的模型免费**，同名付费模型照常扣费；免费实例约 16 个且随上游厂商变动（旧 llama-3.3-70b / gemma-2 / deepseek-r1 等 :free ID 已下架）、限速 20 RPM；每日 50 次（累计充值不足 $10）或 1,000 次（购满 $10 cre… → **只有带 `:free` 后缀的模型免费**，同名付费模型照常扣费；官方提供 25+ 款免费模型，随上游变动、限速 20 RPM；每日 50 次（未购满 $10）或 1,000 次（购满 $10 credits 后），**失败请求同样计入每日上限**、若账户存在负余额（negative balance），将封锁免费…
### Fireworks AI（`fireworks_ai`）
- 摘要：Muse Glimmer 30B SFT 限时免费微调活动的截止日期从 10/31 延长至 11/30。
- `free_quota`：官方已下线新号 $1 免费额度表述，全面转向预付费充值（需绑定支付方式购买点数）；当前仅存限时免费项目：Muse Glimmer 30B SFT 微调截至 10/31 完全免费且免绑定信用卡 → 官方已下线新号 $1 免费额度表述，全面转向预付费充值（需绑定支付方式购买点数）；当前仅存限时免费项目：Muse Glimmer 30B SFT 微调截至 11/30 完全免费且免绑定信用卡
- `validity`：限时活动至 10/31 截止 → 限时活动至 11/30 截止
- `free_models`：`Muse Glimmer 30B` —— SFT 监督微调限时免费，支持 UI 与 Serverless Training API（至 10/31 截止，无需信用卡） → `Muse Glimmer 30B` —— SFT 监督微调限时免费，支持 UI 与 Serverless Training API（至 11/30 截止，无需信用卡）
- `tier_caveats`：原新用户 $1 试用额度已取消，常规 Serverless 推理需添加支付方式充值购买积分（pre-paid）后方可调用、免费微调活动仅限 Muse Glimmer 30B SFT，且截至 10/31 → 原新用户 $1 试用额度已取消，常规 Serverless 推理需添加支付方式充值购买积分（pre-paid）后方可调用、免费微调活动仅限 Muse Glimmer 30B SFT，且截至 11/30
- `promotions`：Muse Glimmer 30B SFT 限时免费（至 10/31，免信用卡）；Batch 批处理推理按 Serverless 定价的 5 折计费（50% of serverless pricing）。 → Muse Glimmer 30B SFT 限时免费（至 11/30，免信用卡）；Batch 批处理推理按 Serverless 定价的 5 折计费（50% of serverless pricing）。

## 2026-10-14
### Google Gemini（`google_gemini`）
- 摘要：Google 上线新旗舰推理模型 Gemini 4 Argon，官方明确注明其不适用于免费层级
- `free_models`：`Gemini 3.8 / 3.7 / 3.6 Flash`、Gemini 3.5 Flash/Flash-Lite、Gemini 3.1 Flash-Lite、Gemini 3 Flash Preview、`Gemini 2.5 Pro/Flash/Flash-Lite`、`Gemma 4`、Gemini Embe… → `Gemini 3.8 / 3.7 / 3.6 Flash`、Gemini 3.5 Flash/Flash-Lite、Gemini 3.1 Flash-Lite、Gemini 3 Flash Preview、`Gemini 2.5 Pro/Flash/Flash-Lite`、`Gemma 4`、Gemini Embe…
- `tier_caveats`：**不是所有模型都有免费层**：3.x Flash / Gemma 4 / Embedding 系列可用；`Gemini 3.1 Pro Preview`、Nano Banana 图像系列**无免费层**，调错模型会直接付费、**隐私代价**：免费层输入/输出数据可能被用于改进 Google 产品；敏感数据不要走免费… → **不是所有模型都有免费层**：3.x Flash / Gemma 4 / Embedding 系列可用；`Gemini 4 Argon`、`Gemini 3.1 Pro Preview`、Nano Banana 图像系列**无免费层**，调错模型会直接付费、**隐私代价**：免费层输入/输出数据可能被用于改进 Go…
### MiniMax（`minimax`）
- 摘要：订阅体系由 Token Plan 更新为 M Plan（Go/Explore/Build 档位）；上线 M3.1 Flash Preview 文本模型并发布 M2.5/M2.7 系列模型下线通知；Free 档不支持 API Key 接入，无免费 API 额度。
- `free_models`：**无免费模型层**：当前旗舰 `MiniMax-M3`（官方原文：全新 MSA 注意力架构、1M 上下文、原生多模态 Coding/Agentic 模型）、`MiniMax-M2.7`/M2.7-highspeed，以及视频 `H3`、`speech-2.8`、`music-3.0` 均为付费（Token Plan… → **无免费 API 模型层**：Free 档不支持 API Key 接入（仅限 MiniMax Code 客户端与网页端有限可用 `M3.1 Flash Preview` 及图像声音模型）、**API 付费与下线动态**：API 调用需订阅 M Plan（Go/Explore/Build）或购买积分包，支持文本模型 …
- `promotions`：**Token Plan 订阅**（官方定价文档）：Plus ¥49/月、Max ¥119/月、Ultra ¥469/月，覆盖 M3/M2.7/图像/语音（Max/Ultra 支持 Hailuo2.3 视频生成，H3 视频、音色设计等特殊模型除外）；预付积分包固定为入门版 ¥30（4,489 积分）、进阶版 ¥150… → **M Plan 订阅**：个人 AI 订阅方案，提供 Go（年付 ¥490/年）、Explore（Go 的 3 倍用量，年付 ¥1,190/年）、Build（Go 的 12 倍用量，年付 ¥4,690/年），支持通过 API Key 接入编程与 Agent 工具；**积分包**：入门版 ¥30（4,489 积分）、…
- `openai_compat`：{"summary": "新用户 Token Plan 订阅/体验", "api_key_label": "控制台申请", "api_key_url": "https://platform.minimax.cn/console/access?tab=api-keys", "base_url": "https://ap… → {"summary": "M Plan 订阅或积分包通过 API Key 接入", "api_key_label": "控制台申请", "api_key_url": "https://platform.minimax.cn/console/access?tab=api-keys", "base_url": "http…
### Fireworks AI（`fireworks_ai`）
- 摘要：官方页面移除了新账号 $1 免费额度并转为预付费充值模式，同时新增 Muse Glimmer 30B SFT 限时免信用卡免费训练活动
- `free_quota`：新账号送 **$1 免费额度**（官方定价页原文 “Get started with $1 in free credits.”），邮箱注册自助开通，用完即止 → 官方已下线新号 $1 免费额度表述，全面转向预付费充值（需绑定支付方式购买点数）；当前仅存限时免费项目：Muse Glimmer 30B SFT 微调截至 10/31 完全免费且免绑定信用卡
- `validity`：用完即止 → 限时活动至 10/31 截止
- `free_models`：serverless 模型可用 $1 赠金抵扣：`Kimi K3`（$3/$15）、Kimi K2.7 Code、`DeepSeek V4 Pro 0813`（$1.32/$3.96）、`DeepSeek V4 Flash 0731`（$0.22/$0.66）、Qwen 3.8 Max / 3.7 Plus 等 → `Muse Glimmer 30B` —— SFT 监督微调限时免费，支持 UI 与 Serverless Training API（至 10/31 截止，无需信用卡）
- `tier_caveats`：**$1 额度极小**，只够几十次测试调用，用完即止、不重置、现行 serverless 价目已无 Llama 聊天模型单列（未列名模型按尺寸档位计费） → 原新用户 $1 试用额度已取消，常规 Serverless 推理需添加支付方式充值购买积分（pre-paid）后方可调用、免费微调活动仅限 Muse Glimmer 30B SFT，且截至 10/31
- `preconditions`：邮箱注册即可自助开通（self-serve） → 参与限时微调无需信用卡（No credit card required）；常规推理需要绑定支付方式购买积分
- `promotions`：Batch 5 折；支持 Function Calling 与 JSON Schema 结构化输出。 → Muse Glimmer 30B SFT 限时免费（至 10/31，免信用卡）；Batch 批处理推理按 Serverless 定价的 5 折计费（50% of serverless pricing）。

## 2026-10-13
### Cursor（`cursor_ide`）
- 摘要：定价体系全面调整，免费层包含有限智能体与 Grok 聊天/Imagine 用量且额度每周重置，付费档改为 Plus ($8/月) 至 Ultra ($200/月)
- `free_quota`：**Hobby 档长期免费**：官方定价页原文 “Free … ✓ No credit card required ✓ Limited Agent requests ✓ Access to Composer”——免信用卡、Agent 请求受限、可用 Composer；**具体条数定价页未公布** → **免费层长期免费**：官方定价显示 $0/月，包含有限 AI 用量（智能体请求次数有限、聊天请求次数有限；Grok 聊天、图像生成 Imagine 与 Grok 构建有限）；用量池额度每周重置
- `validity`：免费档不限时；Pro $20/月 起为「Extended limits on Agent」的付费升级 → 免费档不限时，用量每周重置；付费升级档位调整为 Plus ($8/月)、高级版 ($30/月)、Super ($100/月)、Ultra ($200/月)
- `free_models`：Agent —— Hobby 档限量请求（Limited Agent requests）、Composer —— 免费档即可访问 → Cursor 智能体 —— 免费档请求次数有限、Grok 聊天 —— 免费档请求次数有限、Grok 图像生成 (Imagine) —— 免费档用量有限、Grok 构建 —— 免费档用量有限
- `promotions`：Pro / Pro+ / Ultra 分档；Grok 等模型按档解锁 → 套餐重构为 Plus ($8/月)、高级版 ($30/月)、Super ($100/月)、Ultra ($200/月)；高级版及以上方提供云端智能体与按 API 标价的第三方模型
### DMXAPI（`dmxapi`）
- 摘要：价格表显示小米 MiMO 系列 3 款 TTS 及音色模型当前限时免费（固定价格 ￥0/次），另有万相/Tripo 等异步结果获取接口免费，其余 500+ 模型仍为按量计费。
- `free_models`：**无公开免费模型层**：第三方聚合转发，模型清单随上游更新，当前文档列出 GPT-5.x、Claude 4.5、Gemini 3、DeepSeek 等系列（以文档站模型列表为准） → `mimo-v2.5-tts` —— 小米精品音色 TTS，限时免费（固定价格 ￥0 / 次，上下文 8k）、`mimo-v2.5-tts-voiceclone` —— 小米音色克隆，限时免费（固定价格 ￥0 / 次，上下文 8k）、`mimo-v2.5-tts-voicedesign` —— 小米音色设计，限时免费…

## 2026-10-12
### SiliconFlow 硅基流动（`siliconflow`）
- 摘要：定价页新增 0 元对话模型 Xing4.0-29B 与 bge-large 系列向量模型，并明确语音仅 ASR/GSR 与 SenseVoiceSmall 免费（TTS 合成收费）
- `free_models`：文本 `PaddleOCR-VL-1.5`、`Hunyuan-MT-7B` —— 定价页标注「免费」，**0 元调用**（限速以官方文档为准）、向量 `bge-m3`、重排 `bge-reranker-v2-m3` —— **0 元免费**、图像 `Kolors`、语音 ASR/TTS 系列 —— **0 元免费**… → 对话 `Xing4.0-29B`、`PaddleOCR-VL-1.5`、`Hunyuan-MT-7B` —— 定价页标注「免费」，**0 元调用**、向量 `bge-m3`、`bge-large-zh-v1.5`、`bge-large-en-v1.5` 与重排 `bge-reranker-v2-m3` —— **0 …
- `tier_caveats`：**0 元只覆盖小模型 / 向量 / 重排 / 画图 / 语音**（PaddleOCR-VL、Hunyuan-MT、bge、Kolors 等）；DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，只能用 14 元代金券抵扣、免费模型清单随定价页「免费」标签调整，接入前以 pricing 页… → **0 元只覆盖指定开源模型 / 向量 / 重排 / 画图 / 识别语音**（Xing4.0-29B、PaddleOCR-VL、Hunyuan-MT、bge 系列、Kolors、SenseVoice 等）；DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，需使用 14 元代金券抵扣、免费…
- `openai_compat`：{"summary": "众多 0 元模型 + 注册送 14 元券", "api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn… → {"summary": "众多 0 元模型 + 注册送 14 元券", "api_key_label": "控制台申请", "api_key_url": "https://cloud.siliconflow.cn/account/ak", "base_url": "https://api.siliconflow.cn…
### Nebius（`nebius`）
- 摘要：官网移除了旧按需单价及 2026 年远期生效价标注，GPU 云按需价格调整为 B300 $9.50/h、B200 $8.50/h、H200 $5.40/h 等
- `free_models`：**无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云按需 B300 $7.85/h、B200 $7.15/h、H200 $4.50/h 等，… → **无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云按需 B300 $9.50/h、B200 $8.50/h、H200 $5.40/h、H1…

## 2026-10-11
### Qoder（`qoder`）
- 摘要：Qwen3.8-Flash 限免活动已延长超过 9 月 30 日，具体截止日期改为待公布
- `free_models`：基础模型 —— Free 方案长期可用，消息条数受限（Free 列还含有限补全/NES 与 BYOK）、高级（premium）模型 —— 每日领 100 Credits（2026-09-18 起，官方未公布截止）+ Pro 试用 300 Credits 抵扣、限时免费活动 —— `Qwen3.8-Flash` 限免*… → 基础模型 —— Free 方案长期可用，消息条数受限（Free 列还含有限补全/NES 与 BYOK）、高级（premium）模型 —— 每日领 100 Credits（2026-09-18 起，官方未公布截止）+ Pro 试用 300 Credits 抵扣、限时免费活动 —— `Qwen3.8-Flash` 限免已…
### 文心快码 Comate（`comate`）
- 摘要：个人标准版首次赠送额度由「¥10 智能体请求券」调整为「7 天有效期 5000 积分」
- `free_quota`：**个人标准版单价免费**：官方定价文档原文「智能补全 免费」+ 模型额度「赠智能体请求券¥10（首次）」；付费档额度耗尽后可自动切换「免费Auto-Free模式」（专业版 150k tokens/h、旗舰版 500k tokens/h） → **个人标准版单价免费**：官方定价文档原文「智能补全 免费」+ 模型额度「赠7天有效期5000积分（首次）」；付费档额度耗尽后可自动切换「免费Auto-Free模式」（专业版 150k tokens/h、旗舰版 500k tokens/h）
- `validity`：智能补全长期免费；¥10 智能体请求券为首次赠送，按订阅周期刷新、不可提前预支 → 智能补全长期免费；首次赠送的 5000 积分有效期为 7 天
- `free_models`：智能补全 —— 个人标准版免费不限次、智能体请求 —— 首次赠 ¥10 请求券；Auto-Free 模式在额度用尽后兜底（限付费档） → 智能补全 —— 个人标准版免费不限次、模型额度 —— 首次赠 5000 积分（7天有效期）；Auto-Free 模式在额度用尽后兜底（限付费档）
### Zed（`zed`）
- 摘要：Pro 14 天免费试用包含的托管模型由 GPT-5.6 Luna 调整为 GPT-6 Luna
- `validity`：免费档不限时；Pro 试用为 14 天或 $5 GPT-5.6 Luna 用量耗尽即止（“The trial ends when you use the $5 balance or 14 days pass”） → 免费档不限时；Pro 试用为 14 天或 $5 GPT-6 Luna 用量耗尽即止（“The trial ends when you use the $5 balance or 14 days pass”）
- `notes`：「Free forever」指标题档定价长期 $0，非全部 AI 功能免费；试用条款里的 GPT-5.6 Luna 为当前托管模型名 → 「Free forever」指标题档定价长期 $0，非全部 AI 功能免费；试用条款里的 GPT-6 Luna 为当前托管模型名
### 百度智能云千帆（`baidu_qianfan`）
- 摘要：纠正 17 个免费模型的具体清单（实为 ERNIE 4.5 系列、DeepSeek、Kimi-K2、Qwen3 等，非 ERNIE 5.0/5.1），并补充仅支持在线推理、不支持批量推理的限制条件。
- `free_models`：**17 个模型**（含 `ERNIE 5.1`、`ERNIE 5.0`、`ERNIE X1.1`、`ERNIE 4.5-Turbo` 等）—— 新用户**每个模型赠送 100 万 tokens，有效期 3 个月**、旧 ERNIE-Speed/Lite/Tiny 永久免费模型**已下架**，平台当前无永久免费模型 → **17 个指定预置模型**（含 `ERNIE-4.5-Turbo` 系列、`ERNIE-X1-Turbo-32K`、`DeepSeek-R1/V3/V3.1`、`Kimi-K2-Instruct`、`Qwen3/Qwen3-Coder`、`bge-large` 等） —— 首次开通自动发放，**每个模型赠送 100…
- `tier_caveats`：**17 个模型各 100 万 tokens / 3 个月**，额度按模型独立计算；另送的 20 元代金券只有 **1 个月**有效期、旧 ERNIE-Speed / Lite / Tiny **永久免费模型已下架**，平台当前无永久免费层，额度用尽需开通付费 → **17 个模型各 100 万 tokens / 3 个月**，额度按模型独立计算；仅支持抵扣预置模型服务在线推理，不支持批量推理、旧 ERNIE-Speed / Lite / Tiny **永久免费模型已下架**，平台当前无永久免费层，额度用尽需开通付费
- `openai_compat`：{"summary": "17 个模型各 100 万 / 3 个月", "api_key_label": "控制台申请", "api_key_url": "https://console.bce.baidu.com/qianfan/overview", "base_url": "https://qianfan.bai… → {"summary": "17 个模型各 100 万 / 3 个月", "api_key_label": "控制台申请", "api_key_url": "https://console.bce.baidu.com/qianfan/overview", "base_url": "https://qianfan.bai…
### 腾讯混元（`tencent_hunyuan`）
- 摘要：免费额度范围不仅限于 Hunyuan-a13b，而是包含 Hunyuan-a13b、Hunyuan-role-latest、多模态视觉与翻译等 8 款模型共享 100 万 tokens，且嵌入模型独享 100 万 tokens；接口默认 5 并发且耗尽不自动转后付费。
- `free_quota`：**无额外注册赠金**；免费资源即左栏两款模型的 tokens（官方免费额度文档 /document/product/1729/97731） → 首次开通免费赠送生文/多模态 **共 100 万 tokens**（8 款模型共享消耗）+ 文本嵌入模型 **100 万 tokens**，有效期均 **1 年**；默认资源包耗尽后不自动转入后付费
- `free_models`：`Hunyuan-a13b`（共享版）—— 首次开通赠送 **100 万 tokens，有效期 1 年**、文本嵌入模型 —— 赠送 **100 万 tokens，有效期 1 年**、付费旗舰：混元 `Hy4` 预览版（2026-08-28 发布）、`Hy-MT2-Pro`（翻译）、`Hy-Role-Latest`（… → `Hunyuan-a13b` / `Hunyuan-role-latest` / `Hunyuan-translation` / `Hunyuan-translation-lite` / `Tencent HY Vision 1.5 Instruct` / `Hunyuan-turbos-vision` / `Hun…
- `tier_caveats`：**只有两款模型免费**：Hunyuan-a13b 共享版、文本嵌入模型各 100 万 tokens、有效期 1 年；旗舰 Hy4、Hy-Image、角色扮演等按 token 后付费、旧 Hunyuan-Lite / Standard 已下线——流传的「Hunyuan-lite 完全免费」已失效 → 免费额度分两类：8 款生文/视觉/翻译模型**合并共享** 100 万 tokens，以及 `Hunyuan-embedding` 独立 100 万 tokens，有效期均为 1 年、默认情况下，免费资源包耗尽或到期后**不会自动转入后付费**，未主动开通后付费将报错中断、混元生文接口默认限制 **5 个并发**，由…
- `notes`：免费额度限 a13b 共享版与嵌入模型；旗舰 Hy4 等按 token 后付费。 → 赠送额度包含 a13b、角色扮演、翻译和视觉等多款模型（共享 100 万）以及 embedding（独立 100 万）；默认不自动转后付费。

## 2026-10-10
### Anthropic Claude（`anthropic`）
- 摘要：Claude Max 订阅新增每月 $100 至 $200 API 额度，Team 订阅新增最高 $500/月共享 API 额度。
- `promotions`：Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 从 $100/月起；Batch 5 折、提示缓存读低至 0.1x。 → Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 从 $100/月起，含每月 $100 至 $200 的 Claude Platform API 额度；Team 计划含最高 $500/月池化 API 额度；Batch 5 折、提示缓存读低至 0.1x。
### Together AI（`together_ai`）
- 摘要：平台使用门槛调整：组织首次充值最低金额由 $5 提升至 $15（后续充值最低 $5）；仍然没有免费试用赠额。
- `free_quota`：**无免费试用 / 无赠送**：官方计费文档原文 “Together AI does not currently offer free trials. Access to the Together platform requires a minimum $5 credit purchase.”——$5 是最低充值额而… → **无免费试用 / 无赠送**：官方计费文档原文 “Together AI does not currently offer free trials. Access to the Together platform requires a minimum $15 credit purchase.”——首次充值最低额为 …
- `free_models`：**无免费试用，但存在 $0 / 输出免费定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens；Tev1 4B Experimental 输出免费（Free），输入收取 $0.04/1M tokens。调用前平台访问仍需最低 $5 充值；其余模型均需充值后按… → **无免费试用，但存在 $0 / 输出免费定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens；Tev1 4B Experimental 输出免费（Free），输入收取 $0.04/1M tokens。调用前平台访问仍需首次最低 $15 充值；其余模型均需充…
- `preconditions`：注册账号并至少充值 $5 → 注册账号并完成组织首次最低 $15 充值（后续充值最低 $5）
### 云知声 Token Hub（`unisound_shanhai`）
- 摘要：官方页首活动更新为 U2 Flash 限时免费无限量调用（2026.09.30-2026.10.31），社群活动变更为扫码入群领 5 亿 Token
- `promotions`：平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口；官方页首横幅标注 `U2 Flash` 全新上线，并挂「注册即领 1 亿 Token」活动（查看详情，具体以活动页为准）。 → 平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口；官方页首横幅标注 `U2 Flash` 全新上线并限时免费无限量调用（2026.09.30-2026.10.31）；弹窗标注扫码加入交流群领取 5 亿 token。
### InceptionLabs（`inception_labs`）
- 摘要：官网更新模型定价，Mercury 2.5 输入价格由 $0.25 降至 $0.20/1M tokens，并列出 Mercury Voice 等新模型定价
- `free_models`：`mercury-2.5`（diffusion-based LLM，官方文档唯一具名的免费可用模型）；模型列表另含 Mercury 2 / Mercury Edit、付费定价：输入 $0.25 / 百万 tokens、输出 $0.75 / 百万 tokens（免费额度用完后适用） → `mercury-2.5`（diffusion-based LLM，官方文档唯一具名的免费调用模型）；另含 Mercury Voice、Mercury Router、付费定价：Mercury 2.5 输入 $0.20 / 百万 tokens、输出 $0.75 / 百万 tokens；Mercury Voice 输入 …
- `tier_caveats`：1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量、免费额度对应 mercury 系列模型；超出后输入 $0.25 / 输出 $0.75 每百万 tokens，需到 Billing 加付款方式 → 1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量、免费额度对应 Mercury 系列模型；超出后按量计费（Mercury 2.5 输入 $0.20 / 输出 $0.75 每百万 tokens），需到 Billing 添加付款方式

## 2026-10-08
### Mistral AI（`mistral`）
- 摘要：付费订阅 Vibe Pro 附带的 API credits 调整为 $25.5/月，免费 API 端点与无新用户赠金政策保持不变
- `free_quota`：**无新用户赠金 / 免费实验层**（现行 API 定价页未提及；旧“€5 赠金 / 1 RPS 免费层”无据）；Le Chat 套餐含 $10/月 API credits 属订阅权益 → **无新用户赠金 / 免费实验层**（现行 API 定价页未提及；旧“€5 赠金 / 1 RPS 免费层”无据）；Vibe Pro 订阅套餐含 $25.5/月 API credits 属付费订阅权益

## 2026-10-04
### Together AI（`together_ai`）
- 摘要：官方价目表新增 Tev1 4B Experimental 模型，其输出 token 标为 Free（输入仍收取 $0.04/1M tokens），平台仍需最低充值 $5 方可调用。
- `free_models`：**无免费试用，但存在 $0 定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens（Batch API 表同列 $0.00），调用前平台访问仍需最低 $5 充值；其余代表模型 Kimi K3、DeepSeek V4 Pro 0813 / V4 Flash 0… → **无免费试用，但存在 $0 / 输出免费定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens；Tev1 4B Experimental 输出免费（Free），输入收取 $0.04/1M tokens。调用前平台访问仍需最低 $5 充值；其余模型均需充值后按…

## 2026-09-28
### Anthropic Claude（`anthropic`）
- 摘要：最新模型更新为 Sonnet 5.5，Sonnet 5 已移入 Legacy models；网页端免费版明确支持 Sonnet 与 Haiku（不支持 Opus 与 Fable）。
- `free_models`：**API 无免费模型层**：当前代际 `Claude Fable 5.1`、`Claude Opus 5.5`、`Claude Sonnet 5`、`Claude Haiku 4.5`（上下文最高 1M，随模型而异）均按量付费，`Opus 5`/`Fable 5` 已移入 legacy models；新用户少量测试… → **API 无免费模型层**：当前代际 `Claude Fable 5.1`、`Claude Opus 5.5`、`Claude Sonnet 5.5`、`Claude Haiku 4.5`（上下文最高 1M，随模型而异）均按量付费，`Sonnet 5`/`Opus 5`/`Fable 5` 等已移入 legacy …

## 2026-09-27
### Anthropic Claude（`anthropic`）
- 摘要：官方定价页当前代际已变为 Opus 5.5（Opus 5 与 Fable 5 移入 legacy models），档案所列当前代际模型与“官方建议从 Opus 5 起步”的表述已过时
- `free_models`：**API 无免费模型层**：当前代际 `Claude Fable 5.1`（`claude-fable-5-1`）、`Claude Opus 5`（`claude-opus-5`）、`Claude Sonnet 5`（`claude-sonnet-5`）、`Claude Haiku 4.5`（`claude-hai… → **API 无免费模型层**：当前代际 `Claude Fable 5.1`、`Claude Opus 5.5`、`Claude Sonnet 5`、`Claude Haiku 4.5`（上下文最高 1M，随模型而异）均按量付费，`Opus 5`/`Fable 5` 已移入 legacy models；新用户少量测试…
- `notes`：官方建议多数工作负载从 Opus 5 起步，Fable 5.1 面向复杂推理与长程智能体任务。 → 官方页将 Opus 5.5 定位为日常智能体编码与企业工作的“Daily driver”，Fable 5.1 面向复杂推理与长程智能体任务（“Next generation intelligence for long-running agents”）；另有 Opus 5.5 fast mode（2 倍标准价、最快 2…
### Amazon Bedrock（`aws_bedrock`）
- 摘要：AWS 免费套餐抵扣金为开户立得 $100、最高再得 $100，6 个月内合计最高 $200，档案与攻略中“$100+最高 $200/合计 $300”的数字与官方页不符
- `free_quota`：注册即得 **$100** 额度 + 最高 **$200**（6 个月内分期）探索额度（官方免费套餐页，需绑信用卡）；**AWS Activate** 初创计划最高可申请 **$200,000** 抵扣 → 新 AWS 免费套餐账户开户即得 **$100** 服务抵扣金，探索关键服务最多再得 **$100**，6 个月内合计最高 **$200**（需绑信用卡；账户在开户 6 个月后或抵扣金用完时自行关闭，以先到者为准）；**AWS Activate** 初创计划最高可申请 **$200,000** 抵扣
### 中国电信 天翼云/息壤智算（`china_telecom_tianyi`）
- 摘要：天翼云大模型专项页当前显示 Token Plan 畅享版 29.9 元/月对应 4000 万 Tokens，档案“2500 万 tokens 对应 29.9 元畅享版”与页面数字不符，且页面新增编程 Token Plan 付费系列
- `free_models`：星辰大模型专区托管 GLM、DeepSeek V4/V3.2、Qwen 系列 —— 专区设有 **50 万免费 tokens** 领取入口（以体验中心实际到账为准）、电信自研 `TeleChat3`（TeleChat3-36B-Thinking、TeleChat3-Coder-36B 等）由 Tele-AI 发布并开… → 星辰大模型专区托管 GLM、DeepSeek V4/V3.2、Qwen 系列 —— 专区设有 **50 万免费 tokens** 领取入口（以体验中心实际到账为准）、电信自研 `TeleChat3`（TeleChat3-36B-Thinking、TeleChat3-Coder-36B 等）由 Tele-AI 发布并开…
- `tier_caveats`：「最高 2000 元」是试用中心**多档活动的上限、不是注册即得全额**，实际到账金额与有效期以试用中心规则为准、星辰大模型专区另有 50 万 tokens 领取入口；注意 2500 万 tokens 对应的是 **29.9 元/月付费套餐**，不是免费额度 → 「最高 2000 元」是试用中心**多档活动的上限、不是注册即得全额**，实际到账金额与有效期以试用中心规则为准、星辰大模型专区另有 50 万 tokens 领取入口；注意 **4000 万 tokens 对应的是 29.9 元/月付费畅享版**，不是免费额度
- `notes`：旧档案“2500 万 tokens 免费包”有误：2500 万对应的是 29 元/月付费套餐，非免费额度。 → 旧档案“2500 万 tokens”说法有误：现行官方页畅享版 29.9 元/月对应 4000 万 tokens（2500 万已不在页面出现），均为付费套餐而非免费额度；免费入口仅 50 万 tokens 领取与试用中心体验金。
### Cloudflare Workers AI（`cloudflare_workers_ai`）
- 摘要：官方定价页明确 kimi-k2.6/k2.7-code、glm-5.2/5.3/5.3-flash、deepseek-v4-flash-0731/v4-pro-0813 等模型需付费计费方式（Workers Paid 或预付 AI Gateway credits），不在每日 10,000 Neurons 免费层内，且这些付费模型限速仅 20/50 次每分钟，档案将其列为免费额度覆盖模型有误。
- `free_models`：全目录 **86 个模型**共享免费额度：代表 `@cf/meta/llama-4-scout-17b`、`llama-3.3-70b-fp8`、`@cf/openai/gpt-oss-120b/20b`、`deepseek-v4-flash-0731/v4-pro-0813`、`gemma-4-26b`、`glm-… → 目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-7…
- `tier_caveats`：86 个模型**共享每日 10,000 Neurons** 总额度（不是每模型各 1 万），按太平洋时间午夜重置；超额按 $0.011 / 1,000 Neurons 计费，需开 Workers Paid、免费层主要面向 Workers 平台内调用；Neurons 换算随模型不同 → 免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid、kimi-k2.6/k2.7-code、glm-5.2/5.3/5.3-flash、d…
### Morph Labs（`morph_labs`）
- 摘要：官方定价页显示免费层仅为“每月 200 次请求”，$10 是付费充值起步价、新用户首次充值额外送 $5，并无随 WarpGrep/Glance 工具附带的“每月 $10 免费算力额度”。
- `free_quota`：免费层 **每月 200 次请求** + WarpGrep/Glance 等工具附带 **每月 $10 算力额度**（官方定价页），邮箱注册取 Key，按月重置 → 免费层 **每月 200 次请求**（官方定价页 “200 req free every month”），邮箱注册取 Key、按月重置；付费为按量充值 **$10 起**（From $10），新用户 **首次充值额外送 $5**（First top-up +$5 free）——并无随工具附带的每月 $10 免费算力额度
- `free_models`：OpenAI 兼容端点（api.morphllm.com/v1）：`morph-v3-fast`、`morph-v3-large` 及托管 Qwen 3.5 397B、MiniMax M2.7、DeepSeek V4 Flash 等 —— 免费层 **每月 200 次请求**、WarpGrep/Glance 等工具 … → OpenAI 兼容端点（api.morphllm.com/v1）：`morph-v3-fast`、`morph-v3-large` 及托管 Kimi K3、GLM-5.3、DeepSeek V4/V4.1 Flash、Qwen、MiniMax 等开源模型 —— 免费层 **每月 200 次请求**（200 req f…
- `tier_caveats`：免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够；另有随 WarpGrep / Glance 等工具附带的 $10/月算力额度，不开工具拿不到 → 免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够、$10 是**付费充值的起步价**（From $10），仅新用户**首次充值额外送 $5**（First top-up +$5 free）；旧“随 WarpGrep/Glance 工具附带每月 $10 免费算力额度”的说法与官方定价页不符
- `promotions`：面向 AI 编程与智能体场景优化推理延迟；兼容 OpenAI SDK。 → 面向 AI 编程与智能体场景优化推理延迟，兼容 OpenAI SDK；新用户首次充值送 $5（First top-up +$5 free）；另有面向初创公司的 **Startup Credits**（Up to $5K in API credits for startups）。
### Nebius（`nebius`）
- 摘要：档案记 H200 按需 $4.55/时与官方价目表现价 $4.50/时矛盾，且页面新增 2026-10-01 生效的调价列（B300 $9.50、B200 $8.50、H200 $5.40）；免费额度事实（$25 首付转余额、promo code 送金）不变。
- `free_models`：**无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云 B300 $7.85/h、B200 $7.15/h、H200 $4.55/h 等 → **无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云按需 B300 $7.85/h、B200 $7.15/h、H200 $4.50/h 等，…
### Together AI（`together_ai`）
- 摘要：Together AI 官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens，与档案“无免费模型层、均需充值后按量调用”的免费/付费属性判断矛盾（平台仍要求最低 $5 充值、无免费试用）。
- `free_models`：**无免费模型层**，serverless 代表模型 Kimi K3、DeepSeek V4 Pro 0813 / V4 Flash 0731、GLM-5.2、MiniMax M3、Qwen3.8 2.4T A95B、GPT OSS 120B，图像 GPT Image 2、Nano Banana 2、FLUX.2 均… → **无免费试用，但存在 $0 定价模型**：官方价目表中 Ternary Bonsai 27B 输入/输出均为 $0.00/1M tokens（Batch API 表同列 $0.00），调用前平台访问仍需最低 $5 充值；其余代表模型 Kimi K3、DeepSeek V4 Pro 0813 / V4 Flash 0…
### 云知声 Token Hub（`unisound_shanhai`）
- 摘要：实名认证认证礼包在原有 U2/U2-Med/U1-OCR/ASR/TTS 之外新增 U2 Flash、U1-OCR-Med 各 500 万 tokens 与 U2-TTS-Clone、U2-TTS-Design 各 2 万字，且官方页首标注 U2 Flash 全新上线（注册即领 1 亿 Token 活动），免费模型清单需扩充。
- `free_models`：`Unisound U2`（通用）、`U2-Med`（医疗）、`U1-OCR` —— 实名认证即送**各 500 万 tokens**、`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语音合成）—— 赠送 **5 万字**、另有 `U2-RadiMed`（放射医疗）等在架模型 → `Unisound U2`（通用）、`U2-Med`（医疗）、`U1-OCR`、`U1-OCR-Med`（医疗 OCR）、`U2 Flash`、`U2-RadiMed`（放射医疗）—— 完成实名认证即送**各 500 万 tokens**、`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语…
- `tier_caveats`：额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U1-OCR 各 500 万、ASR 5 小时、TTS 5 万字，互不通兑、有效期官方文档未标注，以账户内资源包为准 → 额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U1-OCR / U1-OCR-Med / U2 Flash / U2-RadiMed 各 500 万 tokens、ASR 5 小时、TTS 5 万字、TTS-Clone / TTS-Design 各 2 万字，互不通兑、有效期…
- `promotions`：平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口。 → 平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口；官方页首横幅标注 `U2 Flash` 全新上线，并挂「注册即领 1 亿 Token」活动（查看详情，具体以活动页为准）。
### 通义千问 Qwen（`aliyun_qwen`）
- 摘要：更新为千问AI平台最新规则：文本模型免费额度累计超 7000 万 Token，新上线模型自发布起另享 90 天独立额度，明确区分未认证与已认证用户的用尽即停策略。
- `free_quota`：**无独立注册赠金 / 代金券**；免费额度即按模型发放的 tokens（见左栏，官方免费额度文档 help.aliyun.com/zh/model-studio/new-free-quota） → 大部分模型自动获得独立免费额度（通常每模型 100 万 Token），文本类模型累计超 7000 万 Token；账号开通后新上线的模型亦会自动发放额度
- `validity`：**90 天**（自额度发放起） → **90 天**（开通时已有模型自账号开通起算；新上线模型自发布起算）
- `free_models`：自研旗舰 `qwen3.8-max` 及 Qwen3 系列、Qwen-Coder 系列 —— 新用户**每个模型 100 万 tokens** 免费额度，**有效期 90 天**，**仅限北京区域**（开通模型后自动生效，无需领取）、托管第三方模型（DeepSeek-V4、GLM 等）—— 同样按**每模型 100 … → `qwen-max` / `qwen3.7-max` 等大语言模型、多模态、向量、语音、视觉模型 —— 大部分模型**独立享有 100 万 Token** 免费额度，**有效期 90 天**，快照版本与最新版本额度独立计算，仅抵扣实时推理
- `tier_caveats`：**额度按模型独立发放，不是账号总额**：每个模型各 100 万 tokens / 90 天，几十个模型各领各的；过期或用完即止，不可结转、**仅限北京区域**：跨区域调用不扣免费额度、会直接按后付费计费、开通模型时务必勾选「免费额度用完即停」，否则超额自动转付费；无独立注册代金券 → **额度按模型独立计算，不可合并或跨模型转移**：用完后系统不会自动切换模型，需手动修改 model 参数、**快照版本独立**：带日期后缀版本（如 `qwen-max-2026-05-17`）与主版本独立享有额度、**适用范围受限**：仅抵扣模型实时推理，不可抵扣批量调用、内置工具（联网搜索/图片搜索等）、微调与部…
- `preconditions`：注册阿里云账号；免费额度按官方文档规则在百炼平台开通模型后即可使用 → 注册千问AI平台账号；如提示安全保障需前往权益页面完成认证后自动发放
- `notes`：建议在控制台开启“免费额度用完即停”避免超额扣费；跨区域调用不扣免费额度。 → 账户欠费时即使其他模型有剩余免费额度也无法调用；工作台额度显示存在分钟级延迟。
### 豆包大模型（`volcengine_doubao`）
- 摘要：火山方舟定价页明确说明豆包大语言模型分别提供 50 万 tokens 免费推理额度
- `free_quota`：**无新用户注册赠金 / 文本 token 免费额度表**（官方免费额度文档现行版本）；唯一可确认的免费项为下方 Managed Agents 时长包 → 豆包模型分别提供 **50 万 tokens** 免费推理额度；另提供 Managed Agents 免费运行时长包
- `free_models`：**Managed Agents（Agent 编排）** —— 赠送 **30 小时运行时长 + 500 次 web_search 工具调用，有效期 2 年**（官方免费额度文档）、文本/多模态大模型**无统一免费 token 额度**：当前在线旗舰 `doubao-seed-evolving`（持续进化版）、See… → **豆包系列大语言模型（Doubao-Seed 等）** —— 分别提供 **50 万 tokens** 免费推理额度、**Managed Agents（Agent 编排）** —— 赠送 **30 小时运行时长 + 500 次 web_search 工具调用，有效期 2 年**
