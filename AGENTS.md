# AGENTS.md — 在本仓库工作的 agent 须知

本仓库是中文 LLM 厂商免费额度情报聚合器（GitHub Pages）。产物由 `crawler_llm_intel.py`
生成，人 + agent 共同维护。**动手前先读 `CONTRIBUTING.md`**（标题翻译、AI 核查通道、
CI 流程的细则都在那）。本文件只放最容易踩、踩了会返工的硬规矩。

## 正文语料翻译：本地一律 agent 精译，MT 只是 CI 的糙覆盖

这是最容易搞反的一条。语料在 `docs/articles/<vendor>/<slug>[.en|].md`，ledger 是
`docs/feeds/bodies.json`，`translator` 字段标明一篇中文是怎么来的：

| 值 | 含义 | 谁产生 |
|---|---|---|
| `agent` | **人工/agent 逐段精译**，质量最高 | **本地** |
| `native` | 源站本身就是中文，无需翻译 | 抓取时自动 |
| `mt` | Google 机器翻译，**糙覆盖**（术语/品牌可能翻坏） | **CI 每日** |
| `llm` | LLM 通道精译（`--ai-bodies`；口径与 agent 相同，模型一次成稿） | **CI 每日**（Go 通道）/ 本地（可选） |

**规矩：**
- **本地要处理待译正文时，一律由 agent 亲自精译**（写 `.md` 标 `translator: agent`，
  或 `--mark-translated`）。**不要在本地跑 `--mt-bodies` 来"代替"精译**——机翻是
  CI 那条不卡额度、求当日覆盖的路子，不是本地的交付标准。
- CI 分工：每日巡检先跑 `--ai-bodies --ai-bodies-go-only`（Go 有额度时出 `translator=llm`，
  精译口径、一次成稿，但没有本地 agent 逐段过一遍），剩余 pending 再交 `--mt-bodies` 出机翻
  （`translator=mt`，无额度墙、长文也能覆盖）。`mt` 是临时糙稿，**重点篇之后由本地 agent 重译、
  覆盖同名 `.md` 升级为 `agent`**；`llm` 稿要不要再升级是偏好问题（本地批量升级时
  一般一并覆盖）。升级走 `--mark-translated`（**已 translated 的行 reconcile 不会再吸收**，
  只改磁盘不会更新 ledger 的 translator）。
