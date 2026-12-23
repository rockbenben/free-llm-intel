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
    fontSize: 24px
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: -0.2px
  heading-xl:
    fontFamily: '同上'
    fontSize: 22px
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: -0.3px
  heading-lg:
    fontFamily: '同上'
    fontSize: 17px
    fontWeight: 700
    lineHeight: 1.4
  body-base:
    fontFamily: '同上'
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.6
  body-md:
    fontFamily: '同上'
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.6
  label-sm:
    fontFamily: '同上'
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  caption-xs:
    fontFamily: '同上'
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.5
  code-sm:
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'
    fontSize: 12px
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

全站导航与页脚由 `site_builder.py` 的 `_site_frame` 和 `_FRAME_CSS` 统一维护。运行 `python crawler_llm_intel.py --render-only` 同步静态页和三张交互页的 `FRAME-*` 标记区，手写内容放在标记区外。导航直接写入 HTML，关闭脚本仍能访问各栏目。桌面端与正文共用 1160px 宽度上限，1120px 及以下保留动态台和当前栏目，其他入口收进「更多」。静态页吸顶全站导航，交互页只吸顶当前任务的页签或工具栏，避免遮挡正文。

单列，紧凑报头下只让页签吸顶。360px 宽时仍要看全页签和计数，首屏能读到内容。筛选区随页面滚动，触屏放大点击区域。订阅面板默认折叠，复制地址随当前视图或厂商同步。用 `/` 聚焦搜索，Escape 先关阅读抽屉再收订阅面板。

## Elevation & Depth

用表面色差和细边线区分卡片与列表。阴影和遮罩留给阅读抽屉。

## Shapes

控件用 `--rd-control`，卡片、面板和告警用 `--rd-surface`。胶囊与徽章共用 `.pill`，角色类只调整颜色、字号和内边距。

## Components

- **厂商动态**按日期扫读。厂商筛选、原文标题和注明语言的「读全文」放在元信息行，给主标题留足宽度。
- **双语阅读**普通点击在抽屉中阅读，保留列表位置和浏览器前进后退。新标签和分享使用独立链接 `read.html?read=<vendor>/<slug>&lang=zh`，英文用 `lang=en`。保留旧入口跳转。独立页缺少所选语言时回退到可用版本，两版都缺时给出原文链接。
- **额度变化**上下对齐改前和改后，突出变化片段。长字段可展开，历史记录若有截断须明示，避免把片段误读为原值。
- **免费额度与活动**先显示免费类型、实际用量与官网入口，再提供限制详情和兼容端点复制。给定期刷新和一次性赠额不同的文字标签。

## Do's and Don'ts

新增视觉值先定义在 `:root`，间距走 `--sp-*`。键盘焦点要清晰，控件自定义布局不能覆盖 `[hidden]`。外部文本用 DOM 节点拼接，不能直接插入 HTML。
