---
vendor: aws_bedrock
title: 在 Amazon Bedrock AgentCore runtime 上用 Strands Box 部署分层、受策略约束的隔离 AI Agent
original_title: Deploy AI agents with layered, policy-governed isolation using Strands Box on Amazon Bedrock AgentCore runtime
url: https://aws.amazon.com/blogs/machine-learning/deploy-ai-agents-with-layered-policy-governed-isolation-using-strands-box-on-amazon-bedrock-agentcore-runtime
date: 2026-12-08
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: 79f5f423b6cc
---

# 在 Amazon Bedrock AgentCore runtime 上用 Strands Box 部署分层、受策略约束的隔离 AI Agent

AI agent 最大的用处在于它能动手做事：运行 shell 命令、编写并运行代码、调用 API，以及改动它正在处理的系统。也正因为这些能力，它很难被信任。一个出错或被攻陷的 agent 可能读到本不该它看到的文件，把数据发到本不该它触达的主机，或者抓到一个凭据拿到别处去用。约束住一个 agent，意味着设立边界，并且这些边界在 agent 主动设法绕过它们时依然守得住。

10 月，我们以开发者预览的形式推出了 [Strands Box](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/)：一个把操作系统级隔离与细粒度策略结合起来的开源沙箱。这些策略用 [Dogwood](https://aws.amazon.com/blogs/opensource/introducing-dogwood-runtime-verification-for-ai-agents/) 编写，这是一门为 agent 及其工具设计的开源治理语言。有了 Box，你能控制 agent 实际做了什么，而不只是它能触达什么。11 月初，[Strands Box 登陆 Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/)，把这些能力带给运行在 [Amazon Bedrock AgentCore runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)、[Amazon Elastic Kubernetes Service（Amazon EKS）](https://aws.amazon.com/eks/) 以及其他 Linux 主机上的 agent。不过，要部署到云上，就得自己打包 Box，并手工创建和串接 AWS 资源。

在 re:Invent 2026 上，我们宣布了一项新能力：用 [AgentCore CLI](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-cli-way-to-interact.html) 把 Strands Box 部署到 AgentCore runtime 上。结果是纵深防御。你的 agent 运行在一个 Box 里，而这个 Box 又位于它自己的 runtime microVM 之内。它的出站流量经过一个 [Amazon Bedrock AgentCore gateway](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway.html)，凭据由 gateway 在 microVM 之外注入，因此 agent 手里并不握着它所调用工具的密钥。在 runtime 上，工具凭据留在 AgentCore identity 和 gateway 中，不在 microVM 里。作为又一层隔离，你还可以把 agent 放进一个没有通往互联网路由、并带有其他网络限制的虚拟私有云（VPC）中。用几条 AgentCore CLI 命令，你就能创建一个项目：agent 从一开始就运行在 Box 里，你还在本地用与生产环境相同的那份 Dogwood 策略对它进行测试。然后把它部署到 AgentCore runtime，gateway、它的 target 以及凭据都会替你配置好。

本文会剖析分层隔离的概念，以及这些新能力如何工作。接着我们走一遍完整流程：在私有 VPC 中创建 agent 项目，在笔记本电脑上让它跑在 Box 里，给它一个工具却不把 token 交给它，最后把它部署到 AgentCore runtime。收尾时我们会看每一层防住了什么、没防住什么，以及加固每一层的最佳实践。

## 分层隔离如何运作

隔离一个 agent 是一种平衡。边界划得太紧，agent 干不了有用的活；划得太松，它就会做出你并不打算让它做的事。每种隔离技术都是在不同层面上看这个 agent，没有哪一种能看到全部，所以 AgentCore runtime 上的 Strands Box 把好几种技术组合起来。正如 Marc Brooker 在 [Strands Box：全局图景](https://strandsagents.com/blog/strands-box-the-big-picture/) 中所建议的，多租户云部署应当让 Box 与每个会话专属的 microVM 搭配使用。AgentCore runtime 上的 Strands Box 正是这么做的，并在 microVM 之外又加了几层。图 1 展示了它们的组合方式。

[![一个请求流经 AgentCore runtime 上的 Strands Box：客户端抵达 microVM 内 Box 中的 agent，被允许的流量从 AgentCore Gateway 流出](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/07/ML-22474-1-2.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/12/07/ML-22474-1-2.png)

图 1：一个请求流经 AgentCore runtime 上的 Strands Box 的过程

每一层掌控的都是其他层看不到的东西。AgentCore runtime 给每个会话一个专属的 Firecracker microVM，这是一道硬件边界，可信计算基很小。但离开 microVM 的流量是加密的，所以网络层控制无法分辨一次被允许的 API 调用和一次数据外泄。Strands Box 工作在更靠上的层面。它用内核把 agent 关住，其 Dogwood 策略引擎对每一个文件路径、命令、HTTP 请求（主机、方法和路径）以及 Model Context Protocol（MCP）工具调用做出裁定。它还能看到 agent 已经做过什么，所以规则可以写成，比如「agent 读取客户数据之后，阻止出站邮件」。AgentCore gateway 完全位于 microVM 之外，保管着你那些工具的凭据，agent 看不到它们。而如果启用了可选的私有 VPC，网络本身除了经 gateway 之外没有出口。

下面是一个请求流经这几层的过程：

1. 一个客户端调用你的 agent。AgentCore runtime 为该会话启动一个 microVM，Box 在其隔离环境内启动 agent，并把请求转发给它。
2. agent 像在任何地方一样调用真实的目标：Amazon Bedrock 中的一个模型，或者像 GitHub 这样的 API。Box 的出站代理拦截该请求，策略引擎决定是否放行。策略不允许的一律拒绝。
3. Box 把每个被放行的请求重新路由到该项目 AgentCore gateway 上该目标对应的 passthrough target，并用 runtime 的角色对它签名。在私有 VPC 中，gateway 的 VPC endpoint 是唯一的出口。如果你用 [AgentCore memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html) 给 agent 加上记忆能力，与记忆相关的调用是例外：Box 直接把它们发给 AgentCore，并用 runtime 的角色签名。
4. gateway 补上该目标的凭据并转发请求。对于像 GitHub 这样的 API，凭据是来自 AgentCore identity 的 API key 或 OAuth token。对于像 Amazon Bedrock 这样的 AWS 服务，gateway 用它自己的 AWS Identity and Access Management（IAM）角色给请求签名。

你不需要为了让流量走 gateway 而改动 agent 代码：agent 发出的是占位符而不是真 token，剩下的交给 Box 和 gateway。你手里只有一份 Box profile，即 `.box/agent/local/profile.toml`，`agentcore dev` 用它在你机器上的 Box 里运行 agent。部署时，AgentCore CLI 会以它为源头生成 runtime 的 profile：agent、策略和工具授权都一样，只是每条出站路由都指向 gateway。生产环境里跑的是同一个 agent 和同一份策略，只有路径和出站路由变了。

## 实操演练

在这次演练中，你会创建一个带 Box 和私有 VPC 的 agent 项目，在笔记本电脑上的 Box 里运行该 agent，给它一个 GitHub 工具，把它部署到 AgentCore runtime，并在 [Amazon CloudWatch Logs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/WhatIsCloudWatchLogs.html) 中查看 Box 的裁定。

### 前置条件

- 一个 AWS 账户，在 us-west-2 可访问 [Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/what-is-bedrock.html) 中的 Anthropic Claude Sonnet 5.5，并已为它配置好 AWS Command Line Interface（AWS CLI）。
- AgentCore CLI 1.5.0 或更高版本（`npm install -g @aws/agentcore`）。
- Box CLI 0.3.3 或更高版本，按 [安装 Box](https://strandsagents.com/docs/user-guide/box/install/) 中所述安装到 `PATH` 上。Box 可运行在 Apple silicon 上的 macOS 以及 ARM64 上的 Linux。Box 安装程序默认开启使用遥测。要关闭，请运行 `box telemetry off`。
- Python 3.10 或更高版本、uv，以及 Docker、Finch 或 Podman，用于在本地运行 agent。在 Linux 主机上，请参阅 Box 的 [Linux 环境要求](https://github.com/strands-agents/box/blob/main/docs/user/linux-requirements.md)。如果你在 macOS 上使用 Colima Docker，请用 `TMPDIR=$HOME/.agentcore/tmp agentcore dev` 启动 dev，并在每次 `colima start` 之后，让 Box 在 Colima 的 VM 中创建用户命名空间：`colima ssh -- sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`。
- 一个 GitHub 细粒度 personal access token，对公开仓库具有只读权限。

本演练中的资源在部署期间会产生费用。按这里使用的容器模板，私有 VPC 每月约 88 美元（代码 zip agent 为 58 美元）。完成后请参阅「清理」一节。

### 第 1 步：在私有 VPC 中创建项目

从 Box 容器模板创建一个项目，并把 containment 级别设为 `private-vpc`：

```
agentcore create --name cliDemo --template agent-python-strands-box-container --containment private-vpc
```

CLI 会在 `app/agent/` 中搭出一个 Strands agent，在 `.box/agent/local/profile.toml` 中生成它的 Box profile，并把项目写在 `agentcore/agentcore.json` 中。默认的 containment 级别 `contained` 会让 agent 跑在一个 Box 里，其唯一出口是它自己的 AgentCore gateway（每个 runtime 一个），这个 gateway 由 CLI 创建（注意 CLI 输出把该 gateway 称为「Box gateway」）。

把 containment 设为 `private-vpc` 还会让 runtime 运行在 CLI 于部署时构建的 VPC 里。该 VPC 没有互联网路由，所以 runtime 只能通过 VPC endpoint 访问 AWS。agent 的模型调用和工具调用经它的 AgentCore gateway 出去，它的 Memory 调用则使用一个只有 runtime 角色才能访问的 AgentCore endpoint。

### 第 2 步：在本地 Box 中运行 agent

在本地容器中把 agent 启动在一个 Box 里，然后从第二个终端调用它：

```
agentcore dev
agentcore invoke --runtime agent --local --payload '{"prompt":"What is 17 times 23?"}'
```

agent 会回答「17 × 23 = 391」。在本地，同样一份 Box profile 和策略生效，但没有 VPC：被放行的请求直接发往各自的目标。

### 第 3 步：给 agent 一个工具

在 Box profile 中添加一条出站条目。它指明 GitHub token 唯一能访问的主机，以及 Box 从哪里找到这个 token：

```
[egress.github]
destinations = ["api.github.com"]
secret.ref = "env://GITHUB_TOKEN"
```

在 `app/agent/main.py` 中，把模板自带的示例工具 `add_numbers` 换成下面这个，并在文件顶部加上 `import os` 和 `import httpx`：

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

添加依赖，导出 token 并重启 dev：

```
(cd app/agent && uv add httpx)
export GITHUB_TOKEN=<your token>
agentcore dev
```

在 Box 内部，`GITHUB_TOKEN` 只是一个占位符。真实的 token 由 Box 在请求离开时附上。用下面的 `invoke` 命令让 agent 调用 `/rate_limit`：它会报告每小时 5,000 次请求，这是 GitHub 给已认证调用方的限额。

```
agentcore invoke --runtime agent --local --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

### 第 4 步：部署到 AgentCore runtime

在保持 `GITHUB_TOKEN` 已导出的情况下部署：

```
agentcore deploy
```

部署会把 Box profile 变成 AgentCore 资源。它把 token 存进一个 AgentCore identity，为每个目标添加一个 AgentCore gateway target，并部署一个 stack：VPC、AgentCore runtime、AgentCore memory 以及各个 IAM 角色。容器镜像由 AWS CodeBuild 构建，所以部署不需要 Docker。

调用已部署的 agent：

```
agentcore invoke --runtime agent --payload '{"prompt":"Use github_get to call /rate_limit."}'
```

它同样报告每小时 5,000 次请求。这一次，请求是经 AgentCore gateway 离开 VPC 的，token 由 gateway 补上，agent 手里并没有它。

### 第 5 步：在 CloudWatch Logs 中查看 Box 的裁定

默认情况下，Box 会把每一次放行和拒绝的裁定都发送到 CloudWatch Logs，写入该 runtime 自己的日志组。先调用 agent，然后读取这些裁定：

```
agentcore logs runtime --name agent --since 15m --query '"strands.box.policy.verdict" "severityNumber"'
```

每条裁定都是一条日志记录，带有它的 action、resource、verdict 和 rule，例如 `permit http:request api.github.com:443/rate_limit`。要只看 Box 拦下了什么，用 `--query '"deny" "severityNumber"'`。第二个查询项会剔除匹配到的 trace span，Box 会把它们写到同一个日志组。AgentCore gateway 还会把它转发的每次调用记录到 `/aws/vendedlogs/bedrock-agentcore/gateway/APPLICATION_LOGS/<gateway-id>`。要把 Box 的裁定发到你自己的日志组，请在 Box profile 中添加一个 `[telemetry.logs]` target。agent 自己的日志行也写到同一个日志组，但那些是 agent 自己写的。Box 把它的记录写在 agent 够不到的地方。Box 和 agent 还会把 trace span 写到 runtime 的日志组，位于 spans 流中。

## 清理

删除项目的资源，然后部署这次变更：

```
agentcore remove all --yes
agentcore deploy --yes
```

该 stack 会保留 VPC 及其子网、路由表和安全组，因为 AgentCore 最长可以把 runtime 的网络接口保留 8 小时。等过了这段时间再删除这些 VPC 资源。同时删除 GitHub 凭据（`agentcore identity api-key-credential-provider delete --name cliDemo_default_github`）以及该项目的 CloudWatch 日志组，包括 runtime、CodeBuild 镜像构建和启动它的 Lambda 函数各自的日志组。要找到它们，在 CloudWatch 控制台的日志组中搜索 `cliDemo`。最后吊销 GitHub token 并删除项目文件夹。

## 在 AgentCore runtime 上使用 Strands Box 的最佳实践

在把这样一个 agent 投入生产之前，请先考虑以下几点。Strands Box 收窄了 agent 能做的事，但它并不改变共担责任模型。你仍然要为你授予的权限、你编写的策略以及你如何监控 agent 负责。Box 用 Linux namespaces 和 seccomp 关住 agent，因此 agent 与其 microVM 的其余部分共用同一个内核。agent 有可能从它的 Box 里逃出来：通过一条允许范围超出你本意的策略，通过你批准过的一个工具中的漏洞，或者通过一个尚未修补的内核缺陷。Box 之外的几层就是为了这种情况而存在的，下面的做法能让它们保持坚固。

- **让执行角色保持最小权限 –** Box 发往 gateway 的调用由 runtime 执行角色签名。一个逃出 Box 的 agent 就可能用上这个角色拥有的每一项权限。这个角色由 AgentCore CLI 为你创建。要限制它，请附加策略，对 agent 不该执行的动作显式 deny（在 `agentcore/agentcore.json` 的 `additionalPolicies` 中）。要移除 CLI 授予的权限，请用你自己的 `executionRoleArn` 替换该角色。此时你的角色必须允许 runtime 和 Box 所需的一切，例如调用 gateway 和写日志。无论哪种方式，都要把工具凭据放在 gateway 背后的 AgentCore identity 中，并可选地在每次部署前运行 [IAM Access Analyzer](https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html)。
- **让该角色的凭据只在你自己的 VPC 内有效 –** 如果你选择 `private-vpc` containment 级别，AgentCore CLI 会替你做这件事：AgentCore gateway 只接受来自该 VPC 的调用，VPC endpoint 策略只允许你的账户或 runtime 的角色，并且只有执行角色能通过该 endpoint 调用 AgentCore gateway。默认的 `contained` 级别没有这样的限制，所以生产环境的 agent 请用 `private-vpc`。
- **编写严格的 Dogwood 策略 –** 从默认拒绝出发，只放行 agent 真正需要的目的地、命令和文件。
- **知道 agent 逃出后还有什么仍然有效 –** 在 AgentCore CLI 部署的架构中，只有 Box 执行 Dogwood 规则。AgentCore gateway 并不施加这些规则。逃出 Box 的 agent 也就不再受它们约束。真出现这种情况时，还有多重限制仍然生效：AgentCore gateway 只为你 profile 允许的目的地设置了 target，而且它们的凭据不会离开 gateway。私有 VPC 没有互联网路由，只有仅限你的账户和 runtime 角色可用的 AWS endpoint。再加上最小权限的执行角色限制了 agent 能调用什么。你也可以给 AgentCore gateway 另加自己的策略规则，例如只允许特定 URI，但 AgentCore CLI 不会把它与你的 Box 策略协同起来。
- **堵住 DNS 这条外泄通道 –** 没有互联网路由的 VPC 依然会解析公网域名，而查询一个类似 `<data>.attacker.example` 的名字就能把数据带出去。请使用带查询日志的 [Amazon Route 53 Resolver DNS Firewall](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver-dns-firewall.html) 允许清单。CLI 构建的私有 VPC 已包含一个。
- **做好监控，并规划你的响应 –** Box 把它的裁定发送到 CloudWatch Logs，形成每一次放行与拒绝的审计记录；AgentCore gateway 也把它转发的每次调用记入日志。请把 gateway 的日志视为敏感数据：其中可能包含请求体和响应体，包括 prompt 和补全结果。开启 [Amazon GuardDuty AI Protection](https://docs.aws.amazon.com/guardduty/latest/ug/ai-protection.html)，它可以标记异常的模型使用和成本攫取行为。配合 [Amazon Bedrock Guardrails](https://aws.amazon.com/bedrock/guardrails/)，它还能标记直接的 prompt 注入尝试。在 Box 项目中，要在这些发现里留意 gateway 的 IAM 角色，因为模型调用是它发起的。如果发现哪里不对，先切断访问。例如，一种处理方式是停止会话，或在某个 AgentCore identity 中吊销该工具的凭据，再由人来决定何时恢复。

## 结语

本文演示了如何用 AgentCore CLI 把一个 agent 以 Strands Box 的形式部署到 AgentCore runtime：从你在笔记本电脑上的第一个项目，到部署到云上、放进一个没有互联网路由的 VPC。整个过程中，agent 调用了 Amazon Bedrock 和各类工具，却从未持有二者的凭据；它发出的每一个请求在离开 Box 之前都通过了 Dogwood 策略检查。

每一层安全措施针对的是一种不同的失效模式。会话 microVM 在硬件层把一个会话与另一个隔开。Box 逐个动作地裁定 agent 能用文件、命令、网络请求和工具做什么。AgentCore gateway 让凭据不在 agent 可及之处，这样即便 agent 逃出了它的 Box，凭据依然受保护。私有 VPC 则去掉了通往互联网的其他路径。

要上手，请安装 AgentCore CLI 并照着上面的演练走一遍。想了解更多，请看以下资源：

- [GitHub 上的 Strands Box](https://github.com/strands-agents/box)
- [Strands Box 快速入门](https://strandsagents.com/docs/user-guide/box/quickstart/)
- [Amazon Bedrock AgentCore runtime 开发人员指南](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agents-tools-runtime.html)
- [推出 Strands Box：由 Dogwood 驱动的 AI agent 沙箱](https://aws.amazon.com/blogs/opensource/introducing-strands-box-ai-agent-sandboxes-powered-by-dogwood/)
- [Strands Box：全局图景](https://strandsagents.com/blog/strands-box-the-big-picture/)
- [Strands Box 把它的开源沙箱带到 Linux](https://strandsagents.com/blog/strands-box-linux-sandbox/)

我们很想听听你做出了什么。欢迎在 Strands Box 的 GitHub 仓库中反馈，或[加入我们的 Discord](https://discord.com/invite/strands)。

## 关于作者

- Brent Rabowsky
- Mahesh Cherukumilli
- Abhilash Panigrahi
- Varun Gunda
- Rui Cardoso
