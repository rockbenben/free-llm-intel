---
vendor: aws_bedrock
title: 推出适用于 Amazon Bedrock 的 Claude Managed Agents（预览版）
original_title: Introducing Claude Managed Agents for Amazon Bedrock (preview)
url: https://aws.amazon.com/blogs/machine-learning/introducing-claude-managed-agents-for-amazon-bedrock-preview
date: 2026-12-11
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 3303de7d73cc
---

# 推出适用于 Amazon Bedrock 的 Claude Managed Agents（预览版）

12 月 1 日，我们宣布 [Claude Managed Agents for Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html) 进入预览。Amazon Bedrock 客户现在可以构建并运行长时间运行的自主 agent，由 AWS 运营该服务并处理数据。

构建 agent 的团队要自己编写并运行 agent loop、沙箱基础设施，以及围绕它们的会话状态管理。Claude Managed Agents for Amazon Bedrock 把这一 loop 与基础设施作为 AWS 上的托管服务提供，工具运行在你掌控的环境中，并使用你已有的 AWS 控制手段与服务。

在本文中，我们解释什么是 agent，展示 Claude Managed Agents for Amazon Bedrock 如何工作，并带你完成第一个 agent 的设置。

## 什么是 agent

单次模型调用回答单条消息。agent 则分步完成一项任务，使用诸如执行命令、读取文件或调用 API 这类工具。模型在调用之间不保留记忆，因此每次调用都会发送到目前为止的整段对话：任务、每一次工具请求，以及每一个工具结果。agent 重复直至任务完成的这个循环称为 agent loop，如图 1 所示。

