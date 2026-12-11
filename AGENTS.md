# AGENTS.md — 在本仓库工作的 agent 须知

本仓库是中文 LLM 厂商免费额度情报聚合器（GitHub Pages）。产物由 `crawler_llm_intel.py`
生成，人 + agent 共同维护。**动手前先读 `CONTRIBUTING.md`**（标题翻译、AI 核查通道、
CI 流程的细则都在那）。本文件只放最容易踩、踩了会返工的硬规矩。

## 正文语料翻译：本地一律 agent 精译，MT 只是 CI 的糙覆盖

语料在 `docs/articles/<vendor>/<slug>[.en|].md`，ledger 是 `docs/feeds/bodies.json`，
`translator` 字段标明一篇中文是怎么来的：

| 值 | 含义 | 谁产生 |
|---|---|---|
| `agent` | **人工/agent 逐段精译**，质量最高 | **本地** |
| `native` | 源站本身就是中文，无需翻译 | 抓取时自动 |
| `mt` | Google 机器翻译，**糙覆盖**（术语/品牌可能翻坏） | **CI 每日** |
| `llm` | LLM 通道精译（`--ai-bodies`；口径与 agent 相同，模型一次成稿） | **CI 每日**（Go 通道）/ 本地（可选） |

**规矩：**
- **本地要处理待译正文时，一律由 agent 亲自精译**（写 `.md` 标 `translator: agent`，
  或 `--mark-translated`）。**不要在本地跑 `--mt-bodies` 来"代替"精译**——机翻是
  CI 求当日覆盖的路子，不是本地的交付标准。
- CI 分工：先跑 `--ai-bodies --ai-bodies-go-only`（出 `translator=llm`），剩余 pending 交
  `--mt-bodies`（出 `translator=mt`）。`mt` 是临时糙稿，**重点篇之后由本地 agent 重译、
  覆盖同名 `.md` 升级为 `agent`**；`llm` 稿要不要再升级是偏好问题。升级走 `--mark-translated`
  （**已 translated 的行 reconcile 不会再吸收**，只改磁盘不会更新 ledger 的 translator）。
- 翻译口径（agent 与 LLM 都遵守）：品牌/模型/产品/术语留英文原样（Claude、GPT、LoRA、
  MCP、token、API、RAG、Hugging Face…，绝不音译）；忠实逐段、不增营销词/总结/漏段；
  保住 markdown 结构，``` 代码块内的代码与 URL **一个字都不动**。

## 页面家具清洗

- `fulltext.strip_page_furniture()` 是判据的**唯一正本**。三个中文写入口（`--mark-translated`、
  `--ai-bodies`、`--mt-bodies`）、中文原生页和**英文侧落盘**都过它。只在脚本里洗一次没用，
  第二天巡检的新稿又会把站件带回正文。
- 只删**独立成行的站件**（闭集标签、标签筛选链接块、纯分隔符行、开头导航碎行与站点字标等，
  完整判据见函数本身）和句内的无障碍提示串。**不删正文本体**：「延伸阅读」、作者简介、目录、
  配图、推荐标题与链接、讨论区都留着。标题、日期或图片形状只能当线索，不能据此删整段或截到文末。
- 不变量：``` 代码块内部、URL 段、链接外的同名词都不动；按**链接目标多重集**判删前删后一致。
  锚点图标链接只删「删了不减少指向」的（`_droppable_icon_targets`）；显示文本被提示串占满的链接
  改写成 `[url](url)`，不要塌成裸 URL。
- **加一条判据就同轮加一格守卫测试**（`TestPageFurnitureStrip`）。可用 `--furniture-preview`
  先看效果。
- 历史正文用同一函数回填，不另写第二套判据；回填要带对撞证据（独立实现一遍朴素删除，
  与链接感知版逐行对撞，删掉的 URL 必须逐个等于「被判为可删的图标目标」，其余逐字保全）。
  删完要重算 `.md` frontmatter 的 `body_sha`；**台账 `body_sha` 跟的是英文侧**，只同步
  「改前本来就对得上」的行，不借机纠正历史陈旧值。

## 公式与逐字动画在抽取口收成一行

- KaTeX/MathJax 是「一个符号一个 `<span>`」。「纯行内容器」整块按 `_inline` 输出一行；
  公式只留**一份**表示：优先 `<annotation encoding="application/x-tex">` 包成 `$TeX$`，
  拿不到就退化成只读 `<math>` 子树压一行。
- 公式容器判据**只认 `<math>` 与 `.katex`/`mjx-container`**（「子树里有 `<math>` 就算」会把整篇
  正文当公式吃掉）；分隔符行的字符类**不许含 `|` `-` `_`**（否则会删掉 `| --- |` 表格分隔行）。
- 存量碎片**不做本地「拼接修复」**（会丢空格、把条目并成数），只能显式点名重抓。

## 批量本地精译的正确做法（>几篇时）

**本地精译、正文补齐等维护流程也必须处理 `status: fetch_failed`（台账字段为
`en_status`），不能只清待译队列就宣告完成。** 先盘点本轮范围内的失败项，用
`--fetch-bodies --allow-browser` 分批回捞（可用 `--fetch-vendor` 限定厂商；默认就会重试
`fetch_failed`，无需 `--refresh`）。仍失败时逐篇打开官方原文核实，能取得真实正文的补回英文
语料，再由 agent 精译；仍不可读的**先留在 `fetch_failed`**（按失败性质自动退避重试），在交付中
列明未恢复项及原因，不编造、不直接塞进翻译队列。已有真实中文译文的行不重抓。

**核实过、确认这条管线取不到的行，标 `unreachable`**（`--mark-unreachable <slug>`，
用 `--unreachable-note` 把结论写进 frontmatter）：正文清空、此后默认不再重抓，
`--retry-unreadable` 可重看。它和 `index_page`（「这不是文章」）是两件事，别混用。

