---
vendor: openai
title: Improving mathematical reasoning with process supervision
original_title: Improving mathematical reasoning with process supervision
url: https://openai.com/index/improving-mathematical-reasoning-with-process-supervision
date: 2023-05-31
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: d5ee99e3fa91
---

[Read paper](https://arxiv.org/abs/2305.20050) · [Browse samples](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#samples) · [Download dataset](https://github.com/openai/prm800k)

![Improving Mathematical Reasoning With Process Supervision](https://images.ctfassets.net/kftzwdyauwt9/373bf52a-5373-4d4e-230d7678254c/e6d514bd3908ce99747c59f686779e2b/improving-mathematical-reasoning-with-process-supervision.jpg?w=3840&q=90&fm=webp)

We’ve trained a model to achieve a new state-of-the-art in mathematical problem solving by rewarding each correct step of reasoning (“process supervision”) instead of simply rewarding the correct final answer (“outcome supervision”). In addition to boosting performance relative to outcome supervision, process supervision also has an important alignment benefit: it directly trains the model to produce a chain-of-thought that is endorsed by humans.

## Introduction

In recent years, large language models have greatly improved in their ability to perform complex multi-step reasoning. However, even state-of-the-art models still produce logical mistakes, often called *hallucinations*. Mitigating hallucinations is a critical step towards building aligned AGI.

We can train reward models to detect hallucinations using either *outcome supervision*, which provides feedback based on a final result, or *process supervision*, which provides feedback for each individual step in a chain-of-thought. Building on previous work[1](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#citation-bottom-1), we conduct a detailed comparison of these two methods using the MATH dataset[2](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#citation-bottom-2) as our testbed. We find that process supervision leads to significantly better performance, even when judged by outcomes. To encourage related research, we release our full dataset of process supervision.

## Alignment impact

Process supervision has several alignment advantages over outcome supervision. It directly rewards the model for following an aligned chain-of-thought, since each step in the process receives precise supervision. Process supervision is also more likely to produce interpretable reasoning, since it encourages the model to follow a human-approved process. In contrast, outcome supervision may reward an unaligned process, and it is generally harder to scrutinize.

In some cases, safer methods for AI systems can lead to reduced performance[3](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#citation-bottom-3), a cost which is known as an *alignment tax*. In general, any alignment tax may hinder the adoption of alignment methods, due to pressure to deploy the most capable model. Our results below show that process supervision in fact incurs a negative alignment tax, at least in the math domain. This could increase the adoption of process supervision, which we believe would have positive alignment side-effects.

## Solving MATH problems

#### MATH Test Performance

Best-of-N test accuracy with process and outcome supervision.

[View original interactive chart](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#chart-4qBi2R3CDymLAXupqYGNtn)

Original data, not a recomputed chart.

| x | y | lo | hi | seriesDisplay |
| --- | --- | --- | --- | --- |
| 10 | 66.973 | 65.83305658 | 68.11294342 | Outcome-Supervised RM |
| 25 | 69.6955 | 68.64441497 | 70.74658502999999 | Outcome-Supervised RM |
| 50 | 70.7955 | 69.85545758 | 71.73554242 | Outcome-Supervised RM |
| 75 | 71.307 | 70.36108721000001 | 72.25291279 | Outcome-Supervised RM |
| 100 | 71.538 | 70.64359741 | 72.43240259 | Outcome-Supervised RM |
| 200 | 71.897 | 71.03863469000001 | 72.75536531 | Outcome-Supervised RM |
| 300 | 72.1095 | 71.1947816 | 73.0242184 | Outcome-Supervised RM |
| 400 | 72.236 | 71.40119224 | 73.07080776000001 | Outcome-Supervised RM |
| 500 | 72.2865 | 71.49807261000001 | 73.07492739 | Outcome-Supervised RM |
| 750 | 72.3885 | 71.65708509999999 | 73.1199149 | Outcome-Supervised RM |
| 1000 | 72.496 | 71.78664536 | 73.20535464 | Outcome-Supervised RM |
| 10 | 67.766 | 66.60598103000001 | 68.92601897 | Process-Supervised RM |
| 25 | 71.4345 | 70.43594617 | 72.43305383 | Process-Supervised RM |
| 50 | 73.335 | 72.39352509 | 74.27647490999999 | Process-Supervised RM |
| 75 | 74.322 | 73.40738751 | 75.23661249 | Process-Supervised RM |
| 100 | 74.9135 | 74.03314908 | 75.79385092 | Process-Supervised RM |
| 200 | 76.008 | 75.14374541 | 76.87225459 | Process-Supervised RM |
| 300 | 76.572 | 75.73712516 | 77.40687484 | Process-Supervised RM |
| 400 | 76.8285 | 76.04040879 | 77.61659121000001 | Process-Supervised RM |
| 500 | 77.0745 | 76.28358297 | 77.86541703 | Process-Supervised RM |
| 750 | 77.4685 | 76.73664773 | 78.20035227000001 | Process-Supervised RM |
| 1000 | 77.6765 | 77.05260277000001 | 78.30039723 | Process-Supervised RM |

We evaluate our process-supervised and outcome-supervised reward models using problems from the MATH test set. We generate many solutions for each problem and then pick the solution ranked the highest by each reward model. The graph shows the percentage of chosen solutions that reach the correct final answer, as a function of the number of solutions considered. Not only does the process-supervised reward model perform better across the board, but the performance gap widens as we consider more solutions per problem. This shows us that the process-supervised reward model is much more reliable.

We showcase 10 problems and solutions below, along with commentary about the reward model’s strengths and weaknesses.

[View this component on the original page](https://openai.com/index/improving-mathematical-reasoning-with-process-supervision/#solving-math-problems)

It is unknown how broadly these results will generalize beyond the domain of math, and we consider it important for future work to explore the impact of process supervision in other domains. If these results generalize, we may find that process supervision gives us the best of both worlds – a method that is both more performant and more aligned than outcome supervision.

## References

1. Uesato, J., Kushman N., Kumar R., Song F., Siegel N., Wang L., Creswell A., Irving G. and Higgins, I., 2022. Solving math word problems with process- and outcome-based feedback. arXiv preprint arXiv:2211.14275.
2. Hendrycks D., Burns C., Kadavath S., Arora A., Basart S., Tang E., Song D. and Steinhardt J., 2021. Measuring Mathematical Problem Solving With the MATH Dataset. arXiv preprint arXiv:2103.03874.
3. Ouyang L., Wu J., Jiang X., Almedia D., Wainwright C.L., Mishkin P., Zhang C., Agarwal S., Slama K., Ray A., Schulman J., Hilton J., Kelton F., Miller L., Simens M., Askell A., Welinder P., Christiano P., Leike J. and Lowe R., 2022. Training language models to follow instructions with human feedback. arXiv preprint arXiv:2203.02155.

## Authors

Karl Cobbe, Hunter Lightman, Vineet Kosaraju, Yura Burda, Harri Edwards, Jan Leike, Ilya Sutskever

## Contributors

Bowen Baker, Teddy Lee, John Schulman, Greg Brockman, Kendra Rimbach, Hannah Wong, Thomas Degry