- 翻译口径（agent 与 LLM 都遵守）：品牌/模型/产品/术语留英文原样（Claude、GPT、LoRA、
  MCP、token、API、RAG、Hugging Face…，绝不音译）；忠实逐段、不增营销词/总结/漏段；
  保住 markdown 结构，``` 代码块内的代码与 URL **一个字都不动**。
- **页面家具在中英两侧落盘口统一洗**：`fulltext.strip_page_furniture()` 是判据的**唯一正本**，
  三个中文写入口（`--mark-translated`、`--ai-bodies`、CI 的 `--mt-bodies`）、中文原生页、
  以及**英文侧落盘**都过它——只在脚本里洗一次没用，第二天巡检的新稿又会把站件带回正文。
  （英文侧此前只洗串级，实测站件残留的大头就在英文侧：`Loading…` 536、`View all` 409、
  `Upvote` 1755 处，所以判据扩到两侧是必须的，不是可选。）
  判据有两种精确度：**行级**——整行等于站件闭集标签（`分类`、`标签：`、`分享本文`、
  `下载全部图片`、`相关新闻`、`阅读更多`、`联系销售`、`试用 ChatGPT`、`返回博客`、播放器倍速、
  加载占位、`Upvote`/`Published`/`Read paper`、`了解更多`/`加入社区`…），或结构块
  （Meta 新闻模板中边界完整的分类/标签值；
  **连续 ≥2 行**的标签筛选链接块 `- [x](…?tags=y)`；只由 `•`/`·`/`/`/不可见字符组成的整行，数字之间的 `/` 保留）；
  **串级**——句内的无障碍提示（`⁠（在新窗口中打开）` / `(opens in a new window)`，实测 4290 处）
  按 `[文字](url)` 切开只改文字段；显示文字全是不可见字符的**锚点图标链接**（`## [​](…#节)标题`）
  整条删，但只删 `_droppable_icon_targets` 坐实「删了不减少指向」的三种（同页锚点 / 本文另有出现 /
  本行标题自己的锚点），唯一指向别处的一律留着。第一条标题之前的导航碎行、头图裸媒体链接、
  以及开头的站点字标可清理。字标（R8）必须在第一条标题之前，且出现在从正文开头
  连续识别出的站件中。标题之后独立成行的品牌词保留。OpenAI 官方文章里只含
  「作者」标题和机构名 OpenAI 的组件（R18），在文末或紧接同级及以上章节时整块清除。
  有个人署名、作者简介、链接或边界不明的区块保留。
  OpenAI 客户案例的档案字段与紧邻的成效短行保留。Hugging Face 的 HTML 抽取可按
  组件标识跳过已确认的投票、登录及上传控件，共用 Markdown 落盘清洗作为兼容路径。
  **``` 代码块内部一个字不动；URL 段与链接外的同名词都不动**（`我们建议在新窗口中打开这个页面`
  这种正常句子必须留着）。不变量按**链接目标多重集**判：`![](x.png)` 这类空 alt 图片整段不动；
  显示文本被提示串占满的链接改写成 `[url](url)`——塌成裸 URL 会让相邻几条黏成 `https://ahttps://b`，
  也没法再查多重集。
  「延伸阅读/继续阅读」、作者简介、目录、配图、推荐标题与链接都保留。标题、日期或图片形状
  只能提供线索，不能据此删除整段或截到文末。Hugging Face 的评论只清登录/注册、相邻上传
  控件与能确认的投票头像列表，讨论、作者补充与后续区块保留。独立站内返回链接只在正文边界
  且确实指向无筛选、无锚点的列表页时清掉。加一条判据就同轮加一格守卫测试
  （`TestPageFurnitureStrip`）。
  历史正文用同一函数回填，不另写第二套判据；回填要带对撞证据（独立实现一遍朴素删除，
  与链接感知版逐行对撞，删掉的 URL 必须逐个等于「被判为可删的图标目标」，其余逐字保全）。
  删完 `.md` 的 frontmatter `body_sha` 要重算；**台账 `body_sha` 跟的是英文侧**，且只同步
  「改前本来就对得上」的行——`mark_translated` 历史不回写它，本就有陈旧值，不借机一并纠。
  仍然**不删正文本体**：卡片列表的标题行、TOC、关于作者段落都留着，只删独立成行的站件。
- **公式与逐字动画在抽取口就该收成一行**：KaTeX/MathJax 的 DOM 是「一个符号一个 `<span>`」，
  `_blocks` 早先把行内容器继续下钻，一个字一段——实测 poolside/modular/minimax 三页
  212/285/389 个单字符行。现在「纯行内容器」整块按 `_inline` 输出一行；公式只留**一份**表示
  （优先 `<annotation encoding="application/x-tex">` 包成 `$TeX$`，拿不到就退化成只读 `<math>`
  子树压一行）——同一公式在 KaTeX 里有三份（MathML 字形 / TeX 源 / `aria-hidden` 的逐字 HTML）。
  两条边界都是踩出来的：公式容器判据**只认 `<math>` 与 `.katex`/`mjx-container`**，写成
  「子树里有 `<math>` 就算」会把整篇正文当一个公式吃掉；分隔符行的字符类**不许含 `|` `-` `_`**，
  否则我们自己生成的 `| --- | --- |` 表格分隔行会被删掉。
  **存量 53 个文件的碎片不做本地「拼接修复」**：实测拼出来的是
  `BingoarbitrarycodeexecutioninModalsandbox!`（空格全丢）与 `123456789`（把 9 个条目并成数），
  比原样更坏；修复只能重抓，而 `zh_status=translated` 的行按规矩永不被重抓冲掉、
  `en_status=ok` 的行 CI 默认也不重抓——所以存量要动就得显式点名重抓。

## 批量本地精译的正确做法（>几篇时）

**本地精译、正文补齐等维护流程也必须处理 `status: fetch_failed`（台账字段为
`en_status`），不能只清待译队列就宣告完成。** 先盘点本轮范围内的失败项，用
`--fetch-bodies --allow-browser` 分批回捞（可用 `--fetch-vendor` 限定厂商）；该命令默认
就会重试 `fetch_failed`，无需 `--refresh`。自动回捞仍失败时，逐篇打开官方原文核实，
能取得真实正文的补回英文语料，再由 agent 精译；仍不可读的**先留在 `fetch_failed`**
（它会按失败性质退避重试：确定性失败一次退 30 天、临时故障走短阶梯），在交付中列明
未恢复项及原因，不编造、不直接塞进翻译队列。已有真实中文译文的行不重抓。

