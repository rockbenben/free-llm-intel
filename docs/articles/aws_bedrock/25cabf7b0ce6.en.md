---
vendor: aws_bedrock
title: Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime
original_title: Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime
url: https://aws.amazon.com/blogs/machine-learning/deploy-ai-agents-with-layered-policy-governed-isolation-using-strands-box-on-amazon-bedrock-agentcore-runtime
date: 2026-12-08
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: 30e9aa43e2a7
---

# Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime

AI agents are most useful when they can act: run shell commands, write and run code, call APIs, and modify the systems they work on. The same abilities make them hard to trust. An agent that is wrong or compromised can read files it was not meant to see, send data to hosts it was not meant to reach, or grab a credential and use it elsewhere. Containing an agent means setting boundaries that hold even when the agent is actively trying to circumvent them.

In October, we introduced [Strands Box](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/) in developer preview: an open source sandbox that pairs operating-system containment with fine-grained policies. You write those policies in [Dogwood](https://aws.amazon.com/blogs/opensource/introducing-dogwood-runtime-verification-for-ai-agents/), an open source governance language designed for agents and their tools. With Box, you control what an agent actually does, not only what it can reach. In early November, [Strands Box came to Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/), bringing these capabilities to agents on [Amazon Bedrock AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html), [Amazon Elastic Kubernetes Service (Amazon EKS)](https://aws.amazon.com/eks/), and other Linux hosts. However, deploying to the cloud meant packaging Box yourself and creating and wiring up the AWS resources by hand.

At re:Invent 2026 we announced a new capability for deploying Strands Box on AgentCore runtime with the [AgentCore CLI](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-cli-way-to-interact.html). The result is defense in depth. Your agent runs inside a Box, inside its own runtime microVM. Its outbound traffic goes through an [Amazon Bedrock AgentCore gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html), which injects credentials outside the microVM, so the agent does not hold the secrets for the tools it calls. On runtime, tool credentials stay in the AgentCore identity and gateway, not in the microVM. As another isolation layer, you can also place the agent in a virtual private cloud (VPC) with no route to the internet and other network limits. With a few AgentCore CLI commands, you create a project where the agent runs in a Box from the start and test it locally under the same Dogwood policy it will run with in production. Then you deploy it to AgentCore runtime, with the gateway, its targets, and the credentials set up for you.

In this post, we will examine layered isolation concepts and how the new capabilities work. Then we will walk through the full journey, from creating an agent project in a private VPC, to running it in a Box on a laptop, to giving it a tool without handing it a token, to deploying it on AgentCore runtime. We will close by examining what each layer protects against, what it doesn’t, and best practices for strengthening each layer.

## How layered isolation works

Isolating an agent is a balancing act. Draw the boundaries too tightly and the agent can’t do useful work. Draw them too loosely and it can do things you did not intend. Each isolation technology sees the agent at a different layer, and none of them sees everything, so Strands Box on AgentCore runtime combines several. As Marc Brooker recommended in [Strands Box: The Big Picture](https://strandsagents.com/blog/strands-box-the-big-picture/), multi-tenant cloud deployments should pair Box with a dedicated microVM for each session. Strands Box on AgentCore runtime does exactly that, and adds layers outside the microVM. Figure 1 shows how they fit together.

[![Request flow through Strands Box on AgentCore runtime: a client reaches the agent in a Box inside a microVM, and allowed traffic exits through AgentCore gateway](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/07/ML-22474-1-2.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/07/ML-22474-1-2.png)

Figure 1: Flow of a request through Strands Box on AgentCore runtime

Each layer controls something the others can’t see. AgentCore runtime gives every session its own Firecracker microVM, a hardware boundary with a small trusted computing base. But traffic leaving the microVM is encrypted, so a network control can’t tell a permitted API call from an exfiltration. Strands Box works higher up. It confines the agent with the kernel, and its Dogwood policy engine decides every file path, command, HTTP request (host, method and path) and Model Context Protocol (MCP) tool call. It also sees what the agent has already done, so a rule can say, for example, “after the agent reads customer data, block outbound email.” The AgentCore gateway sits outside the microVM entirely and holds your tools’ credentials, so the agent does not see them. And with the optional private VPC, the network itself offers no way out except through the gateway.

Here’s how a request flows through those layers:

1. A client invokes your agent. AgentCore runtime starts a microVM for the session, and Box starts the agent inside its containment and relays the request to it.
2. The agent calls the real destination, as it would anywhere: a model in Amazon Bedrock, or an API such as GitHub. Box’s egress proxy intercepts the request, and the policy engine decides whether to allow it. Anything the policy doesn’t permit is denied.
3. Box re-routes each allowed request to the destination’s passthrough target on the project’s AgentCore gateway and signs it with the runtime’s role. In a private VPC, the gateway’s VPC endpoint is the only way out. If you add memory capabilities to your agent with [AgentCore memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html), memory-related calls are the exception: Box sends them directly to AgentCore, signed with the runtime’s role.
4. The gateway adds the destination’s credential and forwards the request. For an API such as GitHub, that’s an API key or OAuth token from an AgentCore identity. For an AWS service such as Amazon Bedrock, the gateway signs the request with its own AWS Identity and Access Management (IAM) role.

You don’t change agent code to route through the gateway: the agent sends a placeholder instead of a real token, and Box and the gateway do the rest. You own a single Box profile, `.box/agent/local/profile.toml`, which `agentcore dev` uses to run the agent in a Box on your machine. When you deploy, the AgentCore CLI generates the runtime’s profile from it, with the same agent, policy and tool grants, and every outbound route pointed at the gateway. What runs in production is the same agent and policy, with only paths and outbound routes changed.

## Walkthrough

In this walkthrough, you create an agent project with Box and a private VPC, run the agent in a Box on your laptop, give it a GitHub tool, deploy it to AgentCore runtime, and watch Box’s decisions in [Amazon CloudWatch Logs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html).

### Prerequisites

- An AWS account, with access to Anthropic Claude Sonnet 5.5 in [Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/what-is-bedrock.html) in us-west-2, and the AWS Command Line Interface (AWS CLI) configured for it.
- The AgentCore CLI 1.5.0 or later (`npm install -g @aws/agentcore`).
- The Box CLI 0.3.3 or later, installed as described in [Install Box](https://strandsagents.com/docs/user-guide/box/install/) on your `PATH`. Box runs on macOS on Apple silicon and on Linux on ARM64. The Box installer turns on usage telemetry by default. To opt out, run `box telemetry off`.
- Python 3.10 or later, uv, and Docker, Finch or Podman, to run the agent locally. On a Linux host, see Box’s [Linux requirements](https://github.com/strands-agents/box/blob/main/docs/user/linux-requirements.md). If you use Colima Docker on macOS, start dev with `TMPDIR=$HOME/.agentcore/tmp agentcore dev`, and after each `colima start`, let Box create user namespaces in Colima’s VM: `colima ssh -- sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`.
- A GitHub fine-grained personal access token with read-only access to public repositories.

The resources in this walkthrough incur charges while they’re deployed. The private VPC costs about $88 per month for the container template used here ($58 for a code zip agent). See the Clean up section when you’re done.

### Step 1: Create a project in a private VPC

Create a project from the Box container template, with the `private-vpc` containment level:

```
agentcore create --name cliDemo --template agent-python-strands-box-container --containment private-vpc
```

The CLI scaffolds a Strands agent in `app/agent/`, its Box profile in `.box/agent/local/profile.toml`, and the project in `agentcore/agentcore.json`. The default containment level, `contained`, runs the agent in a Box whose only way out is its AgentCore gateway, one per runtime, which the CLI creates (note that CLI output refers to this gateway as the “Box gateway”).

Setting containment `private-vpc` also places the runtime in a VPC that the CLI builds when you deploy. The VPC has no internet route, so the runtime reaches AWS only through VPC endpoints. The agent’s model and tool calls leave through its AgentCore gateway, and its Memory calls use an AgentCore endpoint that only the runtime’s role can use.

### Step 2: Run the agent in a Box locally

Start the agent in a Box in a local container, then invoke it from a second terminal:

```
agentcore dev
agentcore invoke --runtime agent --local --payload '{"prompt":"What is 17 times 23?"}'
```

The agent answers “17 × 23 = 391”. Locally, the same Box profile and policy apply, but there’s no VPC: allowed requests go straight to their destinations.

### Step 3: Give the agent a tool

Add an egress entry to the Box profile. It names the only host the GitHub token can reach, and where Box finds the token:

```
[egress.github]
destinations = ["api.github.com"]
secret.ref = "env://GITHUB_TOKEN"
```

In `app/agent/main.py`, replace the template’s sample `add_numbers` tool with this one, and add `import os` and `import httpx` at the top:

```
@tool
def github_get(path: str) -> str:
    """Call the GitHub REST API with a GET request."""
    headers = {"Accept": "application/vnd.github+json"}
    placeholder = os.environ.get("GITHUB_TOKEN")
    if placeholder:
        headers["Authorization"] = f"Bearer {placeholder}"
    response = httpx.get("https://api.github.com" + path, headers=headers, timeout=20)
    return f"HTTP {response.status_code}\n{response.text[:6000]}"
tools.append(github_get)
```

Add the dependency, export the token and restart dev:

```
(cd app/agent && uv add httpx)
export GITHUB_TOKEN=<your token>
agentcore dev
```

Inside the Box, `GITHUB_TOKEN` is only a placeholder. Box attaches the real token as the request leaves. Using the following `invoke` command, ask the agent to call `/rate_limit`: it reports 5,000 requests per hour, the limit GitHub gives authenticated callers.

```
agentcore invoke --runtime agent --local --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

### Step 4: Deploy to AgentCore runtime

Deploy, keeping `GITHUB_TOKEN` exported:

```
agentcore deploy
```

Deploy turns the Box profile into AgentCore resources. It stores the token in an AgentCore identity, adds an AgentCore gateway target for each destination, and deploys one stack: the VPC, the AgentCore runtime, AgentCore memory, and the IAM roles. AWS CodeBuild builds the container image, so you don’t need Docker to deploy.

Invoke the deployed agent:

```
agentcore invoke --runtime agent --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

It again reports 5,000 requests per hour. This time the request left the VPC through the AgentCore gateway, which added the token. The agent did not hold it.

### Step 5: Watch Box’s decisions in CloudWatch Logs

Box sends every permit and deny decision to CloudWatch Logs by default, to the runtime’s own log group. Invoke the agent, then read the decisions:

```
agentcore logs runtime --name agent --since 15m --query '"strands.box.policy.verdict" "severityNumber"'
```

Each decision is a log record with its action, resource, verdict and rule, such as `permit http:request api.github.com:443/rate_limit`. To examine only what Box blocked, use `--query '"deny" "severityNumber"'`. The second term leaves out the matching trace spans, which Box writes to the same log group. AgentCore gateways also log each call they forward to `/aws/vendedlogs/bedrock-agentcore/gateway/APPLICATION_LOGS/<gateway-id>`. To send Box’s decisions to a log group of your own, add a `[telemetry.logs]` target to the Box profile. The agent’s own log lines go to the same log group, but the agent writes those itself. Box writes its records outside the agent’s reach. Box and the agent also write trace spans to the runtime’s log group, in the spans stream.

## Clean up

Remove the project’s resources and deploy the change:

```
agentcore remove all --yes
agentcore deploy --yes
```

The stack keeps the VPC, its subnets, route table and security groups because AgentCore can hold the runtime’s network interfaces for up to 8 hours. Delete these VPC resources after that time. Also delete the GitHub credential (`agentcore identity api-key-credential-provider delete --name cliDemo_default_github`) and the project’s CloudWatch log groups, for the runtime, the CodeBuild image build, and the Lambda function that starts it. To find them, search the CloudWatch console’s log groups for `cliDemo`. Then revoke the GitHub token and delete the project folder.

## Best practices for using Strands Box on AgentCore runtime

Before you put an agent like this into production, consider the following. Strands Box narrows what your agent can do, but it doesn’t change the shared responsibility model. You still own the permissions you grant, the policies you write, and how you monitor your agent. Box confines the agent with Linux namespaces and seccomp, so the agent shares the kernel with the rest of its microVM. An agent could get out of its Box through a policy that allows more than you meant, a vulnerability in a tool you approved, or an unpatched kernel flaw. The layers outside the Box are there for that case, and the following practices keep them strong.

- **Keep the execution role least-privilege –** Box signs its calls to the gateway with the runtime execution role. An agent that escapes its Box could use every permission the role has. The AgentCore CLI creates this role for you. To restrict it, attach policies with explicit denies for actions the agent should not take (`additionalPolicies` in `agentcore/agentcore.json`). To remove permissions the CLI grants, replace the role with your own `executionRoleArn`. Your role must then allow what the runtime and Box need, such as calling the gateway and writing logs. Either way, keep tool credentials in an AgentCore identity behind the gateway, and optionally run [IAM Access Analyzer](https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html) before each deployment.
- **Make the role’s credentials work only inside your VPC –** If you select the `private-vpc` containment level, the AgentCore CLI does this for you: the AgentCore gateway accepts calls only from the VPC, the VPC endpoint policies allow only your account or the runtime’s role, and only the execution role can call the AgentCore gateway through its endpoint. The default `contained` level has no such limit, so use `private-vpc` for production agents.
- **Write tight Dogwood policies –** Start from the default deny and permit only the destinations, commands and files your agent actually needs.
- **Know what still holds if the agent escapes –** In the architecture deployed by the AgentCore CLI, Box alone enforces Dogwood rules. AgentCore gateways don’t apply them. An agent that escapes its Box is no longer bound by them. If that happens, multiple other limits still apply: the AgentCore gateway has targets only for the destinations your profile allows, and their credentials do not leave the gateway. The private VPC has no internet route, only AWS endpoints limited to your account and the runtime’s role. And a least-privilege execution role limits what the agent can call. You can also add your own separate policy rules to the AgentCore gateway, for example to allow only specific URIs, but the AgentCore CLI doesn’t coordinate it with your Box policy.
- **Close DNS as a way out –** A VPC with no internet route still resolves public names, and a lookup of a name like `<data>.attacker.example` can carry data out. Use an [Amazon Route 53 Resolver DNS Firewall](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver-dns-firewall.html) allowlist with query logging. The private VPC built by the CLI includes one.
- **Monitor, and plan your response –** Box sends its decisions to CloudWatch Logs, an audit trail of every permit and deny, and AgentCore gateways log each call they forward. Treat the gateway’s logs as sensitive: they can hold request and response bodies, including prompts and completions. Turn on [Amazon GuardDuty AI Protection](https://docs.aws.amazon.com/guardduty/latest/ug/ai-protection.html), which flags unusual model use and cost harvesting. With [Amazon Bedrock Guardrails](https://aws.amazon.com/bedrock/guardrails/), it flags direct prompt injection attempts too. In a Box project, look for the gateway’s IAM role in these findings, because it makes the model calls. If something looks wrong, cut access first. For example, one way to handle it is to stop the session or revoke the tool’s credential in an AgentCore identity and let a person decide when to restore it.

## Conclusion

In this post, we showed how to use the AgentCore CLI to deploy an agent in Strands Box on AgentCore runtime, from a first project on your laptop to deployment in the cloud, inside a VPC without a route to the internet. Along the way, the agent called Amazon Bedrock and tools without ever holding the credentials for either, and every request it made passed a Dogwood policy check before it left the Box.

Each security layer covers a different failure mode. The session microVM isolates one session from another at the hardware layer. Box decides, action by action, what the agent can do with files, commands, network requests and tools. AgentCore gateways keep the credentials out of the agent’s reach so they stay protected even if the agent gets out of its Box. A private VPC removes other routes to the internet.

To get started, install the AgentCore CLI and follow the preceding walkthrough. To learn more, see the following resources:

- [Strands Box on GitHub](https://github.com/strands-agents/box)
- [Strands Box quickstart](https://strandsagents.com/docs/user-guide/box/quickstart/)
- [Amazon Bedrock AgentCore runtime Developer Guide](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)
- [Introducing Strands Box: AI agent sandboxes powered by Dogwood](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/)
- [Strands Box: The Big Picture](https://strandsagents.com/blog/strands-box-the-big-picture/)
- [Strands Box brings its open source sandbox to Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/)

We’d love to hear what you build. Share feedback in the Strands Box GitHub repository or [join us on Discord](https://discord.com/invite/strands).

## About the authors

- Brent Rabowsky
- Mahesh Cherukumilli
- Abhilash Panigrahi
- Varun Gunda
- Rui Cardoso
