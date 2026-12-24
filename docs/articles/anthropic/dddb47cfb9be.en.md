---
vendor: anthropic
title: Piloting a speed limit on AI self-improvement
original_title: Piloting a speed limit on AI self-improvement
url: https://www.anthropic.com/news/piloting-a-speed-limit
date: 2026-12-21
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: bcad5d7bc720
---

![A hand-drawn line bounces across a blue sky, then settles into a row of evenly spaced dots on graph paper, the first marked by a yellow square.](https://assets.claude.com/adcbf66d12375943bbea42264bb827ad5a1e7b38.jpg?w=2560&q=70&fm=webp&fit=max)

## Introduction

On November 30, we [announced](https://darioamodei.com/post/we-must-pace-the-frontier-part-2) a small step toward a “speed limit” on using AI to build more advanced AI. As a pilot, we would adopt a 14-day waiting period, during which a new frontier model could be used for safety work but not capabilities research. We recently completed our first waiting period and are sharing what we learned.

This pilot is part of a broader effort to keep humans in the loop as AI takes on more of its own development. The more capable AI models become at AI research and development, the faster they can build better models, creating a feedback loop called [recursive self-improvement](https://www.anthropic.com/institute/recursive-self-improvement), or RSI. Left unchecked, this process could yield ever more capable models faster than humans can verify that they are safe. In time, it could enable AI to build new models entirely without human involvement or understanding.

The faster each model follows the last, the less time there may be to catch problems. A flaw could pass unnoticed from one generation to the next, leaving us with systems that are at once more powerful and harder to correct or control. A waiting period creates deliberate space for human oversight as AI research speeds up. Even a short delay gives us more time to study a new model before using it to improve the next.

Implementing this delay, however, isn’t straightforward. Capabilities research and safety work can be hard to tell apart, as they involve similar tasks and teams. If we restrict access to a new model too broadly, we could slow the very work that a waiting period aims to make time for. For this pilot, we designed a policy to separate the two and a process to put it into practice.

The waiting period met its core goals. Our preliminary results suggest that 0.3% of the new model’s usage went directly to the types of capabilities research we set out to pause, compared with roughly 12% for our previous frontier model in the first 14 days of its use. We plan to keep improving our approach, and we hope our experience helps other AI developers considering similar waiting periods and policymakers considering writing them into law.

![With a waiting period, capabilities research can’t use a new model for 14 days, while safety and other work can.](https://assets.claude.com/a40e627a4f2ed72da55f9c990ea19f56b4e62e6f.png?w=2560&q=70&fm=webp&fit=max)

## Decision

On December 3, we finished training a new model, which we’ll call Model 8. We had committed to a waiting period for any model that “advances the frontier of capabilities,” but at first we weren’t sure Model 8 met that bar. In most early evaluations, it was no more capable overall than Model 7, an internal model described in our December [risk update](https://assets.claude.com/5138206ba4bff1f425c849a6198b806a4d962ad5.pdf). But it was slightly better at machine learning research and substantially better at writing kernels (the code that runs models on AI chips). Under this uncertainty, because both skills are key to building new models, we erred on the side of restraint and started the 14-day waiting period.[1](https://www.anthropic.com/news/piloting-a-speed-limit#footnote-1)

In hindsight, this was the right call. Later testing provided more evidence that Model 8 advances the frontier in some areas of AI research. However, early results can be mixed, as ours were, and any future regulation would need clear rules for which models trigger a waiting period.[2](https://www.anthropic.com/news/piloting-a-speed-limit#footnote-2)

## Operationalizing the waiting period into an internal policy

Our pilot policy focused on slowing the capabilities work that most contributes to RSI without delaying critical safety work. To differentiate the two, we looked at the main goal of each task. If the goal was to make future frontier models better at solving harder problems, or faster and easier to train, we counted it as capabilities research. If the goal and primary effect were to prevent harm or help models behave as intended, we considered it safety work. The boundary wasn’t always clear, as some safety work can improve capabilities as a side effect. For example, teaching a model when to proceed on its own and when to check with a human can make it safer, but also more useful.

After a safety and alignment review, Model 8 became broadly available to staff for safety work. For capabilities research, they had to wait or use another model. In practice, the policy delayed four main kinds of capabilities work:

- **Research on compute multipliers (CMs),** which are improvements to algorithms and methods that let us train or run a more capable model with the same amount of computing power. If a new algorithm reaches the same capability with half the compute, this has a similar effect to doubling available chips. These gains compound across model generations, and so are strong contributors to RSI. The new model couldn’t be used to look for CMs, whether by running automated searches, optimizing training data, conducting experiments, or developing new theory and algorithms.
- **Speeding up training.** The new model couldn’t be used to write kernels or optimizations to train models faster or at larger scale. It could still fix reliability problems and improve how we serve existing models.
- **Environments and data for capabilities.** The new model couldn’t be used to build reinforcement learning (RL) environments, make existing environments harder, or design datasets that would be used mainly to advance capabilities. Environments whose core objective was alignment, model behavior, interpretability, safeguards, or security were permitted.
- **Directing other models to do this work.** For example, the new model couldn’t be used to manage another model’s search for compute multipliers.

Other work was allowed by default, including math and science research, fixing security issues, building products, and evaluating Model 8 itself. We also permitted some work that was closer to the line, such as:

- **Fixing reward hacks.** The new model could fix flaws in existing RL environments that reward a model for cheating instead of doing the task. This is critical for improving model alignment, but it can sometimes indirectly make future models more capable.
- **Reviewing code.** The new model could review code, including code for research. This catches bugs and security problems, but it also helps that research indirectly. The new model was not allowed to propose changes meant to make future models more capable.
- **Understanding how models work.** The new model could do interpretability research, which looks at what happens inside a model as it generates responses. This helps to check a model’s safety, but a better understanding can also help improve models.

## Implementing the policy

We primarily relied on our staff to follow the policy, with AI agents and automated monitoring as a second check. AI agents now assist with much of our research, which made it easier to apply the policy consistently: agents across the company read the same rules, checked the tasks they’d been given against those rules, and told researchers to switch to another model if those tasks went against the policy.

To enforce the policy and help people understand where it applied, we also:

- **Asked for commitment.** Before employees could use the new model on a project in key internal research tools, we required them to attest that they wouldn’t use the new model for the paused kinds of work.
- **Ruled on unclear cases.** People and agents could ask questions about the policy, with a small team answering over 95% within 24 hours and adjudicating unclear cases.
- **Looked for violations.** The same team used groups of AI agents to search for any work that didn’t follow the policy, then investigated potential problems. When we found violations (generally minor and unintentional, as described below), we asked the owners to stop the work or move it to another model.
- **Revised the policy.** We iterated on the policy in response to questions and issues.

Not every case was clear, and some required substantial deliberation. One challenge was work that advances safety *and* capabilities. In those gray areas, we weighed how much the work would speed up RSI against how much delaying it would set back safety. We generally allowed useful safety work when any capability gain was an indirect side effect: for example, Model 8 could grade a model’s behavior during alignment training, but couldn’t judge which training changes would make it more capable.

Our approach wasn’t designed to stop someone determined to get around the rules, but it largely prevented Model 8 from being used for capabilities research, while allowing safety work to continue.

## Results from the pilot

The waiting period was practical to implement, requiring mainly a clear written policy, a small team to interpret it, and AI agents to check compliance. The greatest cost, as intended, was the delay itself, which disrupted normal operations and meant many of our researchers went two weeks without a model that could have sped up their work. We think this approach can be replicated, at Anthropic and elsewhere.

We estimate 0.3% of Model 8’s usage as measured by compute went to capabilities work during the waiting period, compared with 12% during the first 14 days of Model 7’s use, or a reduction of roughly 98%.[3](https://www.anthropic.com/news/piloting-a-speed-limit#footnote-3) This estimate doesn’t account for allowed work, such as scientific research, whose results could later be used in training (discussed below).

The violations we found were generally minor and unintentional. Some came from gaps in the initial policy. For instance, it wasn’t clear at first whether Model 8 could work on a simulator for training environments. One team briefly used it for this, then switched to another model once we clarified the rules. Other violations were oversights. When staff moved agents to Model 8, that also moved some ongoing capabilities work, so we added a reminder to keep that work on other models. In one case, a researcher started using Model 8 to build an automated search for compute multipliers, not realizing the policy applied but stopping when they found out.

Despite some difficulties, the waiting period largely worked as intended, and indicated what to change to make it more effective next time.

## What we learned

This process raised some hard questions. One was how to handle the results of allowed work, such as math and science research, that could also be used to improve capabilities. Results in these fields are valuable and don’t directly increase future frontier model capabilities, but they can also be used to train new models, and so can indirectly speed up progress. As a middle ground, we decided to permit math and science work with Model 8, but keep the results out of training. However, this was challenging to implement: because AI agents can read and build on each other’s results, it was difficult to reliably trace which results came from Model 8.

A preliminary check at the end of the waiting period found no results in training data that should have been held back, but it may have missed some, and we couldn’t be sure we could keep them out over time.[4](https://www.anthropic.com/news/piloting-a-speed-limit#footnote-4) We can’t yet enforce this rule reliably, so we lifted it after the waiting period, along with the policy’s other limits on using Model 8’s work products. Later models can now be trained on those results.

For future waiting periods, we’re considering setting rules based on *where* work takes place to help draw a line between work likely to contribute to model training for capabilities and research done for its own sake. We already separate our teams into digital compartments to limit who can see sensitive work. In compartments focused on model training, we could use a broader, simpler definition of what has to wait (e.g., most capabilities-relevant data generation), which would require fewer judgment calls. Elsewhere, research done for its own sake would not be subject to these restrictions. Our security policies would prohibit moving sensitive training work to another compartment to avoid the waiting period. We’re still working out the details.

We’re also considering red-teaming the policy by asking our own researchers to look for ways to advance AI R&D capabilities without breaking the rules. Finding any loopholes would help us improve our approach, and could help policymakers write more careful legislation.

Another hard question was how to tell which models merit a waiting period. The decision necessarily rests on early evaluations, which can underestimate a model. Evaluations that more closely resemble real research would make these decisions easier.

## Conclusion

We see this pilot as a proof of concept. It showed that a frontier lab can delay use of its newest model in the research that most accelerates AI development without disrupting safety and security work. It helped that our staff worked to follow the policy’s intent, and that we kept its scope narrow. This meant judging work by its main purpose and effect, and allowing some safety work that can help capabilities indirectly, such as improving the model’s judgment about appropriate and aligned behaviors. We think that was the right tradeoff; a waiting period is most valuable when the time is used to make future models safer.

This was a small first test, covering one model for 14 days under rules we wrote and interpreted ourselves. With a longer wait or a bigger leap in capabilities, the gray areas would matter more. As we learn and as circumstances change, we may adjust our approach, such as by setting stricter rules in training compartments or extending the waiting period for future models.

The pilot shows how a waiting period can work in practice. It reinforced our cautious optimism that legislation requiring such delays could be workable and effective. There are still open questions about how such a law would be implemented. Two of the biggest are which models should be subject to a waiting period (our pilot covers models more capable than their predecessors, but a law would need a standard way to measure this) and how to draw the boundary between allowed uses and disallowed uses. To help AI labs, policymakers, and evaluators learn from our experience, we’re sharing [a redacted version of our internal policy](https://www.anthropic.com/document/model-8-waiting-period-policy).

## Footnotes

1. We counted the 14 days from December 3. Our internal policy took effect on December 4.

2. Setting the capabilities bar for a waiting period too low has a downside: if a model is better aligned and not meaningfully more capable, requiring that developers wait to use it for AI R&D can discourage switching to better-aligned models. We’d hope that companies would stop using a model with alignment problems, so waiting periods may need to be paired with other incentives to do so.

3. We estimated 0.3% (95% CI: 0.1% to 1.1%) for Model 8 and 12% (95% CI: 11% to 14%) for Model 7 using an agent to classify a random sample of transcripts and research jobs (taking more samples from the projects that used more compute). This covers almost all of our research jobs and all of our transcripts except transcripts from (1) tools outside our primary AI R&D platform and (2) restricted-access projects outside AI R&D. Both estimates also exclude compute used to continue evaluating each model and training new versions (which our policy allows) because the amount of training and evaluation shifts over time and would make the two models harder to compare.

4. We checked this using an agent to trace how each dataset and training environment was made and whether the new model contributed to it. This covers our new synthetic pretraining data, our new fine-tuning datasets, and the training environments in a recent test run.
