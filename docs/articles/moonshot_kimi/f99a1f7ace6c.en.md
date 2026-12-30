---
vendor: moonshot_kimi
title: Kimi k1.5: Scaling Reinforcement Learning with LLMs
original_title:
url: https://www.kimi.com/blog/kimi-k1-5
date: 2025-01-20
lang: en
captured: 2026-12-31
extractor: readability-v1
status: ok
body_sha: 35cb618c0325
---

# Kimi k1.5: Scaling Reinforcement Learning with LLMs

Introducing Kimi k1.5 — an o1-level multi-modal model. Sota short-CoT performance, outperforming GPT-4o and Claude Sonnet 3.5 on AIME, MATH-500, LiveCodeBench by a large margin (up to +550%).

[View on GitHub](https://github.com/MoonshotAI/Kimi-k1.5)

🚀 Introducing Kimi k1.5 --- an o1-level multi-modal model

- Sota short-CoT performance, outperforming GPT-4o and Claude Sonnet 3.5 on 📐AIME, 📐MATH-500, 💻 LiveCodeBench by a large margin (up to +550%)
- Long-CoT performance matches o1 across multiple modalities (👀MathVista, 📐AIME, 💻Codeforces, etc)

![benchmark long](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/883a15a1dbb5c24d37cb6c2fcc833d3d.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

![benchmark short](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/f29f38dd85feaca175c0d75acd42fad2.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

## Key Ingredients of Kimi k1.5

![The Reinforcement Learning Training System for LLM](https://kimi-img.kimi.ai/pub/slides/kimi-fs/weaver/assets/d2a47a0bd19574e012c826ff6922dc75.png?x-tos-process=image%2Fresize%2Cm_lfit%2Cw_3840%2Fquality%2Cq_75%2Fformat%2Cwebp)

There are a few key ingredients about the design and training of k1.5.

- **Long context scaling**. We scale the context window of RL to 128k and observe continued improvement of performance with an increased context length. A key idea behind our approach is to use partial rollouts to improve training efficiency---i.e., sampling new trajectories by reusing a large chunk of previous trajectories, avoiding the cost to re-generate the new trajectories from scratch. Our observation identifies the context length as a key dimension of the continued scaling of RL with LLMs.
- **Improved policy optimization**. We derive a formulation of RL with long-CoT and employ a variant of online mirror descent for robust policy optimization. This algorithm is further improved by our effective sampling strategy, length penalty, and optimization of the data recipe.
- **Simplistic Framework**. Long context scaling, combined with the improved policy optimization methods, establishes a simplistic RL framework for learning with LLMs. Since we are able to scale the context length, the learned CoTs exhibit the properties of planning, reflection, and correction. An increased context length has an effect of increasing the number of search steps. As a result, we show that strong performance can be achieved without relying on more complex techniques such as Monte Carlo tree search, value functions, and process reward models.
- **Mutimodalities**. Our model is jointly trained on text and vision data, which has the capabilities of jointly reasoning over the two modalities.

## Citation

@article{team2025kimi, title={Kimi k1.5: Scaling reinforcement learning with llms}, author={Team, Kimi and Du, Angang and Gao, Bofei and Xing, Bowei and Jiang, Changjiu and Chen, Cheng and Li, Cheng and Xiao, Chenjun and Du, Chenzhuang and Liao, Chonghua and others}, journal={arXiv preprint arXiv:2501.12599}, year={2025} }
