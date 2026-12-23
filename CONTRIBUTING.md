# 贡献指南

按任务跳读。以下 `--选项` 均接在 `python crawler_llm_intel.py` 后，完整参数见 `--help`。提交 Issue 请附官方链接、观察日期和复现命令，截图及日志先去掉密钥和账号信息。

[厂商](#厂商准入与档案) · [攻略](#免费攻略) · [动态与标题](#动态源与标题) · [订阅](#订阅与阅读) · [正文](#正文与翻译) · [清洗](#抽取与清洗) · [周月报](#发布与策展) · [核查](#ai-核查) · [生成](#生成与验证) · [部署](#部署与巡检)

## 厂商准入与档案

**先看谁提供服务，再判断免费权益。** 收录原厂、有可核实主体且自有或租用算力的推理平台，以及不转售 API 的工具平台。排除无模型、无算力、只转售上游 API 的中转站。异常低价、白标分销、匿名主体和签到抽奖值得追查，推广渠道不能单独决定去留。正规聚合平台可收录，免费推荐另行核实。

[候选池](vendor_watchlist.md)和第三方清单只提供线索。核对官方域名、地区、账号类型、新老用户、模型版本和生效日期。查不到免费层时试 `docs.` 子域、带与不带尾斜杠的定价页、`llms.txt` 和官方 Markdown。HTTP 200 也可能跳到首页或别家网站。Free 套餐名、脚本赠金配置和未渲染的多语言文案都不足以证明权益。若控制台旧提示与计费公告冲突，查现行定价和实际售卖条件，仍不确定就写明「无法复核，不予采信」。

- 在 `llm-intel.yaml` 登记厂商和巡检页，用同一 ID 在 `provider_profiles.py` 的 `PROVIDER_PROFILES` 建档。已有厂商还要核对 [AI 覆盖值](#ai-核查)。
- `free_models` 逐模型写额度和限速，`free_quota` 只放账户级赠额。用 `validity`、`preconditions`、`tier_caveats` 说明重置周期、实名或付款要求、版本代差、商用与隐私限制。限速未公开就注明以控制台为准。没有免费模型时明确写出，别把试用扩大为全系永久免费。
- 活动、返利与学生权益分别进 `promotions`、`invite_reward`、`student_benefit`，附官方出处和适用期。`links` 指向定价或额度原页；接入信息可核实时再填 `openai_compat`。失效说法及争议记入 `notes`。
- 用 `--only <vendor_id> --no-browser` 验证单家，再按[生成与验证](#生成与验证)更新受影响的视图。

## 免费攻略

推荐只改 `provider_profiles.py` 的 `GUIDE_META` 与档案。先跑只读 `--picks-audit`。遇到 `sparse` 用浏览器看官方原文，遇到重定向先确认落点，抓取失败不能推断权益取消。

**懒人首选**只推荐新用户无需充值或付费订阅即可通过 API 使用的常设免费模型或定期刷新额度。免费路由须说明模型会轮换。自带 Key、自托管、公测、一次赠金、仅限研究、申请制支持及旧用户保留权益分别说明。`pick` 写推荐理由，`short` 写额度边界，`tip` 提醒潜在扣费。

`tiers` 可多选。按免费档本身的条款区分常设用量 `permanent`、周期刷新 `recurring`、一次性赠额 `onetime`、限时 `limited`、评估 `evaluation` 和自托管 `selfhost`。

`signup` 以目标地区的注册流程为准，不能凭厂商国别猜测。未进攻略可留空。

- `card` 需要绑卡验证。
- `phone` 免卡，大陆手机号为必需或主通道。海外邮箱入口或可选绑定不改变判断。
- `email` 免卡，邮箱或 OAuth 为主，或多种方式真正并列可选。

改后跑 `--guide-render` 更新 README 攻略块和速览图；额度、分类或档案变化再跑 `--render-only`。

<details>
<summary>signup 取值证据（2026-11-15 核实，变更前回访原页）</summary>

| 厂商 | signup | 一手证据（原文 / 表单字段） | 官方页 |
|---|---|---|---|
| `modelscope` | `phone` | 注册 iframe 字段「账号名 / 手机号码 / +86 / 验证码 / 登录密码」，无邮箱注册入口 | https://modelscope.cn/register ；https://www.modelscope.cn/docs/accounts/registration.md |
| `aliyun_qwen` | `phone` | 注册 iframe 输入框「输入登录名 / 输入登录密码 / 输入手机号 / 请输入校验码」+「+86 / 发送」；帮助文档「通过手机号码注册」 | https://account.aliyun.com/register/register.htm ；https://help.aliyun.com/zh/account/user-guide/ali-cloud-account-registration-process |
| `xiaomi_mimo` | `phone` | 中国站注册页「+86 / 手机号 / 请输入验证码 / 获取验证码」（input name=phone）；官方 FAQ「中国大陆用户注册方式 - 手机号注册」，海外另有邮箱注册 | https://cn.account.xiaomi.com/fe/service/register ；https://mimo.mi.com/docs/quick-start/faq/ |
| `iflytek_spark` | `phone` | 注册页「微信扫码注册 / 手机号注册 / +86 / *请使用您本人的手机号进行注册 / 获取验证码」，输入框「请输入手机号 / 请输入手机验证码」 | https://passport.xfyun.cn/register |
| `streamlake` | `phone` | 隐私政策「您需要提供您的手机号码……我们将通过向您的手机号码发送短信验证码来验证您的身份是否有效，帮助您完成账号注册和登录」 | https://www.streamlake.com/document/POL/me16yzjnvq2ssojcjz |
| `trae` | `phone` | 登录页「+86 / 获取验证码」+ 输入框「输入手机号 / 输入验证码」；用户协议「你可以通过移动电话号码……注册账号」，另有抖音 / Apple 三方登录 | https://www.trae.cn/login ；https://www.trae.cn/terms-of-service |
| `tongyi_lingma` | `phone` | 官方 FAQ「Qoder CN（原灵码）：使用阿里云账号登录」「两套账号通过手机号验证码登录已打通」；阿里云账号注册需手机号 + 实名 | https://help.aliyun.com/zh/lingma/faq |
| `comate` | `phone` | 隐私协议「您可以通过手机号创建百度通用账号……您需向我们提供您的手机号码」，绑定邮箱仅可选，三方登录也要补绑手机号 | https://comate.baidu.com/docs/隐私协议/隐私协议.html |
| `codebuddy_workbuddy` | `email`（不改） | 官方文档「支持选择微信、手机号、邮箱或者 SSO 等登录方式」——并列可选、无硬性通道，按枚举定义归 `email` | https://cloud.tencent.com/document/product/1831/134347 |

</details>

## 动态源与标题

先用真实提取器核对标题、链接、日期和内容相关性。优先官方 API 变更日志和原生 RSS/Atom，`feed` 不填 sitemap。相同词在不同来源含义不同，例如 fine-tuning 可能是 API 上新，也可能只是教程。抽查保留与排除两边，防止把客户案例当发布。源名难辨才用 `FEED_ALIASES`，不改订阅文件名。

**新增或换源要回捞历史。** 依次查分页、官方接口和站点归档。前端翻页可配 `api`（`{page}` 从 1 起）和 `api_pages`，参考 `sensetime_sensenova`。默认历史窗口 730 天。只能拿首屏就在源注释说明原因。抓取不完整时保留旧记录，不能据一次空结果删档。

- 日期须属于该条目。缺日期用 `--backfill-dates`，无法定位就留空。回填后用 `--rebuild-only` 更新排序并复核归档差异。合成锚点不可拿整页标题或日期代替分节内容。
- 改标题到 `llm-news/<vendor>.md` 对应行，保留日期、`<!--orig:…-->` 和 `<!--url:…-->`。中文标题已冻结，英文与原题注释相同表示有意保留英文，缺注释的英文可能是待重试。型号、产品名别拆译，标题长也可能完整准确。
- 缺原题用 `--backfill-orig --only <vendor_id>`，不要并发改同一归档。批量润色先 `--repolish-titles --repolish-dry-run`，确认候选再去掉预览参数。重排视图后用 `--repair-body-titles` 对齐正文标题；若改了正文，需再重排。

## 订阅与阅读

- 浏览页读 `articles.json`，保留完整标题和历史条目。动态 RSS 优先保全文，按 `--rss-limit` 和 `--rss-vendor-limit` 限制条数。无日期条目只进单厂商流，未来条目到发布日期才展示。任一动态流超过 `RSS_SOFT_CAP` 时，整条流改用首段摘要和回源链接。没有正文就省略 `content:encoded`。
- 英文镜像按来源声明的语言收录，不能从标题里的型号或英文正文是否抓取成功推断。中文 GUID 沿用条目 URL，英文追加 `?li=1`，避免双订时被阅读器去重。跳转链接仍指向原文。调整订阅入口时同步检查 OPML 和厂商索引。
- 阅读器按 `readable` 和 `langs` 提供入口，仅在打开时加载 Markdown。已知不可读和暂未判定要区分。改 Markdown 渲染时，用 `TestMdHtmlDualRun` 和 `tests/test_read_page.py` 核对 RSS、浏览页和独立阅读页的结构与转义，防止抓取的 HTML 被当作可执行内容。
- 数学原文保留明确的 LaTeX 分隔符。RSS 准确转义公式并保留可读原文；站内两种阅读入口只遇到公式才加载本地 KaTeX 0.19.1（MIT，见 `docs/assets/katex-0.19.1.LICENSE`），使用原生 MathML、不加载第三方 CDN 或字体，关闭信任模式、限制尺寸与宏展开，失败保留原式。价格、代码、链接目标不得误当公式。混元官方中文详情中静态 Markdown、公式、图表、脚注使用 `ops/hunyuan_research.py` 规范化，未知互动块必须显式转换后才能标记验收。 视频用官方原文件链接与可核实的原始说明，避免自动播放或执行示例提示词；多标签和轮播依源数据展开全部面板。超大原图须验证尺寸和内容，必要时保留可点击原图入口并生成等比轻量预览（如 Hy4 基准 JPEG 16296×11998，FFmpeg `-lowres 3` 解码后输出 2400×1767 WebP），不得截去图表信息。

## 正文与翻译

同一篇文章改标题不应换文件，同一变更日志的不同锚点却须分别存储。用 `fulltext.bodies_key` 和 `url_hash` 生成台账键和 slug，直接用去掉锚点的 `normalize_url` 会把多条更新合并。中文文件用展示标题，英文文件用原题。归档清理不能连带删除语料。

**原题证据。** 已有可信原题时，登记译文必须保留 `original_title`。抓取阶段若英文快照的标题和未汉化的整篇归档标题一致，即使索引去掉了重复原题，也把证据写进快照；不拿变更日志整页标题、站点名或中文展示标题冒充原题。原题晚于译文确认时，在刷新索引后用 `--repair-original-titles` 离线回填。每日巡检在译文检查前执行，全量语料验收也检查已知原题不缺失；只补空值，不改人工校定、正文、日期或台账。证据不足仍留空。

**发布日期来源。** 优先官方 RSS/Atom/JSON 的明确发布字段与同 URL 正文的结构化证据（JSON-LD、canonical/OG 对应的 published time、主文章头部明确发布标记）；带时区时间戳可证明两个自然日等价时保留既有归档日。列表无订阅源时只从同一链接或独占该链接的卡片内取日期，不使用相邻链接、推荐卡、评论或全页首个 time。月份不填造1日，省略年份只在倒序更新日志有明确相邻年份边界时推导。新收录未提交的正文抓取后、翻译及重排前统一归档和台账；已提交历史不自动改发布日期，跨页重定向、无明确发布日期或证据冲突留待核查。完整 URL（含真实条目锚点）绑定正文，历史仅存基页的锚点语料仍按 ledger 匹配，跨文章身份不符则校验失败。

**发布日期警告。** `python crawler_llm_intel.py --translation-qc --qc-base HEAD` 对比本次变动涉及的英文正文、中文正文、台账和同身份归档发布日期。新增或变化的冲突、部分缺失或无效日期只记为 `WARN [article-date]`，相同的历史警告不会再刷屏。可用 `--qc-path docs/articles/<vendor>/<slug>.md` 查看指定文章现存的问题。执行 `python crawler_llm_intel.py --qc-article-dates-all` 可离线扫描全部台账。日期与抓取日相同仅提示可能回退，不代表已确认发布日期；检查不会改正文、台账、RSS 日期或 GUID。

**先盘点本轮台账。** 先在原工作区拉回远端最新 `main`（只允许快进，不覆盖本地改动），然后运行 `python -m ops.translation_queue`（可加 `--vendor <id>`）。它只读列出英文文件已存在、尚未登记中文译文的条目，包含台账键、中英文路径及原文链接；不要把它与抓取失败或历史文章复审混在一起。GitHub Actions 默认关闭模型 API。未启用 API 或 Luna 无法完成的正文留给 Dot 精译，不自动机翻。

`docs/feeds/bodies.json` 中的 `en_status` 对应英文文件的 `status`。待译队列只包含英文成功的条目，清零仍可能漏掉抓取失败。

1. 用 `--fetch-bodies --allow-browser --fetch-vendor <id>` 分批回捞。默认遵守退避，确认需要立即重试才加 `--ignore-body-retry`。不要重抓已有真实中文译文的行。
2. 逐篇打开仍失败的官方原文。能取得真实正文就补回英文再译；暂不可读记 `fetch_failed`，留空并在交付中列明原因。确认管线无法取得才用 `--mark-unreachable <slug> --unreachable-note "<证据>"`，以后可用 `--retry-unreadable` 复查。`index_page` 仅用于目录或链接列表。不得从摘要补写正文。
3. 本地以 `docs/articles/<vendor>/<slug>.en.md` 为准逐段精译。保留 Markdown 层级、图片、引用和顺序；源文没有 H1 就不加。围栏内连同注释、缩进和误包的散文逐字保留，URL 不改。不省段、合段、扩写、加导语或营销总结。
   若清单已冻结标题，逐字沿用到 `title`，源文有对应的文章 H1 时在原位同步。发现疑误单独报告，不自行润色或改归档。
4. 品牌、模型、产品及惯用英文术语保留原文，如 Claude Code、Hugging Face、agent、MCP、token、LoRA。区分品牌 Modular 与普通名词 modularity。通用概念按语境选词，同篇统一。模型与工程语境中，reranking 常译为重排序，localization 为本地化，fine-tuning 为微调，inference 为推理，knowledge base 为知识库，gateway 为网关，guardrails 为护栏。
   长句可拆，事实和语气不变。行内代码、命令、配置键和引用的错误输出原样保留。数字换算复核量级、币种、单位和时区。
5. 新稿写同名 `.md`，标 `translator: agent`。分片翻译后由控制者按磁盘结果统一调用 `fulltext.reconcile_translations`、校验并保存台账。已登记译文不会再次吸收，升级机翻 `mt` 或模型稿 `llm` 用 `--mark-translated "<台账完整键>" --zh-file <纯正文文件>`，键为厂商 ID、制表符和规范 URL。原生中文无需翻译。

登记前跑 `--translation-qc`，登记后跑 `--translation-qc --qc-batch`，可加 `--fetch-vendor <id>` 限定台账范围。复核短稿、英文残留和缺失链接。目录、作者栏和追踪参数会造成差异，英文快照也可能过时，改链接前先核实目标。最后[重排并验证](#生成与验证)。

全库抽查从 `python crawler_llm_intel.py --translation-qc --qc-all --qc-links-advisory` 开始。没有英文对照的原生中文不参与译文差异检测。长度比例和链接差异只用来挑待核项：先区分正文与源站后来增加的推荐、目录、评论或历史快照变化；只有用官方正文确认漏译、误译才能改译文。

### 全库结构筛查

用 `python -m ops.corpus_audit --json` 离线扫描全部语料，输出规则、文件和行号。它能找出未闭合代码围栏、畸形图片地址、播放/复制控件文案、可疑标题图片、旧 Qwen 代码标签、可能遗留的播放器时码或展开按钮，以及中英图片数量差异。推荐卡和不同语言的图片取舍可能合理；脚本不联网、不删内容、不把命中当成确认缺陷。

CI 用 `python -m ops.corpus_audit --base <基线>` 只拦截增加的结构硬伤（未闭合围栏、被嵌套 Markdown 弄坏的图片地址），不因未加重的历史问题或普通提示失败。遇到脚本能定位却不能判断的条目，进入逐篇复审；能在开放源站取得明确 DOM 或作者 Markdown 的，就按该结构修提取器，并加上正文反例。

可以复用的历史回填：`python -m ops.modular_archive_codes <官方HTML> <归档Markdown>` 只预览组件代码与旧稿字符逐项吻合的块，`python -m ops.hf_archive_evidence` 只预览重复且无内容的末尾导航标题，`python -m ops.cohere_archive_cards` 只预览可保留原始标题和链接的推荐项。先跑预览并记录不匹配，再写确定部分；保留重复标题的首次出现、相关链接、评论、正文和文章身份。已有付费墙、临时 403 或最新模板不一致时，不把查不到的内容当作不存在。

### 逐篇复审

- `python -m ops.article_review --limit 25` 列出待查和正文变动后需重查的条目。可用 `--vendor <id>`、`--json`，或加 `--all` 看已审和受阻条目。全库核查加 `--include-native`，把官方中文原稿也纳入媒体和版式检查。中英副本正文完全相同且主要为中文，只记为来源待核，不自动删稿。只读队列不会把机器扫描结果当成已审。
- 每篇先辨来源：以原始 URL、地区/语言版本、变更日志锚点和归档台账找原文；中文版是厂商发布的版本，则不为凑双语捏造英文快照。官方现稿改版时保留历史版本，只有跨段原句、标题或专名等证据一致才改归档来源标签。发现正文自称精译却被台账列为原生中文时，一篇一证据；版本不一致就阻塞，不强行统一。
- 打开实际阅读页对照官方正文，逐节查段落、数字、限制和结论；再查表格、代码、图注和链接。遇到重复内容，先分辨作者正文、推荐、讨论和控件；只删有 DOM 或模板证据的控件。缺图先查官方显式懒加载地址并验证能返回图片；只支持互动的图示留图注和原图入口。代码换行须从官方代码节点取证，不能凭外观猜。
- 证据、已检查范围和结论写进 `ops/article-reviews.json`：以中文路径为键，填 `status`（`reviewed` / `blocked`）、`revision`（队列 JSON 给出的最终文件指纹）、官方 `evidence` URL 和 `note`。只核对了来源、某节或图片，就写清范围；`reviewed` 表示该记录所述的核查完成，不代替其余检查。改动任一存档后更新指纹再登记；缺证写 `blocked`，不算完成。复核时用相同入口验证正例与含合法正文或图注的反例。

## 抽取与清洗

先区分请求失败和抽取失败。HTTP 200 且正文为空时检查原始 HTML、编码、`<pre>`、锚点切片及渲染后的 DOM。单页变更日志要验证各分节没有串篇。公式和逐字动画的碎片要修抽取入口后点名重抓，本地拼接会丢空格或合并数字。

站件统一由 `fulltext.strip_page_furniture` 处理。只删有明确模板特征的独立导航、控件和句内无障碍提示。保留目录、延伸阅读、作者简介、图片、推荐链接和讨论正文。标题、日期、头像形状不足以判删。例如「社区」可能是文章小节，须另有评论控件证据。只在删除后不丢指向时移除锚点图标。

互动组件先按官方 DOM 边界识别，不按正文关键词批删。普通图片、图注、可读对照表和代码示例保留；图标承载的表格数据只有能从有明确语义的无障碍标签恢复时才转成文字。不能静态复现的互动图保留图注和原文入口，不把控件名、演示状态或外站脚本带进译文。通义千问正文的已识别播放器和互动容器只保留官方资源链接，不能证明是控件的文字不删除；历史稿里的孤立时码或展开按钮仅作核查提示。对源站已识别的表格音频播放器，保留同一单元格的试听链接并展开分组跨行，不把播放器时码当作内容；只有经逐格匹配的历史表格才回填。旧稿按已验证的页面和段落逐篇回填，不批量重抓并覆盖精译。

OpenAI 正文的已确认延迟互动标签组、带锚点的官方嵌入页、带明确视频标识但无法取得视频地址的占位，以同页已验证的段落锚点或原文入口替代，不嵌入外部 HTML。引文后的独立推荐轮播是站点组件（同时具备引文区、新闻索引入口、卡片图、链接和日期），不是作者正文；保留作者自己撰写的延伸阅读。

Hugging Face 博客正文中，已知作者的隐私增强 YouTube 播放器仅转为静态视频链接，不执行 iframe。历史中译的作者推荐卡、热门徽章、聚合标签须同时符合完整卡片结构；评论登录只匹配同一篇页面的注册/登录目标，附近的翻译上传控件和紧随控件的投票头像才可清洗。保留真实评论，不用移除有效引用来绕过翻译 QC；仅按官方正文纠正链接或恢复缺失的原链接。当前页面未呈现媒体时，可通过官方文章的 Update on GitHub 入口核对作者 Markdown；只有可定位到原段并确认资源地址时，才补回双语归档。

阅读页保留同段连续图片的顺序和各自链接，只有纯图片段才合成图组；不把正文文字或图注塞进图组。图片地址缺失或加载失败时保留图注和有效的原文入口，不试探替代域名、不猜文件路径。表格中的转义竖线保留为单元格内容，不拆列。

新增规则在 `TestPageFurnitureStrip` 补正反例。历史回填复用同一函数，用 `--furniture-preview` 查影响并独立逐行对照，核验围栏、链接目标多重集和可删图标。重算正文文件的 `body_sha`；台账跟英文侧，只同步改前一致的行，保留已有偏差。

## 发布与策展

模型雷达只收原厂首发，按时间正序去重。排除云平台上架、第三方托管、社区客座文章、下线公告及仅提到竞品的文章。

`--digest-packet pending` 列出待编和旧版期数，`--digest-packet weekly:2026-W49` 导出单期材料，月报用 `monthly:YYYY-MM`。可先 `--score-articles` 辅助排序。只编已结束周期，未策展时只呈现事实，不猜总结。

周报用一段说明读者先做什么，月报归纳本月有证据的趋势和例外，不拼接周报；建议 80～160 字。描述当期事实，区分公告日与生效日，不把历史限免、赠额或预付费抵扣写成现行免费。头部数字是期内完整归档，不等于首页上限：额度/政策首页每厂商最多一条、优先需行动的记录，其余完整列在同页；发布按厂商和公告 URL 计数，同一公告的多个模型只算一条。已发布期的标题、页址和 RSS GUID 不随重编改动。精选只写读者能怎么用，允许空选。只给一条主标签，按文章主要交付物选，不按标题关键词：**省钱**回答怎么降低账单；**避坑**处理具体已知风险；**实测**有可核对的测试条件和结果；**工程**给出可复用步骤；**工具**提供能直接使用的工具、接口或权重。端点基准即使带价格仍是实测，介绍如何搭建 MCP 服务是工程，新 CLI 发布才是工具。同一链接跨周报、月报用同一标签；要改分类就用同一个批次修订相关期数。预评分只是参考，旧标签不会带入新版提示，也不用为了标签重跑历史评分。跳过与发布重复的公告、冷门例行下线、纯公关和大客户案例。

临时 JSON 填 `kind`、`period`、`curator` 和 `model`（本地两者均为 `agent`）、`summary`、`selected`。每条精选填 `tag`、候选原样 `url` 和 `reason`。用 `--apply-digest-curation <文件>` 校验并冻结到 `digest_curations.json`，再 `--render-only`。保留历史归档。重编旧报若只需保留已经过审的选文，可加 `--digest-keep-frozen`；只对同一期原有 URL 保留评分豁免，越期或重复发布仍不允许。

## AI 核查

核查当前生效档案与官方原文。补丁必须能在对应 URL 的本次正文中逐字定位证据，页面改版不等于权益变化。人工基线在 `provider_profiles.py`，`profile_overrides.json` 中同名字段整体覆盖基线。修正前先查覆盖值、`_evidence` 和 `llm-intel-changelog.md`。

没有 Key 或需人工复核时，用 `--review-export` 生成 `.ai-review/packets/<id>.prompt.md`，按包尾格式写同目录的 `<id>.json`。确认无事实变化才填 `{"changed": false}`。用 `--review-apply` 重抓核验；若材料变化被拒，重新导包。失败保留旧快照，成功后补丁改名为 `.json.applied`。

只撤销某项就修正对应覆盖字段并重新生成。整次回退前查看巡检提交，避免连带撤销同批新闻。需要强制重查时只处理目标厂商快照，不清空全站状态。

### 发布日期复核

日期疑点交由维护者逐条核对官方原文、明确的发布元数据或同 URL 的官方文章卡片。区分发布日期、更新时间、抓取日：不拿更新时间、相邻卡片的日期、搜索结果时间或者中英文多数值当作原发布日期。有时区的时间戳只有在确指同一时刻时才视为相同；裸日期相差一天不默认是时区。多个官方发布日期互相冲突或日期格式不明确时保留原值待核。
正文提取只采信能归属到本篇的发布元数据或已验证的文章头部（如 Hugging Face 标题紧邻的 Published 标签），不能取整个页面第一个时间。分节变更日志沿用该条目的归档日期，不继承整页日期。
确认后以同一篇的身份（厂商和完整 URL，保留片段）仅修正归档、正文日期字段及台账，再离线重排。验证 RSS 的既有条目 GUID 不变，不改正文、抓取日、标题或文章链接。

## 生成与验证

| 改动 | 生成方式 |
|---|---|
| 归档、语料、策展或订阅展示 | `--render-only` 离线重排视图，不更新 README |
| 归档排序或同标题折叠 | `--rebuild-only` 会重写归档，须逐项复核折叠。锚点卡与直链可能指同一篇，不同日期的同名直链可能是两篇 |
| README 攻略与速览图 | `--guide-render` |
| README 厂商总表 | 用全量巡检刷新；本机网络不完整时先看失败差异，避免覆盖有效数据 |

README 的 `LLM-GUIDE`、`LLM-INTEL` 标记块由脚本写入，块外人工维护。不要直接改生成的 RSS、OPML、索引、周月报或速览图。新增产物时检查巡检提交清单和测试发现范围。

跑 `python -m unittest -v tests.ci_suite`，核对差异和未跟踪文件。产物不一致时查[渲染测试](tests/test_render.py)。离线重排无法补回联网才发现的重定向或原题。线上差异先核对每日巡检提交，再查 Pages 部署和 CDN 缓存。

## 部署与巡检

Fork 后从 `main` 的 `docs/` 发布 GitHub Pages，检查 `docs/CNAME`。订阅前缀可用 Actions 变量 `FEEDS_BASE` 指定，否则按 CNAME 或仓库地址推导。给[每日巡检](.github/workflows/refresh-intel.yml)写入仓库的权限，并确认分支保护允许它提交。[普通 CI](.github/workflows/ci.yml) 只读。[外部定时器](ops/dispatch-worker/README.md) 主触发，GitHub 定时任务兜底。推送冲突会重跑一次，仍失败再手动触发。

密钥放 Actions Secrets。自动模式优先使用 `OPENAI_API_KEY` 调用 `gpt-6-luna`。请求失败时核查、标题与策展改用 `gemini-3.1-flash-lite`，下次巡检重新尝试 Luna，无需手动切换。配置 `GEMINI_API_KEY` 启用 Gemini，可用变量 `AI_REVIEW_MODEL` 指定 Gemini 首选模型。本地用 `--only <vendor_id> --ai-review --no-browser` 复现，`AI_REVIEW_BACKEND` 可选 `auto`、`luna`、`gemini` 或 `anthropic`。核查、标题和策展的 Gemini 默认回退顺序如下。

`gemini-3.1-flash-lite → gemini-3.8-flash → gemini-3.7-flash → gemini-3.6-flash → gemini-3.5-flash → gemini-2.5-flash → gemini-3.5-flash-lite → gemini-2.5-flash-lite`

正文默认由 Luna 翻译，不使用 Gemini。缺密钥、额度耗尽或服务不可用时直接走 Google 机翻。长文分块验收，任一块失败则整篇留待机翻。设置 `AI_BODIES_LIMIT` 限制每轮尝试篇数（默认 0，不限），巡检通过临时清单 `MT_FALLBACK_PATH` 仅将失败项交给 Google 机翻。受篇数或时间限制未轮到的文章留给下轮 Luna。没有核查 Key 仍可更新新闻。排障时区分抓取冷却 `[source-skip]`、核查冷却 `[ai-cooldown]`、额度耗尽 `[ai-quota]` 和服务故障 `[ai-outage]`。

### 搜索与引用入口

静态免费 API 对比页由同一份厂商档案生成，要求明确的 model_api、免费 tier、核查日期及官方证据链接；免绑卡需要 no_card 明确为真，常设视图只包含 permanent/recurring。付费订阅附带额度、仅自托管或非推理权益不计入精选，证据不足留在完整档案。英文页共享分类和官方链接；free_api_summaries_en.json 保存 Dot 精译的短摘要与精确中文源；原文改变时隐藏旧译。常设视图及 llms-full.txt 使用同文件内单独的 recurring 中英摘要，以 recurring_source_sha 绑定实际权益字段；不可复用混合厂商摘要，源字段变化时只显示待复核提示及厂商档案/官方链接，核对后更新源指纹和双语摘要。

维护 canonical、互惠 hreflang、sitemap 和可直接抓取的 HTML，保留全文阅读器 noindex 与原始 articles 抓取限制。机器人搜索与训练权限分开，不以训练开放换取搜索排名。IndexNow 工作流以 main GitHub Pages 成功部署事件为触发，比较前后发布提交的 canonical 页面变化，并等待真实 EdgeOne 自定义域名 sitemap 内容指纹匹配；配置 INDEXNOW_KEY 与站点根目录公开验证文件后启用。无变化或未配置时跳过。