[![Agent loop：应用发送任务，模型请求一个工具，tool runner 返回结果，模型给出回答](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-1.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-1.png)

图 1：agent loop

1. 你的应用向 Claude 模型发送一项任务。
2. 模型决定下一步，并请求一个工具。
3. 工具运行，并把结果返回给模型。步骤 2 和 3 按任务需要重复任意多次。
4. 模型把答案返回给你的应用。

## 为什么要在托管基础设施上构建 agent

自己运行 agent loop，意味着要写代码调用模型、在安全环境中执行它请求的工具、在各步骤之间保存对话，并把进度流式回传给用户。每个构建 agent 的团队都在写大量同样的代码，其中没有一行是针对该 agent 为业务所做之事的专有逻辑，而且随着模型与工具需求变化，这些代码还需要维护。原型往往运行良好。真正让这项工作变得繁重的是在生产环境中可靠地运行它。

Anthropic 构建 Claude Managed Agents 就是为了接管这一层，并针对 Claude 做了调优。现在，借助 Claude Managed Agents for Amazon Bedrock，由 AWS 运营该服务并处理数据。服务运行 loop 并保存每个会话的状态，因此你的代码只需发送消息、读取 agent 的进度。你可以在 agent 运行时对其进行引导或中断，prompt 缓存也内建其中。agent 在你自己 AWS 账户的控制范围内运行：工具运行在你掌控的环境中。AWS 运行 agent loop，并存储会话历史与记忆，直到你将其删除。[AWS Identity and Access Management (IAM)](https://aws.amazon.com/iam/) 决定谁可以使用它们。tool runner 可以通过 [AWS PrivateLink](https://aws.amazon.com/privatelink/) 连接，模型用量通过你的 AWS 账户计费。留给你团队的，只有 agent 该做什么、它拿到哪些工具，以及什么算做好。

## Claude Managed Agents for Amazon Bedrock 如何工作

Claude Managed Agents for Amazon Bedrock 运行在两个地方，对应图 2 中的两个区域。AWS 上的托管服务运行 agent loop、调用 Claude 模型，并保存每一段会话。你的这一侧（即你的 AWS 账户，或你运行的某台机器）承载你的应用，以及运行 agent 工具的 tool runner。你的应用通过遵循 [Claude API](https://platform.claude.com/docs/en/api/overview) 的 API 调用该服务，并用你的 AWS 凭证而非 API key 对请求签名。

你会用到四个构件：

- **Agent –** agent 的定义：所用的 Claude 模型、它的指令（system prompt），以及它可以使用的工具。你只需创建一次 agent，配置变更会创建新版本。
- **Environment –** agent 的工具运行的地方。它是你的 [Amazon Bedrock AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)，如果你自己运行 tool runner，也可以是你自己的算力。你在启动会话时指定它。
- **Session –** 与一个 agent 的一段会话。会话会在多条消息之间保留历史，因此你可以追问。每个任务你启动一个会话。
- **Events –** 你与会话之间的消息。你以事件的形式发送消息，会话也以事件的形式报告进度，比如每一次工具调用与 agent 的回复。你可以随事件发生实时流式接收，也可以事后把它们列出来。

每个会话还有两部分在干活：

- **Tool runner –** 环境中负责运行 agent 工具（例如 shell 命令与文件编辑）的进程。你不必为它开放任何网络端口。在 Amazon Bedrock AgentCore runtime 上，服务会启动容器，随后 tool runner 向外连接服务，并在这条连接上接收工具调用——与你自己的算力上一样。
- **Agent role –** 你账户中的一个 IAM role，由你交给 agent。会话默认以该 role 运行：服务用它来调用 Amazon Bedrock 上的 Claude 模型，并启动 tool runner。该 role 必须带标签 `ManagedAgentsExecutionRole`，值为 `enabled`。你在创建 agent 时设置它，编辑 agent 时也可以更改。如果调用方对该 role 拥有 `iam:PassRole` 权限，会话可以指定另一个带同样标签的 role。会话创建之后，其 role 无法更改。

agent 还可以使用工具与 skills、调用其他 agent，并跨会话保留一个 memory store。以下各节分别介绍这些内容，之后是安全、数据控制与可观测性。

[![架构：托管服务运行 agent loop 并调用 Claude；你的 tool runner 在你自己的环境中运行工具](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-2.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-2.png)

图 2：Claude Managed Agents for Amazon Bedrock 的架构

1. 你的应用向一个会话发送消息。
2. 服务使用 agent 的 role 调用 Amazon Bedrock 上的 Claude 模型。
3. 模型决定下一步，并在需要工具时返回一次工具调用。
4. 服务把该工具调用发送给 tool runner。
5. tool runner 在你的环境中运行该工具并返回结果。步骤 2–5 重复，直到任务完成。
6. 服务把 agent 的进度与最终答案流式回传给你的应用。

## 选择 tool runner 运行在哪里

你启动会话时选择 tool runner 运行在哪里。两种选项下，每条命令都以 tool runner 的用户身份运行，且 tool runner 不限制命令能做什么。只给它 agent 的任务所需的文件、网络访问与凭证。

### Amazon Bedrock AgentCore runtime

由服务替你运行 tool runner。当一个会话收到第一条消息时，服务使用该会话的 role 在你的 Amazon Bedrock AgentCore runtime 上启动一个新容器。随后服务通过 AgentCore runtime 把该会话的工具调用发送给容器内的 tool runner。每个会话在你 AWS 账户中获得自己的容器，因此会话彼此隔离，而你无需运行任何服务器。容器内的命令可以使用该 runtime 的 AWS Identity and Access Management (IAM) role、网络与存储。

[![tool runner 运行在你 AWS 账户内 Amazon Bedrock AgentCore runtime 上的按会话容器中](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-3.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-3.png)

图 3：Amazon Bedrock AgentCore runtime 上的 tool runner

### 你自己运行的算力

你也可以自己运行 tool runner，跑在任何能运行其容器镜像或二进制的算力上，例如 [Amazon Elastic Compute Cloud (Amazon EC2)](https://aws.amazon.com/ec2/)、[Amazon Elastic Container Service (Amazon ECS)](https://aws.amazon.com/ecs/)、[Amazon Elastic Kubernetes Service (Amazon EKS)](https://aws.amazon.com/eks/)、[AWS Lambda MicroVMs](https://aws.amazon.com/lambda/lambda-microvms/)，或者你的笔记本电脑。

你的应用为该会话请求一个 activation，并用它启动 tool runner。tool runner 随后向外连接服务，使用一个仅有 `bedrock:CreateAnthropicSessionConnection` 权限的 AWS IAM role 签名，因此它只能连接到该会话，别的都做不了。你在发送第一条消息之前，为每个会话启动一个 tool runner。当 agent 需要只存在于那台机器或那套环境中的文件或工具时，选择这个选项，并把任务不需要的东西都挡在它够不着的地方。

[![tool runner 运行在你自己的算力上，为每个会话向外连接托管服务](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-4.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-4.png)

图 4：你自己运行的算力上的 tool runner

## agent 能使用什么

agent 通过工具完成工作。Claude Managed Agents for Amazon Bedrock 支持三类工具：内置工具、自定义工具与 Model Context Protocol (MCP) 工具。它们的区别在于由谁来运行。对于内置工具与 MCP 工具，你可以选择每个工具的访问控制。默认是 Auto，由一个 Claude 模型在调用执行前进行检查。你也可以选择 **Always ask**、**Always allow** 或 **Always deny**。

| **工具类型** | **它做什么** | **由谁运行** |
| --- | --- | --- |
| 内置工具 | 运行 shell 命令，以及读取、写入、编辑和搜索文件 | tool runner |
| 自定义工具 | 调用你写的代码，例如在你自己的数据库中做一次查询 | 你的应用。会话会等待，直到你把结果回传 |
| MCP 工具 | 使用放在 [Amazon Bedrock AgentCore gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html) 后面的 MCP 服务器提供的工具 | MCP 服务器。服务使用 agent 的 role 调用 gateway |

MCP 工具通过 [Amazon Bedrock AgentCore gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html) 到达 agent——它是 Amazon Bedrock AgentCore 的一项能力，位于你的 AWS 账户中。服务改为调用 gateway 而不是 tool runner，并用 agent 的 role 为每次调用签名，因此没有客户端密钥需要管理。gateway 后面的每个目标，例如一个 MCP 服务器、一个 AWS Lambda 函数或一个托管连接器，都以工具的形式呈现给 agent。Amazon Bedrock AgentCore gateway 还可以对它收到的每次调用执行自己的策略。

agent 还可以使用 skills。一个 skill 就是一个装满指令（可选还有脚本）的文件夹，教 agent 完成某项特定任务，比如根据 git log 写 release notes。skill 放在 tool runner 里，或放在你在 agent 配置中指定的 [Amazon Simple Storage Service (Amazon S3)](https://aws.amazon.com/s3/) 文件夹里，agent 在任务需要时读取它们。

## 与多个 agent 协作

有些任务，让承担不同职责的 agent 共同分担会更好，比如一个 agent 写草稿、另一个 agent 来审阅。对于这类情况，你把一个 agent 设为协调者（coordinator），并列出它可以调用的 agent。协调者把任务中各自的部分发给每个 agent，每个 agent 带着自己的指令与工具、在同一个会话与同一个 tool runner 中工作，如图 5 所示。一个协调者最多可调用 20 个 agent，而这些 agent 不能再调用自己的下属 agent。

[![一个协调者 agent 把任务的各部分委派给同一会话与 tool runner 中的多个 agent](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-5.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-5.png)

图 5：一个协调者 agent 及其在同一会话中调用的 agent

## 跨会话记忆

会话保留自己的历史，但新会话从空白开始。memory store 保存 agent 从一个会话带到下一个会话的文本文件，例如用户的偏好，或先前一次运行学到的东西。你创建一次 memory store，把 memory 工具添加到 agent，再把该 store 挂到会话上。随后 agent 在会话期间读写记忆，之后任何使用同一 store 的会话都能读到它们。Claude Managed Agents for Amazon Bedrock 自己运行 memory 工具，因此两种 runtime 选项下都能用。

[![一个由文本文件组成、在 agent 的多个会话之间共享的 memory store](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-6.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-6.png)

图 6：跨会话共享的 memory store

agent 决定何时保存一条记忆。你也可以用自己的定制内容为它的记忆做初始填充。

## 安全、数据控制与可观测性

Claude Managed Agents for Amazon Bedrock 与你已在使用的 AWS 控制手段配合：

- **身份 –** 只有 IAM role 能调用 API，请求使用 AWS Signature Version 4 签名，因此没有单独的 API key 需要管理。AWS IAM 策略决定谁能创建 agent、启动会话或读取事件，粒度细到单个 agent 或会话。
- **模型调用 –** 模型调用以会话的 role 运行（默认就是 agent 的 role），因此它们会出现在你账户的 [AWS CloudTrail](https://aws.amazon.com/cloudtrail/) 中，Amazon Bedrock 的模型调用日志可以记录每次调用及其会话 ID。
- **可观测性 –** agent 的每次工具调用与每条回复都记录为会话事件，因此你可以回顾 agent 做了什么。在 AgentCore runtime 上，tool runner 的日志会写入你账户中的 [Amazon CloudWatch Logs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html)。
- **数据 –** AWS 是 Claude Managed Agents for Amazon Bedrock 的数据处理方。按设计，会话转写、事件与 memory store 会一直保留，直到你删除它们。这让 agent 在工作过程中保持上下文。你现有的 [Amazon Bedrock 数据保留设置](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) 适用于模型输入与输出。
- **加密 –** 服务存储的内容在静态时是加密的。若要为某个项目的存储内容使用你自己的 [AWS Key Management Service (AWS KMS)](https://aws.amazon.com/kms/) 密钥，请在该项目的第一个 agent、会话或 memory store 之前设置好。

## 开始使用 Claude Managed Agents for Amazon Bedrock

你可以在 Amazon Bedrock 控制台通过三步引导式设置创建第一个 agent 与会话：配置 agent、配置它的会话，然后审阅并创建。本演练会从起始模板创建一个技术写作 agent，并启动一个运行两条 shell 命令的会话，让你看到 agent loop 实际运转。

### 前提条件

1. 一个位于该预览可用 AWS Region 的 AWS 账户。
2. 一个拥有使用 Claude Managed Agents 权限的 IAM role。[文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock-account-setup.html) 列出了所需的权限。
3. 一个位于同一 Region 的私有 [Amazon Elastic Container Registry (Amazon ECR)](https://aws.amazon.com/ecr/) 仓库中的 tool runner 容器镜像。要构建一个，参见 [Create the repository and push the image](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock-account-setup.html#claude-managed-agents-bedrock-account-setup-step-3-create-the-repository-and-push-the-image)。步骤 3 会使用该镜像通过 Quick create runtime 创建 Amazon Bedrock AgentCore runtime，你也可以使用已有的 runtime。

### 步骤 1：打开 Claude Managed Agents

在 Amazon Bedrock 控制台中，选择 **Agent solutions** > **Claude Managed Agents**。该页面会列出你的 agent、会话与 memory store。选择 **Create agent and session**。

### 步骤 2：配置 agent

先挑一个起始模板，因为模板会填好 agent 的名称、模型、system prompt 与描述。本演练使用 Technical writer。然后把 agent 命名为 `getting-started-demo`。从模型选择器中选择模型。模板设定的是 Claude Sonnet 5.5。如果你希望 agent 表现出不同的行为，可以编辑 system prompt。

[![Amazon Bedrock 控制台中使用 Technical writer 模板、名称与模型来配置 agent](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-7.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-7.png)

图 7：在 Amazon Bedrock 控制台中用起始模板、名称与模型配置 agent

然后设置 agent 的工具与权限：

1. 在 **Tools** 下，让 **Claude built-in tools** 保持开启。该设置给 agent 13 个工具。用于命令与文件的六个工具（bash、read、write、edit、glob、grep）设为 **Auto**，即由一个 Claude 模型在每次调用执行前进行审阅。七个 memory 工具设为 **Always allow**。如果你想亲自批准某个工具的调用，把它的访问控制改为 **Always ask**。让 **AgentCore gateway** 保持关闭；这个 agent 不需要 tool runner 之外的任何工具。
2. 让 **Multiagent** 留空。你之后可以添加 subagent。
3. 在 **Permission** 下，选择该 agent 的会话默认以其身份运行的 IAM role：

| **选项** | **何时使用** |
| --- | --- |
| Create default role | 你还没有 role。控制台会创建一个具有该服务所需权限的 role。 |
| Use another role | 你已有 role。它必须信任 Amazon Bedrock，并带有标签 `ManagedAgentsExecutionRole`，值为 `enabled`。 |

选择 **Next**。

### 步骤 3：配置会话

给会话起个名字，并给出初始消息，这样会话一创建 agent 就开始干活。这里的消息要求 agent 运行 `uname -a` 与 `df -h`，并描述这台机器。

在 **Environment** 下，选择 **AgentCore Runtime** 并选中一个已有 runtime，或选择 **Quick create runtime** 新建一个。选择 **Next**。

[![Amazon Bedrock 控制台中的配置会话名称、初始消息与 runtime 环境](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-8.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-8.png)

图 8：在 Amazon Bedrock 控制台中配置会话名称、初始消息与环境

### 步骤 4：审阅并创建

1. 检查 agent 与会话设置，然后选择 **Create agent and session**。
2. 控制台会打开新会话。当 agent 处理初始消息时，其状态显示为 **Running**；处理完毕并等待下一条消息时显示为 **Idle**。
3. 从会话的 **Agent name** 链接打开该 agent。agent 页面会显示它的配置、它的会话，以及一个 **Versions** 列表。每次编辑都会保存一个新版本。

agent 页面上的 **View invocation code** 会给出可直接运行的 Python、TypeScript 或 Java 片段，用 Anthropic SDK 与你的 AWS 凭证启动一个会话并流式接收 agent 的回复。

[![Amazon Bedrock 控制台中的 agent 页面，显示带有可直接运行片段的 View invocation code](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-9.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-9.png)

图 9：显示 View invocation code 及其可直接运行片段的 agent 页面

### 步骤 5：从代码给 agent 发送任务

控制台可以创建 agent 与会话，但不显示 agent 的回复。要看完整的流转，就从代码给 agent 发一个任务并打印它的回复。下面这段 Python 片段使用 Anthropic SDK 的 Amazon Bedrock 客户端，该客户端会用你的 AWS 凭证为请求签名。它为你创建的 agent 打开一个新会话、发送一个任务、在 Auto 暂停某个工具调用时请求你批准，并在 agent 完成时打印其回复：

```
# pip install "anthropic[bedrock]"
from anthropic import AnthropicBedrock

client = AnthropicBedrock(aws_region="us-west-2")

# The session runs as the agent's IAM role by default.
session = client.beta.sessions.create(
    agent="<agent ID from the agent's page>",
    environment_id="<your AgentCore Runtime ARN>",
)

with client.beta.sessions.events.stream(session.id) as stream:
    client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message", "content": [
            {"type": "text", "text": "Run uname -a and df -h and describe this machine."}]}],
    )
    for event in stream:
        if event.type == "agent.message":
            for block in event.content:
                if block.type == "text":
                    print(block.text, end="")
        elif event.type == "agent.tool_use" and event.evaluated_permission == "ask":
            # Auto paused this call for your approval
            answer = input(f"\nAllow {event.name}? [y/N] ")
            client.beta.sessions.events.send(
                session.id,
                events=[{
                    "type": "user.tool_confirmation",
                    "tool_use_id": event.id,
                    "result": "allow" if answer.lower() == "y" else "deny",
                }],
            )
        elif event.type == "session.status_idle":
            if event.stop_reason.type != "requires_action":
                break
        elif event.type == "session.status_terminated":
            break
```

agent 在 tool runner 中运行这两条命令并回复。它的回答（节选）：

```
This machine is an ARM64 (aarch64) Linux container. It looks like a lightweight sandbox or microVM, not a full host.

System (uname -a)
- Kernel: Linux 6.1.161, built Feb 13 2026 (SMP).
- Distro: the kernel string says amzn2023, so the host is Amazon Linux 2023.
- Architecture: aarch64, for example AWS Graviton.

Disk (df -h)
- Root (/): an overlay filesystem of 8.8 GB, with 117 MB used (2%) and 8.2 GB free.
[...]

Disk usage is minimal and there is plenty of free space.
```

Claude Managed Agents for Amazon Bedrock 的[文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html)涵盖完整 API 与 SDK，[示例仓库](https://github.com/aws-samples/anthropic-on-aws/tree/main/claude-managed-agents-for-amazon-bedrock) 里有可用的示例，从 quickstart 开始。之后，试着给你的 agent 加一个 memory store、自定义工具或 AgentCore gateway。

## 预览可用性

该预览在部分 AWS Region 可用。完整列表见 [Amazon Bedrock 用户指南中支持的 Region](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html#claude-managed-agents-bedrock-endpoints)。把 agent 的模型设为该 Region 的 Amazon Bedrock inference profile ID：美国 Region 用 `us.` 开头的 ID，例如 `us.anthropic.claude-sonnet-5-5`；欧盟 Region 用 `eu.` 开头的 ID，例如 `eu.anthropic.claude-sonnet-5-5`；或使用 `global.` 开头的 ID，例如 `global.anthropic.claude-sonnet-5-5`。

## 价格

Claude Managed Agents for Amazon Bedrock 不另行收费。你的 agent 使用 Claude 模型的费用按现有的 [Amazon Bedrock 定价](https://aws.amazon.com/bedrock/pricing/) 计费。它们创建或使用的 AWS 资源按这些服务现有的定价计费，例如会话运行期间使用的 Amazon Bedrock AgentCore runtime，以及用于文件的 Amazon S3。

即使没有会话在运行，tool runner 镜像的 Amazon ECR 存储与它日志的 Amazon CloudWatch Logs 存储也会计费，直到你将其删除。所有费用都通过你的 AWS 账户结算。详情见 [Amazon Bedrock 定价](https://aws.amazon.com/bedrock/pricing/) 与 [Amazon Bedrock AgentCore 定价](https://aws.amazon.com/bedrock/agentcore/pricing/)。

## 结论

Claude Managed Agents for Amazon Bedrock 以托管服务的形式为 Claude 模型运行 agent loop，工具在你的环境中，访问经由 AWS IAM。你定义 agent 并启动会话，服务负责 loop、模型调用与对话状态。要开始使用，见 Claude Managed Agents for Amazon Bedrock [文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html) 与[示例仓库](https://github.com/aws-samples/anthropic-on-aws/tree/main/claude-managed-agents-for-amazon-bedrock)。

## 关于作者

- Dani Mitchell
- Nirmal Kumar
- Mike Schrag
- Alfredo Castillo
- Ayan Ray
- Sofian Hamiti
