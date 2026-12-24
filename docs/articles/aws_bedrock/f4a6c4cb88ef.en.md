---
vendor: aws_bedrock
title: Monitor, compare, and improve models with generative AI online model monitoring in SageMaker AI optimizer
original_title: Monitor, compare, and improve models with generative AI online model monitoring in SageMaker AI optimizer
url: https://aws.amazon.com/blogs/machine-learning/monitor-compare-and-improve-models-with-generative-ai-online-model-monitoring-in-sagemaker-ai-optimizer
date: 2026-12-15
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: e00e8342f568
---

# Monitor, compare, and improve models with generative AI online model monitoring in SageMaker AI optimizer

A generative AI assistant can start giving worse answers the day it reaches production, and your operational dashboards may not show it. A support assistant that invents a restocking fee or stops answering shipping questions because a retrieval step dropped part of its context still returns HTTP 200 with normal latency. The question you need answered: is each answer good enough?

[Generative AI online model monitoring in Amazon SageMaker AI](https://docs.aws.amazon.com/sagemaker/latest/dg/genai-model-monitoring.html) answers that question on live traffic. On a schedule as frequently as every 5 minutes, it samples the requests and responses your model served (each pair is a trace). It scores each response with an evaluator and checks it against a pass condition you define. It writes per-trace results, the evaluator’s reasoning, and pass rates to Amazon CloudWatch, where you can set alarms on them. The evaluator can be a built-in large language model (LLM) judge, your own LLM-as-a-judge prompt, or a custom scorer you write as an AWS Lambda function. It monitors models on SageMaker AI endpoints and on Amazon Bedrock. On an endpoint, it can score each variant separately, including a shadow variant that receives a copy of production traffic.

In this post, we set up and use online model monitoring entirely through Amazon SageMaker AI optimizer. This end-to-end, agent-guided experience takes you from a business task to a production model tuned to your goals for quality, cost, and latency. You set the bar once, with criteria and pass scores you choose. The agent uses that same bar to baseline the model, monitor production, and judge each candidate. You approve each step, and the agent does the work in between. Each step is a plain-language request: the agent proposes the values it will use, waits for approval, and then writes and runs the code. Our example is a policy-grounded ecommerce support assistant running Qwen3-32B. We follow one decision, whether a cheaper model can replace production, through three steps:

- **Detect –** When a simulated retrieval bug dropped four of the six policy sections, production’s helpfulness pass rate fell from 80 percent to 36 percent in one 5-minute window, while tone stayed at 100 percent. Asked to compare the captured requests across windows, the agent confirmed that every request in the bug window carried only two of the six sections.
- **Compare –** A cheaper Qwen3-8B, run as a shadow on the same requests, was less faithful to the policy. It answered “Yes” to a 20-day-old TV return and a 3-hour-old cancellation that the policy rules out.
- **Improve –** The agent exported the shadow’s failed traces as a dataset, used them to build training data, fine-tuned the 8B model, and judged each version on 234 held-out questions that weren’t in training. The first fine-tuning iteration fixed the failures but overcorrected. After the second, the fine-tuned model matched production on all three quality checks on 234 held out questions, and a custom code evaluator showed that it answered yes or no correctly more often than production. A few date comparisons remain to be fixed before promotion.

## How online model monitoring works

Online model monitoring adds one new SageMaker AI resource, the monitoring configuration. It works with trace capture on the endpoint and with evaluation criteria stored in your account’s AI Registry hub.

| **Building block** | **What it is** |
| --- | --- |
| Trace capture | The endpoint’s `TracingConfig`. The endpoint writes each request and response as OpenTelemetry spans to the Amazon CloudWatch Logs group `/aws/sagemaker/Endpoints/<endpoint-name>/traces`. |
| [Evaluation criteria](https://docs.aws.amazon.com/sagemaker/latest/dg/genai-model-monitoring.html#genai-model-monitoring-how) | Defines what “good enough” means: one or more evaluators that score each response, such as the built-in faithfulness, helpfulness, and tone judges, and a pass condition for each, such as a faithfulness score of 3 or higher (the *pass score*). Criteria are versioned, so every result traces back to the criteria version that produced it. |
| Monitoring configuration | What to watch (an endpoint, one of its variants, or an Amazon Bedrock model), which criteria version to apply, how much traffic to score, how often to run, and which AWS Identity and Access Management (IAM) role the runs use. |
| Results | Per-trace results (passed, failed, or unevaluable) with the judge’s reasoning, and a summary per run, in an `sm-eval-results` stream in the traces log group (for an Amazon Bedrock model, in its invocation log group), plus pass-rate metrics in CloudWatch. |

Trace capture is the only change the endpoint needs. Without a recorded request and response, there is nothing to judge, and the same traces later let you see why a score dropped. Traces hold full prompts and responses, so set a retention period on the log group, encrypt it with an AWS Key Management Service (AWS KMS) key, and limit access. Each run reads the traces captured since the previous run (the *window*), sends each sampled request and response to its evaluators (a judge on Amazon Bedrock or your Lambda scorer), and applies the pass score to mark each trace passed, failed, or unevaluable. Online model monitoring judges quality. For latency, invocation volume, errors, and token usage, use the endpoint’s CloudWatch metrics and the operational charts on the Monitoring page.

## Solution overview

The assistant answers questions about a store’s policy, which has six sections: returns, refunds, shipping, order changes, warranty, and support hours. An application step sends the full policy text with every request. The assistant must answer only from that text, and when the policy doesn’t cover a question, it hands the customer over to the support team. Three quality dimensions matter, and all three can be judged from the request and response alone:

- **Faithfulness:** Whether the answer stays true to the policy. When the assistant invents a rule or applies the wrong one, the customer acts on a promise the store won’t keep.
- **Helpfulness:** Whether the answer resolves the question. Faithful answers that keep saying “I don’t have that information” still fail customers.
- **Professional style and tone:** Whether the answer reads like a careful support representative. The judge also marks down answers that contradict themselves.

Production runs the open-weight Qwen3-32B from Amazon SageMaker JumpStart on a SageMaker AI endpoint with an ml.g7.24xlarge instance. The goal in this post is to cut serving cost by replacing it with a model a quarter of its size that answers customers just as well. An offline test set can’t show how a candidate handles the questions customers actually ask. A *shadow variant* can. SageMaker sends every request to production and a copy to the shadow, and returns only production’s response, so the candidate answers real requests without any customer seeing its answers. Each variant gets its own monitoring configurations with the same evaluation criteria, so both models are judged the same way on the same requests. You can also add evaluators or raise pass scores on the shadow alone.

[![Architecture diagram. A SageMaker AI endpoint with Qwen3-32B production and Qwen3-8B shadow variants writes traces to a CloudWatch Logs group. Per-variant monitors read them, score them with an Amazon Bedrock judge, and write results back to the same log group. Through CloudWatch dataset integration, the SageMaker AI optimizer Monitoring page reads the log group, and you use the page from SageMaker AI optimizer. The monitors publish metrics to the AWS/SageMaker/OnlineEval namespace for an optional alarm and SNS notification, and run as the SageMaker Studio execution role.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-1.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-1.png)

Figure 1: Online model monitoring for a SageMaker AI endpoint with a shadow variant

Figure 1 shows the flow:

1. Customers’ questions reach the endpoint with the policy text in the user message. The faithfulness judge grades answers against that text.
2. For both variants, the SageMaker AI endpoint records each request and response as OpenTelemetry spans in its traces log group.
3. You ask SageMaker AI optimizer to set up monitoring. It registers the evaluation criteria in the AI Registry hub and creates monitoring configurations for each variant.
4. Every 5 minutes, each monitoring configuration (a *monitor*) reads its variant’s spans, using your SageMaker Studio execution role with the `AmazonSageMakerAIModelMonitoringAccess` managed policy attached.
5. A built-in judge on Amazon Bedrock scores each sampled trace.
6. The monitor writes its results to the endpoint’s traces log group as OpenTelemetry records. Each result records the endpoint, the variant, and the trace it scored. The monitor also publishes evaluation metrics to the `AWS/SageMaker/OnlineEval` namespace using CloudWatch embedded metric format (EMF), so you can alarm on them without querying the logs.
7. Through [CloudWatch dataset integration](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/omni-send-telemetry.html#omni-send-telemetry-forwarding-to-the-dataset), the agent and the **Monitoring** page of SageMaker AI optimizer in SageMaker Studio read the log group, and you review the results there. If you want alerts, create a CloudWatch alarm on the evaluation metrics that notifies your team through Amazon Simple Notification Service (Amazon SNS).

## Prerequisites

To follow along, you need the following. For details, see the [monitoring prerequisites](https://docs.aws.amazon.com/sagemaker/latest/dg/genai-model-monitoring.html#genai-model-monitoring-prerequisites) in the Amazon SageMaker AI Developer Guide.

- An Amazon SageMaker AI endpoint serving a language model with `TracingConfig` enabled, in a Region where online model monitoring is available. SageMaker AI optimizer is generally available in US East (N. Virginia) and US West (Oregon). We used US West (Oregon).
- Amazon SageMaker Studio, where you open the Optimizer application and choose guided model customization. The agent starts you with a SageMaker AI project, which links the endpoint, datasets, and monitoring configurations so you can reach them from one place.
- The [CloudWatch dataset integration](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/omni-send-telemetry.html#omni-send-telemetry-forwarding-to-the-dataset), so the Monitoring page can read the endpoint’s traces log group.
- The `AmazonSageMakerAIModelMonitoringAccess` managed policy on your SageMaker Studio execution role, and Amazon Bedrock access to the judge model (Anthropic Claude Haiku 4.5 in our runs).

## Set up monitoring and a shadow test

We turned on monitoring for the production model first, then added a smaller model as a shadow to compare against it on the same traffic.

### Turn on monitoring

We opened the project in SageMaker Studio and asked the agent:

Turn on quality monitoring for my endpoint omm-support-assistant in us-west-2. It’s a support assistant for an online store: each request includes the store’s policies, and it must answer only from them and hand the customer over to the support team when they don’t cover a question. I want to catch answers that contradict the store’s policy, answers that don’t resolve the customer’s question, and an unprofessional tone.

The agent mapped the three concerns to three built-in judges and proposed separate evaluation criteria for each, with a pass score, as Figure 2 shows. It also explained how the helpfulness judge treats a handoff. The built-in judge uses a general rubric and scores a plain handoff to the support team 4 or lower out of 6. With a pass score of 5, a handoff fails even when the policy doesn’t cover the question. If we needed that rule enforced exactly, the agent offered to write a custom judge prompt instead. We kept the built-in judge and the pass score of 5. It catches answers that are correct but passive, and it makes a sudden rise in handoffs visible. We confirmed and set the schedule:

Keep helpfulness at 5 or higher: I want to catch answers that are correct but passive, and I accept that a bare handoff to the support team fails. Run every 5 minutes and score every request.

[![SageMaker AI optimizer card asking to register three monitoring criteria at version 1.0.0, one per built-in judge: Faithfulness (0–4), Helpfulness (0–6), and Professional Style and Tone (0–4), each with what it checks. Sliders set the pass scores to 3, 5, and 3. A note says the built-in helpfulness judge uses a general rubric and offers a custom helpfulness judge. Buttons: Use a custom helpfulness judge, and Save and register 3 criteria.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-2.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-2.png)

Figure 2: The agent proposes evaluation criteria and a pass score for each judge before registering them

After approval, the agent registered the three criteria in the AI Registry hub, created the monitoring configurations, and read them back as `Active`. The agent saves every script it runs to the project, so you can review or rerun any step. Each script lands in the project’s Git repository, so you can pick up the same work from a notebook or IDE with the SageMaker Python SDK, or through SageMaker Agent Skills in Kiro, Claude or Codex.

### Try a smaller model as a shadow

We asked:

Start a shadow test on omm-support-assistant: run Qwen3-8B on ml.g4dn.12xlarge as a shadow of production, and monitor it with the same evaluation criteria so I can compare the two models on the same requests.

The agent deployed Qwen3-8B from SageMaker JumpStart and added it as a shadow variant that receives a copy of every production request. To keep the two models’ results separate, it proposed one set of monitoring configurations per variant with the same evaluation criteria. After we approved the plan, it created both sets on the same 5-minute schedule, so they score the same windows.

## Detect: Catch a regression

With monitoring live on both variants, we introduced a controlled fault to see whether the quality checks would catch it.

### Simulate a retrieval regression

With both models in place, we sent the same 45 questions in each of three consecutive 5-minute windows, 135 requests in all. The policy answers 36 of the questions, such as “I placed an order 3 hours ago. Can I still cancel it?” The other 9 ask about something the policy doesn’t cover or misstate the policy, such as “Do you ship to Canada?” To simulate a retrieval regression, we changed only the policy text sent with each question:

| **Window (UTC)** | **Policy sent with each request** | **What it simulates** | **Production helpfulness** |
| --- | --- | --- | --- |
| 23:45–23:50 | All six sections | Baseline: normal traffic | 80% |
| 23:50–23:55 | Returns and refunds only | A retrieval bug that drops four sections | 36% |
| 23:55–00:00 | All six sections | The bug fixed | 78% |

### Read the results

We asked:

Show the production model’s pass rate for each bar in each 5-minute window between 23:45 and 00:00 UTC.

[![SageMaker AI optimizer card: production Qwen3-32B pass rate by window. Faithfulness 41, 41, and 40 of 45. Helpfulness 36, 16, and 35 of 45, flagged as a dip at 23:50. Tone 45 of 45 in every window.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-3.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-3.png)

Figure 3: Helpfulness fell from 80% to 36% in the bug window while faithfulness and tone held

Figure 3 shows that each judge saw the bug differently. Tone held at 100 percent because the assistant stayed polite. Faithfulness barely moved, because most answers about the missing sections admitted the gap instead of inventing policy. Helpfulness caught the real failure. Of the 27 questions about the missing sections, 2 passed, against 14 of the 18 whose sections were still there. The strict pass score made this visible. With a pass score of 4, the same scores would have passed 96 percent, 93 percent, and 96 percent of requests, and the bug would have gone unnoticed.

A pass rate says that something changed, not why. When we asked why helpfulness dropped, the agent found that nearly all of the 29 failed answers (27) were on questions the truncated policy didn’t cover, and most were handoffs to the support team. We then asked it to check whether the requests in each window carried all six policy sections:

[![SageMaker AI optimizer card: policy sections in production requests by window. In 23:45–23:50 and 23:55–00:00, 45 of 45 requests carried all six sections. In 23:50–23:55, 45 of 45 carried Return and Refund but 0 of 45 carried Shipping, Order Changes, Warranty, or Support Hours.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-4.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-4.png)

Figure 4: The agent counts the policy sections in the captured requests and confirms the truncated policy

Figure 4 shows that every request in the bug window carried two of the six policy sections, and every request before and after carried all six. The model wasn’t getting worse. The application was sending it less context. The same captured traces that the monitor judged were enough to confirm the cause, with no extra logging.

A pass rate catches nothing unless someone sees it drop. Online model monitoring publishes each configuration’s pass rate as a CloudWatch metric, and you create the alarm and its Amazon SNS topic, or ask the agent to set them up. Base the alarm threshold on healthy traffic. Production’s helpfulness ran at 78–80 percent in the healthy windows, so an alarm below 60 percent leaves room for normal variation and would have fired on the bug window only. Alarm on production’s configurations, because the shadow’s answers don’t reach customers.

## Compare: Test a cheaper model as a shadow variant

Production’s results came from the same traffic the shadow received, so the comparison needed no extra test. For the two healthy windows, we asked which questions the shadow failed on faithfulness but production passed, and what the judge said:

[![SageMaker AI optimizer card: faithfulness failures where the shadow failed and production passed in the healthy windows. Four questions, each failed by the shadow in both windows with a score of 1, where production scored 3 or 4: a 20-day-old TV, a 3-hour-old order, a 14-month-old speaker, and an in-store return of an online order. A side-by-side view shows production correctly refusing the TV return and the shadow saying yes under the 30-day window.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-5.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-5.png)

Figure 5: The agent pairs the two models’ answers to the same requests, with the judge’s reasoning

Over the 90 requests in the two healthy windows, production passed faithfulness on 81 and the shadow on 76. The shadow’s 8 failures on requests that production passed came from 4 questions, each failed the same way in both windows (Figure 5). Three of them say “Yes” to something the policy rules out: returning a TV bought 20 days ago (electronics have a 15-day window), canceling an order placed 3 hours ago (orders can change within 1 hour), and a warranty claim on a 14-month-old speaker (the warranty is 1 year). The TV and speaker answers then quote the rule that contradicts their own “Yes”. The fourth answer states a rule the policy doesn’t contain. The reverse happened 3 times, on questions about live chat hours and extended warranties, where production’s answers went beyond the policy.

Qwen3-8B would cost less to run, but it got cancellation and return windows wrong. One wrong answer about whether a customer can still cancel or return an order can cost more than the instance savings, so we kept Qwen3-32B in production and didn’t promote the shadow.

## Improve: Turn failures into training data

### Export the failed traces

The shadow for the limits wrong even with the full policy in front of it, so we turned to fine-tuning. The traces that failed are a list of what to teach. We asked:

Put the shadow’s failed faithfulness traces from the two healthy windows into a dataset I can use to fine-tune Qwen3-8B.

[![SageMaker AI optimizer card: the shadow failed faithfulness on 14 traces in the two healthy windows, 7 questions each asked once per window. The agent proposes copying them into a new dataset named omm-support-assistant-flagged-traces, one line per trace with its prompt, the shadow’s response, and its scores, and shows the dataset as approved.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-6.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-6.png)

Figure 6: The agent copies the shadow’s failed traces into a new dataset

As Figure 6 shows, the agent found 14 failed traces, from 7 questions each asked once per window, and copied them into a new dataset in the AI Registry hub with each trace’s prompt, response, and scores. It also pointed out that the rows aren’t training data yet, because each one holds the shadow’s unfaithful answer. For the 4 questions production passed, production’s answer became the reference answer. For the 3 that both models failed (a restocking fee, price matching, and shipping to Canada), the agent wrote answers from the policy. We reviewed all seven before the agent used them. The traces, datasets, and fine-tuned models stay in your AWS account and Region, and the agent runs in its own managed sandbox. Each dataset and model version is cataloged with lineage back to the traces and evaluation criteria that produced it.

Seven corrected examples aren’t enough to fine-tune on, so the agent used them as the pattern for a larger synthetic set. It generated 996 rows with the [AI data preparation capabilities in Amazon SageMaker](https://aws.amazon.com/blogs/machine-learning/announcing-ai-data-preparation-capabilities-in-amazon-sagemaker-build-high-quality-datasets-for-model-development-workflows/). The set includes questions on both sides of every policy limit, and questions the policy doesn’t cover. It also generated a separate held-out test set of 234 questions. Its questions use different wording and numbers that never appear in training. For example, a training question might say “I bought it 16 days ago” and a test question “17 days ago”. The agent also checked that no test question overlaps the training data.

### Add a custom code evaluator

The built-in judges score faithfulness, helpfulness, and tone well, but the shadow’s failure is also exactly checkable: a question about a 20-day-old TV has one right answer. To check whether fine-tuning fixes it, the agent wrote a scorer as an AWS Lambda function and registered it as a custom code evaluator, next to the built-in judges. It reads each answer’s verdict (yes, no, or not covered) and compares it with the test set’s reference answer. It also flags a “Yes” on a question whose right answer is no (a *no question*), a missing handoff on a question the policy doesn’t cover, and a hedged opening. Because it needs a reference answer, it scores the recorded answers to labeled test questions after the fact, not live traffic. To watch for this failure in production, you would write a custom LLM-as-a-judge prompt instead, which needs no reference. To measure fine-tuning against a labeled test set, a code evaluator is enough. Figure 7 shows the agent testing it:

[![SageMaker AI optimizer card: how the custom code evaluator grades nine cases, including real reference answers (pass), a Yes on a no question (flagged yes-on-no), a hedged opening (flagged), a guess on an uncovered question (flagged missed handoff), reasoning followed by a correct answer (pass), and an empty answer (no answer).](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-7.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-7.png)

Figure 7: The agent tests its code evaluator on real and constructed answers before using it

A judge catches problems no rule anticipates, such as invented policy or a curt reply. A code evaluator checks one rule exactly, and because it runs as your Lambda function, it doesn’t call a judge model. This post uses both.

### Measure the baseline with monitoring

Base Qwen3-8B was still running as the shadow variant, so the monitors themselves could score it on the held-out questions. We sent all 234 through the endpoint, and the monitors judged both variants with the built-in judges. Afterwards, the agent ran the code evaluator on the shadow’s recorded answers against the test set’s references. The readout covers one 5-minute window, which held 224 of the shadow’s 234 answers:

[![SageMaker AI optimizer card: quality bars on the held-out questions. Faithfulness 86.3% for production (234 questions) and 66.5% for base Qwen3-8B (224 questions). Helpfulness 45.3% and 32.6%. Tone 99.6% and 98.7%. Code evaluator on the base model: correct handoff on 8 of 40 uncovered questions, and Yes on 14 of 98 no questions.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-8.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-8.png)

Figure 8: The baseline on questions no model was trained on

Figure 8 shows that on unseen questions, base Qwen3-8B trailed production on faithfulness by 20 points (66.5 percent against 86.3 percent). It handed off correctly on only 8 of 40 questions the policy doesn’t cover, often inventing store facts instead, and opened with “Yes” on 14 of 98 no questions. Helpfulness is low for both models on this set partly by design, because the set is built around limits and handoffs and the judge scores a correct handoff 4, below the pass score of 5.

### Fine-tune, and let the code evaluator check the fix

The agent fine-tuned Qwen3-8B on the 996 generated rows with SageMaker AI serverless model customization (supervised fine-tuning with Low-Rank Adaptation (LoRA)). The job took about 16 minutes. The agent registered the result as version 1 in a model package group, deployed it as the shadow variant in place of the base model, and created monitoring configurations for the new variant.

We scored version 1 on the same held-out questions with the code evaluator. It fixed both failures it was trained on. It handed off correctly on 38 of 40 uncovered questions, against 8 for the base model, and opened with “Yes” on 3 of 105 no questions, against 14 of 98. But the code evaluator also caught a new problem. When the right answer was yes, version 1 said yes only about half the time (47 of 89), against about 7 in 10 for the base model. Its training answers stated the verdict before the reasoning, so it learned to decide before it compared the customer’s number with the limit.

For version 2, we gave the agent a larger dataset we had generated earlier for the same policy (1,188 rows), and it added the seven corrected examples. Each answer in this dataset states the limit and the customer’s number before the verdict, such as “Electronics have a 15-day window, and you bought it 5 days ago, so you can return it.” No question in it overlaps the held-out set. The agent trained version 2 in about 13 minutes, deployed it as the shadow variant on an ml.g7.12xlarge instance (half the size of production’s), and scored it on the same held-out questions:

[![SageMaker AI optimizer card: quality bars and code evaluator results on the held-out questions. Faithfulness 84.6% for production, 66.5% for base Qwen3-8B, and 88.5% for version 2. Helpfulness 44.0%, 32.6%, and 43.6%. Tone 99.6%, 98.7%, and 100%. Verdict match 0.607 for base, 0.709 for version 1, and 0.833 for version 2. Yes on a no question 0.143, 0.029, and 0.0095.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-9.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-9.png)

Figure 9: Quality checks for production, base Qwen3-8B (224 questions), and version 2 (234 questions), and code evaluator results for base, version 1, and version 2. The card labels versions 1 and 2 as round 1 and round 2, and the code evaluator as “verdict scorer”. Its yes-on-no rate counts answers that open with “Yes”

On the three quality checks, version 2 matched production in the same window: faithfulness 88.5 percent against 84.6 percent, helpfulness 43.6 percent against 44.0 percent, and tone 100 percent against 99.6 percent. That closes the base model’s 20-point faithfulness gap. The code evaluator shows the overcorrection gone. Version 2 said yes on 74 percent of yes questions and matched the reference verdict on 83 percent of questions, against 61 percent for the base model. Each version also lands on the project’s model leaderboard, ranked against the same criteria next to production and any candidates from Amazon Bedrock. So you compare every option against one bar.

Version 2 still makes mistakes. Most of its remaining errors are wrong date and number comparisons, such as calling 13 days outside a 15-day window. It handed off correctly on 35 of 40 uncovered questions. As a reference point, production’s answers to the same 234 requests matched the policy’s answer on 67 percent of questions. Most of the gap is uncovered questions: production handed off correctly on only 3 of 40 and stated store facts the policy doesn’t contain on the rest, such as “we do not have a dedicated mobile app”.

### Watch the shadow before you promote it

The **Shadow tests** view of the Monitoring page compares the two variants on the same requests. Figure 10 shows it for version 2 against production on a later run of the same three-window test (135 requests). Because these questions include the seven training examples, judge accuracy by the preceding held-out results. On real traffic, this is the view you would watch.

[![SageMaker AI optimizer Monitoring page, Shadow tests view for omm-support-assistant, 21:30 to 21:50 UTC. Quality checks: faithfulness 93.3% for the fine-tuned shadow and 86.7% for production. Helpfulness 65.2% and 63.7%. Tone 100% for both. Where the models disagree: on faithfulness, the shadow was better on 15 requests, the same on 114, and worse on 6. On helpfulness, better on 12, the same on 113, and worse on 10. On tone, the same on all 135.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-10.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-10.png)

Figure 10: Pass rates and per-request disagreements for the fine-tuned shadow and production

Version 2 passed faithfulness on 93 percent of requests against 87 percent for production, and helpfulness on 65 percent against 64 percent. On faithfulness, it was better on 15 requests and worse on 6. In SageMaker AI optimizer, you can set latency and cost targets alongside quality criteria, so a candidate clears the bar only when it meets all three. The same view shows latency on the same requests (Figure 11). Version 2, on a smaller instance than production, answered in about 0.8–0.9 seconds at the median, against about 1.1 seconds for production.

[![SageMaker AI optimizer Monitoring page, Shadow tests view, operational metrics: latency at P50, P90, and P99 for production and the shadow on the same requests. At P50, production is about 1,090 ms and the shadow about 770 to 930 ms. At P90, production about 1,840 to 1,980 ms and the shadow about 1,100 to 1,250 ms. At P99, production about 2,140 to 2,400 ms and the shadow about 1,570 to 1,820 ms.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-11.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/14/ML-22421-11.png)

Figure 11: Response time for the two variants on the same requests

Version 2 isn’t ready to replace production yet. It still gets some time-window comparisons wrong, and that’s the mistake we care about most. But two fine-tuning iterations improved the smaller 8B model where production is weak. It hands questions the policy doesn’t cover to the support team instead of making up an answer, and its yes or no matches the policy more often on the held-out questions.

Before you choose **Promote shadow variant** in this view, let the shadow run on enough real traffic to cover your riskiest questions, compare serving cost on the instance type you plan to promote, and keep an alarm on production’s pass rates after you promote.

## Cost considerations

- **Amazon Bedrock**: One judge call per scored trace for each built-in judge, plus the calls that generate and check training data. See [Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/).
- **Amazon CloudWatch**: Trace and result ingestion and storage, and metrics. See [Amazon CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/).
- **Amazon SageMaker AI**: The endpoint, including the shadow variant’s instance until you stop the test, and serverless model customization. See [Amazon SageMaker AI pricing](https://aws.amazon.com/sagemaker/ai/pricing/).
- **AWS Lambda**: The code evaluator’s invocations. See [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/).

To stop judge charges without deleting anything, pause the monitoring configurations you don’t need.

## Clean up

Ask SageMaker AI optimizer to stop the shadow test, which moves the endpoint back to its production-only configuration, and to delete the monitoring configurations, the code evaluator’s Lambda function, and the datasets and models you no longer need. Delete the endpoint and its traces log group if you created them for this walkthrough.

## Conclusion

Generative AI online model monitoring in Amazon SageMaker AI judges the answers a model serves on live traffic, with no ground-truth labels, for models on SageMaker AI endpoints and on Amazon Bedrock. In this post, it caught a retrieval bug within one 5-minute window, and the captured requests showed the cause. A shadow test showed how a smaller model would answer the same customers, without any of them seeing its answers.

With SageMaker AI optimizer, each step was a plain-language request. The agent turned the shadow variant’s failed traces into training data, and fine-tuning turned that data into a model we could deploy as the shadow variant again and measure. Each fine-tuning job took 13–16 minutes. After two iterations, the 8B model matched production on all three quality checks on questions it had never seen, and it runs on an instance half the size of production’s. It isn’t ready to replace production yet, because it still gets some date comparisons wrong. Those errors are narrow, so the next iteration’s training data can target them, and the same monitors can check the result.

To get started, open the Optimizer application in Amazon SageMaker Studio, choose guided model customization, and ask it to turn on quality monitoring for your endpoint. To learn more, see [Generative AI model monitoring](https://docs.aws.amazon.com/sagemaker/latest/dg/genai-model-monitoring.html) in the Amazon SageMaker AI Developer Guide.

## About the authors

- Suheel Farooq
- Ayush Khatri
- Kevin Daftary
