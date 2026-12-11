# 贡献指南

总原则：**只收录官方页面能核实的信息**。第三方博客的数字、无法复核的「历史额度」不写进档案；宁可留空，在 `notes` 注明「无法复核，不予采信」。

## 提交 Issue

- 额度变化 / 模型下架 / 活动到期：附**官方链接**（定价页、文档、公告），有截图更好。
- 抓取异常：附运行命令与终端输出（先脱敏，不贴 API Key）。

## 新增 / 修改一个厂商

### 0. 先过背景关：排除「中小型中转站」

收录对象：模型厂商官方平台；有真实主体、有自有/租用推理算力（GPU、RDU 等加速器）的推理平台（含官方合作聚合）；不转售模型 API 的工具平台。不收：

- 无自研模型、无自有/租用算力，转售上游模型 API（尤其 Claude / GPT / Gemini 等闭源模型）；
- 典型信号：匿名主体或新注册账号、远低于官方的价格、空投 / 签到 / 轮盘等羊毛机制、白标分销（reseller storefront）。

推广渠道不作判据，判的是主体与业务模式。已拒绝的例子：APInex（PR #4）、DMXAPI、数眼智能（数言 AI）。OpenRouter、硅基流动等有公司主体与自有设施的正规聚合平台不在此列。

**收录资格与攻略推荐分开判断**：合规平台可以收录，但只有官方可核实的免费权益才进攻略。计划名叫 Free、页面脚本里的赠金配置、未渲染的模板文案，都不能单独证明免费；无法核实的金额、有效期、免卡条件不予采信。

改动只涉及**两个输入文件**，爬虫通常不用动。

### 1. `llm-intel.yaml`

- 在 `vendors:` 下加一条：`id`（snake_case，全站唯一）、`brand`、`products`、`homepage`；
- 在 `sources:` 下加待巡检页面，每条为 `{vendor_id, type, url}`。常用 `type`：
  `pricing`（定价页）、`free_quota` / `free_tier`（免费额度）、`billing` / `billing_docs`（计费文档）、
  `rate_limits`（限速）、`activities`（活动页）、`api_docs`（API 文档）、
  `referral`（邀请返利 / 拉新）、`student_program`（学生 / 高校扶持）、
  `blog` / `news` / `changelog` / `feed`（博客动态；`feed` 只用于真正的 RSS/Atom XML，**不要填 sitemap.xml**）。
- **判定「无免费层」前**，至少试过三处：`docs.` 子域、带与不带尾部斜杠的 pricing 路径、文档站的 `llms.txt`。免费额度常只写在文档站，根站首页与 `/pricing` 可能是 404。

### 2. `provider_profiles.py`

在 `PROVIDER_PROFILES` 中以同一 `id` 为键加档案：

| 字段 | 内容 |
|---|---|
| `category` | `domestic` / `international` / `cloud` |
| `display_name` | README 中展示的厂商名 |
| `free_models` | **列表**，每条 bullet = 模型名 + **内联的免费额度 / 限速**（不要分开写）；无免费层写「**无免费模型层**」并说明在架付费模型 |
| `free_quota` | 只写**账户级注册赠送**（代金券、token 资源包）；模型层额度写进 `free_models`，不重复 |
| `validity` | 额度有效期：滚动重置 / N 天 / 永久免费等 |
| `tier_caveats` | **列表**，免费层的真实边界：①只免旧版/特定模型时写清版本代差；②限速数值（RPM/RPD/TPM，无公开数字就写「以控制台为准」）；③商用限制、数据隐私；④公测/限时等失效风险。**禁止「全家桶永久免费」式笼统表述**。归在无条件免费层（tiers 含 permanent/recurring/onetime 且 `signup` 非 card）时必填（`TestTierCaveats` 强制） |
| `preconditions` | 手机号、实名、信用卡、企业认证等门槛。实名/邮箱不算门槛，只有「需要付款方式」才单列 |
| `promotions` | 限时折扣、订阅档位等活动，标注截止日与来源 |
| `invite_reward` | （可选）邀请返利。只填官方页可核实的规则；无官方页就写明死链并写「不予采信」。**不填则不出这一行** |
| `student_benefit` | （可选）学生 / 高校扶持。同上。**不填则不出这一行** |
| `openai_compat` | （可选）字典，有则进「一键接入」速查表。键：`summary`、`api_key_label`、`api_key_url`、`base_url`、`models`（推荐的 model id）。缺 `base_url` 不出表；填了就必须写全 `base_url`/`api_key_url`/`models`（`TestEndpointTable` 拦截） |
| `notes` | 已作废的旧说法、品牌变迁等；查不到的旧额度写「无法复核，不予采信」 |
| `links` | 元组列表 `(标签, URL)`，至少一条官方定价 / 免费额度页 |

### 3. 本地验证后提交

```bash
# 1. 只跑新增厂商，验证抓取与解析（调试模式，不覆盖全局文档）
python crawler_llm_intel.py --only <vendor_id> --no-browser

# 2. 全量巡检生成完整 README 与博客总表（加 --no-news 更快）
python crawler_llm_intel.py --no-browser --no-news

# 3. 运行全部测试（TestCrawlerCleanup 在临时目录里跑，不碰仓库根的 .ai-changed）
python -m unittest

# 4. 确认 README 表格与归档正常后再提交
git diff README.md
```

