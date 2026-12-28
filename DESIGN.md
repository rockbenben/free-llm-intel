---
version: 2
name: free-llm-intel 浏览页设计契约
description: docs/index.html（厂商动态 / 额度变化 / 免费额度与活动）的唯一设计面。单文件、无构建、无组件库，设计面就是该文件 `<style>` 里的 CSS 自定义属性。
colors:
  bg: "#f6f7f9"
  surface: "#ffffff"
  surface-subtle: "#f1f4f7"
  fg: "#18212b"
  muted: "#556270"
  line: "#e2e7ee"
  line-strong: "#cdd5df"
  card: "#ffffff"
  card-hover: "#f3f6f9"
  accent: "#0f766e"
  accent-hover: "#115e59"
  accent-soft: "#ecfdf5"
  accent-line: "#99d5cc"
  chip-bg: "#eef2f6"
  chip-fg: "#364152"
  chip-active-bg: "#0f766e"
  chip-active-hover-bg: "#115e59"
  chip-active-fg: "#ffffff"
  ok-bg: "#ecfdf5"
  ok-fg: "#065f46"
  ok-line: "#a7f3d0"
  info-bg: "#eff6ff"
  info-fg: "#1e40af"
  info-line: "#bfdbfe"
  warn-bg: "#fffbeb"
  warn-fg: "#92400e"
  warn-line: "#f59e0b"
  bg-dark: "#0e1319"
  surface-dark: "#151c24"
  surface-subtle-dark: "#1b242f"
  fg-dark: "#e7edf4"
  muted-dark: "#93a1b2"
  line-dark: "#25303e"
  line-strong-dark: "#334154"
  accent-dark: "#2dd4bf"
  accent-hover-dark: "#5eead4"
  accent-soft-dark: "#122b2b"
  accent-line-dark: "#1f5c58"
  chip-active-hover-bg-dark: "#137f76"
  warn-bg-dark: "#2b2110"
  warn-fg-dark: "#fcd34d"
  warn-line-dark: "#a16207"
typography:
  display-xl:
    fontFamily: 'system-ui + PingFang SC / Microsoft YaHei 兜底'
    fontSize: 1.5rem
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: -0.2px
  heading-xl:
    fontFamily: '同上'
    fontSize: 1.375rem
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: -0.3px
  heading-lg:
    fontFamily: '同上'
    fontSize: 1.0625rem
    fontWeight: 700
    lineHeight: 1.4
  body-base:
    fontFamily: '同上'
    fontSize: 0.9375rem
    fontWeight: 400
    lineHeight: 1.6
  body-md:
    fontFamily: '同上'
    fontSize: 0.875rem
    fontWeight: 400
    lineHeight: 1.6
  label-sm:
    fontFamily: '同上'
    fontSize: 0.8125rem
    fontWeight: 400
    lineHeight: 1.5
  caption-xs:
    fontFamily: '同上'
    fontSize: 0.75rem
    fontWeight: 400
    lineHeight: 1.5
  code-sm:
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'
    fontSize: 0.75rem
    fontWeight: 400
    lineHeight: 1.5
spacing:
  sp-2: 2px
  sp-4: 4px
  sp-6: 6px
  sp-8: 8px
  sp-10: 10px
  sp-12: 12px
  sp-16: 16px
  sp-20: 20px
  sp-24: 24px
  sp-32: 32px
  sp-40: 40px
  sp-48: 48px
rounded:
  control: 8px
  surface: 12px
  pill: 999px
components:
  tab:
    backgroundColor: transparent
    textColor: muted
    typography: body-md
    rounded: control
    padding: 10px 12px
  tab-selected:
    backgroundColor: surface
    textColor: fg
    typography: body-md
    indicator: 2px inset bottom accent
    padding: 10px 12px
  chip:
    backgroundColor: chip-bg
    textColor: chip-fg
    typography: label-sm
    rounded: pill
    padding: 6px 10px
  chip-selected:
    backgroundColor: chip-active-bg
    textColor: chip-active-fg
    typography: label-sm
    rounded: pill
    padding: 6px 10px
  button:
    backgroundColor: card
    textColor: fg
    typography: label-sm
    rounded: control
    padding: 6px 12px
  button-primary:
    backgroundColor: chip-active-bg
    textColor: chip-active-fg
    typography: label-sm
    rounded: control
    padding: 6px 12px
  search-field:
    backgroundColor: card
    textColor: fg
    typography: body-md
    rounded: control
    padding: 8px 12px 8px 32px
  card-surface:
    backgroundColor: surface
    textColor: fg
    rounded: surface
    padding: 16px
  warning-surface:
    backgroundColor: warn-bg
    textColor: fg
    rounded: control
    padding: 8px 10px
