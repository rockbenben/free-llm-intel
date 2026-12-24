---
vendor: aws_bedrock
title: Scale your existing agent CLI with AWS Batch and Amazon Bedrock
original_title: Scale your existing agent CLI with AWS Batch and Amazon Bedrock
url: https://aws.amazon.com/blogs/machine-learning/scale-your-existing-agent-cli-with-aws-batch-and-amazon-bedrock
date: 2026-12-07
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: 0b0aa6a1ac3e
---

# Scale your existing agent CLI with AWS Batch and Amazon Bedrock

You built an agent CLI, and it works. Maybe it is a Claude Code plugin, a Kiro CLI configuration, or an agent you assembled on a framework such as Strands Agents. You tuned the prompts, defined the tools, and validated the output on a single work item.

Now you need it to run across thousands of items, unattended. One malformed input must not take down the run. You need to know what each item cost, not what the batch cost. And if the run fails halfway through, you need to resubmit it without paying twice for the items that already succeeded.

Most teams meet that requirement by rebuilding the agent as a distributed system of orchestrated service calls, which means re-earning correctness they already have. There is a less expensive path: package the agent as it stands into a container image, and run one container per work item on AWS Batch with AWS Fargate, using Amazon Bedrock for model access. The agent runs unchanged. It reads its input from a local file and writes its output to a local file, exactly as it does on your laptop, and the surrounding architecture supplies the scale, the isolation, and the accounting.

Wrapping the agent instead of rewriting it gives you four properties:

- **No rewrite, and no correctness to re-earn.** The agent keeps deciding its own sequence of actions. You do not reimplement its control flow as a state machine and then spend your time debugging the difference between the two.
- **A comparable cost estimate for every item.** One invocation maps to one item, so the usage that invocation reports is that item’s usage. The CLI computes that cost figure locally from token counts rather than reading it from your bill, so it is an estimate for comparison rather than an invoice. It is still enough to turn model selection into a measurement rather than a judgment call.
- **Fault isolation and cheap idempotency.** A malformed input, an unexpected model response, or an out-of-memory condition affects one item. No shared process crashes, and no partially written batch state needs reconciling. Because each worker checks a ledger for a terminal status before it starts work, you can resubmit a failed run in full.
- **No API keys and no internet egress.** The container authenticates to Amazon Bedrock through its AWS Identity and Access Management (IAM) task role, and it runs in a private subnet with no route to the public internet. Nothing to rotate, and nothing to leak.

This post shows you how to build that wrapper and what to instrument in the first version. The pattern can apply to an agent CLI that can run non-interactively, authenticate from the environment, and emit machine-readable output.

## Why AWS Batch fits bulk agentic work

Three properties of this workload drive the compute choice: each item runs for minutes across many sequential model calls, it needs multi-turn tool use, and the agent already exists.

**AWS Batch** is the compute layer this post uses. Rather than rebuild the agent, you wrap it: submit one job per item, or one array job sized to the item count, and each job runs on its own AWS Fargate task with its own retry, timeout, and vCPU and memory allocation. No cluster to manage and no scheduler to write.

## Solution overview

The solution wraps your existing agent CLI in a container and runs one instance of that container for every work item, so the agent itself needs no changes. AWS Batch supplies the queueing and the parallelism, Amazon Bedrock supplies model access, and a ledger table records the outcome, the usage, and the cost of every item.

Each work item flows through 10 steps.

1. A work item is uploaded to an Amazon Simple Storage Service (Amazon S3) input prefix.
2. A job is submitted to an AWS Batch job queue, individually or as an array job sized to the item count.
3. AWS Batch launches one AWS Fargate task for that item.
4. The task runs in a private subnet with no public IP address.
5. The container image is pulled from Amazon Elastic Container Registry (Amazon ECR).
6. The worker checks an Amazon DynamoDB ledger for a terminal status on this item, exiting early if it finds one and otherwise recording that processing has started.
7. The agent CLI runs non-interactively and invokes a model on Amazon Bedrock, authorized by the task’s IAM role.
8. The result is written to an S3 output prefix.
9. The item’s status, duration, token usage, and cost are written to the ledger.
10. Logs and metrics stream to Amazon CloudWatch.

