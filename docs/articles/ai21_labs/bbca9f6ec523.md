---
vendor: ai21_labs
title: 推出 AI21 Platform：面向前沿级专业智能的 AI21 Platform
original_title: Announcing the AI21 Platform for frontier-level specialized intelligence
url: https://www.ai21.com/blog/ai21-post-training-platform
date: 2026-12-16
lang: zh
captured: 2026-12-17
extractor: readability-v1
translator: agent
status: translated
body_sha: f509aeefb2f9
---

今天，我们推出 AI21 Platform，这是面向后训练的前沿平台。它由我们的研究实验室历经多年后训练工作打磨而成，是我们 Forward-Deployed Researchers (FDRs) 为客户构建的每一个模型背后的技术栈，这些客户包括 [Alice](https://www.ai21.com/blog/ai21-alice-case-study/)、[Deel](https://www.ai21.com/blog/ai21-deel-case-study/)、[Gong](https://www.ai21.com/blog/ai21-post-trains-nvidia-nemotron-35-super-vl/) 和 [NVIDIA](https://www.ai21.com/blog/hardening-nvidia-nemotron-against-over-reliance-risks/)。现在，你的团队将与我们一起在其中工作。

我们的 FDRs 会在平台中与你的工程师一起训练模型，因此每一次评估、运行和决策都是实时可见的。当第一个模型交付时，你的团队会保留该平台以及其中构建的一切，随时准备主导下一轮训练。

- **你的专家信赖的评估。** 我们基于你自己的任务和数据构建评估套件，每一个 LLM 评审都会在训练开始前用你专家的标注进行校验。
- **harness 与权重协同调优。** 我们的 FDRs 将你 agent 的 harness 与模型一起优化，并挑选最适合你任务的训练方法。
- **一切都归你的团队所有。** 权重、数据集、评估套件、训练配方和优化后的 harness 配置都保存在平台中，随时可用于下一轮。
- **随时间累积的质量。** 用 AI21 部署模型，或部署到你自己的环境中。上线后，生产流量会变成新的评估任务，平台 agent 会提出新的训练轮次供你批准。

## **建立在你对「好」的定义之上的评估**

专业 AI 只有在达到你对「好」的定义后才应交付给客户，因此每个项目都从评估开始。

我们会就「好」在质量、成本和速度上的含义共同达成一致，然后基于你自己的任务和数据构建评估套件。代码评估器检查可以确定性验证的内容，例如语法或必需的 schema。LLM 评审负责需要判断力的部分，每一个都要用你领域专家的标注进行校验，并且必须先达到质量阈值，其评分才会被计入。

![](https://www.ai21.com/wp-content/uploads/2026/12/Blog_Evals-1024x702.png)

只有在你的团队认可该套件后才开始训练。从那时起，每一次运行都会报告 pass@k、失败原因、按任务划分的结果以及每个 checkpoint 的回归情况，使问题在生产之前就暴露出来。每一项资产也都经过版本管理并保存在平台中，因此你可以追溯每个数据集、评估、harness 和 checkpoint 背后的确切研究工作。

由于评估并不总能捕捉品味，你的团队可以在 Platform 的 Playground 中用你自己的请求测试训练好的模型，并与前沿模型的答案并排查看。

## **最适合你任务的配方**

与其他平台不同，[我们将你 agent 的 harness](https://www.ai21.com/blog/gitlab-case-study/) 与模型权重一起调优，因为正确的模型-harness 配对能提升整体质量——并且能比单纯的后训练更快地带来前沿级提升。在其余方面，我们的 FDRs 凭借多年模型训练和后训练经验，选择最适合你任务的训练方法或方法组合，从继续预训练 (CPT) 和监督微调 (SFT) 到偏好优化 (DPO) 和强化学习 (GRPO, OPD)。

![](https://www.ai21.com/wp-content/uploads/2026/12/Blog_training-1024x702.png)

训练对你的团队完全透明。曲线实时更新，每个 checkpoint 都用同一套评估套件打分，任何结果都可以追溯到产生它的原因。Reward-hacking 检查会标记出训练奖励上升而真实质量下降的运行，以便及早发现。每一轮的支出、GPU 小时数和运行次数都会被追踪，因此你的团队可以随时查看项目进展，而无需召开状态会议。

数据生成、harness 优化和训练运行各自在自己的注册表中进行版本管理，随时可供你的团队复用。

## **让你的团队准备好主导下一轮**

我们承诺在数周内将专业 AI 交付到生产环境。在整个过程中，我们的 FDRs 与你的团队并肩工作，他们的所有工作都保存在平台中。交付时，你的团队会收到一个可用于生产的完整包：

- 最终模型及其权重
- 优化后的 harness 配置
- 评估套件及其结果
- 训练配方

![](https://www.ai21.com/wp-content/uploads/2026/12/Blog_Delivered-assets-1024x702.png)

可以用 AI21 托管模型，也可以部署到你自己的环境中。有了这个平台，再加上与我们的 FDRs 一起训练的数周时间，你的团队将能够主导下一轮。

## **追踪你的投入**

后训练是一项战略投资，客户需要一种监控回报的方式。由于你的团队看到的是与我们的 FDRs 相同的视图，AI21 Platform 就无需再仅仅为了询问项目进展、上一轮带来了什么以及花费多少而召开状态会议。每一轮的支出、GPU 小时数和运行次数都会被追踪，因此这些答案随时都能在平台中看到。

## **质量随时间累积**

在第一个模型交付后，AI21 Platform 会继续在此基础上迭代。真实的接入请求会变成新的评估任务，使你的评估套件保持新鲜并反映模型的实际使用方式。你的团队还可以与平台的 agent 一起分析评估结果，提出、审查和批准新的训练轮次，从而使每一轮都建立在前一轮质量之上。

## **开启你的专业智能之旅**

与我们的一位训练专家预约时间，讨论如何利用 AI21 Platform 训练专业模型。[**立即预约**](https://www.ai21.com/contact-sales/) **→**
