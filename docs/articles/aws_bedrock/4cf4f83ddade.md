---
vendor: aws_bedrock
title: 用 AWS Batch 和 Amazon Bedrock 扩展现有的 agent CLI
original_title: Scale your existing agent CLI with AWS Batch and Amazon Bedrock
url: https://aws.amazon.com/blogs/machine-learning/scale-your-existing-agent-cli-with-aws-batch-and-amazon-bedrock
date: 2026-12-07
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: d09e61996989
---

# 用 AWS Batch 和 Amazon Bedrock 扩展现有的 agent CLI

你构建了一个 agent CLI，而且它确实能跑通。它可能是一个 Claude Code 插件、一份 Kiro CLI 配置，也可能是你自己在 Strands Agents 这类框架上一点一点拼出来的 agent。你调好了 prompt，定义好了工具，并且在单个工作项上验证了输出结果，看起来一切都很顺。

接下来，你需要让它无人值守地跑过数千个工作项。在这样一个规模上，任何一个格式错误的输入，都不能把整轮运行搞垮。你需要知道的是每一个工作项各自花了多少钱，而不是整批一共花了多少钱。而且，如果运行到一半失败了，你还需要能够把整轮运行重新提交一次，同时不为那些已经成功完成的工作项再付一次钱。

大多数团队满足这项要求的方式，是把 agent 重建为一套由服务调用编排起来的分布式系统；而这实际上等于要把他们本来已经拥有的那份正确性，从头再挣一遍。其实还有一条更便宜的路：把现有的 agent 原样打包成一个容器镜像，在 AWS Batch 搭配 AWS Fargate 上为每一个工作项运行一个容器，并用 Amazon Bedrock 提供模型访问。agent 本身完全不用改动。它从本地文件里读取输入，把输出写到本地文件里，和它在你笔记本电脑上运行时一模一样，而周围这一套架构负责提供规模、隔离和计量。

把 agent 包一层，而不是把它重写一遍，能给你带来四个方面的特性：

- **不用重写，也不用重新挣一遍正确性。** agent 依然自己决定动作序列。你既不必把它的控制流重新实现成一台状态机，也不必之后再花时间去调试两者之间的差异。
- **每一个工作项都有可比的成本估算。** 一次调用对应一个工作项，因此这次调用上报的用量，就是该工作项的用量。CLI 是在本地根据 token 数算出这个成本数字的，而不是从你的账单里读出来的，所以它给出的只是一个用于比较的估算值，而不是一张发票。即便如此，这也已经足以把「选哪个模型」这件事，从一次拍板变成一次测量。
- **故障隔离，以及廉价的幂等性。** 一个格式错误的输入、一次意料之外的模型响应，或者一次内存耗尽的状况，都只会影响一个工作项。既没有共享进程会崩溃，也没有写到一半的批处理状态需要核对。由于每一个 worker 在开始干活之前，都会先查一次 ledger 里的终态，你可以把一次失败的运行整轮重新提交。
- **没有 API key，也没有互联网出口。** 容器通过它的 AWS Identity and Access Management (IAM) task role 向 Amazon Bedrock 认证，并且运行在一个没有通往公网路由的私有子网里。没有任何东西需要轮换，也没有任何东西会泄露出去。

本文会展示如何构建这一层包装，以及在第一版里应该埋下哪些观测点。这个模式适用于这样一类 agent CLI：它能够以非交互方式运行，能够从环境里完成认证，并且能够输出机器可读的结果。

## 为什么 AWS Batch 适合批量的 agentic 工作

这个负载有三个特性，共同决定了计算选型：每一个工作项都要跑上几分钟，其间经过许多次顺序的模型调用；它需要多轮的工具使用；而且 agent 本身已经存在了。

**AWS Batch** 是本文使用的计算层。你不必重建 agent，而是把它包起来：为每一个工作项提交一个 job，或者提交一个按工作项数量设定规模的 array job，每一个 job 都运行在自己的 AWS Fargate task 上，拥有自己的重试策略、超时时间，以及 vCPU 和内存配额。既没有集群需要管理，也没有调度器需要编写。