Traffic to Amazon S3 and DynamoDB uses gateway VPC endpoints, and traffic to Amazon Bedrock, Amazon ECR, and Amazon CloudWatch Logs uses interface VPC endpoints. Declare only isolated subnets so that no internet gateway is created, and set the NAT gateway count to zero. Encrypt the bucket and the table, and scope the task role to the prefixes and table it needs.

[![Architecture diagram showing one work item’s path through ten numbered steps. A client or scheduler uploads the work item to an Amazon S3 input prefix (step 1) and submits a job, or an array job, to an AWS Batch job queue (step 2). AWS Batch launches one AWS Fargate task per work item (step 3). The task runs in a private isolated subnet with no public IP address (step 4), inside a VPC that has no internet gateway and no NAT gateway. The task pulls its container image, holding the agent CLI and its logic, from Amazon ECR (step 5). The task checks an Amazon DynamoDB per-item ledger for a terminal status and then records that processing has started (step 6), and the agent CLI invokes a model on Amazon Bedrock, authorized by the IAM task role with no API keys (step 7). The task writes the result to an Amazon S3 output prefix (step 8), writes status, duration, token usage, and cost to the ledger (step 9), and streams logs and metrics to Amazon CloudWatch (step 10). All traffic leaves the subnet through VPC endpoints: gateway endpoints for Amazon S3 and Amazon DynamoDB, and interface endpoints for Amazon Bedrock Runtime, Amazon ECR API, Amazon ECR DKR, and Amazon CloudWatch Logs.](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/11/25/ML-21652-1.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/11/25/ML-21652-1.png)

Figure 1: One AWS Fargate task per work item, with the 10 numbered steps of a single item’s path through the architecture

### Why one container per work item

The design decision that shapes everything else is the granularity: one item, one container invocation, which is what AWS Batch makes practical. Container startup repeats for every item, real overhead that for a run lasting minutes is a small fraction of the total, and it is what makes the four properties in the introduction hold. Fault isolation, per-item cost attribution, and idempotency all follow from the one-to-one mapping between an invocation and an item. Parallelism becomes a submission concern rather than a code concern: to go wider, submit more jobs, and the compute environment maximum vCPU setting bounds the vCPUs running at once, so concurrency is that number divided by the vCPUs per job, and what it caps is peak hourly burn rather than the total cost of the run.

The worker checks for a terminal status before it starts work, so you can resubmit a failed batch in full without duplicating the work or the spend. To genuinely reprocess an item, though, you must clear both its ledger row and its output object, or the worker correctly skips it.

## Solution walkthrough

The walkthrough that follows builds the pattern in seven steps: package the agent into an image, point it at Amazon Bedrock, run it non-interactively, make failures loud, record every item in a ledger, submit a job, and choose a model from measured results. Start with the prerequisites.

### Prerequisites

- An AWS account with permissions to create Amazon Virtual Private Cloud (Amazon VPC), Amazon S3, Amazon DynamoDB, Amazon ECR, AWS Batch, AWS IAM, and Amazon CloudWatch resources.
- Permission to invoke your target models in your Region. Access to most Amazon Bedrock foundation models is enabled by default, and the first invocation in an account initiates the subscription automatically, which needs AWS Marketplace permissions on the calling principal. Some Anthropic models also need a one-time use case submission, once per account or once at the organization management account. Complete that enablement before you run the fleet, so the task role needs nothing beyond invoke permissions. Foundation model availability still varies by Region, so confirm that the models you plan to use are offered in the Region you deploy to. For the current matrix, see [model support by AWS Region in Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html). For current model access behavior, see [Simplified model access in Amazon Bedrock](https://aws.amazon.com/blogs/security/simplified-amazon-bedrock-model-access/).
- AWS Cloud Development Kit (AWS CDK) v2 and a build host with `Node.js` and a running Docker daemon. The AWS CDK builds the container image locally and pushes it to Amazon ECR, so both cdk synth and cdk deploy need Docker. The [companion repository](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock) covers the options if your own machine cannot provide it.
- Your agent CLI and its configuration, in a form that can be copied into an image.
- Enough AWS Fargate capacity for the concurrency you intend. The Fargate On-Demand vCPU resource count quota defaults to 6 per Region, so at the 2 vCPU task size this post uses, a new account runs three items at a time. Multiply the vCPUs per job by your target concurrency and request an increase in Service Quotas before the first large batch.

**Note:** For regulated workloads, eligibility is service-specific and, for Amazon Bedrock, model-specific. A use that involves protected health information requires an AWS Business Associate Addendum (BAA) first. For the current position, see the [AWS HIPAA eligible services reference](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/).

Where inference actually runs is a property of the inference profile, which matters if you carry data residency obligations. A profile tied to a geography has a fixed list of destination Regions, while a global profile can route across commercial Regions. Choose a geographic profile when residency matters, and confirm its destination list by calling GetInferenceProfile from each Region you call from rather than reading the prefix in the profile ID, because a cross-Region profile can route to Regions you have not enabled yourself.

### Step 1: Package the agent into an image

Put the agent CLI, its dependencies, and its configuration into the image at build time, and install nothing at run time. These containers have no route to a package registry, and an image resolved at build time gives you byte-identical workers and a reproducible artifact to point at when a result is questioned. Pin the CLI to a specific version rather than installing whatever is current, or two images built a week apart will not contain the same agent.

```
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl unzip ca-certificates && rm -rf /var/lib/apt/lists/*

# AWS CLI, for S3 and DynamoDB access from the worker script
RUN curl -sS "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscli.zip \
    && unzip -q /tmp/awscli.zip -d /tmp && /tmp/aws/install && rm -rf /tmp/aws*

# Your agent CLI, installed at build time
RUN curl -fsSL https://<agent-cli-install-url> | bash -s -- <pinned-version>

# Your agent logic: prompts, tool definitions, reference material
COPY agent-logic/ /opt/agent-logic/
COPY worker.sh /usr/local/bin/worker.sh

ENTRYPOINT ["/usr/local/bin/worker.sh"]
```

The worker script is the whole wrapper. It fetches the item from Amazon S3 to a local path, checks the ledger, runs the CLI, parses the output, uploads the result, and records the outcome. The agent sees a local file, which is why it needs no modification.

### Step 2: Point the agent at Amazon Bedrock

For the Claude Code CLI, one environment variable switches model access from a public API endpoint to Amazon Bedrock:

```
CLAUDE_CODE_USE_BEDROCK=1
AWS_REGION=<your-region>
ANTHROPIC_MODEL=<bedrock-inference-profile-id>
CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
```

Credentials arrive through the default AWS SDK credential chain, supplied by the Batch job’s IAM task role. No API key is stored in the image, in an environment variable, or in AWS Secrets Manager, because this configuration does not use one. The IAM task role fits a batch fleet: credentials are short-lived, there is nothing to rotate or leak, and access follows the same policy as the rest of the task. AWS_REGION is optional in recent CLI versions, which fall back to the active profile’s Region, but a container has no profile. The fourth variable turns off the CLI’s non-essential network calls: automatic updates, telemetry, error reporting, and its checks for new releases. In a subnet with no route to the internet each of those is attempted and then fails, which costs start-up time on every container and fills the logs with errors that have nothing to do with your work.

Pin the model to a specific version rather than an alias. Aliases resolve to the CLI’s built-in default for Amazon Bedrock, and that default changes between releases. A deployment that does not pin a primary model can therefore run on a more capable or less capable model than you intended, and be billed at that model’s rate. For the current defaults and the variables that control them, see the [Claude Code Amazon Bedrock documentation](https://code.claude.com/docs/en/amazon-bedrock). Across thousands of items an unintended tier change is an expensive surprise, and an unpinned fleet makes results irreproducible.

The task role needs three Amazon Bedrock actions:

```
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": [
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream",
      "bedrock:GetInferenceProfile"
    ],
    "Resource": [
      "arn:aws:bedrock:*:*:inference-profile/*",
      "arn:aws:bedrock:*:*:application-inference-profile/*",
      "arn:aws:bedrock:*:*:foundation-model/*"
    ]
  }]
}
```

Note the wildcard Region in those resource ARNs. Cross-Region inference profiles can route a request to a Region other than the one you called, so a Region-pinned ARN produces intermittent access-denied errors that are unpleasant to diagnose because most requests succeed. The bedrock:GetInferenceProfile action lets the CLI resolve a profile to its backing foundation model. Without it the CLI retries once with an alternate request shape, which works but adds a round-trip per model. You may also see bedrock:ListInferenceProfiles in example policies for agent CLIs, and it is left out here deliberately. That action is authorized against all resources, so granting it takes a separate statement with a wildcard resource. This pattern does not need it: the stack was deployed and run with the action denied, and items completed normally. Prefer the narrower policy, and check your own against the IAM policy simulator, which returns a decision for each action rather than leaving you to infer one from a failed run.

Check your agent’s tool list against the environment before you build the image. This VPC has no route to the public internet, so confirm that no tool in the list requires one.

Each work item is untrusted input to the model. Apply Amazon Bedrock Guardrails to filter prompt attacks and harmful content in each work item before the agent acts on it, and to check model output before the worker records `SUCCESS`. A guardrail is configured independently of the compute layer, so adding one changes the model invocation rather than the job definition or the ledger.

### Step 3: Run the CLI non-interactively

Run the agent in print mode and ask for structured output, so usage and cost come back as data rather than as prose you must parse:

```
claude -p "${PROMPT}" \
    --plugin-dir /opt/agent-logic \
    --permission-mode acceptEdits \
    --output-format stream-json \
    --verbose > "$RAW_OUTPUT" 2> "$STDERR_LOG"
```

`--output-format stream-json` requires print mode, and the stream includes a terminal result event carrying token counts and a total cost for the run. Redirect stdout and stderr to separate files, or diagnostic output will interleave with the JSON stream and corrupt it.

Permission mode is the setting most likely to stall a batch run, and the right value depends on what your agent does. The acceptEdits mode auto-approves file edits and a short list of filesystem commands, but not arbitrary shell or network calls. That covers the agent in this example, which reads an input file and writes a result and needs nothing else, which is why the example sets it. Check your own agent against that boundary before relying on it. If it runs shell commands or reaches the network, either stay on acceptEdits and add an explicit allowed-tools list, or use dontAsk, which is documented for scheduled jobs. The reason to settle this before the first large run is that getting it wrong is quiet rather than loud: in print mode there is nobody to answer a permission prompt, and a blocked call does not fail the run. The CLI continues without the tool and the item completes with the work missing.

Verify that your agent logic actually loaded rather than assuming it did. Naming one of your own commands in the prompt does work in print mode, but only once the plugin that holds it has loaded, and a plugin whose manifest fails validation does not load. Nothing announces that: the run exits zero, reports no error, spends real tokens, and answers the prompt from the model’s general knowledge instead of from your agent logic. In one test that returned a confident prose summary where the contract called for a bare JSON object, which is a result a wrapper has no way to tell apart from a real one. Validate the plugin manifest during the image build so a packaging mistake fails one build rather than every item in the run, and keep the assertion on output shape in Step 7 for the cases a build check cannot see.

Because the model is selected by an environment variable on the job definition, changing models needs no image rebuild. Register a new job definition revision, or pass a container override at submission time.

A CLI that can run non-interactively, authenticate from the ambient AWS credential chain, and emit machine-readable output fits this pattern, and an agent built on a framework that uses the AWS SDKs, such as Strands Agents, inherits all three. A CLI that can only authenticate against a provider’s own endpoint will still run in a container, but it gives up the two properties that make this architecture worth building: no API keys, and no internet egress.

### Step 4: Make failures loud

An item stuck in a non-terminal state is worse than an item that failed. If the error handler itself fails, the item stays in `PROCESSING` indefinitely, indistinguishable from work in progress. Nothing alerts, the batch looks healthy, and you find out when someone counts the outputs. So build error payloads with a real JSON serializer rather than string interpolation, because model output and stack traces contain quotes and newlines that produce malformed JSON and a failed status write, and guard every failure path so a terminal state is reached. Recording that an item failed matters more than recording why.

The harder case is the run that reports success without doing the work. A container that exits zero, uploads a result, and writes a `SUCCESS` row is indistinguishable from a real one at the queue level, so decide what evidence of work you require and enforce it. Reported usage is the cheapest such signal: zero model calls means whatever is in the output did not come from the model, whatever the exit code says. Fail those items rather than logging a warning. A warning that leaves the status `SUCCESS` is a line nobody reads at a thousand items.

Add bounded retry with exponential backoff and jitter for transient conditions such as throttling, and do not retry deterministic failures. Many concurrent containers share your account’s Amazon Bedrock throughput, so check your tokens-per-minute quota against your intended concurrency before the first large batch, and set the compute environment maximum vCPUs to your target concurrency multiplied by the vCPUs per job to hold it there. Give the worker its own shorter timeout around the model call as well, because a job that AWS Batch terminates for exceeding attemptDurationSeconds is not retried however many attempts the retry strategy allows. Under the worker’s own timeout a hung call fails on the worker’s terms and stays retryable. Trap SIGTERM too: AWS Batch sends it 30 seconds before SIGKILL, which is enough to write a terminal row rather than leave the item in `PROCESSING`.

### Step 5: Record every item in a ledger

Add the ledger in your first working version. Every later question about cost, throughput, and reliability depends on data you can only collect while the jobs run, and retrofitting it means re-running batches to get comparable numbers. One row per item, keyed by item ID:

| **Field** | **Purpose** |
| --- | --- |
| `item_id` (partition key) | Idempotency and lookup |
| `processing_status` | `PROCESSING`, `SUCCESS`, or `ERROR` |
| `start_timestamp`, `end_timestamp`, `duration_seconds` | Throughput and latency |
| `cost_usd` | Estimated cost for this item, as reported by the CLI |
| `input_tokens`, `output_tokens` | Usage breakdown |
| `cache_creation_tokens`, `cache_read_tokens` | Prompt cache behavior |
| `num_turns` | Model calls in this item’s run |
| `model_used` | Which model version produced this result |
| `error_message` | Failure cause |
| `output_location` | Where the result was written |

Record `model_used` explicitly. Without it you cannot establish which model version produced a given result, and that question does get asked.

Verify that your usage capture is complete before you build cost reporting on top of it. In a small test of this pattern, the ledger recorded three turns for one item while Amazon Bedrock model invocation logging showed roughly 85 model calls for the same run, and the token columns implied a cost more than 20 times below the total the run reported. The ledger was not wrong about what it saw: it captured the top-level result envelope, and the agent’s sub-agent calls never appeared there. Treat the reported total as authoritative about what the run itself saw, compare it against the sum of your token columns, and investigate any material gap. For dollars, your billing data is the source of truth: the CLI computes its cost figure inside the container rather than reading your account, so reconcile the ledger against AWS Cost Explorer or the AWS Cost and Usage Report before you report a number outside your own team. Model invocation logging can be enabled with metadata only and no request or response payloads, which makes it usable when the content is sensitive.

Read the cache columns alongside cost rather than separately. A long agentic run re-reads a large stable context of instructions and tool definitions on every turn, and cache reads bill at a fraction of fresh input tokens, so large cache-read totals represent a saving. Across three documents of comparable length in one run of the companion repository, the item that produced the most output tokens was the cheapest of the three, because cost tracked cache behavior rather than output volume.

Design for one more constraint early. If you will ever process the same item twice, to compare two configurations, use a composite key or namespace the item IDs per run. With `item_id` alone, the idempotency check will silently skip every comparison run and hand back the original results.

Alongside the ledger, emit one structured log line per stage transition:

```
{"timestamp":"...","item_id":"...","stage":"analyze",
 "status":"success","elapsed_seconds":247,"message":"..."}
```

Choose these field names before building the dashboard, because every CloudWatch Logs Insights query depends on them. With the ledger and these log lines in place you can chart completions by status, cost per item, stage timing, and failures by stage.

### Step 6: Submit a job and confirm the results

Upload a sample item to the input prefix, then submit:

```
aws batch submit-job \
    --job-name agent-test \
    --job-queue <queue-name> \
    --job-definition <job-definition-name> \
    --container-overrides '{"environment":[{"name":"ITEM_ID","value":"sample-001"}]}' \
    --region <your-region>
```

For bulk runs, submit an array job with `--array-properties size=N` and have the worker resolve its array index against a manifest written at submission time rather than a live listing of the input prefix, so a resubmit maps each index to the same item it ran before.

Open the output object rather than checking that it exists, and read the ledger’s cost and turn counts rather than only its status. A green job status means the container exited zero, which is a claim about the container and not about the work. Then resubmit the same item ID: the second job should skip it and say so. Neither check is interesting when everything works, and both are the only way to find out when it does not.

Size the task deliberately, because under-provisioning to save money tends to cost more. In a small test, moving from a fraction of a vCPU with 512 MB to 2 vCPU with 8 GB cut per-item runtime from roughly 20 minutes to roughly 4, lowering total cost as well as latency because the Fargate task billed for far less time. Record the reasoning next to the value so it is not tuned back down later.

### Step 7: Choose a model empirically

Because each item’s cost is reported per item rather than only per batch, model selection becomes a measurement rather than a judgment call. Run a small comparison first. Pick three to five representative items spanning easy to hard, use the same set for every variant, and give each variant its own item IDs so idempotency does not skip the reruns. Record cost, duration, tokens, and turns per item, inspect the output artifacts rather than trusting the status field, and confirm which model actually ran with model invocation logging.

Per-token price does not predict per-item cost in an agentic workload, because the number of turns dominates and turn count is a property of how a given model approaches your particular task. A price list will not tell you. Measure it on your own representative items.

Judge the variants on two metrics rather than one, because a single status field conflates whether the job ran with whether the artifact is usable. A run that finishes unusually fast and cheaply is as likely to have abandoned the task as to have done it efficiently, so compare output size and duration against a known-good baseline. A result that describes the work instead of containing it has failed, whatever it cost.

## Clean up resources

To avoid ongoing charges, delete the stack with cdk destroy, then empty and delete the S3 bucket, the DynamoDB table, the CloudWatch log group, and the dashboard if you retained any of them, and terminate the build host. Container images published as AWS CDK assets live in the shared bootstrap repository rather than in the stack, so cdk destroy does not remove them. Delete those images separately, along with any log groups left by the AWS CDK custom resources. Confirm the VPC interface endpoints are gone first, because they bill hourly per endpoint per Availability Zone whether or not jobs run.

## Conclusion

An agentic workload does not need to be interactive, and scaling one does not need to mean rebuilding it. Wrapping an existing agent CLI in a container and running one container per work item on AWS Batch with AWS Fargate gives you fault isolation, parallelism you control by submission, and a cost estimate for every item, while Amazon Bedrock supplies model access with no API key and no route to the public internet.

If you are evaluating this pattern, do three things in order. Instrument per-item accounting before you optimize anything, track infrastructure success and output quality as separate metrics, and run a model comparison on your own representative items instead of selecting a tier from a price list. The sample code, including the AWS CDK stack and the worker script, is available in the [aws-samples repository](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock).

## About the author

- Yugank Purohit
