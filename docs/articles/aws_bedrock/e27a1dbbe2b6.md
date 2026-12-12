---
vendor: aws_bedrock
title: 推出适用于 Amazon Bedrock 的 Claude Managed Agents（预览版）
original_title: Introducing Claude Managed Agents for Amazon Bedrock (preview)
url: https://aws.amazon.com/blogs/machine-learning/introducing-claude-managed-agents-for-amazon-bedrock-preview
date: 2026-12-11
lang: zh
captured: 2026-12-12
extractor: readability-v1
translator: llm
status: translated
body_sha: cb9b46579be6
---

# 推出 Claude Managed Agents for Amazon Bedrock（预览版）

12 月 1 日，我们宣布了 [Claude Managed Agents for Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html) 的预览版。Amazon Bedrock 客户现在可以构建并运行长时间运行的自主智能体，由 AWS 运营该服务并处理数据。

构建智能体的团队需要编写并运行智能体循环、沙箱基础设施以及围绕它们的会话状态管理。Claude Managed Agents for Amazon Bedrock 在 AWS 上以托管服务的形式提供该循环和基础设施，工具在你控制的环境中运行，并使用你已有的 AWS 控制措施和服务。

本文将解释什么是智能体，展示 Claude Managed Agents for Amazon Bedrock 如何工作，并演示如何设置你的第一个智能体。

## 什么是智能体

单次模型调用只回答一条消息。智能体通过多个步骤完成任务，使用运行命令、读取文件或调用 API 等工具。模型在调用之间不保留记忆，因此每次调用都会发送到目前为止的整个对话：任务、每个工具请求和每个工具结果。智能体重复执行直到任务完成的这个循环称为智能体循环（agent loop），如图 1 所示。

![智能体循环：应用发送任务，模型请求工具，工具运行器返回结果，模型给出答案](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-1.png)

图 1：智能体循环

- 你的应用向 Claude 模型发送任务。
- 模型决定下一步，并请求一个工具。
- 工具运行并将结果返回给模型。步骤 2 和 3 会根据任务需要重复多次。
- 模型将答案返回给你的应用。

## 为什么要在托管基础设施上构建智能体

自己运行智能体循环意味着要编写代码来调用模型、在安全环境中执行模型请求的工具、在步骤之间保留对话，并将进度流式传输回用户。每个构建智能体的团队都会编写大量相同的代码，而这些代码与智能体为业务做的事情无关，并且随着模型和工具需求的变化还需要维护。原型通常运行良好。要在生产环境中可靠运行，这部分工作才会变得繁重。