**核实过、确认这条管线取不到的行，标 `unreachable`**（`--mark-unreachable <slug>`，
用 `--unreachable-note` 把结论写进 frontmatter）：正文清空、此后默认不再重抓，
`--retry-unreadable` 可重看。它和 `index_page`（「这不是文章」）是两件事，别混用——
后者会让读者以为这篇是目录页。

分片交翻译子代理各写若干 `.md`（`translator: agent`），**控制者单点收口**：
`reconcile_translations` 从磁盘吸收译文更新 ledger → `validate_bodies` 过 schema →
提交。**以磁盘为准，不信子代理的"已完成"报告**（报告可能乐观/漏篇/夹英文）：
reconcile 后必查 `pending_translation_keys` 归零、并对每篇新 `.md` 扫 CJK 占比与长度，
把英文漏网/过短挑出来重做。

## 更新「懒人首选 / 白嫖信息」（本地 coding 工具用这条流水线）

推荐语的唯一源是 `provider_profiles.py` 的 `GUIDE_META`（`pick` / `short` / `tip`）与厂商档案字段；
README 攻略块与 `docs/images/top-picks.svg` 都是它的**视图**。改推荐不要手改 README / SVG：

```bash
python crawler_llm_intel.py --picks-audit      # ① 只抓首选厂商官方页：额度原句 + 快照是否变化（只读）
#   → 按输出改 GUIDE_META / 档案（sparse = JS 渲染壳，必须开浏览器或看官方页，不许凭印象写数字）
python crawler_llm_intel.py --guide-render     # ② 不联网，重排 README 攻略块 + 速览图
python crawler_llm_intel.py --render-only      # ③ 档案字段也改过时跑，同步 quotas.json / 订阅源视图
python test_workflow_and_review.py             # ④ 门禁（含「SVG 与 GUIDE_META 不同步」守卫）
```

`--picks-audit` 的输出标记：`ok` 正常 / `sparse` JS 壳（静态抓不到事实）/ `FAIL` 抓取失败；
`快照：一致 | 已变化 | 无记录` 表示与上次巡检相比该页有没有变；`（请求的 … 被重定向）`
说明官方页搬家了（如 `groq.com/pricing` 跳首页、Gemini 文档迁到 aistudio.google.com）。

## 周报 / 月报策展与历史回填流程

- **模型发布雷达（`model-releases.json`）严格只收第一方原厂模型发布**：由 `THIRD_PARTY_HOST_VENDORS` 与
  `FIRST_PARTY_MODEL_FAMILIES` 联合把关，排除云/推理平台上新、第三方托管、HF 社区客座博客、下线弃用与竞品对比词，
  并按**时间正序**去重以保住首发日期。
- **周报 / 月报策展结果冻结在 `digest_curations.json`**（按 `weekly:YYYY-WNN` / `monthly:YYYY-MM` 索引）：
  已取消与下文重复的「本期要点」，改在开篇写一段 **30~260 字（建议 80~160 字）的连贯「本期总结」**，随后是额度变化、原厂模型发布与带标签精选。未经策展的期数**不猜测总结**，仅渲染去重清洗后的事实清单；已生成历史归档 `.md` 永久保留（仅 RSS 限制最近 12 期）。
- **精选规则（以开发者实质性帮助为主轴，宁缺毋滥）**：
  周报最多 **5 篇**、月报最多 **8 篇**（单厂商最多 **2 篇**），无合适文章时允许 `selected: []`；每条必须选自 5 个标签之一：
  `省钱`（账单/缓存/批处理/折扣/免费额度）、`避坑`（破坏性迁移/主力停服/限流/合规隐私风险）、`实测`（带数据的评测/量化/性能对比）、`工程`（可复用的 Agent/微调/部署/上下文方案）、`工具`（CLI/SDK/MCP/开源可商用工具或权重）。
  排除与 `releases` 重复的模型公告、冷门单模型常规下线、纯企业大客户案例及无实质动作的公关通稿。
