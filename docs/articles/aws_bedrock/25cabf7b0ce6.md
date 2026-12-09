---
vendor: aws_bedrock
title: 使用 Amazon Bedrock AgentCore 运行时上的 Strands Box 部署具有分层、策略控制隔离的 AI 代理
original_title: Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime
url: https://aws.amazon.com/blogs/machine-learning/deploy-ai-agents-with-layered-policy-governed-isolation-using-strands-box-on-amazon-bedrock-agentcore-runtime
date: 2026-12-08
lang: zh
captured: 2026-12-09
extractor: readability-v1
translator: llm
status: translated
body_sha: 7cd2b8b140c3
---

# 使用 Strands Box 在 Amazon Bedrock AgentCore runtime 上部署具有分层、策略治理隔离的 AI agent

AI agent 在能够行动时最有价值：运行 shell 命令、编写并运行代码、调用 API，以及修改它们所操作的系统。同样的能力也使它们难以被信任。一个出错或被攻陷的 agent 可能读取本不应看到的文件、将数据发送到本不应访问的主机，或获取凭据并在别处使用。约束一个 agent 意味着设定边界，即使 agent 主动试图绕过这些边界，边界仍然有效。

10 月，我们在开发者预览中推出了 [Strands Box](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/)：一个将操作系统级隔离与细粒度策略结合起来的开源沙箱。你在 [Dogwood](https://aws.amazon.com/blogs/opensource/introducing-dogwood-runtime-verification-for-ai-agents/) 中编写这些策略，这是一种为 agent 及其工具设计的开源治理语言。借助 Box，你控制的是 agent 实际做什么，而不仅仅是它能访问什么。11 月初，[Strands Box 登陆 Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/)，将这些能力带给运行在 [Amazon Bedrock AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)、[Amazon Elastic Kubernetes Service (Amazon EKS)](https://aws.amazon.com/eks/) 及其他 Linux 主机上的 agent。然而，部署到云上意味着需要自行打包 Box，并手动创建和连接 AWS 资源。

在 re:Invent 2026 上，我们宣布了一项新能力：使用 [AgentCore CLI](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-cli-way-to-interact.html) 在 AgentCore runtime 上部署 Strands Box。结果是纵深防御。你的 agent 在 Box 内运行，而 Box 位于其专用的 runtime microVM 内。其出站流量经过 [Amazon Bedrock AgentCore gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html)，该 gateway 在 microVM 外注入凭据，因此 agent 不持有其调用工具所需的密钥。在 runtime 上，工具凭据保留在 AgentCore identity 和 gateway 中，而不在 microVM 内。作为另一层隔离，你还可以将 agent 放入一个没有互联网路由并带有其他网络限制的 virtual private cloud (VPC) 中。通过几条 AgentCore CLI 命令，你可以创建一个项目，其中 agent 从一开始就在 Box 中运行，并在本地使用与生产环境相同的 Dogwood 策略进行测试。然后将其部署到 AgentCore runtime，gateway、其 target 和凭据都会为你配置好。

在这篇博文中，我们将探讨分层隔离概念以及这些新能力如何工作。然后，我们将走完整个流程：在私有 VPC 中创建 agent 项目，在笔记本电脑上的 Box 中运行它，为它提供一个工具而不直接交给它 token，再将其部署到 AgentCore runtime。最后，我们将分析每一层能防范什么、不能防范什么，以及加强每一层的最佳实践。

## 分层隔离如何工作

隔离一个 agent 是一种平衡术。边界收得太紧，agent 就无法完成有用的工作。边界放得太松，它就可能做出你并未打算让它做的事情。每种隔离技术都在不同的层面观察 agent，没有一种技术能看到全部，因此 Strands Box on AgentCore runtime 将多种技术结合起来。正如 Marc Brooker 在 [Strands Box：整体图景](https://strandsagents.com/blog/strands-box-the-big-picture/)中所建议的，多租户云部署应将 Box 与每个会话专用的 microVM 配对。Strands Box on AgentCore runtime 正是这样做的，并在 microVM 之外增加了更多层。图 1 展示了它们如何组合在一起。

![请求流经 Strands Box on AgentCore runtime：客户端到达 microVM 内 Box 中的 agent，允许的流量通过 AgentCore Gateway 离开](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/07/ML-22474-1-2.png)

图 1：请求流经 Strands Box on AgentCore runtime 的流程

每一层控制其他层看不到的东西。AgentCore runtime 为每个会话提供自己的 Firecracker microVM，这是一个具有小型可信计算基础的硬件边界。但离开 microVM 的流量是加密的，因此网络控制无法区分被允许的 API 调用与数据外泄。Strands Box 在更高层工作。它通过内核限制 agent，其 Dogwood 策略引擎对每个文件路径、命令、HTTP 请求（host、method 和 path）以及 Model Context Protocol (MCP) 工具调用做出决策。它还能看到 agent 已经做了什么，因此规则可以规定，例如“在 agent 读取客户数据后，阻止出站电子邮件”。AgentCore gateway 完全位于 microVM 之外，并持有你工具的凭据，因此 agent 看不到这些凭据。而通过可选的私有 VPC，除经过 gateway 之外，网络本身没有其他出口。

以下是请求流经这些层的方式：

- 客户端调用你的 agent。AgentCore runtime 为该会话启动一个 microVM，Box 在其隔离环境中启动 agent，并将请求转发给它。
- agent 像在任何地方一样调用真实目标：Amazon Bedrock 中的模型，或 GitHub 之类的 API。Box 的出站代理拦截该请求，策略引擎决定是否允许。策略不允许的任何内容都会被拒绝。
- Box 将每个被允许的请求重新路由到项目 AgentCore gateway 上该目标位置的 passthrough target，并使用 runtime 的角色对其签名。在私有 VPC 中，gateway 的 VPC endpoint 是唯一出口。如果你使用 [AgentCore memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html) 为 agent 添加记忆能力，与记忆相关的调用是例外：Box 会直接将其发送到 AgentCore，并使用 runtime 的角色签名。
- gateway 添加目标位置的凭据并转发请求。对于 GitHub 之类的 API，这是来自 AgentCore identity 的 API key 或 OAuth token。对于 Amazon Bedrock 之类的 AWS 服务，gateway 使用自己的 AWS Identity and Access Management (IAM) 角色对请求签名。

你无需修改 agent 代码就能通过 gateway 路由：agent 发送占位符而不是真实 token，其余由 Box 和 gateway 完成。你只需维护一个 Box profile，`.box/agent/local/profile.toml`，`agentcore dev` 使用它在你的机器上以 Box 运行 agent。部署时，AgentCore CLI 会基于它生成 runtime 的 profile，其中包含相同的 agent、策略和工具授权，并且每个出站路由都指向 gateway。生产环境中运行的是同一个 agent 和策略，只有路径和出站路由发生了变化。

## 演练

在本次演练中，你将创建一个带有 Box 和私有 VPC 的 agent 项目，在笔记本电脑上的 Box 中运行 agent，为它提供一个 GitHub 工具，将其部署到 AgentCore runtime，并在 [Amazon CloudWatch Logs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html) 中查看 Box 的决策。

### 先决条件

- 一个 AWS 账户，能够访问 us-west-2 中 [Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/what-is-bedrock.html) 里的 Anthropic Claude Sonnet 5.5，并已为其配置 AWS Command Line Interface (AWS CLI)。
- AgentCore CLI 1.5.0 或更高版本（`npm install -g @aws/agentcore`）。
- Box CLI 0.3.3 或更高版本，按照 [Install Box](https://strandsagents.com/docs/user-guide/box/install/) 中的说明安装到你的 `PATH` 中。Box 可在 Apple silicon 上的 macOS 以及 ARM64 上的 Linux 运行。Box 安装程序默认开启使用遥测。要退出，请运行 `box telemetry off`。
- Python 3.10 或更高版本、uv，以及 Docker、Finch 或 Podman，用于在本地运行 agent。在 Linux 主机上，请参阅 Box 的 [Linux 要求](https://github.com/strands-agents/box/blob/main/docs/user/linux-requirements.md)。如果你在 macOS 上使用 Colima Docker，请使用 `TMPDIR=$HOME/.agentcore/tmp agentcore dev` 启动 dev，并在每次 `colima start` 之后，让 Box 在 Colima 的 VM 中创建 user namespaces：`colima ssh -- sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`。
- 一个具有公共仓库只读访问权限的 GitHub fine-grained personal access token。

本演练中的资源在部署期间会产生费用。对于此处使用的 container 模板，私有 VPC 每月费用约为 $88（code zip agent 为 $58）。完成后请参阅清理部分。

### 步骤 1：在私有 VPC 中创建项目

从 Box container 模板创建项目，并将 containment 级别设为 `private-vpc`：

```
agentcore create --name cliDemo --template agent-python-strands-box-container --containment private-vpc
```

CLI 会在 `app/agent/` 中搭建一个 Strands agent，在 `.box/agent/local/profile.toml` 中生成其 Box profile，并在 `agentcore/agentcore.json` 中生成项目。默认 containment 级别 `contained` 会在 Box 中运行 agent，其唯一出口是其 AgentCore gateway（每个 runtime 一个），该 gateway 由 CLI 创建（请注意，CLI 输出将此 gateway 称为“Box gateway”）。

将 containment 设置为 `private-vpc` 还会在你部署时，让 CLI 将 runtime 放入它构建的 VPC 中。该 VPC 没有互联网路由，因此 runtime 仅通过 VPC endpoint 访问 AWS。agent 的模型和工具调用通过其 AgentCore gateway 离开，其 Memory 调用使用只有 runtime 角色才能使用的 AgentCore endpoint。

### 步骤 2：在本地 Box 中运行 agent

在本地容器中的 Box 里启动 agent，然后从第二个终端调用它：

```
agentcore dev
agentcore invoke --runtime agent --local --payload '{"prompt":"What is 17 times 23?"}'
```

agent 回答“17 × 23 = 391”。在本地，应用相同的 Box profile 和策略，但没有 VPC：被允许的请求会直接发往其目标位置。

### 步骤 3：为 agent 提供一个工具

向 Box profile 添加一个 egress 条目。它指定 GitHub token 可访问的唯一 host，以及 Box 在哪里找到该 token：

```
[egress.github]
destinations = ["api.github.com"]
secret.ref = "env://GITHUB_TOKEN"
```

在 `app/agent/main.py` 中，将模板的示例 `add_numbers` 工具替换为以下工具，并在顶部添加 `import os` 和 `import httpx`：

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

添加依赖、导出 token 并重启 dev：

```
(cd app/agent && uv add httpx)
export GITHUB_TOKEN=<your token>
agentcore dev
```

在 Box 内，`GITHUB_TOKEN` 只是一个占位符。请求离开时，Box 会附加真实 token。使用以下 `invoke` 命令，让 agent 调用 `/rate_limit`：它会报告每小时 5,000 次请求，这是 GitHub 给经过身份验证的调用者的限制。

```
agentcore invoke --runtime agent --local --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

### 步骤 4：部署到 AgentCore runtime

在保持 `GITHUB_TOKEN` 已导出的情况下进行部署：

```
agentcore deploy
```

部署会将 Box profile 转换为 AgentCore 资源。它会把 token 存储在 AgentCore identity 中，为每个目标位置添加一个 AgentCore gateway target，并部署一个 stack：VPC、AgentCore runtime、AgentCore memory 和 IAM 角色。AWS CodeBuild 会构建容器镜像，因此部署时不需要 Docker。

调用已部署的 agent：

```
agentcore invoke --runtime agent --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

它再次报告每小时 5,000 次请求。这一次，请求通过 AgentCore gateway 离开 VPC，由 gateway 添加了 token。agent 并未持有它。

### 步骤 5：在 CloudWatch Logs 中查看 Box 的决策

默认情况下，Box 会将每个 permit 和 deny 决策发送到 CloudWatch Logs，写入 runtime 自己的日志组。调用 agent，然后读取这些决策：

```
agentcore logs runtime --name agent --since 15m --query '"strands.box.policy.verdict" "severityNumber"'
```

每条决策都是一条日志记录，包含其 action、resource、verdict 和 rule，例如 `permit http:request api.github.com:443/rate_limit`。要仅检查 Box 阻止的内容，请使用 `--query '"deny" "severityNumber"'`。第二个词项会排除匹配的 trace span，Box 会将这些 span 写入同一日志组。AgentCore gateway 还会将它转发的每次调用记录到 `/aws/vendedlogs/bedrock-agentcore/gateway/APPLICATION_LOGS/<gateway-id>`。要将 Box 的决策发送到你自己的日志组，请向 Box profile 添加一个 `[telemetry.logs]` target。agent 自己的日志行也会进入同一日志组，但这些日志由 agent 自己写入。Box 会在 agent 无法触及的地方写入其记录。Box 和 agent 还会将 trace span 写入 runtime 的日志组，位于 spans stream 中。

## 清理

移除项目的资源并部署更改：

```
agentcore remove all --yes
agentcore deploy --yes
```

该 stack 会保留 VPC、其子网、路由表和安全组，因为 AgentCore 可能最多保留 runtime 的网络接口 8 小时。请在该时间之后删除这些 VPC 资源。还要删除 GitHub 凭据（`agentcore identity api-key-credential-provider delete --name cliDemo_default_github`）以及项目的 CloudWatch 日志组，包括 runtime、CodeBuild 镜像构建和启动它的 Lambda 函数对应的日志组。要找到它们，请在 CloudWatch 控制台中的日志组里搜索 `cliDemo`。然后撤销 GitHub token 并删除项目文件夹。

## 在 AgentCore runtime 上使用 Strands Box 的最佳实践

在将这样的 agent 投入生产之前，请考虑以下事项。Strands Box 缩小了 agent 能做的事情范围，但它不会改变共享责任模型。你仍然要对自己授予的权限、编写的策略以及监控 agent 的方式负责。Box 通过 Linux namespaces 和 seccomp 限制 agent，因此 agent 与其 microVM 的其余部分共享内核。agent 可能通过允许范围超出你本意的策略、你批准的工具中的漏洞，或未修补的内核缺陷逃出 Box。Box 之外的各层正是为这种情况而存在，以下实践可让这些层保持强大。

- **保持执行角色最小权限 –** Box 使用 runtime 执行角色对其发往 gateway 的调用签名。逃出其 Box 的 agent 可能使用该角色拥有的每一项权限。AgentCore CLI 会为你创建此角色。要限制它，请附加策略，对 agent 不应执行的操作使用显式 deny（`agentcore/agentcore.json` 中的 `additionalPolicies`）。要移除 CLI 授予的权限，请用你自己的 `executionRoleArn` 替换该角色。届时你的角色必须允许 runtime 和 Box 所需的内容，例如调用 gateway 和写入日志。无论哪种方式，都要将工具凭据保留在 gateway 后面的 AgentCore identity 中，并可选地在每次部署前运行 [IAM Access Analyzer](https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html)。
- **让该角色的凭据仅在 VPC 内有效 –** 如果你选择 `private-vpc` containment 级别，AgentCore CLI 会为你完成此操作：AgentCore gateway 仅接受来自该 VPC 的调用，VPC endpoint 策略仅允许你的账户或 runtime 角色，并且只有执行角色可以通过其 endpoint 调用 AgentCore gateway。默认的 `contained` 级别没有这种限制，因此生产 agent 请使用 `private-vpc`。
- **编写严格的 Dogwood 策略 –** 从默认拒绝开始，仅允许 agent 实际需要的目标位置、命令和文件。
- **了解 agent 逃逸后仍有哪些限制有效 –** 在 AgentCore CLI 部署的架构中，只有 Box 强制执行 Dogwood 规则。AgentCore gateway 不应用这些规则。逃出其 Box 的 agent 不再受这些规则约束。如果发生这种情况，仍有多项其他限制适用：AgentCore gateway 仅为你的 profile 允许的目标位置提供 target，且其凭据不会离开 gateway。私有 VPC 没有互联网路由，只有限于你的账户和 runtime 角色的 AWS endpoint。最小权限执行角色会限制 agent 可以调用的内容。你也可以向 AgentCore gateway 添加自己单独的策略规则，例如仅允许特定 URI，但 AgentCore CLI 不会将其与你的 Box 策略协调。
- **堵住 DNS 作为出口的途径 –** 没有互联网路由的 VPC 仍会解析公共名称，查询 `<data>.attacker.example` 这样的名称可以将数据带出。使用带查询日志的 [Amazon Route 53 Resolver DNS Firewall](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver-dns-firewall.html) allowlist。CLI 构建的私有 VPC 包含一个。
- **监控并规划响应 –** Box 将其决策发送到 CloudWatch Logs，形成每次 permit 和 deny 的审计轨迹，AgentCore gateway 会记录其转发的每次调用。将 gateway 的日志视为敏感信息：它们可能包含请求和响应正文，包括 prompt 和 completion。启用 [Amazon GuardDuty AI Protection](https://docs.aws.amazon.com/guardduty/latest/ug/ai-protection.html)，它会标记异常的模型使用和成本攫取行为。结合 [Amazon Bedrock Guardrails](https://aws.amazon.com/bedrock/guardrails/)，它还会标记直接的 prompt injection 尝试。在 Box 项目中，请在这些发现中查找 gateway 的 IAM 角色，因为是它发起模型调用。如果发现问题，先切断访问。例如，一种处理方式是停止会话或撤销 AgentCore identity 中该工具的凭据，并让人决定何时恢复。

## 结论

在这篇博文中，我们展示了如何使用 AgentCore CLI 在 AgentCore runtime 上的 Strands Box 中部署 agent，从笔记本电脑上的第一个项目，到部署到云中一个没有互联网路由的 VPC 内。在此过程中，agent 调用了 Amazon Bedrock 和工具，却从未持有二者的凭据，并且它发出的每个请求在离开 Box 之前都经过了 Dogwood 策略检查。

每个安全层覆盖不同的故障模式。会话 microVM 在硬件层将一个会话与另一个会话隔离。Box 逐项决策 agent 可以对文件、命令、网络请求和工具做什么。AgentCore gateway 让凭据处于 agent 无法触及的范围，因此即使 agent 逃出其 Box，凭据仍受到保护。私有 VPC 移除了通往互联网的其他路由。

要开始使用，请安装 AgentCore CLI 并按照前面的演练操作。要了解更多信息，请参阅以下资源：

- [GitHub 上的 Strands Box](https://github.com/strands-agents/box)
- [Strands Box 快速入门](https://strandsagents.com/docs/user-guide/box/quickstart/)
- [Amazon Bedrock AgentCore runtime 开发者指南](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)
- [推出 Strands Box：由 Dogwood 提供支持的 AI agent 沙箱](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/)
- [Strands Box：整体图景](https://strandsagents.com/blog/strands-box-the-big-picture/)
- [Strands Box 将其开源沙箱带到 Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/)

我们很想听听你构建了什么。请在 Strands Box GitHub 仓库中分享反馈，或[加入我们的 Discord](https://discord.com/invite/strands)。

## 关于作者
