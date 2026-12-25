---
vendor: openai
title: Dota 2 更多详情
original_title: More on Dota 2
url: https://openai.com/index/more-on-dota-2
date: 2017-08-16
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 6a58c6718716
---

# Dota 2 更多详情

![Dota 2 比赛中专注操作的玩家。](https://images.ctfassets.net/kftzwdyauwt9/ba4575a3-7d89-40f5-8fea18a441d7/b86f86f6733d1b69561a8323fb382076/more-on-dota-2.jpg?w=3840&q=90&fm=webp)

我们的 Dota 2 成果表明，在算力充足的前提下，自我对弈能把机器学习系统的表现从远低于人类水平一举提升到超人类水平。一个月内，我们的系统从勉强追平一名高分玩家，到击败顶级职业选手，此后还在持续进步。监督式深度学习系统只能和其训练数据集一样好，但在自我对弈系统中，随着智能体变强，可用数据会自动改善。

![机器人 TrueSkill 评分随训练时间变化的官方图。](https://images.ctfassets.net/kftzwdyauwt9/f5a3cc18-6716-4c68-6e6f6a219382/9fb1e9e47b5349b2428c2addb1cb7c21/chart-1.png?w=3840&q=90&fm=webp)

我们用 [TrueSkill](https://en.wikipedia.org/wiki/TrueSkill) 评分（类似国际象棋的 ELO 评分）记录最佳机器人随时间的变化：通过在机器人之间模拟对局并观察胜率算出。改进来自系统的每个部分——添加新特征、算法改进、规模扩大，无所不包。曲线惊人地接近线性，意味着团队是在指数级地提升机器人。

项目时间线如下。给点参照：15% 的玩家 MMR 低于 1.5k [MMR](https://dota.rgp.io/mmr/)；58% 的玩家低于 3k；99.99% 低于 7.5k。

- **3 月 1 日**：在简单的 Dota 环境中取得首个经典强化学习[成果](https://www.youtube.com/watch?v=5Fv2c4aNS2w&feature=youtu.be)——卓尔游侠学会风筝一个硬编码的撼地者。
- **5 月 8 日**：1.5k MMR 测试员说他进步得比机器人还快。
- **6 月初**：击败 1.5k MMR 测试员。
- **6 月 30 日**：对 3k MMR 测试员赢下大部分对局。
- **7 月 8 日**：艰难取得对 7.5k MMR 半职业测试员的首场[胜利](https://www.youtube.com/watch?v=FBoUHay7XBI&feature=youtu.be&t=345)。
- **8 月 7 日**：3–0 击败 [Blitz](http://wiki.teamliquid.net/dota2/Blitz)（6.2k 前职业）、2–1 击败 [Pajkatt](http://wiki.teamliquid.net/dota2/Pajkatt)（8.5k 职业）、3–0 击败 [CC&C](http://wiki.teamliquid.net/dota2/CC%26C)（8.9k 职业）。所有人都认为 Sumail 会想出击败它的方法。
- **8 月 9 日**：10–0 击败 Arteezy（10k 职业，顶尖选手）。他说 Sumail 能参透这个机器人。
- **8 月 10 日**：6–0 击败 Sumail（8.3k 职业，顶级 1v1 选手），他表示这不可战胜。他还玩了 8 月 9 日的机器人，战绩 2–1。
- **8 月 11 日**：2–0 击败 Dendi（7.3k 职业，前世界冠军，老牌人气选手）。机器人对 8 月 10 日机器人的胜率为 60%。

## 任务

完整游戏是 5v5，但 1v1 也[出现](https://www.youtube.com/watch?v=KOlw9SYjr4c)在某些[锦标赛](http://wiki.teamliquid.net/dota2/Dota_2_Asia_Championships/2017/Solo_Tournament#Rules)中。我们的机器人按标准比赛规则对战——我们没有为 1v1 加入任何 AI 专用的简化。

机器人使用以下接口：

- **观测**：Bot API 特征，设计为与人类可见的特征集相同，涉及英雄、小兵、信使和英雄附近地形。游戏是部分可观测的。
- **动作**：Bot API 可执行的动作，以与人类相当的频率选择，包括移动到某位置、攻击某单位或使用某物品。
- **反馈**：机器人会获得对胜利的激励以及一些基本指标，如生命值和[补刀](https://dota2.gamepedia.com/Creep_control_techniques#Last-hitting)。

我们允许机器人使用几十种预先选定的装备路线，并选定一种用于评估。我们还用传统 RL 技术单独训练了开局卡兵环节，因为它发生在对手出现之前。

## 国际邀请赛

我们把少量“教练指导”与自我对弈相结合的方法，让我们得以在国际邀请赛（TI）周一到周四之间大幅提升智能体。周一晚上，Pajkatt 用一套出人意料的装备路线（早早买魔杖）获胜。我们把这套装备路线加入了训练白名单。

周三下午 1 点左右，我们测试了最新机器人。机器人在第一波兵线会掉不少血。我们想着也许要回滚版本，但注意到之后的打法非常精彩——第一波的行为是在诱使其他机器人对它激进。进一步的自我对弈解决了这个问题，机器人学会了反制这种诱敌策略。与此同时，我们把它和周一机器人的第一波行为拼接起来，并在 4 点 Arteezy 到场前 20 分钟完成了整个流程。

与 Arteezy 的比赛后，我们更新了卡兵模型，TrueSkill 提升了一点。周四 Sumail 比赛前的进一步训练又提升了点。Sumail 指出机器人学会了在敌方视野外释放影压（Shadowraze）。这源于一个我们此前不了解的机制：在敌方视野外释放技能会让敌人无法获得魔杖充能。

Arteezy 还与我们的 7.5k 半职业测试员打了一场。Arteezy 全场压制，但我们的测试员仍用一个从机器人那里学来的策略让他吃了一惊。Arteezy 赛后说，这个策略 Paparazi 曾对他用过一次，并不常见。

Pajkatt 击败周一的机器人。注意他把机器人引诱进交战，并用回复手段（魔杖和魔棒之类）回血。机器人在判断一场遭遇谁会赢方面普遍非常强，但它从没对过早早出魔杖的对手。

## 机器人的漏洞

尽管 Sumail 称机器人“不可战胜”，在与其所见极为不同的场景中它仍会被迷惑。我们在国际邀请赛的一个 LAN 活动现场部署了机器人，玩家们打了超过 1000 场，想尽一切办法击败它。

成功的套路分为三类：

- **拉兵**：可以在兵线小兵刚刷新时（在机器人的二塔与三塔之间）反复把它们吸引来追你。最终会有几十个小兵满地图追你，机器人的一塔最终被磨掉。
- **毒球+风杖**：这在 1 级给你巨大的移速优势，便于快速拿一血。你需要利用这个先发优势再杀掉机器人一次。
- **1 级影压**：这需要很高的操作，但几位 6–7k MMR 玩家在短时间内命中 3–5 次影压，成功在 1 级杀掉机器人。

为 1v1 修复这些问题类似于修复 Pajkatt 遇到的 bug。但对 5v5 来说，这些问题根本算不上漏洞，我们将需要一个能处理完全没见过、奇奇怪怪情况的系统。

## 基础设施

我们还不能谈智能体内部——团队专注于先解决 5v5。

项目的第一步是搞清楚如何在云上带物理 GPU 运行 Dota 2。游戏在 GPU 云实例上报一个晦涩的错误。但在 Greg 的个人 GPU 台式机（就是活动现场搬上舞台的那台）上启动时，我们发现接上显示器 Dota 能启动，拔掉显示器就报同样的错。于是我们把云 GPU 实例配置成假装接了物理显示器。

当时 Dota 不支持自定义专用服务器，这意味着想可扩展地、不用 GPU 地运行，就只有极慢的软件渲染。于是我们做了一个 兼容层，模拟除启动所需之外的大部分 OpenGL 调用。

同时，我们写了一个脚本机器人——我们需要一个对照基线（尤其是内置机器人在 1v1 上表现很差），并借此理解 [Bot API](https://developer.valvesoftware.com/wiki/Dota_Bot_Scripting) 的全部语义。脚本机器人在空兵线十分钟能补 70 个刀，但仍会输给具备一定水平的人类玩家。我们当前最强的 1v1 机器人能补到约 97 个（在那之前它就把塔推了，只能外推），理论上限是 101。

机器人对战 [SirActionSlacks](http://wiki.teamliquid.net/dota2/SirActionSlacks)。用信使冲锋骚扰机器人的策略没有奏效。

## 5v5

1v1 已经复杂，但 5v5 是复杂性的汪洋。我们知道必须进一步推高 AI 的极限才能解决它。

一个成熟的起点是行为克隆。Dota 每天约有 100 万场公开比赛，这些比赛录像在 Valve 服务器上保存两周。从去年 11 月起，我们一直在下载每一场专家级录像，已积累 580 万场比赛的数据集（每场约 45 分钟、10 名人类）。我们用 [OpenDota](https://www.opendota.com/) 发现这些录像，并向该项目捐款 1.2 万美元（相当于他们十年筹款目标）以示支持。

我们还有很多想法，并正在[招聘](https://openai.com/careers/)工程师（必须对机器学习感兴趣，但不必是专家）和研究员帮我们实现。我们感谢 Microsoft Azure 和 Valve 对这一事业的支持。

## 原始视频

[Sumail 1v1 对局](https://player.vimeo.com/video/755252361?h=7863b57517)

[Arteezy 1v1 对局](https://player.vimeo.com/video/755251991?h=dfde0d983b)

[Pajkatt 1v1 对局](https://player.vimeo.com/video/755252088?h=4987ec29b9)

[SirActionSlacks 1v1 对局](https://player.vimeo.com/video/755252259?h=6947d57da8)
