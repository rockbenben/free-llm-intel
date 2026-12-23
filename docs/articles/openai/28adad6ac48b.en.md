---
vendor: openai
title: Point-E: A system for generating 3D point clouds from complex prompts
original_title: Point-E: A system for generating 3D point clouds from complex prompts
url: https://openai.com/index/point-e
date: 2022-12-16
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: 7a7a457451a1
---

# Point-E: A system for generating 3D point clouds from complex prompts

[Read paper(opens in a new window)](https://arxiv.org/abs/2212.08751)[View model card(opens in a new window)](https://github.com/openai/point-e/blob/main/model-card.md)

![Point E A System For Generating 3d Point Clouds From Complex Prompts](https://images.ctfassets.net/kftzwdyauwt9/7e4ba260-7655-4049-5a2568c94158/2f2af956a356ee2b507296d01e45e766/image-5.webp?w=3840&q=90&fm=webp)

## Abstract

While recent work on text-conditional 3D object generation has shown promising results, the state-of-the-art methods typically require multiple GPU-hours to produce a single sample. This is in stark contrast to state-of-the-art generative image models, which produce samples in a number of seconds or minutes. In this paper, we explore an alternative method for 3D object generation which produces 3D models in only 1-2 minutes on a single GPU. Our method first generates a single synthetic view using a text-to-image diffusion model, and then produces a 3D point cloud using a second diffusion model which conditions on the generated image. While our method still falls short of the state-of-the-art in terms of sample quality, it is one to two orders of magnitude faster to sample from, offering a practical trade-off for some use cases. We release our pre-trained point cloud diffusion models, as well as evaluation code and models, at [this https URL⁠(opens in a new window)](https://github.com/openai/point-e).

## Authors

Alex Nichol, Heewoo Jun, Prafulla Dhariwal, Pamela Mishkin, Mark Chen
