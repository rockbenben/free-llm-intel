---
vendor: openai
title: Point-E：从复杂提示词生成 3D 点云的系统
original_title: Point-E: A system for generating 3D point clouds from complex prompts
url: https://openai.com/index/point-e
date: 2022-12-16
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: agent
status: translated
body_sha: 0c80d0548681
---

# Point-E：从复杂提示词生成 3D 点云的系统

[阅读论文](https://arxiv.org/abs/2212.08751)

[查看模型卡](https://github.com/openai/point-e/blob/main/model-card.md)

![Point-E：从复杂提示词生成 3D 点云的系统](https://images.ctfassets.net/kftzwdyauwt9/7e4ba260-7655-4049-5a2568c94158/2f2af956a356ee2b507296d01e45e766/image-5.webp?w=3840&q=90&fm=webp)

## 摘要

尽管近期文本条件 3D 物体生成的工作已显示出可观前景，但最先进的方法通常需要数个 GPU 小时才能生成一个样本。这与在数秒或数分钟内即可生成样本的先进生成式图像模型形成鲜明对比。本文我们探索一种替代的 3D 物体生成方法，仅需在单块 GPU 上 1–2 分钟即可产出 3D 模型。我们的方法先用文生图扩散模型生成一张合成视图，再用第二个以该图像为条件的扩散模型生成 3D 点云。虽然我们的方法在样本质量上仍不及最先进水平，但采样速度加快了一到两个数量级，对某些用例而言是一种务实的权衡。我们在[此处](https://github.com/openai/point-e)发布了预训练的点云扩散模型，以及评估代码与模型。

## 作者

Alex Nichol, Heewoo Jun, Prafulla Dhariwal, Pamela Mishkin, Mark Chen