分片交翻译子代理各写若干 `.md`（`translator: agent`），**控制者单点收口**：
`reconcile_translations` 从磁盘吸收译文更新 ledger → `validate_bodies` 过 schema →
提交。**以磁盘为准，不信子代理的"已完成"报告**：reconcile 后必查 `pending_translation_keys`
归零，并对每篇新 `.md` 扫 CJK 占比与长度，把英文漏网/过短挑出来重做。

## 更新「懒人首选 / 白嫖信息」

推荐语的唯一源是 `provider_profiles.py` 的 `GUIDE_META`（`pick` / `short` / `tip`）与厂商档案字段；
README 攻略块与 `docs/images/top-picks.svg` 都是它的**视图**。改推荐不要手改 README / SVG：

```bash
python crawler_llm_intel.py --picks-audit      # ① 只抓首选厂商官方页：额度原句 + 快照是否变化（只读）
#   → 按输出改 GUIDE_META / 档案（sparse = JS 渲染壳，必须开浏览器或看官方页，不许凭印象写数字）
python crawler_llm_intel.py --guide-render     # ② 不联网，重排 README 攻略块 + 速览图
python crawler_llm_intel.py --render-only      # ③ 档案字段也改过时跑，同步 quotas.json / 订阅源视图
python -m unittest -v tests.ci_suite           # ④ 门禁（含「SVG 与 GUIDE_META 不同步」守卫）
```

`--picks-audit` 的输出标记：`ok` 正常 / `sparse` JS 壳（静态抓不到事实）/ `FAIL` 抓取失败；
`快照：一致 | 已变化 | 无记录` 表示与上次巡检相比该页有没有变；`（请求的 … 被重定向）`
说明官方页搬家了。

## 周报 / 月报策展与历史回填流程

- **模型发布雷达（`model-releases.json`）严格只收第一方原厂模型发布**：由 `THIRD_PARTY_HOST_VENDORS` 与
  `FIRST_PARTY_MODEL_FAMILIES` 联合把关，排除云/推理平台上新、第三方托管、HF 社区客座博客、下线弃用与竞品对比词，
  并按**时间正序**去重以保住首发日期。
- **策展结果冻结在 `digest_curations.json`**（按 `weekly:YYYY-WNN` / `monthly:YYYY-MM` 索引）：
  开篇一段 **30~260 字（建议 80~160 字）的连贯「本期总结」**，随后是额度变化、原厂模型发布与带标签精选。
  未经策展的期数**不猜测总结**，只渲染去重清洗后的事实清单；已生成的历史归档 `.md` 永久保留（RSS 只留最近 12 期）。
- **精选规则（以开发者实质性帮助为主轴，宁缺毋滥）**：
  周报最多 **5 篇**、月报最多 **8 篇**（单厂商最多 **2 篇**），无合适文章时允许 `selected: []`；每条必须选自 5 个标签之一：
  `省钱`（账单/缓存/批处理/折扣/免费额度）、`避坑`（破坏性迁移/主力停服/限流/合规隐私风险）、`实测`（带数据的评测/量化/性能对比）、`工程`（可复用的 Agent/微调/部署/上下文方案）、`工具`（CLI/SDK/MCP/开源可商用工具或权重）。
  排除与 `releases` 重复的模型公告、冷门单模型常规下线、纯企业大客户案例及无实质动作的公关通稿。
- **Gemini Decision 预评分**（`--score-articles` → `digest_scores.json`）：对新文章做排除闸门与 0~3 分
  实用价值评估，`build_digest_packet` 据此排序并把 `decision` 透传给策展 Agent。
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
  列表分页、官方接口、站点归档都算。列表页是前端翻页的，在 yaml 源里加 `api`（`{page}` 从 1 替换）
  + `api_pages`，见 `sensetime_sensenova`；只能拿到第一屏又没有接口的，把「为什么取不到历史」写进源注释。
  历史量按 `JSON_NEWS_WINDOW_DAYS`（730 天）截断，要全量就显式调大窗口。
- **push 前先问**（用户惯例）；推语料可能触发 GitHub secret-scanning 对抓取正文里
  示例 token 的误报，需要用户在浏览器点 unblock-Allow URL。
- 抓取/翻译**绝不编造**：抓不到记 `fetch_failed`、正文留空；目录页/链接列表记
  `index_page`；核实过取不到正文的记 `unreachable`——三者都**不进翻译队列**
  （`pending_translation_keys` 只放行 `en_status==ok`）。
- 测试都在 `tests/`。改文案/产物要跑门禁：`python -m unittest -v tests.ci_suite`
  （本地 `python -m unittest` 效果相同；含 CI 实产物 schema 兜底守卫）。
- **改了 `llm-news/` 归档或 `docs/articles/` 语料，必须同轮跑 `python crawler_llm_intel.py --render-only`
  并把产物一起提交**：展示层（`docs/feeds/articles.json`、各 RSS、OPML、`llm-news-feeds.md`）是归档
  与语料的**视图**，不重排就停在旧快照上。`--render-only` 只写视图、**绝不写源**
  （守卫 `test_render_never_writes_sources`），幂等，任何时候都可以安全重跑；忘了重排会被守卫
  G1/G2/G4 拦下。需要连归档一起重排（改排序/折叠本身）才用 `--rebuild-only`——它会写归档、
  折掉同标题的影子行，那种 diff 要逐条判断而不是默认接受。
- 维护工作流注释、文档时只写**现在**的规则和理由；改动经过写在提交信息里。
- 本地命令的输出日志写进 `logs/`（已忽略），别在仓库根目录留 `*.log`；新测试文件放 `tests/`。
