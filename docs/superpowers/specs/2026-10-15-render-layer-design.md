# 产出层（render）与源层分离设计

日期：2026-10-15
状态：待审
相关：`.github/workflows/refresh-intel.yml`、`crawler_llm_intel.py`、`docs/superpowers/specs/2026-10-05-rss-redesign.md`

## 1. 问题

展示层产物（`docs/feeds/articles.json`、RSS/Atom XML、`llm-news-feeds.md/.opml`、
`model-releases.json`、`intel-changes.json`）是**派生物**：它们完全由源
（`llm-news/*.md` 归档 + `docs/articles/**/*.md` 语料 + `llm-intel.yaml`/`profile_overrides.json`）
决定。但今天的管线里，派生物只在「巡检那一次、且在正文步骤之前」生成，于是出现三类滞后：

1. **正文必然晚一天**（结构性，每天发生）。CI 顺序是
   crawler(:144) → fetch-bodies(:163) → mt-bodies(:175) → Verify(:188) → Commit(:211)；
   RSS 由 crawler 生成，而当天新文章的 `.md` 在它之后两步才落盘。workflow 注释自己写明
   「今天新文章的正文今天进 reader，但 RSS 的 `content:encoded` 要到次日那次巡检重排 feed 时才带上全文」。
2. **本地改源不会重排产物**（每次本地精译都复现）。2026-10-15 实测：13 篇精译 + 37 条标题分流 +
   19 条标题修正都已进 main，但线上 `articles.json` 仍是 04:27 的旧快照——34 条已汉化的标题在页面上
   显示英文，Higgsfield 那条在合并流里只有 title/link/guid（456 字节，无 `content:encoded`）。
   本地手动跑一次 `--rebuild-only` 后两者都恢复。
3. **没有任何检查能发现"产物比源旧"**。当天门禁 512 绿，展示层滞后照样绿。

顺带发现的一处职责混淆：`--rebuild-only` 名义上是「从磁盘产物重建」，实际**同时改写归档**
（2026-10-15 实测改写了 5 个 `llm-news/*.md`，其中 deepseek 因影子折叠 46 → 42 行）。
所以「重排产物」这个动作现在会写源，每次都要人工判断那几行 diff 是折叠还是丢数据。

## 2. 目标 / 非目标

**目标**
- 产出层可随时、独立、幂等地从源复算，且**复算过程绝不写源**。
- 正文当天进 feed：CI 在正文步骤之后再渲染一次。
- 「忘记重排」会被闸拦下，而不是静默上线旧标题/旧正文。

**非目标**
- 不把产出层拆成独立模块（那是方案 B，本次明确不做）。
- 不改抓取、翻译、折叠、标题冻结等既有判据。
- 不修源数据质量缺陷（属提取层，另行立项）：单页 changelog 的合成 `#锚点` 行里，少数条目
  会把接口参数名（`width` 一类）当成标题；引导页 / 付费墙残段可能被记成 `en_status=ok`。
  **订正（同日核实）**：本节初稿把订阅流的排除数说成「77 条日期晚于今天」，那是一条 warn
  文案在说谎——实测当时全库晚于今天的日期为 0 条，那 77 条其实是 canonical-only 厂商的合成
  锚点剔除加同标题影子折叠，两类都是判据本身要的。现在 `render_outputs` 按
  `rss_future_excluded`（真·日期问题）与 `rss_other_excluded`（按判据正常剔除）分开计数，
  只有前者会提示核查。

## 3. 架构：两层职责

**源层**（只有抓取路径可写）
`llm-news/*.md` 归档、`docs/articles/**/*.md` 语料、`docs/feeds/bodies.json` 台账、
`llm-intel-state.json` 快照、`README.md`（情报区需要实抓页面）。

**产出层**（可由源随时复算）
`docs/feeds/*.xml`、`docs/feeds/articles.json`、`vendors.json`、`model-releases.json`、
`intel-changes.json`、`quotas.json`、`llm-news-feeds.md`、`llm-news-feeds.opml`。

