---
vendor: mistral
title: Robostral Navigate：单摄像头 AI 导航
original_title: Robostral Navigate: single-camera AI navigation
url: https://mistral.ai/news/robostral-navigate
date: 2026-07-08
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 8320d6bd96e6
---

今天我们介绍 Robostral Navigate，我们首个为具身导航构建的模型。它是一个 8B 模型，输入 RGB 图像和一句自然语言指令，就能驱动机器人穿越环境：

> "离开大厅，穿过走廊，进入储物间，停下并面向第二个货架。"

要执行这类任务，其他模型往往需要深度传感器、LiDAR 或多个摄像头协同。Robostral Navigate 只用一个普通 RGB 摄像头、不用深度传感器，却在 R2R-CE（连续环境中的 Room-to-Room）unseen 验证集——即在训练保留环境上遵循指令的基准——达到 76.6%。因此，它比最佳单摄像头方案高 9.7 分，比使用深度或多摄像头的最佳系统高 4.5 分，尽管它两样都不用。

## **导航**

我们的模型为机器人导航而设计，让机器人自主穿越复杂环境，包括办公室、住宅与商业楼宇以及户外场景。

[在 YouTube 查看原始视频](https://www.youtube.com/watch?v=7dpLB9NoY1A)

*Robostral Navigate 在一个真实办公环境中，以单条长程指令路线完全自主运行。*

这项技术为制造、配送、物流和酒店服务业开启了大量应用，也是我们客户如今最渴求的能力之一。给 Robostral Navigate 一条指令，它就独立完成任务全程，穿行于满是人员和它从未见过的障碍的活跃空间，能适应任何场景。

## **亮点**

- R2R-CE 上的最先进性能
    - **79.4% 成功率**（seen 验证集）
    - **76.6% 成功率**（unseen 验证集）
- 仅凭单个 RGB 摄像头运行，无需 LiDAR 或深度传感器
- 8B 模型，完全自研并在仿真中训练
- 可运行于轮式、足式和飞行机器人，并跨机器人尺寸泛化
- 对相机内参差异稳健
- 通过前缀缓存实现 token 高效训练

![](https://mistral.ai/cms-media/api/media/file/model-performance-comparison-%28success-rate-%E2%86%91%29%203-1.svg)

![](https://mistral.ai/cms-media/api/media/file/model-performance-comparison-%28oracle-success-rate-%E2%86%91%29%203-1.svg)

![](https://mistral.ai/cms-media/api/media/file/model-performance-comparison-%28success-weighted-by-path-length-%E2%86%91%29%203-1.svg)

![](https://mistral.ai/cms-media/api/media/file/model-performance-comparison-%28navigation-error-%E2%86%93%29%203-1.svg)

## **以指点实现导航**

给定任务和观测历史，Robostral Navigate 通过*指点（pointing）*预测机器人下一步该移动到哪儿：它推断目标位置在机器人当前相机视角中的图像坐标，以及到达时期望的朝向。与依赖度量位移的指令不同，指点让策略天然对相机内参和世界尺度变化保持稳健。

不过，当目标位置在当前视场之外时，这种方法无能为力。当指点不适用时，模型退回到机器人局部坐标系中的位移，例如：

> "向前移动 2 米，向左移动 1.5 米，左转 25 度。"

## **从零构建**

Robostral Navigate 完全由内部构建，不依赖现成的开源 VLM。

模型从我们专攻 grounding 任务（指点、计数、物体定位）的视觉-语言模型初始化。导航是这些能力的自然延伸：一旦理解了物体在哪里，它就学会如何移动。

我们构建了一条完全在仿真中的高效数据生成流水线。这让我们能快速迭代数据，最终得到约 **240 万条轨迹、覆盖 35 万个场景**的数据集。

## **高效的监督训练**

Robostral Navigate 的一个关键要素是基于前缀缓存的高效训练算法。借助基于树的注意力掩码策略，我们的方法把整个 episode 压缩成一个序列，在单次前向传播中训练所有时间步，同时防止时间步之间的信息泄漏。

与每个时间步一个样本的训练方式相比，我们的方法把训练 token 数量减少 **22 倍**，同时保留全部学习信号。实践中，这一方法**把原本需要数月的训练变成几天即可完成。**

**在线强化学习**

我们利用在大规模 LLM 后训练上的知识，用在线强化学习提升 Robostral Navigate 的性能。在监督训练阶段之后，我们用在线强化学习算法 CISPO 进一步提升模型表现。这让模型能够从试错中学习、从失败中恢复、获得探索行为，有效缓解朴素行为克隆的分布偏移问题。仅此一项就把成功率提升了 3.2%。我们没有看到任何平台期迹象，因此我们相信更多训练和更多实验会继续推高这个数字。

## **下一步**

Robostral Navigate 只是迈向统一具身 agent 的第一步。

我们相信导航是通用机器人的基础能力。通过结合大规模仿真、高效训练和强大的 grounding 先验，Robostral Navigate 证明用一个紧凑模型和单个 RGB 摄像头就能实现最先进的具身导航。

开启你的具身前沿 AI 之旅，[与我们团队聊聊](https://mistral.ai/contact)。

## 顺便说一句，我们在招人！

导航模型的发布标志着我们的重要前进，但征程远未结束。我们的雄心是让机器人能自主导航复杂环境——办公室、家、商业楼宇和户外空间——还有大量工作要做。我们正在积极扩充机器人团队，寻找与我们怀抱同样雄心的优秀研究科学家和工程师。

如果你有兴趣加入我们，为全世界的机器人带来无缝导航的使命，欢迎[投递简历加入我们的团队！](https://jobs.ashbyhq.com/mistral.ai?departmentId=f96aa804-10b5-45e7-8132-560137936a6b)

*作者：Théo Cachet、Arjun Majumdar、Srijan Mishra、Thomas Chabal、Chris Bamford、Elliot Chane-Sane、Benjamin Tibi、Ludovic Ho Fuh、Olivier Duchenne——AI Science Robotics*

## 技术报告

完整的架构、训练设置与基准结果请阅读 [Robostral Navigate 技术报告](https://arxiv.org/abs/2607.20785)。