---

# 浏览页设计

## Overview

`docs/index.html` 由 Pages 直接发布。页面从 `feeds/*.json` 读取数据，不硬编码厂商或条目。中文读者要能快速扫过长列表，比较变化，再按需读原文。信息密度优先，避免大片装饰性留白。

## Colors

冷灰画布配白卡，青色表示交互，绿色表示免费用量，蓝色表示一次性赠金，琥珀色提示活动期限、绑卡或错误。状态同时写明文字。用语义色区分正文和辅助信息，不靠降低文字透明度。新颜色同步亮暗主题，兼顾系统偏好和手动切换。

## Typography

字号用 `--fs-*`，正文用 base，日期与控件用 sm，徽章和辅助说明用 xs，最小 12px。标题依层级使用 lg、xl、2xl。日期和计数用等宽数字。完整数值见文件开头的设计变量。

## Layout

全站导航与页脚由 `site_builder.py` 的 `_site_frame` 和 `_FRAME_CSS` 统一维护。运行 `python crawler_llm_intel.py --render-only` 同步静态页与交互页的 `FRAME-*` 标记区，手写内容放在标记区外。顶栏采用唯一 3 项主导航（`动态` / `免费额度` / `周报`）配右侧图标化工具（RSS 弹层、`EN` 切换、GitHub 仓库图标、纯图标主题开关），桌面端与 360px 移动端均保持单行 48–52px 吸顶，无需汉堡菜单或二级折叠；独立阅读页 `read.html` 使用单层 52px 专注上下文顶栏。导航直接写入 HTML，关闭脚本仍能访问各栏目。

首页默认进入「资讯」，正文上方保留固定控制栏（`资讯` / `模型发布` / `额度与接入` 范围切换 + 结果数与重置 + 可搜索厂商下拉 + 搜索框；宽屏一行，窄屏固定两行）。筛选只更新结果与控件状态，不额外插入摘要行；厂商与关注切换集中在下拉框，切换后列表顶部位置不变，按日期分组并自动折叠同日同厂商超 3 篇刷屏，不堆砌报头、导语、芯片墙或说明文案。按 `/` 聚焦搜索，Escape 依次关闭阅读抽屉、厂商选择器或 RSS 弹层。

## Elevation & Depth

用表面色差和细边线区分卡片与列表。阴影留给浮层弹框（RSS / 厂商选择）和阅读抽屉。

## Shapes

控件用 `--rd-control`，卡片、面板和告警用 `--rd-surface`。胶囊与徽章共用 `.pill`，角色类只调整颜色、字号和内边距。

## Components

- **动态流**按日期分组扫读，左侧短厂商名用于一键筛选，中间标题为最大主动作区：可站内阅读条目点击标题直接在右侧抽屉打开中文全文，无站内正文条目附 `↗` 直达原文；英文与外链作为行尾轻量辅助动作。
- **双语阅读**点标题打开正文，关闭后保留原列表位置和筛选。抽屉按当前结果切换可读文章（键盘 `j/k`），优先使用读者选择的语言。手机顶栏固定显示可用的上一篇和下一篇，只提供可切换的语言，不重复显示另一种语言的标题。独立页 `read.html?read=<vendor>/<slug>&lang=zh` 没有列表筛选上下文，手机端按站点索引连读，默认跳过公告和案例。从公告或案例开始连读时，切篇链接保留完整范围，确保能沿原路返回。先加载正文，再读取切篇索引。两种入口都去除重复标题，缺少所选语言时回退可用版本，两版都缺时给出原文链接。
- **额度异动**按日期分组，上下对齐改前和改后，突出变化片段。长字段可展开，历史记录若有截断须明示。
- **免费额度**默认仅展示已核实存在免费权益的平台，按「常设免费 + 免绑卡 + OpenAI 兼容」优先排序；顶部提供 `免绑卡` / `常设免费` / `OpenAI 兼容` 3 枚零术语开关，每行支持一键复制兼容端点与原地展开完整限速和官方证据，全量 88 家档案按需展开。

## Do's and Don'ts

新增视觉值先定义在 `:root`，间距走 `--sp-*`。键盘焦点要清晰，控件自定义布局不能覆盖 `[hidden]`。外部文本用 DOM 节点拼接，不能直接插入 HTML。