## 方案总览

这个方案把你现有的 agent CLI 包进一个容器里，并且为每一个工作项运行该容器的一个实例，因此 agent 本身不需要任何改动。AWS Batch 负责提供队列和并行度，Amazon Bedrock 负责提供模型访问，而一张 ledger 表把每一个工作项的结果、用量和成本都记录下来。

每一个工作项都会流经 10 个步骤，顺序如下。

1. 一个工作项被上传到某个 Amazon Simple Storage Service (Amazon S3) 输入前缀。
2. 一个 job 被提交到 AWS Batch job queue，可以单独提交，也可以作为按工作项数量设定规模的 array job 提交。
3. AWS Batch 为这个工作项启动一个 AWS Fargate task。
4. 这个 task 运行在一个没有公网 IP 地址的私有子网里。
5. 容器镜像从 Amazon Elastic Container Registry (Amazon ECR) 拉取下来。
6. worker 在 Amazon DynamoDB ledger 里检查这个工作项是否已经有终态：如果发现已经有终态，就提前退出；否则记录下处理已经开始。
7. agent CLI 以非交互方式运行，并在 Amazon Bedrock 上调用模型，由这个 task 的 IAM role 授权。
8. 结果被写入某个 S3 输出前缀。
9. 这个工作项的状态、耗时、token 用量和成本被写入 ledger。
10. 日志和指标被流式写入 Amazon CloudWatch。

发往 Amazon S3 和 DynamoDB 的流量走 gateway 类型的 VPC endpoint，发往 Amazon Bedrock、Amazon ECR 和 Amazon CloudWatch Logs 的流量走 interface 类型的 VPC endpoint。只声明隔离子网，这样就不会创建 internet gateway，并把 NAT gateway 的数量设为零。加密存储桶和表，并且把 task role 的权限收窄到它真正需要的那些前缀和那张表上，别的一概不给。

[![架构图：一个工作项穿过十个编号步骤的路径。客户端或调度器把工作项上传到 Amazon S3 输入前缀（步骤 1），并向 AWS Batch job queue 提交一个 job 或一个 array job（步骤 2）。AWS Batch 为每一个工作项启动一个 AWS Fargate task（步骤 3）。这个 task 运行在一个没有公网 IP 地址的私有隔离子网里（步骤 4），所在 VPC 既没有 internet gateway 也没有 NAT gateway。这个 task 从 Amazon ECR 拉取容器镜像，镜像里装着 agent CLI 及其逻辑（步骤 5）。这个 task 检查 Amazon DynamoDB 中按项记录的 ledger 是否已经有终态，然后记录下处理已经开始（步骤 6），随后 agent CLI 在 Amazon Bedrock 上调用模型，由 IAM task role 授权、不需要任何 API key（步骤 7）。这个 task 把结果写入 Amazon S3 输出前缀（步骤 8），把状态、耗时、token 用量和成本写入 ledger（步骤 9），并把日志和指标流式送入 Amazon CloudWatch（步骤 10）。所有流量都通过 VPC endpoint 离开子网：Amazon S3 和 Amazon DynamoDB 走 gateway endpoint，Amazon Bedrock Runtime、Amazon ECR API、Amazon ECR DKR 和 Amazon CloudWatch Logs 走 interface endpoint。](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/11/25/ML-21652-1.png)](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/11/25/ML-21652-1.png)

图 1：每个工作项一个 AWS Fargate task，图中标出了一个工作项穿过整套架构的 10 个编号步骤

### 为什么每个工作项一个容器

真正决定了其他一切的那个设计选择，是粒度：一个工作项、一次容器调用，而这正是 AWS Batch 使之变得可行的做法。容器启动会为每一个工作项重复一次，这是实实在在的开销，但对于一次持续数分钟的运行来说，它只占总时长的很小一部分；而正是这一点，让引言里那四个特性得以成立。故障隔离、按项归集成本和幂等性，统统来自「一次调用对应一个工作项」这个一一对应的关系。并行度因此变成了提交层面而不是代码层面的事情：想让规模铺得更宽，就多提交一些 job，而计算环境的最大 vCPU 设置会限制同时运行的 vCPU 数量，所以并发度就是这个数字除以每个 job 的 vCPU 数；它限制住的是峰值每小时的消耗，而不是整轮运行的总成本。