- **本地复现 CI**：`python -m unittest -v tests.ci_suite`。测试都在 `tests/` 目录；它发现全部用例，再排除 `CI_EXCLUDED_CLASSES`（当前为空）。装了 Node.js 时也会跑 `docs/app.test.mjs` 的浏览页测试。
- 面向 `main` 的 PR 和常规推送由 [CI](.github/workflows/ci.yml) 以只读权限校验产物。[每日巡检](.github/workflows/refresh-intel.yml) 在同一工作目录内依次更新归档、正文和视图，跑同一套测试后一次提交。推送若因 `main` 在巡检期间前进被拒，工作流会在最新 `main` 上自动重跑一次；重跑仍被拒才需要手动 **Run workflow**。
- 巡检的主触发是外部定时器发的 `repository_dispatch`（见 [ops/dispatch-worker](ops/dispatch-worker/README.md)），GitHub 的 `schedule` 只做兜底：当天已有成功的非 `schedule` 巡检（外部触发、手动或自动重跑）就跳过。
- **新用例不要依赖真实仓库根**：要读写仓库文件，把落点做成可注入（照 `_repo_root()`），测试里 patch 到临时目录。否则只能排除出 CI，等于零覆盖。
- **新增产物或守卫时，确认 CI 真的会跑它**（`ci_suite()` 取得到即可）。
- **失败源冷却**：单个情报源连续失败 `SOURCE_SKIP_FAILS` 次后，跳过 `SOURCE_RETRY_DAYS` 天（日志 `[source-skip]`，计数在 `llm-intel-state.json` 的 `failures`）；到期放行重试一次，成功即清零。强制抓取用 `--force-sources`。它管抓取失败，别和管核查失败的 `[ai-cooldown]` 混淆。

### 生成产物：不要手改

- README 的两个自动生成区块不要手改：`LLM-GUIDE:BEGIN/END`（项目介绍后的白嫖攻略）与 `LLM-INTEL:BEGIN/END`（「快速开始」后的厂商总表）。标记块之外（含文末开发者章节与 365 页脚）人工维护，巡检原样保留。
- 以下也只由脚本生成：`llm-news-feeds.md`、`llm-news-feeds.opml`、`llm-news/`、`docs/feeds/`、`docs/digests/`。`llm-intel-changelog.md`（AI 采纳变更日志）只由脚本追加、CI 随巡检提交；首次 AI 采纳前它不存在是常态。
- `llm-news-feeds.opml` 的自建源分组需要可用的订阅前缀；本地渲染同样读 `docs/CNAME`。厂商官网自带 RSS 的判断（`_native_feed_vendors`）由 OPML 与 `llm-news-feeds.md` 共用。
- `docs/feeds/` 内容（GitHub Pages 从这里发布）：`*.xml` 自建 RSS；`vendors.json` 厂商索引；`articles.json` **全量文章索引**；`model-releases.json` 模型发布雷达（**严格只收第一方原厂**，从归档标题抽「日期+厂商+模型」）；`quotas.json`「免费额度与活动一览」机读镜像；`intel-changes.json` 变化流伴生 JSON；`digests.json` 周报 / 月报索引。
- 周报 / 月报正文在 `docs/digests/{weekly,monthly}/*.md`；策展结果冻结在仓库根 `digest_curations.json`（本地用 `--digest-packet` + `--apply-digest-curation` 由 agent 精编；CI 用 `--ai-digests` 只给新结束周期自动策展；未策展期不猜「本期要点」，只出清洗去重后的事实速览）。不收无日期条目；只出已结束周期（周报每周一出上一周，月报次月 1 日出上个月）；历史归档永久保留，仅 RSS 限最近 N 期。
- `--no-news` 跳过整条新闻链路（含发布雷达），不会刷新上述产物。改了归档相关的抓取 / 排序 / 清洗逻辑，要跑一次**不带 `--no-news`** 的巡检确认产物。新增厂商会自动多一个 `llm-news-<vendor_id>.xml`，各索引同步增减，已下线厂商的旧源会被清理。
- `docs/index.html` 是自建 RSS 的**浏览页**（读 `docs/feeds/articles.json` 列出**全部**条目，可筛选搜索；选中厂商时订阅地址切成单源；每行给中 / EN 两个 `?read=…&lang=…` 深链），**人工维护、不参与巡检**。`docs/digest.html` 是周报 / 月报浏览页（读 `feeds/digests.json` 与 `digests/*.md`），同样人工维护。厂商清单来自 `feeds/vendors.json`，**页面里不要硬编码厂商列表**；`docs/.nojekyll` 关闭 Jekyll，不要删。
- 页面读 `articles.json` 而不是合并流：体积更小、免 XML 解析、**标题不截断且带原文标题**（feed 截到 60 字）。别把页面「简化」成读合并流。
- **合并流默认收最近 100 条有日期的文章，单厂商流默认最多 50 条**。用 `--rss-limit N` / `--rss-vendor-limit N` 调整，`0` 表示不限。任一流全文 XML 超过 2,000,000 字节时，整源改为首段摘要加回源链接。浏览页仍从文章索引提供全量。
- `--render-only` 从 `llm-intel-state.json` 的 `news_pages` 恢复官方订阅入口和抓取状态，从 `llm-news/*.md` 行尾 `orig` 注释读原文标题。旧快照没有 `news_pages` 时兼容读取上一版总表和索引。
- `.translate_cache.json` 是本地缓存，不要提交。
- commit message 只描述变更本身。

## AI 自动核查是怎么工作的

