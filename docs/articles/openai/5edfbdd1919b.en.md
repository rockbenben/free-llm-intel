---
vendor: openai
title: Prediction and control with temporal segment models
original_title: Prediction and control with temporal segment models
url: https://openai.com/index/prediction-and-control-with-temporal-segment-models
date: 2017-03-12
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: d3e00c5a650c
---

# Prediction and control with temporal segment models

[Read paper(opens in a new window)](https://arxiv.org/abs/1703.04070)

![Prediction And Control With Temporal Segment Models](https://images.ctfassets.net/kftzwdyauwt9/5348ee30-00af-44d3-f59fdee55813/35c58aa3ae6a48446bd6b5041cd01a58/image-3.webp?w=3840&q=90&fm=webp)

## Abstract

We introduce a method for learning the dynamics of complex nonlinear systems based on deep generative models over temporal segments of states and actions. Unlike dynamics models that operate over individual discrete timesteps, we learn the distribution over future state trajectories conditioned on past state, past action, and planned future action trajectories, as well as a latent prior over action trajectories. Our approach is based on convolutional autoregressive models and variational autoencoders. It makes stable and accurate predictions over long horizons for complex, stochastic systems, effectively expressing uncertainty and modeling the effects of collisions, sensory noise, and action delays. The learned dynamics model and action prior can be used for end-to-end, fully differentiable trajectory optimization and model-based policy optimization, which we use to evaluate the performance and sample-efficiency of our method.

## Authors

Nikhil Mishra, Pieter Abbeel, Igor Mordatch
