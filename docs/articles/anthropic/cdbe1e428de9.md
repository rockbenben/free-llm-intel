---
vendor: anthropic
title: 用 Claude 3D Builds 将创意变成实体物品
original_title: Turn ideas into physical objects with Claude 3D Builds
url: https://claude.com/resources/articles/claude-3d-builds
date: 2026-12-21
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 27c92f497c36
---

借助 Claude 3D Builds，把创意变成三维模型，现已进入 beta。

今天，我们推出 [Claude 3D Builds](https://claude.ai/new/3d-builds)，这是一种新的 artifact 类型，可以使用 Claude 设计三维物体。描述你想制作的东西，例如定制收纳用品或能够自行活动的玩具，Claude 就会构建三维模型。你可以和 Claude 一起完善模型，再导出用于 3D 打印或自行制作的文件。无需任何计算机辅助设计（CAD）经验即可上手。

这是 Claude 如何帮助你设计实体物品的一次早期展示，也体现出 Claude Opus 5.6 和 Sonnet 5.6 在视觉推理及空间感知方面的改进。

Claude 3D Builds 今日在 Claude Pro、Max 和 Ultra 套餐中以 beta 版上线。

![Claude 3D Builds 中壁挂式 LED 显示屏外壳的三种视图：展示时间、天气和下一班列车的成品显示屏、分解为各个零件的设计，以及中间部分的应力测试](https://assets.claude.com/5f8e43799282d455ccef48b076d757967e30734d.png)

使用 Claude 3D Builds 和 Opus 5.6 设计的壁挂式 LED 显示屏外壳。将设计分解即可查看零件如何装配，再运行应力测试来估算它可能在哪些部位弯曲。

## 设计、试验、制作

每一次制作都从对话开始，最后得到可用于制造实际物体的文件，无论你使用 3D 打印机，还是仅用剪刀和纸板。具体方式如下：

**设计：** 描述你希望制作的物品，如一座外形与你家相似的鸟屋，也可以提供照片、草图或 CAD 文件。附上关键尺寸以及计划采用的制作方式。Claude 会构建初版，之后你可以在聊天中提出修改、直接在设计上添加评论标明需要调整的位置，或修改尺寸和规格。设计便于反复调整，也始终可以恢复到较早版本。

**试验：** 在动手制作前，先看看设计如何运行。你可以在具有真实物理特征的模拟环境中拉动外套，测试兔子造型的衣架；也可以推动带轮子的玩具，观察它如何移动。还可以运行应力测试，初步估算零件可能弯曲或断裂的位置。对于任何需要承重或涉及安全的物品，也应在现实中测试其零件。

**制作：** Claude 会列出所需零件、各零件的制作方法及装配方式。下载文件后，可以在 3D 打印软件中打开，或继续在其他 CAD 程序中加工。不使用 3D 打印？Claude 也能通过可打印模板等方式帮助你制作。

[观看原文视频：Claude 3D Builds 设计的带翅膀独角兽玩具](https://assets.claude.com/1c470a6abee452f8d39790ae297e46a03d5d1f11.mp4)

用 Claude 3D Builds 和 Fable 5.2 设计的带翅膀独角兽玩具。推动它时，齿轮会带动四条腿小跑，同时扇动翅膀。

## 开始使用

首先打开一个聊天，要求 Claude 使用 3D Builds，再描述你想制作的东西。Claude 会直接在会话中打开新的 artifact 并开始设计。你也可以从 artifacts 菜单开始[新的 3D Build](https://claude.ai/new/3d-builds)。

这里有两条可以尝试的提示词：

```
Use 3D Builds to design a low bookshelf with two shelves that fits under my window, 48 inches wide and 28 inches tall. I have a saw and a drill, and I want to use wood from the hardware store. Include a shopping list and assembly steps.
```

```
Use 3D Builds to make a winged unicorn that walks and flaps its wings when I push it. Show off the gears, skip the motors, and make sure I can print it on a home 3D printer.
```

3D Builds 设计计入套餐用量限制，且每个设计比普通聊天消耗更多用量。我们的使用政策不允许制作武器或受版权保护的角色，Claude 被设计为拒绝此类请求。有关套餐用量、文件格式及当前支持范围的更多信息，请阅读[帮助中心文章](https://support.claude.com/en/articles/19151300)。
