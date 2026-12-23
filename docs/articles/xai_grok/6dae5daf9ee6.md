---
vendor: xai_grok
title: 在 OpenClaw 中使用 Grok
original_title: Use Grok in OpenClaw
url: https://x.ai/news/grok-openclaw
date: 2026-05-19
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: ffb8326a07a9
---

从发布之日起，SuperGrok 或 X Premium 订阅用户可直接在 OpenClaw 中登录并使用 Grok。

OpenClaw 是开源、以本地为优先的智能体和个人助手，可运行在 Mac mini、笔记本电脑、服务器、VPS 或树莓派上，并在多次会话之间保存记忆。它支持连接 WhatsApp、Telegram、Slack、Discord、Signal、iMessage 等消息平台。

现有 Grok 或 X Premium 订阅的所有档位都可以连接 Grok 模型。

## [设置](https://grok.com/news/grok-openclaw#setup)

安装 OpenClaw：

```bash
curl -fsSL https://openclaw.ai/install.sh | bash
```

运行引导配置：

```bash
openclaw onboard --install-daemon
```

在 VPS 或 SSH 环境中，使用设备验证码方式。OpenClaw 显示短验证码和网址，可在任一浏览器完成登录：

```bash
openclaw onboard --auth-choice xai-device-code
```

也可以连接消息应用，直接在其中与智能体对话。

更多信息见 [OpenClaw 入门指南](https://docs.openclaw.ai/start/getting-started) 与 [xAI 服务商文档](https://docs.openclaw.ai/providers/xai)。后续将推出更多开源智能体集成。