- **Gemini Decision 1 增量预评分（`--score-articles` → `digest_scores.json`）**：
  每日巡检可增量调用 `gemini-decision-1`（Decisions API，零输出 token）对新文章做排除闸门与 0~3 分实用价值评估，结果缓存在 `digest_scores.json`，`build_digest_packet` 会据此排序并把 `decision` 预评分透传给策展 Agent。
- **本地 agent 回填 / 精编历史期数的标准流水线**：

```bash
python crawler_llm_intel.py --score-articles                   # ① 可选：对未评分文章增量跑 Gemini Decision 预评分
python crawler_llm_intel.py --digest-packet pending            # ② 列出未冻结或仍为旧版（legacy_v1）的已结束周期
python crawler_llm_intel.py --digest-packet weekly:2026-W49    # ③ 导出单期清洗后的 changes/releases/candidates
#   → 按以下 v2 JSON 格式精编（单段 summary + 带标签的 selected），写入临时 JSON
python crawler_llm_intel.py --apply-digest-curation cur.json   # ④ 硬校验引用、标签与 URL 后冻结进 digest_curations.json
python crawler_llm_intel.py --render-only                      # ⑤ 刷新 docs/digests/*.md、digests.json 与 RSS
```

策展 JSON 结构（`validate_digest_curation` 会拦截 `highlights`、项目符号列表式总结、非法标签与不在候选包里的 `url`）：
```json
{
  "kind": "weekly",
  "period": "2026-W49",
  "curator": "agent",
  "model": "agent",
  "summary": "80~160字单段连贯总结：概括本周免费层松紧趋势、原厂发布重点与最值得留意的工程动向。",
  "selected": [
    {"tag": "省钱|避坑|实测|工程|工具", "url": "原样取自 candidates[].url（不得与 releases 重复）", "reason": "15~120字中文推荐理由（只写读完能得到什么或怎么用）"}
  ]
}
```

## 其它硬规矩

- **换源要带历史**：新增或替换「动态源」时，先把该源的往期条目**尽量回捞**再收工——
  列表分页、官方接口、站点归档都算，别让归档从今天开始。列表页是前端翻页的，在 yaml 源里
  加 `api`（`{page}` 从 1 替换）+ `api_pages`，见 `sensetime_sensenova`（首页只渲染 12 条，
  `/api/news` 有 779 条历史）；只能拿到第一屏又没有接口的，把「为什么取不到历史」写进源注释。
  历史量沿用 AI21 的口径（`JSON_NEWS_WINDOW_DAYS` = 730 天）截断：把公司 2017 年的旧闻
  灌进订阅流没有价值，要全量就显式调大窗口。
- **push 前先问**（用户惯例）；推语料可能触发 GitHub secret-scanning 对抓取正文里
  示例 token 的误报，需要用户在浏览器点 unblock-Allow URL（`gh api` 点前是空的）。
- 抓取/翻译**绝不编造**：抓不到记 `fetch_failed`、正文留空；目录页/链接列表记
  `index_page`；核实过取不到正文的记 `unreachable`——三者都**不进翻译队列**
  （`pending_translation_keys` 只放行 `en_status==ok`）。
- 改文案/产物要跑门禁：`python test_workflow_and_review.py`（含 CI 实产物 schema 兜底守卫）。
- **改了 `llm-news/` 归档或 `docs/articles/` 语料，必须同轮跑 `python crawler_llm_intel.py --render-only`
  并把产物一起提交**：展示层（`docs/feeds/articles.json`、各 RSS、OPML、`llm-news-feeds.md`）是归档
  与语料的**视图**，不重排就停在旧快照上（实测 34 条已冻成中文的标题在页面上仍显示英文、
  新译正文在合并流里干脆没有 `content:encoded`）。`--render-only` 只写视图、**绝不写源**
  （守卫 `test_render_never_writes_sources` 钉着），同一份源连跑两次必须零改写（幂等），
  所以任何时候都可以安全重跑。忘了重排会由守卫 G1/G2/G4 拦下（标题/日期对账、有译文必须带全文）。
  需要连归档一起重排（改排序/折叠本身）才用 `--rebuild-only` —— 它会写归档，
  因此实测会折掉同标题的影子行（deepseek 46→42），那种 diff 要逐条判断而不是默认接受。
