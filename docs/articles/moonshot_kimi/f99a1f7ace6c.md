---
vendor: moonshot_kimi
title: Kimi k1.5：扩大大语言模型的强化学习规模
original_title: Kimi k1.5: Scaling Reinforcement Learning with LLMs
url: https://www.kimi.com/blog/kimi-k1-5
date: 2025-01-20
lang: zh
captured: 2026-12-31
extractor: readability-v1
translator: agent
status: translated
body_sha: 46d925886a2b
---

# Kimi k1.5：扩大大语言模型的强化学习规模

推出 Kimi k1.5，一款达到 o1 水平的多模态模型。短思维链（short-CoT）表现达到业界领先水平，在 AIME、MATH-500、LiveCodeBench 上大幅超过 GPT-4o 和 Claude Sonnet 3.5（最高提升 +550%）。

[在 GitHub 上查看](https://github.com/MoonshotAI/Kimi-k1.5)

🚀 推出 Kimi k1.5 —— 一款达到 o1 水平的多模态模型

- 短思维链（short-CoT）表现达到业界领先水平，在 📐AIME、📐MATH-500、💻 LiveCodeBench 上大幅超过 GPT-4o 和 Claude Sonnet 3.5（最高提升 +550%）
- 长思维链（Long-CoT）在多种模态的基准测试中达到 o1 水平（👀MathVista、📐AIME、💻Codeforces 等）

![长思维链基准测试](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/883a15a1dbb5c24d37cb6c2fcc833d3d.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

![短思维链基准测试](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/f29f38dd85feaca175c0d75acd42fad2.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

## Kimi k1.5 的关键要素

![大语言模型强化学习训练系统](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/d2a47a0bd19574e012c826ff6922dc75.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

k1.5 的设计与训练包含几个关键要素。

- **长上下文扩展**。我们将强化学习（RL）的上下文窗口扩展至 128k，并观察到随着上下文长度增加，性能也持续提升。我们的方法有一个关键思想：利用部分采样轨迹（partial rollouts）提高训练效率，即通过复用以往轨迹的大段内容来采样新轨迹，从而避免从头生成新轨迹的开销。这一观察表明，上下文长度是大语言模型强化学习持续扩展的一个关键维度。
- **改进策略优化**。我们推导了带长思维链（long-CoT）的强化学习形式，并采用在线镜像下降法的一个变体实现稳健的策略优化。有效的采样策略、长度惩罚和数据配方优化进一步改进了此算法。
- **简洁的框架**。长上下文扩展结合改进的策略优化方法，构建了一个简洁的大语言模型强化学习框架。由于可以扩展上下文长度，学习到的思维链（CoT）呈现出规划、反思和纠正的特性。增加上下文长度的效果之一是增加搜索步骤数。因此，我们证明，不依赖蒙特卡洛树搜索、价值函数和过程奖励模型等更复杂的技术，也能获得出色的性能。
- **多模态能力**。我们的模型在文本和视觉数据上联合训练，因此具备在两种模态间进行联合推理的能力。

## 引用

@article{team2025kimi, title={Kimi k1.5: Scaling reinforcement learning with llms}, author={Team, Kimi and Du, Angang and Gao, Bofei and Xing, Bowei and Jiang, Changjiu and Chen, Cheng and Li, Cheng and Xiao, Chenjun and Du, Chenzhuang and Liao, Chonghua and others}, journal={arXiv preprint arXiv:2501.12599}, year={2025} }
