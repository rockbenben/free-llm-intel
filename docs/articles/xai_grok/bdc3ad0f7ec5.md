---
vendor: xai_grok
title: 自定义声音（Custom Voices）
original_title: Custom Voices
url: https://x.ai/news/grok-custom-voices
date: 2026-04-30
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 6d5011f758af
---

你的声音，你的品牌。通过一段简短录音创建自定义音色，并在 Grok 文本转语音和语音智能体 API 中使用。

[试听官方公告音频](https://data.x.ai/releases/custom-voices-announcement-v2.mp3)

今天，我们推出 **Custom Voices（自定义音色）**。通过短时间音频录制来克隆自己的声音，并在 [Grok 文本转语音 API](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog) 和[语音智能体 API](https://docs.grok.com/developers/model-capabilities/audio/speech-to-speech?campaign=custom-voices-blog) 中使用。

官方页面提供 SpaceX 广播主持人 Tyler 的原声与克隆声音对照示例。

## [应用场景](https://grok.com/news/grok-custom-voices#use-cases)

自定义音色可以用于多种应用。

### 品牌语音智能体

让客服智能体拥有符合品牌识别度、容易辨认的固定声音，而非通用预设。

客服示例：客户询问近期订单，智能体查询后发现订单被放在前台并协助处理。

### 内容创作者

用自己的声音批量为视频、播客及社交媒体内容配音，无需每次都重新录制。

### 无障碍辅助

为失去说话能力的人创建个性化声音，保留其原有的声音特征。

### 多语言团队

将 CEO 的主题演讲自然地转换成多种主要语言，包括英语、西班牙语、法语、德语、中文、日语等。

### 游戏与娱乐

通过独特音色让角色更鲜活，无需为每句台词安排录音室时间。

### 播客与有声书朗读

将脚本变成使用本人音色逐章讲述的完整有声书，无需亲自进录音室录制。

## [自定义音色](https://grok.com/news/grok-custom-voices#custom-voices)

**两分钟内克隆自己的声音，并在不同服务中使用。**

在 [xAI 控制台](https://console.x.ai/team/default/voice/voice-library?campaign=custom-voices-blog&utm_source=website&utm_medium=referral&utm_campaign=custom-voices-blog) 录制约一分钟的自然语音。系统验证音色属于录制者本人，处理录音并生成可用于实际业务的语音模型，整个过程不到两分钟。自定义音色支持文本转语音的全部能力，包括[语音标签](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog)、多语言输出及 REST、WebSocket 流式传输。

创建时需朗读随机验证短语，确认本人身份和同意。

自定义音色与内置音色适用于相同的服务。可将 `voice_id` 传给任意 [TTS 端点](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog)，或通过[语音智能体 API](https://docs.grok.com/developers/model-capabilities/audio/speech-to-speech?campaign=custom-voices-blog) 构建实时对话智能体。

使用自定义音色调用文本转语音或语音智能体 API 不额外收费。

## [语音安全](https://grok.com/news/grok-custom-voices#voice-safety)

每个自定义音色在创建前都要经过两阶段验证。首先，录制者朗读一个验证短语，语音转文字引擎实时转录并比对，确认本人在场和录制意愿。然后，系统分别计算验证片段和完整录音的说话人嵌入，确认两段语音来自同一人。

不能使用预先录制的音频克隆声音，也不能克隆他人的声音。

### 验证短语

现场朗读验证短语，通过语音识别实时匹配，验证本人同意并在场。

### 说话人相似度

比较验证短语与完整录音的说话人嵌入，确认其属于同一个人。

[创建自己的音色](https://console.x.ai/team/default/voice/voice-library?campaign=custom-voices-blog&utm_source=website&utm_medium=referral&utm_campaign=custom-voices-blog)
