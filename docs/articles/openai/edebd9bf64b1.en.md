---
vendor: openai
title: Variational option discovery algorithms
original_title: Variational option discovery algorithms
url: https://openai.com/index/variational-option-discovery-algorithms
date: 2018-07-26
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: 3e7f2c4d044d
---

# Variational option discovery algorithms

[Read paper(opens in a new window)](https://arxiv.org/abs/1807.10299)

![Variational Option Discovery Algorithms](https://images.ctfassets.net/kftzwdyauwt9/ba39ccab-81e7-43bd-5ef84ee641e0/8108e75f706fd9d79b0718164f026359/image-46.webp?w=3840&q=90&fm=webp)

## Abstract

We explore methods for option discovery based on variational inference and make two algorithmic contributions. First: we highlight a tight connection between variational option discovery methods and variational autoencoders, and introduce Variational Autoencoding Learning of Options by Reinforcement (VALOR), a new method derived from the connection. In VALOR, the policy encodes contexts from a noise distribution into trajectories, and the decoder recovers the contexts from the complete trajectories. Second: we propose a curriculum learning approach where the number of contexts seen by the agent increases whenever the agent's performance is strong enough (as measured by the decoder) on the current set of contexts. We show that this simple trick stabilizes training for VALOR and prior variational option discovery methods, allowing a single agent to learn many more modes of behavior than it could with a fixed context distribution. Finally, we investigate other topics related to variational option discovery, including fundamental limitations of the general approach and the applicability of learned options to downstream tasks.

## Authors

Joshua Achiam, Harri Edwards, Dario Amodei, Pieter Abbeel