1. 每次巡检把各官方页正文做哈希快照（`llm-intel-state.json`），与上次比对。快照除 `sha256` 外还存 `fact`（按 `FACT_TEXT_LIMIT` 截断的事实行）；页面变化时新旧 fact 相减得「变化行」，让核查聚焦实际改动。
2. 快照变化的厂商进入核查队列（`ai_review.py`），输入 = 该厂商全部情报页正文 + 当前生效档案。另有 `--stale-review-days` 例行复查：超期未核查的厂商即使页面未变也入队（每轮至多 `STALE_REVIEW_PER_RUN` 家），设 `0` 关闭。
3. LLM 只输出严格 JSON：变化字段、攻略元数据、**页面原文逐字证据**。证据无法在正文中逐字定位的补丁整条拒绝（防幻觉）。
4. 通过校验的补丁写入 `profile_overrides.json`（AI 永远不直接改 `provider_profiles.py`），CI 中**与快照 / 新闻一起原子提交到 main**，不开 PR。LLM 调用失败或未配 Key 时保留旧快照，下次巡检重试。

人工基线在 `provider_profiles.py`，AI 补丁在 `profile_overrides.json`（同名字段整体覆盖，`_evidence` 保留最近 20 条证据）。

默认后端是 **Google AI Studio 的 Gemini API**（`generativelanguage.googleapis.com`，免费层 Key 在 [aistudio.google.com/apikey](https://aistudio.google.com/apikey) 申请）：

- 环境变量 `GEMINI_API_KEY`（兼容 `GOOGLE_API_KEY`），默认模型 `gemini-3.8-flash`，可用 `AI_REVIEW_MODEL` 覆盖；
- `AI_REVIEW_BACKEND=auto|opencode-go|gemini|anthropic` 选后端；`auto`（默认）优先用有效的 Go 配置，否则按 Gemini → Anthropic 的 Key 顺序；
- CI 配置：
  1. **Settings → Secrets and variables → Actions** 配置 `GEMINI_API_KEY` Secret；
  2. **Settings → Actions → General → Workflow permissions** 选 **Read and write permissions**（不需要勾选 Allow GitHub Actions to create and approve pull requests）；
  3. `main` 开了 Branch Protection 时，把 `github-actions[bot]` 加为允许直推或 bypass；
  4. 未配 Key 时新闻照常原子提交 main，事实变化保留旧快照等待重试。
- 自建 RSS 订阅前缀由 `default_feeds_base()` 先读 `docs/CNAME`，缺省时按 `GITHUB_REPOSITORY` 推导 Pages 地址。要覆盖就在 Actions 仓库变量设 `FEEDS_BASE`（形如 `https://<你的域名>/feeds`），下一次巡检和同轮渲染都会用它。

### OpenCode Go 临时接管 CI

在 Actions Secrets 加 `OPENCODE_GO_API_KEY`，Variables 设置：

- `OPENCODE_GO_ENABLED=true`：显式启用；留空或 false 即走旧流程。
- `OPENCODE_GO_UNTIL`：可选的订阅截止时刻。不设时持续优先用 Go，失效或不可用时自动回退旧流程；填写必须带时区，如 `2026-12-16T18:00:00+08:00`（仅格式示例）。格式错误或已到期都跳过 Go。
- `OPENCODE_GO_MODEL`：默认 `deepseek-v4.1-flash`。`AI_REVIEW_MODEL` 只用于原有后端，回退 Gemini 时不会混用 Go 的模型名或 Key。
- `AI_BODIES_LIMIT`：正文篇数上限，默认 0（不限）；已有译文不重译。
- `AI_BODIES_BUDGET_SECONDS`：CI **每个正文翻译步骤**的墙钟上限，默认 900 秒。每日任务从第一步起算同一个截止时间，给渲染、校验、提交留最后 180 秒；Go 和机翻启动时各取「当前剩余时间」与单步上限的较小值。设 0 取消单步上限，整轮截止仍生效。时间不足就跳过翻译，篇目留在 pending。Go 的请求与退避共用步骤截止；机翻逐块按剩余时间限制请求超时，晚于截止的整篇留待重试。本地 Gemini 等后端在两篇之间检查预算。主巡检超时、或正文抓取中断导致产物校验失败时，本轮保留上次已发布的结果。

Go 有效时优先完成档案核查、新标题润色和待译正文。

- **瞬时错误**（429/5xx/网络抖动）先按 `Retry-After`（缺省 5s，封顶 30s）重试一次，仍失败才熔断；400/401/403 配置错误不重试。
- 熔断日志带原因（HTTP 状态 / `finish_reason` / 异常类型）；每次请求的 `usage.opencode.allowance` 逐条打印（核查段与正文步骤收尾各汇总一次），用来区分短期限流、额度用尽与服务故障。
- 熔断后：核查和标题立即用 Gemini 重试当前任务，后续任务沿用旧通道；正文留 pending，交给随后的 `--mt-bodies` 机翻，**正文不回退 Gemini**。核查与正文是两个独立进程，各至多探测失败一次。语义证据校验不过仍拒绝补丁，不绕过证据闸门。

**CI 正文（Go）**：用 `--ai-bodies --ai-bodies-go-only`，成功写 `translator=llm`。优先整篇译，每次请求上限 32,768 输出 token；按 1.5 个源字符约 1 个输出 token 估算，超过 49,152 字符或整篇返回 `finish_reason=length` 时，按 Markdown 段落和围栏边界分段。每块至多 24,576 字符、每篇至多 8 块；纯代码等无需翻译的块原样保留，其余逐块检查中文、长度、围栏内容和行内结构。切不动或任一块验收失败，整篇留 pending（只影响该篇）。Gemini 正文仍用 12,000 字符与 8,192 输出 token 上限，供本地可选。未启用 Go 时该步骤直接退出。`--render-only` 在两种正文翻译后统一更新视图。

**CI 正文（机翻）**：`--mt-bodies` 走 Google gtx。**代码块、行内代码、链接/图片目标、HTML 标签与裸 URL 都不进翻译接口**（占位后逐字还原），因为 gtx 会把 URL 路径里的英文词翻掉，导致链接 404。任一翻译块请求失败或丢失占位符，整篇留在待译队列。同样受 `AI_BODIES_BUDGET_SECONDS` 约束（默认 900 秒），到点剩余留给下一轮。

接口与范围见 [Go 官方文档](https://opencode.ai/docs/console/go/)。请求使用项目自己的 User-Agent 和会话标识；需在 Go 控制台允许 DeepSeek 所需的 Global 区域。建议关闭 Extra Usage，避免超额按量扣款；截止开关不代替取消自动续费。

本地维护仍以 agent 精译为交付标准；上述配置只用于 CI 增量处理，不要在本地批量调模型或机翻来替代 agent 精译。

MT 和 Go 都逐字沿用同篇 `.en.md` 的 `original_title`。旧英文快照缺该字段时，从当前 `articles.json` 按厂商和 slug 取已回填的原题；两处都没有就留空。用 `--mark-translated` 升级译文时，中文文件里已校定的原题优先保留。

### 免费层限流 / 模型下线的自动回退

Google 不公开免费层具体限额（只在 AI Studio 控制台显示；RPD 太平洋时间午夜重置；按项目而非 Key 计数）。`ai_review.py` 的保护：

1. **模型回退链**：首选模型 404 / 免费层未开放（400 模型类错误）→ 依次尝试
   `gemini-3.8-flash → gemini-3.7-flash → gemini-3.6-flash → gemini-3.5-flash
   → gemini-2.5-flash → gemini-3.5-flash-lite → gemini-3.1-flash-lite
   → gemini-2.5-flash-lite`（均经 [pricing 页](https://ai.google.dev/pricing) 核实免费层
   "Free of charge"，2026-09-15）。完整 Flash 系按新到旧排（严格 JSON + 逐字证据对能力最敏感），Lite 系垫底（更弱但限额更宽）；不纳入 preview 模型（弃用通知期太短）。`AI_REVIEW_MODEL=<id>` 把该模型插到链首，其余仍兜底。
2. **429 短期限流**（RPM/TPM，按模型独立计量）：尊重 `Retry-After`，否则按 5 / 10 / 20 / 40 秒退避，最多重试 4 次；仍不缓解就换下一个模型，全链都限流才按额度耗尽终止整批。
3. **429 当日额度（RPD）耗尽**：错误体含 `PerDay` / `per day` / `RPD` 等特征时立即抛 `AiQuotaExhausted`，**只调一次、不重试、不消耗后续厂商**。crawler 终止本次 AI 环节，变化厂商全部保留旧快照，新闻 / 渲染照常。多个模型连续 5xx 时抛 `AiServiceOutage`，同样处理。
4. **熔断**：非额度类错误（Key 无效、网络）连续 3 个厂商失败即停止，全部保留旧快照。
5. **失败冷却**：单厂商核查持续失败（如证据闸门不过）时按 **1 / 2 / 4 / 7 天**退避，冷却期内不触发调用。状态记在 `llm-intel-state.json` 条目的 `ai_attempts / ai_retry_after / ai_last_error`；核查成功或人工不带 `--ai-review` 跑一次即清除。
6. 5xx / 网络抖动：同模型短重试后再换模型；400/401/403 配置错误立即报错，不换模型。
7. **墙钟预算**：单厂商核查受 `MAX_REVIEW_WALL_SECONDS`（默认 900s）约束，单次请求 `timeout=180s`；超预算即放弃该厂商、保留旧快照，下次重试。CI 的 `timeout-minutes: 60` 是第二道保险。

日志标记：`[warn]` 回退 / 退避、`[ai-quota]` 日额度终止、`[ai-outage]` 服务故障终止、`[ai-abort]` 连续失败终止、`[ai-cooldown]` 冷却跳过、`[ai-error]` 单厂商失败（保留旧快照并计入冷却）。

### CI 自动采纳

- 巡检（`.github/workflows/refresh-intel.yml`）把档案更新（`profile_overrides.json` + 重渲染的 README）、快照、新闻**一次原子提交**，不分两段（两段之间失败会静默丢失事实变更）。
- **不要再建 `ai/intel-update` 分支**：巡检不读它，测试有守卫防止该步骤复活。
- 不需要人工审核：补丁必须带**页面原文逐字证据**，定位不到就整条拒绝；每条改动留 `_evidence` + `_summary`，可追溯，改错 `revert` 即可。
- 快照随巡检更新到 main：同一批页面文本第二天不会再触发 AI，有新的真实变化才重新核查。

### 人工回退手段（撤销 AI 的动作）

| 情况 | 操作 |
|---|---|
| 不认可某次 AI 更新 | **`git revert` 那次巡检提交**（提交信息以 `chore(ai):` 开头）；AI 从未碰 `provider_profiles.py` |
| 已合并但发现有误 | 编辑或删除 `profile_overrides.json` 中该厂商的键，重跑 `python crawler_llm_intel.py --no-browser --no-news`，即恢复人工基线 |
| 想把某厂商打回重查 | 删除 `llm-intel-state.json` 中该厂商的快照条目，下次 `--ai-review` 强制重查 |
| 想临时关掉 AI | 本地不带 `--ai-review`（只更新快照）；CI 关闭 `OPENCODE_GO_ENABLED` 并移除 Gemini / Anthropic Key（事实变化只标记、新闻照更；正文仍可机翻） |

本地复现 AI 核查：

```bash
export GEMINI_API_KEY=AIza...          # Windows: set GEMINI_API_KEY=AIza...
python crawler_llm_intel.py --only <vendor_id> --ai-review --no-browser
# 可选：AI_REVIEW_MODEL 钉死首选模型（仍有免费层回退链兜底）
#       AI_REVIEW_BACKEND=anthropic 改用 ANTHROPIC_API_KEY
```

### 本地 AI 核查（无 API Key 的正式通道）

Gemini 免费层 RPD 耗尽，或希望本地 agent 亲自核查时：

```bash
python crawler_llm_intel.py --review-export          # 组卷：待核查厂商 → .ai-review/packets/<vid>.prompt.md（指纹登记在 .ai-review/manifest.json）
# 让本地 AI 阅读核查包（与远端模型所见 prompt 完全一致），
# 按包尾「输出格式」写 .ai-review/packets/<vid>.json；无事实变化填 {"changed": false}
python crawler_llm_intel.py --review-apply           # 过同一道逐字证据闸门后入库并前进快照
```

- `--review-apply` 只重抓有待应用补丁的厂商，按证据的 URL 对照**当次页面**原文；`--only` 可再限定厂商。manifest 指纹记录导包时的本地状态，供追溯。
- 给本地 agent 的标准指令：「处理 .ai-review/packets/ 下所有 prompt.md，按包尾输出格式填同名 json」。
- 证据失效的补丁保留原文件和旧快照。`changed: false` 只在当次核查材料及实抓快照与导包时一致时采纳；收到 `[local-reject]`（材料已变）就重新导包。补丁采纳成功后才改名为 `.json.applied` 并推进快照；导包本身不推进快照。
- `.ai-review/` 已 gitignore；核查产物（overlay / changelog / 快照）与远端通道用同一套校验规则。

## 维护「白嫖攻略」

README 的「白嫖攻略」**不是手写 Markdown**：爬虫写入 `LLM-GUIDE:BEGIN/END` 生成块（在快速开始之前），依据 `provider_profiles.py` 顶部的 **`GUIDE_META`** 渲染（AI 核查可通过补丁里的 `guide_meta` 更新归类）。

- `tiers`：`permanent` 新用户可用的常设免费用量；`recurring` 按周期刷新的常设额度；`onetime` 一次性赠额或试用；`limited` 限时免费或公测；`evaluation` 仅供非生产评估或研究；`selfhost` 开源权重自托管。周期刷新以免费档本身的条款为准。试用期、付费档、已停新购的旧档、申请制扶持分别写明适用条件。自带 Key 或免费自托管不算托管免费额度。
- `signup`：三值 + 空串。
  - `email`：邮箱 / OAuth 为主，或邮箱与手机号并列可选、无硬性通道；免信用卡。
  - `phone`：中国大陆账号体系以手机号为**必需 / 主**通道（`+86` 短信验证码，常伴实名）；邮箱只是可选绑定或海外入口、三方 OAuth 登录都不改变取值。
  - `card`：需绑卡验证。
  - 空串：不在攻略里，暂不标注。
  - **只有 `card` 是真门槛**：`phone` 与 `email` 同属免卡注册，A/B 类分级按 `signup != "card"` 判定。
  - 改成 `phone` 必须有注册页 / 官方文档的**一手证据**（issue #9），不许按「国内平台都用手机号」批量推断。`docs/index.html` 已有「手机号注册」分支。改完跑 `python crawler_llm_intel.py --render-only` 同步 `docs/feeds/quotas.json`（守卫 `test_committed_quotas_signup_matches_guide_meta`）。
- `scenarios`：`code` / `flagship` / `longctx` / `multimodal`（图片/视频理解与实时音视频交互）/ `image` / `embed` / `deploy` / `credit` / `referral` / `student`。
- `short`：一句话额度摘要；`tip`：防扣费提示；`pick`：懒人首选推荐语，渲染为攻略第 0 节，按厂商编号排序。
  - 首选只推荐新用户无需充值或付费订阅、可通过 API 使用的常设免费模型或定期刷新额度。写清官方可核实的模型或套餐及用量边界。
  - 平台有常设免费路由和明确的刷新额度时，可推荐路由入口，并写明模型会轮换。
  - 公测、限免、首登赠额、临时上游模型放到对应档位或场景。
  - 渲染时用生效的 `tiers` 检查是否含 `permanent` 或 `recurring`，用 `signup` 标注需绑卡的平台。

#### signup 取值证据（issue #9，2026-11-15 一手核实）

注册页均用无头浏览器实际渲染取字（JS 壳不算证据）。改值前回访这些官方页复核，链接失效就同轮更新。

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

边界：`phone` 指「手机号为必需 / 主通道」，不是「页面上只有手机号一个入口」；真正并列可选（谁都不是必需）时记 `email`。

### 懒人首选速览图与更新流水线

README 顶部的「懒人首选速览」是 **`docs/images/top-picks.svg`**，由 `render_picks_svg()` 从 `GUIDE_META` 生成，随 `--render-only` / `--guide-render` 重写。**不要手绘 PNG**（名单一改图就过期）。测试 `test_picks_svg_matches_guide_meta` 对撞磁盘文件与现渲染结果，改完 `pick` 不跑渲染就会红。

本地（含 coding agent）更新推荐的固定流水线：

```bash
python crawler_llm_intel.py --picks-audit    # ① 联网：只抓首选厂商的官方页
python crawler_llm_intel.py --guide-render   # ② 离线：重排攻略块 + 速览图
python crawler_llm_intel.py --render-only    # ③ 离线：档案也改过时同步 quotas/订阅源视图
python -m unittest -v tests.ci_suite         # ④ 门禁
```

- ① 输出：`ok` = 抓到了；`sparse` = JS 渲染壳（静态抓不到事实，要看官方页或用浏览器）；`FAIL` = 抓取失败；`快照：一致 / 已变化 / 无记录` = 与上次巡检相比有没有变；`（请求的 … 被重定向）` = 官方页搬家（如 `groq.com/pricing` 跳首页、Gemini 文档迁到 `aistudio.google.com`），先把 `llm-intel.yaml` 的源地址改准，再谈额度数字。审计**只读**，不写快照。
- ② 只重排 README 攻略块与 SVG，不联网、不碰其他产物；连跑两次零改写（测试 `test_guide_render_mode_rewrites_only_the_guide_block`）。`--render-only` 按契约不碰 README。

### 过期活动自动隐藏

「限时 / 易变信息」一节与厂商表三列时效字段（`promotions`「邀请 / 特惠活动」、`free_quota`「注册福利」、`validity`「额度有效期」）无需手工维护。爬虫按两类判据识别已翻篇的片段：写明截止/结束日期（`YYYY-MM-DD`、`YYYY年M月D日` 等）且已过当天；或把免费期终点写成收费起点（「将于 X 起按次收取调用费用」）且该日已过。命中即从展示层摘掉（README 与 `docs/feeds/quotas.json` 同步），**前端不复述过期活动**。档案字段与 `_evidence` 保留原句，AI 核查照样看得见，所以到期活动不必急着从档案删。

改元数据后用 `python crawler_llm_intel.py --only <vendor_id> --no-browser` 验证单厂商；提交前跑全量巡检生成完整攻略区块。攻略区块不含时间戳，无内容变化时不会改写。

## 订阅源显示名（FEED_ALIASES）

RSS 频道标题、OPML 条目、`llm-news-feeds.md` 标题、`vendors.json` 四处用**同一个名字**：默认取 `display_name` 去掉末尾括号限定（`通义千问 (阿里云)` → `通义千问`），例外才查 `provider_profiles.FEED_ALIASES`。

- **默认不改名**：`Anthropic Claude`、`Cloudflare Workers AI`、`Meta Llama`、`Groq Cloud` 这类完整名保持原样，去掉公司名 / 平台名反而丢信息。
- 只在回落名对普通读者不友好时加别名，目前只有 `StreamLake` → `快手万擎`。
- 别名**不带括号限定**（阅读器侧栏会截断）；只能给**有动态源**的厂商（守卫 `test_feed_aliases_cover_only_news_vendors`）。
- 合并流的频道名 / OPML 分别是「全部厂商 · 官方动态」「All Vendors · Official News」「全部厂商 · 一条订完」。
- 改完跑 `python crawler_llm_intel.py --render-only` 重排四处产物。feed **文件名**（`llm-news-<vendor_id>.xml`）是订阅地址，**不要改名**，否则订阅者会断流。

## 标题汉化与 AI 优化

中文标题按来源分两层：

- **新抓到、尚未进归档的文章**：标题走 `translate_to_zh`（Google 公开接口 + `.translate_cache.json` 缓存；纯模型 id / 含型号 / 纯专名标题不翻）。CI 缓存靠 GitHub Actions cache 续命，被逐出后译文可能变化。
- **已进归档 `llm-news/<vendor>.md` 的文章**：归档里该 URL 的标题已是中文，就**原样沿用**（`Article.zh_title`），不再重译。沿用前先过品牌复原（`_restore_brand_names`：原文确实写着该英文品牌时，把音译换回英文）；另有守卫扫描全部产物，禁止品牌音译残留。
- **归档行的三种状态**（决定次日会不会再动它）：
  1. 可见标题含汉字 → 冻结译文，不再翻译。
  2. `<!--orig:X-->` 与可见标题**完全相同** → 冻结「判定留英文」（如产品名 `Grok Imagine API`），不再翻译。注释丢了就退化成「还没汉化」，会被机翻改写。注意：同形态里也有抽取 artifact（如 `llm-news/minimax.md` 的 `width` 等参数名、`llm-news/deepseek.md` 的 `deepseek-chat` 等日期段名），照旧冻结，但别当成人判过。
  3. 可见标题是英文且**没有**注释 → 机翻失败留下的，下一轮继续试（机翻失败不写注释，所以状态 2 是无歧义的冻结信号）。
- 读归档时会 `html.unescape` 标题与注释（`--rebuild-only` 直读 `.md`，不做这步会把 `&amp;` 漏进产物）。
- **同篇双入口折叠**（`_dedup_same_title`）：标题+日期完全相同、或一条是锚点卡（`/blog#…`）一条是直链的同名条目，视为同一篇，锚点卡折进直链（优先级：直链 > 锚点，其次 URL 更短）。两条都是直链且日期不同则不动，那是真同名文章。

所以想优化某篇标题（人工润色或 AI 重译），**唯一编辑点是 `llm-news/<vendor>.md` 里那一行**。`docs/feeds/*.xml`、`docs/feeds/articles.json`、`llm-news-feeds.md`、README 总表都从归档重建，直接改等于白改。`articles.json` 第 5 列 `original_title` 保留英文原文，供重译对照。

巡检启用 `--ai-titles` 时，首次收录的英文标题按预算分批润色，模型以编号文本返回译文，写进归档后冻结。事实核查已熔断、或标题润色遇到整批限流 / 服务故障时，本轮剩余标题回落 Google 机翻；已成功的批次保留译文。

两个已知取舍：官方日后改标题，我们停在旧译文（改归档那一行即可）；Google 机翻的新标题同样会被冻结，不过 CI 的 `--ai-titles` 在冻结前已润色一轮，只有 LLM 不可用的日子才落到机翻。

### 把仍是机翻的冻结标题补润色：`--repolish-titles`

标题润色只在**首次收录当天**跑一次、结果进归档即冻结，所以「那天通道不可用」会留下永久的机翻标题（2026-12 实测：近期 26 条标题里 22 条是 Google 机翻，其中 4 条有硬错 —— agents 译成「客服人员」、Claude Code 拆成「Claude 代码」、alignment 译成「一致性」、整条留英文）。补润色走脚本，**不手改归档**：

```bash
python crawler_llm_intel.py --repolish-titles --repolish-dry-run   # 只打印候选与将写入的标题
python crawler_llm_intel.py --repolish-titles                      # 改归档标题 + 台账 title
python crawler_llm_intel.py --render-only                          # 重排视图（articles.json / RSS / 页面）
python crawler_llm_intel.py --repair-body-titles                   # 语料 frontmatter 的 title 对齐索引
```

- 候选判据由 `_looks_like_machine_title` 自证：① 可见标题是中文且与「拿英文原题重跑一次机翻」逐字相同（LLM 稿不会撞上）；② 可见标题没有汉字、又不是「有意留英文」形态（`<!--orig:-->` 与可见标题同名）。纯型号行不算。
- 只改 `llm-news/<vendor>.md` 的行内链接文字：日期、`<!--orig:-->`、`<!--url:-->` 与其余字节原样保留；台账只同步「旧标题与可见标题逐字相同」的行；视图与语料 frontmatter 一律不碰，交给后面两条命令。
- 默认只看最近 30 天、最多改 40 条（`--title-since` / `--repolish-limit`），可用 `--only` 分批；幂等，重跑不会重复改。

### 刷新产物：`--render-only` 与 `--rebuild-only`

改完归档想本地立即刷新产物（不等 CI、不跑全量抓取）：

```bash
python crawler_llm_intel.py --render-only
```

- `--render-only` 只重排**视图**（`docs/feeds/*.xml` 与各类 JSON、`docs/digests/*.md`、`llm-news-feeds.md`、OPML）。**不写归档、语料、台账、快照，不渲染 README**；零网络请求，幂等，任何时候都能安全重跑。`feeds_base` 默认从 `docs/CNAME` 推导，覆盖用 `--feeds-base`。
- 要连**归档本身**一起重排（改了排序、标题折叠、汉化沿用等抓取路径逻辑）才用 `--rebuild-only`。它也零网络请求，但会按抓取规则重写 `llm-news/*.md`，包括折掉「同标题 + 一锚点一直链」的影子行。这类 diff 要逐条判断是否为预期折叠，不要默认接受。只改过 XML 没同步归档的条目会被拉齐成归档现状，这属于修正。
- 归档条目缺发布日期时，跑 `python crawler_llm_intel.py --backfill-dates`：只访问**缺日期**条目的文章页，从 JSON-LD `datePublished` / `article:published_time` / `<time datetime>` 回填（分批礼貌抓取，单次上限见 `DATE_BACKFETCH_LIMIT`；解不出就留空，绝不猜）。日期决定排序与是否进合并流，回填后用 `--rebuild-only` 刷新。

### 英文原文回填（`--backfill-orig`）

`<!--orig:…-->` 是 AI 重译标题的对照素材，也是 `articles.json` 第 5 列 `original_title` 的来源。`--backfill-orig` 逐篇访问「可见标题已汉化、但归档没存原文」的条目，只补注释，不动可见标题 / 顺序 / 日期。

- **锚点行不发请求**：URL 带 `#` 的行是单页列表的合成锚点，访问它拿到的是列表页标题，写进去就是假原文。
- **台账 `.backfill_orig_ledger.json`**（同 `.translate_cache.json`，不进 git，CI 走 actions/cache）：记「这一页给不出原文」（`none`）和站方的**稳定**拒绝（`http-403/404/410` 等 4xx），下轮不再打。`408/425/429`、5xx、超时、连接失败**不记账**，下轮再试（与 `_fetch_with_requests` 的可重试集合一致）。每 25 条增量落盘。台账是缓存不是判决，删掉文件就重新尝试。
- **别同时跑两轮**：没有跨进程互斥，并发会互相触发限流，还会竞争写同一份归档。
- **`--only` 可分批**：`python crawler_llm_intel.py --backfill-orig --only huggingface` 只处理一家，避免整批 403 的厂商在中途烧光配额。

CI 在爬虫**之前**跑这一步（回填的原文当轮进产物），失败不阻断巡检（`continue-on-error`）。

## 正文语料维护

### 本地精译前先回捞失败正文

本地精译、正文补齐等维护流程须先检查本轮范围内的 `fetch_failed`：`.en.md` 中字段是 `status`，`docs/feeds/bodies.json` 中是 `en_status`。它们不在 `pending_translation_keys` 里，待译队列清零不代表失败正文已处理。

```bash
python crawler_llm_intel.py --fetch-bodies --allow-browser --fetch-vendor <vendor_id>
```

默认就会重试 `fetch_failed`，无需 `--refresh`；可按厂商分批。仍失败的由本地 agent 逐篇打开官方原文核实，取得真实正文后补回英文语料，再逐段精译并登记 `translator: agent`。仍不可读的保留失败状态与空正文，在交付中列明未恢复项及原因。不得凭标题或摘要编正文，不得把失败项直接加入待译队列；已有真实中文译文的不重抓。

**抓不到的行会退避**（`.body_retry_ledger.json`，同翻译缓存：不进 git，CI 走 Actions cache，删掉即恢复每天重试）。按失败性质分三档：

| 失败性质 | 判据 | 下次再试 |
|---|---|---|
| 页面没了 | `404 / 410` | 180 天后 |
| 临时故障 | 没拿到响应 / `429` / `5xx` | 1/2/4/7/14/30 天阶梯 |
| 确定性失败 | 拿到 200 却没有正文、`403` 反爬 | **一次就退 30 天** |

抓成功即清账。立刻重试窗口内全部行用 `--ignore-body-retry`（`--refresh`、`--retry-unreadable` 同样绕过退避）。「连续失败」按**同一环境**计：本地与 CI 各存各的台账，因为出口 IP 与浏览器能力不同，两边观察不能互相覆盖。

**核实过的失败要落成状态**：退避台账按机器存，换机器或缓存被逐出就会重试；「已确认取不到」是结论，要写进语料：

```bash
python crawler_llm_intel.py --mark-unreachable <slug> \
    --unreachable-note "Cloudflare + 客户端渲染：requests 200 仅 JS 外壳，无头 Edge 为 403"
```

- `unreachable` = **已核实**这条管线取不到正文（反爬 / 客户端渲染 / 已下线 / 非文章页面）：正文清空、退出每日重试、清掉退避账；`--retry-unreadable` 可重看。
- 它和 `index_page`（「这不是文章」）是两件事。别拿 `index_page` 当「别抓了」的开关：会让读者和维护者误以为是目录页，本地 `--allow-browser` 回捞也会跳过它。
- 退避只改「下次什么时候试」，**不改判据**：`fetch_failed` 仍是「正文没拿到」。
- 正文有变更后同轮跑 `--render-only` 和门禁，产物随源一起提交。

### 页面家具清洗预览

```bash
python crawler_llm_intel.py --furniture-preview
python crawler_llm_intel.py --furniture-preview --furniture-rule R8 --furniture-path docs/articles/openai/xxx.en.md
```

只读。默认扫描中英文正文，按规则汇总受影响篇数、行数与移除的链接目标，每条规则展示前三个命中的上下文。`--furniture-path` 可重复，查看指定文件的全部命中；`--furniture-rule` 聚焦某条规则；句内变动记为 `INLINE`。预览对账链接目标多重集、代码围栏和二次清洗结果，有异常返回 1。

### 翻译批次 QC（`--translation-qc`）

本地精译一批正文后，先跑只读 QC，再 reconcile / 提交：

```bash
python crawler_llm_intel.py --translation-qc          # 默认检查 git 改动/未跟踪的 docs/articles/*.md
python crawler_llm_intel.py --translation-qc --qc-path docs/articles/openai/xxx.md
```

- 范围：中文稿或英文源相对 HEAD 有新增或修改时，检查对应的现存中文稿，每篇一次。`--qc-path` 点名译稿，`--qc-base` 改起点。每日巡检在重排前跑；常规 CI 按 PR 或推送的基线跑。
- **硬问题（退出码 1）**：已知 `original_title` 丢失或被 MT / LLM 改写、代码块与英文源不一致或数量不同、译文多出英文源没有的链接、U+FFFD 替换字符、乱码。
- Groq 的 GitHub 提交页从结构化差异读原始行，恢复 Markdown 示例和缩进；缺文件或差异数据截断时记 `fetch_failed`。任一侧把代码围栏写进行号表，增量 QC 也报错。
- 每日 LLM 和 MT 译稿写入前复用同一套代码块检查。漏块、改动代码、围栏写进 Groq 行号表时，该篇留在待译队列，同批其他篇继续。
- **提示（不阻断）**：英文源有链接未出现在译文。目录、作者栏、追踪串等结构差异也落在这里，需人工判断，别把 WARN 当泄漏。
- **链接差异只是信号**：英文源也是抓取快照，站方可能已改址。修 URL 前先打开目标核对，别直接把英文源的 URL 抄回去。
- 品牌词译法在精译时按上下文判断。
- 链接身份复用 `normalize_url`，并把 www / 自链接 / `__hs*`、`_gl` 追踪参数折成同一形态；命令只读，不写文件。