分界线一句话：**归档与语料是事实，其余都是视图**。视图不得反向修改事实。

影子折叠（`_dedup_same_title`）留在源层的 `write_news_archives` 里——它决定归档长什么样，
判据与代价已由 `TestArchiveShadowFold` 钉住。产出层只读归档结果，因此渲染永远不会改变归档条目集合。

## 4. 组件与接口

新增一个函数 + 一个旗标，复用既有实现，不复制第二套判据：

```python
def render_outputs(root: Path, intel_list: list[VendorIntel], *, feeds_base: str,
                   rss_limit: int = 0, rss_vendor_limit: int = 0) -> dict:
    """只写产出层：从 intel_list（可由 rebuild_intel_from_disk 得到）重排全部视图文件。

    契约：**不得**写 llm-news/*.md、docs/articles/**、docs/feeds/bodies.json、
    llm-intel-state.json、README.md。返回值含 {files, items, rewritten, future_excluded}，
    供 CLI 打印与测试断言。
    """
```

- CLI 新增 `--render-only`：`rebuild_intel_from_disk(...)` → `render_outputs(...)`，不联网、
  不写快照、不渲染 README。
- `--rebuild-only` 保留，改为 `render_outputs(...)` + `write_news_archives(...)` 的组合调用
  （实现只有一份，避免两套产出逻辑漂移）。
- 巡检主路径（非 rebuild）末尾同样调 `render_outputs(...)`，把 crawler 现有的内联产出写出收进同一函数。

## 5. 数据流

**CI 新时序**（只加一步、只挪一处）

```
backfill-orig → crawler(抓取 + 写归档) → fetch-bodies(写语料 .en.md)
             → mt-bodies(写语料 .md) → render-only(产出层重排) → Verify(含同步守卫) → Commit
```

`render-only` 步骤**不加 `continue-on-error`**：它失败时当天不提交，与既有
`INTEL_FAIL_ABORT_RATIO`「宁可不提交当天产物，也不提交不一致的产物」同一取向。
正文步骤仍是 `continue-on-error`（增强层挂了不该挡当天巡检）。

## 6. 不变量与守卫

`tests/test_render.py` 中的 `TestIndexMatchesArchives`（G1/G2）、`TestIndexCoverageIndependent`（G3）和
`TestFeedCarriesTranslatedBodies`（G4）对账归档、索引与 RSS。`TestRenderOutputs` 检查幂等性（G5）和源文件保护（G6）。

## 7. 错误处理与失败模式

- `render_outputs` 内部单个源写出失败 → 抛出，不吞（当天不提交优于提交半成品）。
- 归档解析异常（实体、方括号标题）沿用既有守卫，不在本次改动。
- 源缺失（精简检出 / fork 无语料）→ 实产物级守卫 `skipTest`，夹具级守卫照常跑。
- 已知不等价边界要如实披露：render 与完整巡检的产物**不保证逐字节相同**
  （OPML 的重定向解析、`--backfill-orig` 的注释回填都只在联网路径发生）。
  CI 里 render 排在 crawl 之后，当天产物以 render 为准，差异会体现在当天 diff。

## 8. 测试入口

本地和 CI 共用 `python -m unittest -v tests.ci_suite`。巡检顺序见 `tests/test_workflow.py` 的 `test_render_step_sits_after_bodies_and_before_verify`。

## 9. 迁移与回滚

- 迁移一步到位：加函数 + 旗标 + CI 一步 + 守卫；`--rebuild-only` 行为对外不变（仍写归档）。
- 回滚：删掉 CI 的 render 步骤与 `--render-only` 旗标即回到今天的行为，
  因为 render 只是既有 rebuild 的子集，不留兼容垫片。
- 首次上线前先在本地跑一次 `--render-only`，确认「已同步状态下再跑一次 = 0 文件改写」（幂等证据），
  避免 CI 第一次就产出一大坨无关 diff。