Anthropic 构建 Claude Managed Agents 来接管这一层，并针对 Claude 进行调优。现在，借助 Claude Managed Agents for Amazon Bedrock，AWS 运营该服务并处理数据。该服务运行循环并保留每个会话的状态，因此你的代码发送消息并读取智能体的进度。你可以在智能体运行时引导或中断它，并且内置了提示缓存。智能体在你 AWS 账户的控制范围内运行：工具在你控制的环境中运行。AWS 运营智能体循环并存储会话历史和记忆，直到你将其删除。[AWS Identity and Access Management（IAM）](https://aws.amazon.com/iam/) 决定谁可以使用它们。工具运行器可以通过 [AWS PrivateLink](https://aws.amazon.com/privatelink/) 连接，模型使用量通过你的 AWS 账户计费。留给你的团队的是：智能体应该做什么、它获得哪些工具，以及什么才算做好。

## Claude Managed Agents for Amazon Bedrock 如何工作

Claude Managed Agents for Amazon Bedrock 在两个地方运行，与图 2 中的两个区域相对应。AWS 上的托管服务运行智能体循环、调用 Claude 模型并保留每个对话。你这一侧——你的 AWS 账户或你运行的机器——持有你的应用和运行智能体工具的工具运行器。你的应用通过遵循 [Claude API](https://platform.claude.com/docs/en/api/overview) 的 API 调用该服务，并使用你的 AWS 凭证而不是 API 密钥对请求签名。

你使用四个构建块：

- **智能体（Agent）——** 智能体的定义：Claude 模型、其指令（系统提示词）以及它可以使用的工具。你创建一次智能体，配置变更会创建新版本。
- **环境（Environment）——** 智能体的工具运行的地方。这是你的 [Amazon Bedrock AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)，或者如果你自己运行工具运行器，则是你自己的计算资源。你在启动会话时指定它。
- **会话（Session）——** 与一个智能体的一次对话。会话在消息之间保留其历史记录，因此你可以提出后续问题。你为每个任务启动一个会话。
- **事件（Events）——** 你和会话之间的消息。你以事件形式发送消息，会话以事件形式报告其进度，例如每次工具调用和智能体的回复。你可以实时流式接收事件，也可以事后列出它们。

另外两个部分为每个会话完成工作：

- **工具运行器（Tool runner）——** 环境中运行智能体工具（例如 shell 命令和文件编辑）的进程。你不需要为它开放任何网络端口。在 Amazon Bedrock AgentCore runtime 上，服务启动容器，然后工具运行器向外连接到服务，并通过该连接接收工具调用，就像在你运行的计算资源上一样。
- **智能体角色（Agent role）——** 你在账户中授予智能体的 IAM 角色。会话默认以该角色运行：服务使用它来调用 Amazon Bedrock 上的 Claude 模型并启动工具运行器。该角色必须带有标签 `ManagedAgentsExecutionRole`，值为 `enabled`。你在创建智能体时设置它，并可以在编辑智能体时更改它。如果调用方对该角色有 `iam:PassRole` 权限，会话可以指定另一个具有相同标签的角色。会话创建后，其角色无法更改。

智能体还可以使用工具和技能、调用其他智能体，并跨会话保留记忆存储。以下各节将分别介绍这些内容，然后介绍安全、数据控制和可观测性。

![架构：托管服务运行智能体循环并调用 Claude；你的工具运行器在你的环境中运行工具](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-2.png)

图 2：Claude Managed Agents for Amazon Bedrock 的架构

- 你的应用向会话发送消息。
- 服务使用智能体的角色调用 Amazon Bedrock 上的 Claude 模型。
- 模型决定下一步，当需要工具时，返回工具调用。
- 服务将工具调用发送给工具运行器。
- 工具运行器在你的环境中运行工具并返回结果。步骤 2–5 重复，直到任务完成。
- 服务将智能体的进度和最终答案流式传输回你的应用。

## 选择工具运行器的位置

你在启动会话时选择工具运行器的运行位置。在两种选项中，每条命令都以工具运行器的用户身份运行，并且工具运行器不限制命令可以做什么。只授予它智能体任务所需的文件、网络访问和凭证。

### Amazon Bedrock AgentCore runtime

服务为你运行工具运行器。当会话收到第一条消息时，服务使用会话的角色在你的 Amazon Bedrock AgentCore runtime 上启动一个新容器。然后，服务通过 AgentCore runtime 将会话的工具调用发送到容器内的工具运行器。每个会话在你的 AWS 账户中获得自己的容器，因此会话保持隔离，并且你无需运行任何服务器。容器中的命令可以使用运行时的 AWS Identity and Access Management（IAM）角色、网络和存储。

![工具运行器在你 AWS 账户中 Amazon Bedrock AgentCore runtime 上的每会话容器中运行](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-3.png)

图 3：Amazon Bedrock AgentCore runtime 上的工具运行器

### 你运行的计算资源

你也可以自己运行工具运行器，运行在任何能运行其容器镜像或二进制文件的计算资源上，例如 [Amazon Elastic Compute Cloud（Amazon EC2）](https://aws.amazon.com/ec2/)、[Amazon Elastic Container Service（Amazon ECS）](https://aws.amazon.com/ecs/)、[Amazon Elastic Kubernetes Service（Amazon EKS）](https://aws.amazon.com/eks/)、[AWS Lambda MicroVMs](https://aws.amazon.com/lambda/lambda-microvms/)，或你的笔记本电脑。

你的应用为会话请求激活，并使用它启动工具运行器。然后工具运行器向外连接到服务，使用仅具有 `bedrock:CreateAnthropicSessionConnection` 权限的 AWS IAM 角色签名，因此它只能连接到会话，不能做其他事情。你在发送第一条消息之前，为每个会话启动一个工具运行器。当智能体需要仅存在于该机器或环境中的文件或工具时，选择此选项，并让任务不需要的任何内容都远离它的访问范围。

![工具运行器在你自己的计算资源上运行，为每个会话向外连接到托管服务](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-4.png)

图 4：你运行的计算资源上的工具运行器

## 智能体可以使用什么

智能体通过工具完成工作。Claude Managed Agents for Amazon Bedrock 支持三种工具：内置工具、自定义工具和 Model Context Protocol（MCP）工具。它们的不同之处在于由谁运行。对于内置工具和 MCP 工具，你可以选择每个工具的访问控制。默认的 Auto 会让 Claude 模型在调用运行前检查。你也可以选择 **Always ask**、**Always allow** 或 **Always deny**。

| **工具类型** | **作用** | **运行者** |
| --- | --- | --- |
| 内置工具 | 运行 shell 命令，以及读取、写入、编辑和搜索文件 | 工具运行器 |
| 自定义工具 | 调用你编写的代码，例如在你自己的数据库中查询 | 你的应用。会话会等待，直到你发回结果 |
| MCP 工具 | 使用位于 [Amazon Bedrock AgentCore Gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html) 后面的 MCP 服务器中的工具 | MCP 服务器。服务使用智能体的角色调用网关 |

MCP 工具通过你 AWS 账户中的 [Amazon Bedrock AgentCore Gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html) 到达智能体，这是 Amazon Bedrock AgentCore 的一项能力。服务调用网关而不是工具运行器，并使用智能体的角色对每次调用签名，因此无需管理客户端密钥。网关后面的每个目标，例如 MCP 服务器、AWS Lambda 函数或托管连接器，都会作为工具呈现给智能体。Amazon Bedrock AgentCore Gateway 还可以对它收到的每次调用执行自己的策略。

智能体还可以使用技能。技能是一个包含指令（可选包含脚本）的文件夹，用于教会智能体执行特定任务，例如根据 git 日志编写发布说明。技能位于工具运行器中，或位于你在智能体配置中指定的 [Amazon Simple Storage Service（Amazon S3）](https://aws.amazon.com/s3/) 文件夹中，智能体在任务需要时读取它们。

## 使用多个智能体

有些任务在由承担不同工作的智能体共同处理时效果更好，例如一个智能体撰写草稿，另一个智能体审核。对于这类任务，你可以将一个智能体设为协调者，并列出它可以调用的智能体。协调者将任务的各部分发送给每个智能体，每个智能体在同一个会话和同一个工具运行器中按照自己的指令和工具工作，如图 5 所示。一个协调者最多可以调用 20 个智能体，并且这些智能体不能调用自己的智能体。

![一个协调者智能体在一个会话和工具运行器中把任务各部分委派给多个智能体](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-5.png)

图 5：一个会话中的一个协调者智能体及其调用的智能体

## 跨会话记忆

会话保留自己的历史记录，但新会话开始时为空。记忆存储保存智能体从一个会话带到下一个会话的文本文件，例如用户偏好或先前运行学到的内容。你创建一次记忆存储，将记忆工具添加到智能体，并将存储附加到会话。然后智能体在会话期间读取和写入记忆，之后使用同一存储的任何会话都可以读取它们。Claude Managed Agents for Amazon Bedrock 自行运行记忆工具，因此它们可与任一运行时选项配合使用。

![一个在智能体多个会话之间共享的文本文件记忆存储](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-6.png)

图 6：跨会话共享的记忆存储

智能体决定何时保存记忆。你也可以用自己的定制内容为它的记忆提供初始内容。

## 安全、数据控制和可观测性

Claude Managed Agents for Amazon Bedrock 与你已在使用的 AWS 控制措施配合工作：

- **身份——** 只有 IAM 角色可以调用 API，请求使用 AWS Signature Version 4 签名，因此无需管理单独的 API 密钥。AWS IAM 策略决定谁可以创建智能体、启动会话或读取事件，甚至可以精确到单个智能体或会话。
- **模型调用——** 模型调用以会话的角色运行，默认即智能体的角色，因此它们会出现在你账户的 [AWS CloudTrail](https://aws.amazon.com/cloudtrail/) 中，Amazon Bedrock 模型调用日志可以记录每次调用及其会话 ID。
- **可观测性——** 每次工具调用和智能体的每次回复都会记录为会话事件，因此你可以审查智能体做了什么。在 AgentCore runtime 上，工具运行器的日志会进入你账户中的 [Amazon CloudWatch Logs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html)。
- **数据——** AWS 是 Claude Managed Agents for Amazon Bedrock 的数据处理者。按照设计，会话记录、事件和记忆存储会一直保留，直到你删除它们。这让智能体在工作时保持上下文。你现有的 [Amazon Bedrock 数据保留设置](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) 适用于模型输入和输出。
- **加密——** 服务存储的内容会静态加密。要为项目存储的内容使用你自己的 [AWS Key Management Service（AWS KMS）](https://aws.amazon.com/kms/) 密钥，请在该项目的第一个智能体、会话或记忆存储之前设置它。

## 开始使用 Claude Managed Agents for Amazon Bedrock

你可以在 Amazon Bedrock 控制台中通过三步引导式设置创建第一个智能体和会话：配置智能体、配置其会话，以及审查并创建。本演练会从起始模板创建一个技术写作智能体，并启动一个运行两条 shell 命令的会话，以便你看到智能体循环的工作过程。

### 先决条件

- 位于预览版可用 AWS 区域中的 AWS 账户。
- 一个具有使用 Claude Managed Agents 权限的 IAM 角色。[文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock-account-setup.html) 列出了你需要的权限。
- 同一区域中私有 [Amazon Elastic Container Registry（Amazon ECR）](https://aws.amazon.com/ecr/) 仓库中的工具运行器容器镜像。要构建一个，请参阅 [创建仓库并推送镜像](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock-account-setup.html#claude-managed-agents-bedrock-account-setup-step-3-create-the-repository-and-push-the-image)。步骤 3 使用此镜像通过 Quick create runtime 创建 Amazon Bedrock AgentCore runtime，你也可以使用现有运行时。

### 步骤 1：打开 Claude Managed Agents

在 Amazon Bedrock 控制台中，选择 **Agent solutions** > **Claude Managed Agents**。页面会列出你的智能体、会话和记忆存储。选择 **Create agent and session**。

### 步骤 2：配置智能体

先选择一个起始模板，因为模板会填写智能体的名称、模型、系统提示词和描述。本演练使用 Technical writer。然后将智能体命名为 `getting-started-demo`。从模型选择器中选择模型。模板设置为 Claude Sonnet 5.5。如果你希望智能体以不同方式行为，请编辑系统提示词。

![Amazon Bedrock 控制台中使用 Technical writer 模板、名称和模型配置智能体](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-7.png)

图 7：在 Amazon Bedrock 控制台中使用起始模板、名称和模型配置智能体

然后设置智能体的工具和权限：

- 在 **Tools** 下，保持 **Claude built-in tools** 开启。此设置会为智能体提供 13 个工具。六个用于命令和文件的工具（bash、read、write、edit、glob、grep）设置为 **Auto**，即由 Claude 模型在每次调用运行前审查。七个记忆工具设置为 **Always allow**。要自己批准某个工具的调用，请将其访问控制改为 **Always ask**。保持 **AgentCore Gateway** 关闭；此智能体不需要工具运行器之外的任何工具。
- 将 **Multiagent** 留空。你稍后可以添加子智能体。
- 在 **Permission** 下，选择此智能体会话默认运行所用的 IAM 角色：

| **选项** | **使用时机** |
| --- | --- |
| Create default role | 你还没有角色。控制台会创建一个具有该服务所需权限的角色。 |
| Use another role | 你已有角色。它必须信任 Amazon Bedrock，并带有标签 `ManagedAgentsExecutionRole`，值为 `enabled`。 |

选择 **Next**。

### 步骤 3：配置会话

为会话指定名称和初始消息，以便会话创建后智能体立即开始工作。这里的消息要求智能体运行 `uname -a` 和 `df -h` 并描述机器。

在 **Environment** 下，选择 **AgentCore Runtime** 并选择一个现有运行时，或选择 **Quick create runtime** 创建新运行时。选择 **Next**。

![Amazon Bedrock 控制台中配置会话名称、初始消息和运行时环境](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-8.png)

图 8：在 Amazon Bedrock 控制台中配置会话名称、初始消息和环境

### 步骤 4：审查并创建

- 检查智能体和会话设置，然后选择 **Create agent and session**。
- 控制台会打开新会话。当智能体处理初始消息时，其状态显示 **Running**；完成并等待下一条消息时显示 **Idle**。
- 通过会话的 **Agent name** 链接打开智能体。智能体页面显示其配置、会话和 **Versions** 列表。每次编辑都会保存一个新版本。

智能体页面上的 **View invocation code** 会提供一段可直接运行的 Python、TypeScript 或 Java 代码片段，它使用 Anthropic SDK 和你的 AWS 凭证启动会话并流式传输智能体的回复。

![Amazon Bedrock 控制台中的智能体页面，显示 View invocation code 及可直接运行的代码片段](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/10/ML-22350-9.png)

图 9：智能体页面显示 View invocation code 及可直接运行的代码片段

### 步骤 5：从代码向智能体发送任务

控制台可以创建智能体和会话，但不会显示智能体的回复。要查看完整流程，请从代码向智能体发送任务并打印其回复。此 Python 代码片段使用 Anthropic SDK 及其 Amazon Bedrock 客户端，后者使用你的 AWS 凭证对请求签名。它会为你创建的智能体打开一个新会话，发送一个任务，请求你批准 Auto 暂停的任何工具调用，并在完成时打印智能体的回复：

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

智能体在工具运行器中运行两条命令并回复。其答案（节选）：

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

Claude Managed Agents for Amazon Bedrock [文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html) 介绍了完整 API 和 SDK，[示例仓库](https://github.com/aws-samples/anthropic-on-aws/tree/main/claude-managed-agents-for-amazon-bedrock) 提供了可运行的示例，从快速入门开始。接下来，尝试向你的智能体添加记忆存储、自定义工具或 AgentCore Gateway。

## 预览版可用性

预览版在部分 AWS 区域可用。完整列表请参阅 [Amazon Bedrock 用户指南中支持的区域](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html#claude-managed-agents-bedrock-endpoints)。将智能体的模型设置为该区域的 Amazon Bedrock 推理配置文件 ID：美国区域使用 `us.` ID，例如 `us.anthropic.claude-sonnet-5-5`；欧盟区域使用 `eu.` ID，例如 `eu.anthropic.claude-sonnet-5-5`；或使用 `global.` ID，例如 `global.anthropic.claude-sonnet-5-5`。

## 定价

Claude Managed Agents for Amazon Bedrock 不单独收费。你的智能体对 Claude 模型的使用按现有的 [Amazon Bedrock 定价](https://aws.amazon.com/bedrock/pricing/) 收费。它们创建或使用的 AWS 资源按这些服务的现有定价收费，例如会话运行期间的 Amazon Bedrock AgentCore runtime 和用于文件的 Amazon S3。

用于工具运行器镜像的 Amazon ECR 存储以及其日志的 Amazon CloudWatch Logs 存储，即使没有会话运行也会收费，直到你删除它们。所有费用都通过你的 AWS 账户计费。详情请参阅 [Amazon Bedrock 定价](https://aws.amazon.com/bedrock/pricing/) 和 [Amazon Bedrock AgentCore 定价](https://aws.amazon.com/bedrock/agentcore/pricing/)。

## 结论

Claude Managed Agents for Amazon Bedrock 以托管服务的形式为 Claude 模型运行智能体循环，工具在你的环境中，访问通过 AWS IAM 进行。你定义智能体并启动会话，服务处理循环、模型调用和对话状态。要开始使用，请参阅 Claude Managed Agents for Amazon Bedrock [文档](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-managed-agents-bedrock.html) 和 [示例仓库](https://github.com/aws-samples/anthropic-on-aws/tree/main/claude-managed-agents-for-amazon-bedrock)。

## 关于作者
