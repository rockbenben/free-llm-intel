---
vendor: openai
title: “Trolling Stone”行动：与俄罗斯关联的影响活动
original_title: Operation “Trolling Stone”: Russia-linked influence activity
url: https://openai.com/index/disrupting-malicious-uses-of-ai-trolling-stone
date: 2026-02-01
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 8e0f8e49c582
---

# “Trolling Stone”行动：与俄罗斯关联的影响活动

OpenAI 封禁了一批账号，它们与一个此前未被报道、我们将之命名为“Trolling Stone”的行动有关。该行动使用 AI 生成关于一名据称是俄罗斯“邪教领袖”者在阿根廷被捕的评论。

*本案例研究最初发表于 OpenAI 的*[2026 年 2 月](https://cdn.openai.com/pdf/df438d70-e3fe-4a6c-a403-ff632def8f79/disrupting-malicious-uses-of-ai.pdf)*关于打击 AI 恶意使用的报告。*

## 行为者

我们封禁了一批 ChatGPT 账号，这些账号使用我们的模型批量生成社交媒体评论，内容关于据称是俄罗斯“邪教领袖”的 Konstantin Rudnev 在[阿根廷](https://www.batimes.com.ar/news/argentina/russian-cult-leader-14-others-arrested-in-south-of-argentina.phtml?utm_source=chatgpt.com)[被捕](https://english.elpais.com/international/2025-04-01/russian-cult-leader-linked-to-human-and-drug-trafficking-arrested-in-argentina.html?utm_source=chatgpt.com)一事。该活动的不同部分极有可能分别来自巴基斯坦、亚美尼亚和乌拉圭，另有部分活动可能源自阿根廷和哈萨克斯坦。源自巴基斯坦的活动与一个受雇参与行动的人有关。部分社交媒体评论支持这名所谓的“邪教领袖”，另一些则抨击阿根廷司法系统，并骚扰（troll）曾[报道](https://es.rollingstone.com/arg-la-historia-de-konstantin-rudnev-el-extravagante-guru-de-la-secta-rusa-detenido-en-bariloche/?utm_source=chatgpt.com)此案的《Rolling Stone》杂志阿根廷版。基于这些活动，我们将该行动命名为“Trolling Stone”。

## 行为

这一行动包含分布在相距极远地点的多个活动集群。位于巴基斯坦的用户用英语下达提示词，其他用户则主要用俄语。尽管地理上分散，他们的行为却表现出协调性：生成阿根廷西班牙语的挺 Rudnev 内容，发布到该行动的 Facebook 主页以及在线文章中。

其中一条主要活动方向是生成关于阿根廷一般新闻的短文（通常为三到四段）。我们确认其中一些文章发布在一批伪装成阿根廷新闻机构的 Facebook 主页（Pages）上。这些主页全部注册于 2025 年 10 月 14 日至 15 日。六个主页中有四个在 Facebook 的主页透明度设置下显示了其管理员所在地。其中三个显示由乌拉圭、亚美尼亚和巴基斯坦管理，第四个由巴基斯坦和乌拉圭管理。

![El Horizonte 的 Facebook 主页及管理地记录截图。](https://images.ctfassets.net/kftzwdyauwt9/4xQYqWpO2P0uPzaeO0DanP/f28b9f74f6421d5f8be1fd1dff93ce23/trolling-stone-el-horizonte-page-screenshot.png?w=3840&q=90&fm=webp)

发布了该行动生成内容的 Facebook 主页“El Horizonte”（意为“地平线”）的简介与主页信息。注意其声称编辑部地址位于阿根廷，而主页管理员所在地为乌拉圭、亚美尼亚和巴基斯坦。

除了这些一般新闻文章外，该行动还将关于 Rudnev 案件的俄语文章翻译成阿根廷西班牙语。部分文章发布在伪装成新闻机构的 Facebook 主页上，另一些发布在专门围绕 Rudnev 案件的 Facebook、YouTube 和 Medium 账号上，少数发布在阿根廷新闻网站上。至少有一次，发表版本与 ChatGPT 生成的版本几乎完全一致，只是破折号（em-dash）被删掉了，显示出掩盖文本 AI 性质的企图。

网络中的更多 ChatGPT 账号随后使用我们的模型生成针对这些文章的评论，再由一批账号将评论发布到相关站点上。这是所谓“astroturfing”（伪造草根运动）行动的典型行为，其目标是制造真实草根运动的假象。

![调查报告中的西班牙语评论截图。](https://images.ctfassets.net/kftzwdyauwt9/4kQ952lgXegvB912AW51l1/26d4d6528aefdb287d1764cf4c407dc4/trolling-stone-comments-screenshot.png?w=3840&q=90&fm=webp)

发布在阿根廷新闻网站 perfil.com、YouTube 和 Medium 上的评论，均为回复该行动生成的文章。不同站点上的评论，有时甚至同一帖子下的不同评论，是由该行动中不同账号生成的。

该行动发布的大多数社交媒体评论，回复的其实是该行动自己生成的文章。关键的例外是一批针对《Rolling Stone》阿根廷版社交媒体帖子的回复。该杂志曾在 6 月发表一篇关于 Rudnev 的文章，称他为“古怪的大师（extravagant guru）”，是一个“怪异且令人不安”的邪教组织的创始人。作为回应，该行动的一些账号生成了指责《Rolling Stone》在 Rudnev 案中未尽新闻职责的评论，并把它们发布到《Rolling Stone》阿根廷版关于音乐的 Facebook 和 Instagram 帖子下面。

![Rolling Stone 的 Instagram 帖子及相关评论截图。](https://images.ctfassets.net/kftzwdyauwt9/1JUUlLLcB1OQ20s3AE1JPS/ed4c43530edd88ec67bc2a90a196bbae/trolling-stone-rolling-stone-instagram-comments.png?w=3840&q=90&fm=webp)

《Rolling Stone》阿根廷版的 Instagram 帖子，封面人物是其封面艺术家 Santiago Motorizado，2025 年 11 月 3 日。右侧是关于 Rudnev 的评论，由与这一行动关联的 ChatGPT 账号生成，并由两个不同的 Instagram 账号发布。

针对《Rolling Stone》的这一宣传战有一个显著特点：一些批评该杂志对 Rudnev 报道的社交媒体评论，引用了一篇看似驳斥该报道的网络文章。这篇署名作者为一名看似西语背景记者的“驳斥文”，在发表前一天由该行动中一名俄语用户用 ChatGPT 编辑过。

![调查报告中的 Facebook 评论及站外文章链接截图。](https://images.ctfassets.net/kftzwdyauwt9/5ovk02kKuV79orqZ3yfp9V/d1272abdca9692926413f970c883177a/trolling-stone-spanish-facebook-comment.png?w=3840&q=90&fm=webp)

由该行动参与者生成的 Facebook 评论，其中包含链接，指向同时发布在多家新闻网站上的平台外文章。这篇文章于 10 月 27 日发表的文本，此前在 10 月 26 日由该行动中一名俄语 ChatGPT 用户编辑过。

## 其他活动

该行动的绝大多数内容聚焦于 Rudnev 案。典型内容要么是赞扬 Rudnev 并否认任何不当行为，要么是抨击阿根廷司法系统及其代表。如上所述，部分内容批评了《Rolling Stone》的报道。有些提示词明确要求模型生成符合 Meta 平台准则的内容。

虽然该行动的活动大多聚焦内容生成，但有一小部分聚焦于网络内部的协调。有一次，位于巴基斯坦的 ChatGPT 用户请模型帮助落实其收到的一套关于如何运营该行动的指令。指令内容包括每个虚假账号每天须发帖 20 次的要求，以及每日上报行动进展的要求。另一次，一名俄语用户请 ChatGPT 把另一套指令翻译成英语。这些指令似乎是发给最初那名巴基斯坦用户的某位同事的，内容包括每日预期发帖量，以及如何让该行动的虚假社交媒体账号看起来可信。

一些俄语账号还请 ChatGPT 帮忙为女性团体生成宣传材料，包括主动联系陌生人的宣传文案。其中部分材料提及神秘学、萨满教、瑜伽和冥想——开源报道将这些活动描述为向 Rudnev 所谓“邪教”的[招募](https://en.iz.ru/en/1863675/sofia-prohorcuk-dara-versta/occult-attraction-what-threat-head-shambhala-ashram-detained-argentina)[手段](https://edition.cnn.com/2025/04/11/americas/rudnev-argentina-russia-intl-latam)。我们无法独立证实这些材料所指活动的性质。

## 影响

与我们在早期威胁报告中描述的许多影响行动（IO）一样，该行动的活动似乎意在制造在线互动的表象，而非真正获得互动。其 Facebook 主页通常只有几百名关注者，典型的 Facebook 帖子只有个位数的互动量。不过，该行动的部分文章似乎确实由阿根廷的地方新闻机构刊发；我们无法独立证实这些文章是如何提交并被采用的。

按照 IO 影响的 [Breakout Scale](https://www.brookings.edu/articles/the-breakout-scale-measuring-the-impact-of-influence-operations/)（该量表将 IO 影响从 1（最低）到 6（最高）分级）来评估，基于其部分新闻文章被刊登在阿根廷新闻网站上这一点，我们会将该行动评为第 4 级（进入主流媒体）中影响较低的情况。