worker 在开始干活之前会先检查一次终态，因此你可以把一个失败的批次完整地重新提交一遍，而不会重复工作，也不会重复花钱。不过，如果你想真正重跑某个工作项，就必须同时清掉它的 ledger 行和它的输出对象，否则 worker 会正确地跳过它。

## 方案逐步讲解

接下来的逐步讲解会分七步构建这个模式：把 agent 打包成镜像、让它指向 Amazon Bedrock、以非交互方式运行它、让失败显形、把每一个工作项记进 ledger、提交一个 job，以及从实测结果中挑出模型。我们先从前置条件开始。

### 前提条件

- 一个 AWS 账户，具备创建 Amazon Virtual Private Cloud (Amazon VPC)、Amazon S3、Amazon DynamoDB、Amazon ECR、AWS Batch、AWS IAM 和 Amazon CloudWatch 资源的权限。
- 在你所在的 Region 中调用目标模型的权限。大多数 Amazon Bedrock 基础模型的访问默认已经启用，账户内的首次调用会自动发起订阅，而这需要调用主体具备 AWS Marketplace 权限。部分 Anthropic 模型还需要一次性提交用例，每个账户一次，或者在组织管理账户上做一次。请在运行整个机群之前完成这项开通工作，这样 task role 除了调用权限之外就不需要别的了。基础模型的可用性仍然因 Region 而异，因此请确认你打算使用的模型在你部署的 Region 中确有提供。当前的矩阵见 [model support by AWS Region in Amazon Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)。当前的模型访问行为见 [Simplified model access in Amazon Bedrock](https://aws.amazon.com/blogs/security/simplified-amazon-bedrock-model-access/)。
- AWS Cloud Development Kit (AWS CDK) v2，以及一台装有 `Node.js` 并运行着 Docker daemon 的构建主机。AWS CDK 会在本地构建容器镜像并推送到 Amazon ECR，所以 cdk synth 和 cdk deploy 这两个命令都需要 Docker。如果你自己的机器提供不了这些，[配套仓库](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock) 里覆盖了其他的选择。
- 你的 agent CLI 及其配置，形式要能够被复制进镜像。
- 足够的 AWS Fargate 容量，支撑你打算达到的并发度。Fargate On-Demand 的 vCPU 资源计数配额默认每个 Region 为 6，因此在本文使用的 2 vCPU task 规格下，一个新账户一次只能跑三个工作项。把每个 job 的 vCPU 数乘以你的目标并发度，并在第一次大批量之前申请 Service Quotas 提额。

**注意：** 对于受监管的工作负载，资格是按服务而定的，对 Amazon Bedrock 而言更是按模型而定。涉及受保护健康信息的用途，需要先有 AWS Business Associate Addendum (BAA)。当前的立场见 [AWS HIPAA eligible services reference](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/)。

推理究竟在哪里运行，是 inference profile 的一个属性，如果你承担数据驻留义务，这一点就很要紧。绑定到某个地理区域的 profile 有一份固定的目标 Region 清单，而全局 profile 可以跨商业 Region 路由请求。当驻留要求重要时，就选地理 profile，并通过从你发起调用的每一个 Region 调用 GetInferenceProfile 来确认它的目标清单，而不是去读 profile ID 里的那个前缀，因为一个跨 Region profile 有可能路由到你并没有自行启用的 Region。

### 第 1 步：把 agent 打包成镜像

在构建期就把 agent CLI、它的依赖和它的配置放进镜像里，运行期什么都不安装。这些容器没有通往包仓库的路由，而在构建期解析出来的镜像，能给你字节级一致的 worker，以及一个在结果受到质疑时可以指着它说话的可复现产物。把 CLI 固定到某个具体的版本上，而不是安装当时最新的那一版，否则相隔一周构建出来的两个镜像里，装着的就不是同一个 agent。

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

worker 脚本就是整层包装。它把工作项从 Amazon S3 取到本地路径、检查 ledger、运行 CLI、解析输出、上传结果，并记录下最终结果。agent 看到的只是一个本地文件，这正是它完全不需要修改的原因。

### 第 2 步：让 agent 指向 Amazon Bedrock

对 Claude Code CLI 来说，只要一个环境变量，就能把模型访问从公共 API endpoint 切换到 Amazon Bedrock：

```
CLAUDE_CODE_USE_BEDROCK=1
AWS_REGION=<your-region>
ANTHROPIC_MODEL=<bedrock-inference-profile-id>
CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
```

凭证通过默认的 AWS SDK 凭证链传入，由 Batch job 的 IAM task role 提供。API key 既不存放在镜像里，也不存放在环境变量里，更不存放在 AWS Secrets Manager 里，因为这套配置根本不用它。IAM task role 很适合批处理机群：凭证是短期的，没有任何东西需要轮换或者泄露，访问权限与 task 的其余部分遵循同一套策略。在较新的 CLI 版本中 AWS_REGION 是可选的，它们会回退到当前 profile 的 Region，但容器里并没有 profile。第四个变量关掉 CLI 的非必要网络调用：自动更新、遥测、错误上报，以及它对更新版本的检查。在一个没有通往互联网路由的子网里，这些调用每一个都会先尝试再失败，既在每次容器启动时浪费启动时间，又让日志里塞满与你工作无关的错误。

把模型固定到某个具体的版本上，而不是用别名。别名会解析成 CLI 为 Amazon Bedrock 内置的默认值，而这个默认值会随版本变化。因此，一个没有固定主模型的部署，可能会跑在你本想用的更强或者更弱的模型上，并按那个模型的费率计费。当前的默认值以及控制它们的变量见 [Claude Code Amazon Bedrock 文档](https://code.claude.com/docs/en/amazon-bedrock)。在数千个工作项上，一次非本意的档位变化就是一次代价高昂的意外，而未固定版本的机群会让结果无法复现。

task role 需要三个 Amazon Bedrock 动作：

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

注意这些资源 ARN 里的通配 Region。跨 Region inference profile 可以把请求路由到你调用时所用的 Region 之外，因此把 ARN 钉死在一个 Region 上，就会产生间歇性的 access-denied 错误；而这类错误特别难诊断，因为大多数请求其实都是成功的。bedrock:GetInferenceProfile 动作让 CLI 能够把一个 profile 解析到它背后的基础模型。没有它，CLI 会用另一种请求形态重试一次，这虽然能生效，但每个模型会多出一个来回。你可能还会在 agent CLI 的示例策略里看到 bedrock:ListInferenceProfiles，这里是有意省略的。该动作的授权对象是所有资源，因此授予它需要单独一条带通配资源的 statement。这个模式并不需要它：整套 stack 是在该动作被拒绝的情况下部署并运行的，工作项正常完成。优先使用更窄的策略，并用 IAM policy simulator 核对你自己的策略，它会为每一个动作返回一个判定，而不是让你从一次失败的运行里反推。

在构建镜像之前，把 agent 的工具清单与环境对一遍。这个 VPC 没有通往公网的路由，所以请确认清单里没有任何一个工具需要公网。

每一个工作项对模型来说都是不可信输入。在 agent 对它动手之前，用 Amazon Bedrock Guardrails 过滤每一个工作项里的 prompt 攻击和有害内容，并在 worker 记录 `SUCCESS` 之前检查模型输出。guardrail 的配置独立于计算层，因此加上它改变的是模型调用，而不是 job definition 或者 ledger。

### 第 3 步：以非交互方式运行 CLI

以 print 模式运行 agent，并要求结构化输出，这样用量和成本就是以数据形式回来的，而不是你必须解析的散文：

```
claude -p "${PROMPT}" \
    --plugin-dir /opt/agent-logic \
    --permission-mode acceptEdits \
    --output-format stream-json \
    --verbose > "$RAW_OUTPUT" 2> "$STDERR_LOG"
```

`--output-format stream-json` 要求 print 模式，而且这个流里包含一个终态结果事件，携带 token 数和本次运行的总成本。把 stdout 和 stderr 重定向到不同的文件，否则诊断输出会与 JSON 流交织在一起，把它弄坏。

权限模式是最容易让一次批处理运行卡住的设置，而正确的取值取决于你的 agent 做什么。acceptEdits 模式会自动批准文件编辑和一小串文件系统命令，但不批准任意 shell 或者网络调用。这正好覆盖了本例中的 agent——它读一个输入文件、写一个结果，别的什么都不需要，这也是示例这样设置的原因。在依赖它之前，先用这条边界核对你自己的 agent。如果它会跑 shell 命令或者访问网络，要么留在 acceptEdits 并加上一份显式的 allowed-tools 清单，要么改用 dontAsk，文档里说明它用于定时任务。要在第一次大批量之前把这件事定下来的原因是：搞错了是安静而不是响亮——在 print 模式下，没有人来回答权限提示，而被阻止的调用并不会让运行失败。CLI 会在没有那个工具的情况下继续，工作项会以「活儿没干」的状态完成。

要确认你的 agent 逻辑真的加载了，而不是假设它加载了。在 prompt 里点你自己的命令，在 print 模式下确实会生效，但前提是持有它的 plugin 已经加载，而 manifest 校验失败的 plugin 不会加载。没有任何东西会宣告这件事：运行以 0 退出，不报错，花掉真金白银的 token，然后用模型的通用知识而不是你的 agent 逻辑来回答 prompt。在一次测试里，它返回了一段自信的散文式摘要，而约定要求的是一个裸 JSON 对象，这种结果包装层根本没有办法与真实结果区分开。在镜像构建期校验 plugin manifest，这样打包失误只会让一次构建失败，而不是让整轮运行里的每一个工作项都失败；至于构建检查看不到的那些情况，就保留第 7 步里对输出形态的断言。

由于模型是由 job definition 上的环境变量选择的，换模型不需要重建镜像。注册一个新的 job definition 修订版，或者在提交时传入 container override 即可。

一个能够非交互运行、能够从环境里的 AWS 凭证链认证、并且能够输出机器可读结果的 CLI，就适合这个模式；而基于使用 AWS SDK 的框架构建的 agent，比如 Strands Agents，三样全都继承下来。一个只能对着厂商自己的 endpoint 认证的 CLI 仍然能在容器里跑，但它放弃了让这套架构值得构建的两个特性：没有 API key，以及没有互联网出口。

### 第 4 步：让失败显形

一个卡在非终态的工作项，比一个失败的工作项更糟。如果错误处理程序本身失败了，这个工作项会无限期停留在 `PROCESSING` 里，与正在进行的工作完全无法区分。没有任何告警，批次看起来是健康的，直到有人去数输出才发现。所以，要用真正的 JSON 序列化器来构建错误载荷，而不是字符串拼接，因为模型输出和堆栈跟踪里有引号和换行，会产生格式错误的 JSON 和一次失败的状态写入；并且要守住每一条失败路径，确保最终能够到达终态。记录一个工作项失败了，比记录它为什么失败更重要。

更难的情况，是那种报告成功却没有干活的运行。一个以 0 退出、上传了结果、写了 `SUCCESS` 行的容器，在队列层面与真实结果无法区分，所以你要决定自己要求什么样的工作证据，并强制执行它。上报的用量是最便宜的这种信号：零次模型调用意味着，输出里的东西无论退出码怎么说，都不是模型给的。让这类工作项失败，而不是记一条警告。在上千个工作项的规模上，一条把状态留在 `SUCCESS` 的警告，就是没人会去看的一行。

为限流这类瞬时状况加上带上限的指数退避重试与抖动，并且不要重试确定性的失败。许多并发容器共享你账户的 Amazon Bedrock 吞吐，所以在第一次大批量之前，把 tokens-per-minute 配额与你打算的并发度对一遍，并把计算环境的最大 vCPU 设成目标并发度乘以每个 job 的 vCPU 数，以此来把它压在那里。还要给 worker 自己围绕模型调用设一个更短的超时，因为一个被 AWS Batch 因超过 attemptDurationSeconds 而终止的 job，无论重试策略允许多少次都不会被重试。在 worker 自己的超时之下，一个卡住的调用会按 worker 的条件失败，并保持可重试。也要捕获 SIGTERM：AWS Batch 会在 SIGKILL 之前 30 秒发出它，这足够用来写一条终态行，而不是把工作项留在 `PROCESSING` 状态里。

### 第 5 步：把每个工作项记进 ledger

在你第一个能跑通的版本里，就加上 ledger。之后关于成本、吞吐和可靠性的每一个问题，都依赖只有在 job 运行时才能收集到的数据，而事后补装意味着要重跑批次才能拿到可比的数字。每个工作项一行，以 item ID 为键：

| **字段** | **用途** |
| --- | --- |
| `item_id`（分区键） | 幂等性与查询 |
| `processing_status` | `PROCESSING`、`SUCCESS` 或 `ERROR` |
| `start_timestamp`、`end_timestamp`、`duration_seconds` | 吞吐与延迟 |
| `cost_usd` | 该工作项的估算成本，由 CLI 上报 |
| `input_tokens`、`output_tokens` | 用量拆分 |
| `cache_creation_tokens`、`cache_read_tokens` | prompt cache 行为 |
| `num_turns` | 该工作项运行中的模型调用次数 |
| `model_used` | 产出该结果的是哪个模型版本 |
| `error_message` | 失败原因 |
| `output_location` | 结果写入的位置 |

显式地记录 `model_used`。没有它，你就无法确立某个结果是由哪个模型版本产出的，而这个问题确实会被人问到。

在把成本报表建在用量采集之上以前，先确认你的用量采集是完整的。在这个模式的一次小规模测试中，ledger 为一个工作项记录了三次 turn，而 Amazon Bedrock 的 model invocation logging 显示同一次运行大约有 85 次模型调用，token 两列所隐含的成本比该次运行上报的总额低了 20 倍以上。ledger 对它所见的内容并没有记错：它捕获的是顶层的结果信封，而 agent 的子 agent 调用从来没有在那里出现过。把上报的总额视为关于这次运行自身所见内容的权威，把它与你 token 列的总和对比，并对任何实质性的差距进行调查。至于美元金额，你的账单数据才是事实来源：CLI 是在容器内算出成本数字的，而不是读你的账户，所以在向自己团队之外报告任何数字之前，用 AWS Cost Explorer 或者 AWS Cost and Usage Report 核对 ledger。model invocation logging 可以只开启元数据、不记录请求与响应载荷，这样在内容敏感时也能用。

把 cache 列与成本一起读，而不是分开读。一次长时间的 agentic 运行，每一轮都会重读一大段稳定的上下文——指令和工具定义，而 cache 读取按新输入 token 的一小部分计费，因此很大的 cache 读取量代表的是节省。在配套仓库的一次运行中，三份长度相当的文件里，产出 output token 最多的那一项反而是三者中最便宜的，因为成本跟随的是 cache 行为，而不是输出体量。

尽早再为一个约束做设计。如果你以后要处理同一个工作项两次——比如比较两套配置——就用复合键，或者按运行给 item ID 加命名空间。只用 `item_id` 的时候，幂等检查会静默跳过每一次对比运行，把原始结果还给你。

除了 ledger，每一次阶段迁移都输出一行结构化日志：

```
{"timestamp":"...","item_id":"...","stage":"analyze",
 "status":"success","elapsed_seconds":247,"message":"..."}
```

在构建仪表盘之前先定好这些字段名，因为每一条 CloudWatch Logs Insights 查询都依赖它们。有了 ledger 和这些日志行，你就可以按状态统计完成数、按项看成本、看各阶段的耗时，以及按阶段看失败。

### 第 6 步：提交 job 并确认结果

上传一个样本工作项到输入前缀，然后提交：

```
aws batch submit-job \
    --job-name agent-test \
    --job-queue <queue-name> \
    --job-definition <job-definition-name> \
    --container-overrides '{"environment":[{"name":"ITEM_ID","value":"sample-001"}]}' \
    --region <your-region>
```

批量运行时，用 `--array-properties size=N` 提交一个 array job，并让 worker 把它的 array index 对着提交时写下的 manifest 解析，而不是对着输入前缀的实时列表，这样重新提交时，每个 index 映射到的还是它之前跑过的同一个工作项。

打开输出对象，而不是只检查它存在；读 ledger 里的成本和 turn 数，而不是只看状态。绿色的 job 状态只意味着容器以 0 退出，这是关于容器的断言，不是关于工作的断言。然后把同一个 item ID 重新提交一次：第二个 job 应当跳过它，并把这一点说出来。一切正常的时候，这两项检查都不有趣；而当一切不正常时，它们都是找出问题的唯一办法。

有意识地定 task 规格，因为为省钱而配置不足往往会更费钱。在一次小规模测试中，从零点几个 vCPU 加 512 MB 换到 2 vCPU 加 8 GB，把单项运行时间从大约 20 分钟降到大约 4 分钟，总成本随延迟一起下降，因为 Fargate task 计费的时间少得多。把推理过程记在这个数值旁边，以免日后被重新调低。

### 第 7 步：用实测数据选模型

由于每一个工作项的成本都是按项上报而不是只按批上报，模型选择就变成了一次测量，而不是一次拍板。先跑一轮小规模对比。挑三到五个有代表性的工作项，覆盖从易到难，每一个变体都用同一组，并给每个变体各自的 item ID，这样幂等性不会跳过重跑。记录每一项的成本、耗时、token 和 turn 数，检查输出产物而不是相信状态字段，并用 model invocation logging 确认实际跑的到底是哪个模型。

在 agentic 负载里，每 token 单价并不能预测每项成本，因为 turn 数占主导，而 turn 数是某个特定模型应对你这个特定任务的方式所带来的属性。价格表不会告诉你这一点。在你自己的代表性工作项上测。

用两个指标而不是一个来评判这些变体，因为单个状态字段会把「job 跑没跑」与「产物能不能用」混为一谈。一次异常快速且便宜的运行，既可能是高效完成，也可能是放弃了任务，所以要把输出体量和耗时与一个已知良好的基线对比。一个描述工作而不是包含工作结果的产出，无论花了多少钱，都是失败。

## 清理资源

为避免持续计费，用 cdk destroy 删除 stack，然后清空并删除 S3 存储桶、DynamoDB 表、CloudWatch 日志组和仪表盘（如果你保留了它们中的任何一个），并终止构建主机。作为 AWS CDK asset 发布的容器镜像，存放在共享的 bootstrap 仓库里而不是 stack 里，所以 cdk destroy 不会删除它们。请单独删除这些镜像，以及 AWS CDK 自定义资源留下的任何日志组。先确认 VPC interface endpoint 已经不存在，因为无论 job 是否在跑，它们都按每个 endpoint、每个 Availability Zone 逐小时计费。

## 结论

agentic 负载不必是交互式的，扩展它也不必意味着重建它。把现有的 agent CLI 包进容器，在 AWS Batch 搭配 AWS Fargate 上为每一个工作项跑一个容器，你就能得到故障隔离、由提交量控制的并行度，以及每一个工作项的成本估算，同时 Amazon Bedrock 以无 API key、无公网路由的方式提供模型访问。

如果你在评估这个模式，按顺序做三件事。先给按项计量埋点，再谈任何优化；把基础设施成功率与输出质量作为两个独立的指标来跟踪；在你自己的代表性工作项上跑模型对比，而不是从价格表里挑档位。示例代码，包括 AWS CDK stack 和 worker 脚本，都在 [aws-samples 仓库](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock) 里。

## 关于作者

- Yugank Purohit
