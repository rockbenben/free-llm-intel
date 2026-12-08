---
vendor: aws_bedrock
title: 使用 AWS Batch 和 Amazon Bedrock 扩展现有代理 CLI
original_title: Scale your existing agent CLI with AWS Batch and Amazon Bedrock
url: https://aws.amazon.com/blogs/machine-learning/scale-your-existing-agent-cli-with-aws-batch-and-amazon-bedrock
date: 2026-12-07
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: mt
status: translated
body_sha: 1dbe4c2a5b0a
---

# 使用 AWS Batch 和 Amazon Bedrock 扩展现有代理 CLI

您构建了一个代理 CLI，并且它可以工作。也许它是 Claude Code 插件、Kiro CLI 配置或您在 Strands Agents 等框架上组装的代理。您调整了提示、定义了工具并验证了单个工作项的输出。

现在您需要它在无人值守的情况下运行数千个项目。一项格式错误的输入不得导致运行失败。您需要知道每件商品的成本，而不是批次的成本。而且如果运行中途失败，您需要重新提交，而不必为已经成功的项目支付两次费用。

大多数团队通过将代理重建为精心策划的服务调用的分布式系统来满足这一要求，这意味着重新获得他们已经拥有的正确性。有一种成本较低的路径：将代理直接打包到容器映像中，并使用 AWS Fargate 在 AWS Batch 上为每个工作项运行一个容器，并使用 Amazon Bedrock 进行模型访问。代理运行不变。它从本地文件读取输入并将输出写入本地文件，就像在笔记本电脑上一样，周围的架构提供规模、隔离和会计。

包装代理而不是重写它会为您提供四个属性：

- **没有重写，也没有重新获得的正确性。** 代理不断决定自己的行动顺序。您不必将其控制流重新实现为状态机，然后花时间调试两者之间的差异。
- **每个项目的可比成本估算。** 一次调用映射到一个项目，因此调用报告的使用情况就是该项目的使用情况。 CLI 根据令牌计数在本地计算成本数字，而不是从账单中读取成本数字，因此它是用于比较的估计值，而不是发票。将模型选择转变为测量而不是判断就足够了。
- **故障隔离和廉价的幂等性。** 格式错误的输入、意外的模型响应或内存不足的情况都会影响一项。没有共享进程崩溃，也没有部分写入的批处理状态需要协调。由于每个工作人员在开始工作之前都会检查分类帐的终端状态，因此您可以完整地重新提交失败的运行。
- **没有 API 密钥，也没有互联网出口。** 容器通过其 AWS Identity and Access Management (IAM) 任务角色向 Amazon Bedrock 进行身份验证，并且它在私有子网中运行，没有通往公共互联网的路由。没有任何东西可以旋转，也没有任何东西可以泄漏。

这篇文章向您展示了如何构建该包装器以及在第一个版本中检测哪些内容。该模式可以应用于可以非交互式运行、从环境中进行身份验证并发出机器可读输出的代理 CLI。

## 为什么 AWS Batch 适合批量代理工作

该工作负载的三个属性决定了计算选择：每个项目在许多顺序模型调用中运行几分钟，它需要使用多轮工具，并且代理已经存在。

**AWS Batch** 是本文使用的计算层。您无需重新构建代理，而是对其进行包装：为每个项目提交一个作业，或者提交一个根据项目数量调整大小的数组作业，每个作业都在自己的 AWS Fargate 任务上运行，并具有自己的重试、超时以及 vCPU 和内存分配。无需管理集群，也无需编写调度程序。

## 解决方案概述

该解决方案将现有的代理 CLI 包装在一个容器中，并为每个工作项运行该容器的一个实例，因此代理本身不需要更改。 AWS Batch 提供排队和并行性，Amazon Bedrock 提供模型访问，账本表记录每个项目的结果、使用情况和成本。

每个工作项目都经过 10 个步骤。

- 工作项上传到 Amazon Simple Storage Service (Amazon S3) 输入前缀。
- 作业单独提交到 AWS Batch 作业队列或作为大小适合项目计数的数组作业提交到 AWS Batch 作业队列。
- AWS Batch 为该项目启动一项 AWS Fargate 任务。
- 该任务在没有公共 IP 地址的私有子网中运行。
- 容器映像是从 Amazon Elastic Container Registry (Amazon ECR) 中提取的。
- 工作人员检查 Amazon DynamoDB 分类账中该项目的终端状态，如果找到则提前退出，否则记录处理已开始。
- 代理 CLI 以非交互方式运行，并调用 Amazon Bedrock 上的模型（由任务的 IAM 角色授权）。
- 结果写入 S3 输出前缀。
- 项目的状态、持续时间、代币使用情况和成本被写入分类账。
- 日志和指标流式传输至 Amazon CloudWatch。

流向 Amazon S3 和 DynamoDB 的流量使用网关 VPC 终端节点，流向 Amazon Bedrock、Amazon ECR 和 Amazon CloudWatch Logs 的流量使用接口 VPC 终端节点。仅声明隔离子网，以便不创建 Internet 网关，并将 NAT 网关计数设置为零。加密存储桶和表，并将任务角色的范围限制为其所需的前缀和表。

![显示一个工作项通过十个编号步骤的路径的架构图。客户端或调度程序将工作项上传到 Amazon S3 输入前缀（步骤 1），并将作业或数组作业提交到 AWS Batch 作业队列（步骤 2）。 AWS Batch 为每个工作项目启动一个 AWS Fargate 任务（步骤 3）。该任务在没有公共 IP 地址的私有隔离子网中运行（步骤 4），且位于没有 Internet 网关和 NAT 网关的 VPC 内。该任务从 Amazon ECR 中提取其容器映像，其中包含代理 CLI 及其逻辑（步骤 5）。该任务检查 Amazon DynamoDB 每项分类账的终端状态，然后记录处理已开始（步骤 6），代理 CLI 调用 Amazon Bedrock 上的模型，由 IAM 任务角色授权，无需 API 密钥（步骤 7）。该任务将结果写入 Amazon S3 输出前缀（步骤 8），将状态、持续时间、令牌使用情况和成本写入分类帐（步骤 9），并将日志和指标流式传输到 Amazon CloudWatch（步骤 10）。所有流量都通过 VPC 终端节点离开子网：Amazon S3 和 Amazon DynamoDB 的网关终端节点，以及 Amazon Bedrock Runtime、Amazon ECR API、Amazon ECR DKR 和 Amazon CloudWatch Logs 的接口终端节点。](https://d2908q01vomqb2.cloudfront.net/f1f836cb4ea6efb2a0b1b99f41ad8b103eff4b59/2026/11/25/ML-21652-1.png)

图 1：每个工作项目一个 AWS Fargate 任务，以及单个项目在架构中的路径的 10 个编号步骤

### 为什么每个工作项一个容器

决定其他一切的设计决策是粒度：一项、一次容器调用，这正是 AWS Batch 的实用之处。容器启动对每个项目都会重复，持续几分钟的运行的实际开销只占总数的一小部分，这就是介绍中的四个属性成立的原因。故障隔离、每项成本归因和幂等性都遵循调用和项之间的一对一映射。并行性成为提交问题而不是代码问题：要更广泛，提交更多作业，并且计算环境最大 vCPU 设置限制了同时运行的 vCPU，因此并发性是该数字除以每个作业的 vCPU，它限制的是每小时的峰值消耗，而不是运行的总成本。

工作人员在开始工作之前检查终端状态，因此您可以完整地重新提交失败的批次，而无需重复工作或支出。但是，要真正重新处理某个项目，您必须清除其分类帐行及其输出对象，否则工作人员会正确地跳过它。

## 解决方案演练

接下来的演练分七个步骤构建了该模式：将代理打包到图像中，将其指向 Amazon Bedrock，以非交互方式运行它，大声说出失败的声音，将每个项目记录在分类账中，提交作业，并从测量结果中选择模型。从先决条件开始。

### 先决条件

- 有权创建 Amazon Virtual Private Cloud (Amazon VPC)、Amazon S3、Amazon DynamoDB、Amazon ECR、AWS Batch、AWS IAM 和 Amazon CloudWatch 资源的 AWS 账户。
- 在您所在区域调用目标模型的权限。默认情况下启用对大多数 Amazon Bedrock 基础模型的访问，并且账户中的首次调用会自动启动订阅，这需要调用主体的 AWS Marketplace 权限。某些 Anthropic 模型还需要一次性提交用例，每个帐户提交一次或在组织管理帐户提交一次。在运行队列之前完成该启用，因此任务角色除了调用权限之外不需要任何其他东西。基础模型的可用性仍然因区域而异，因此请确认您部署到的区域中提供了您计划使用的模型。有关当前矩阵，请参阅 [Amazon Bedrock 中 AWS 区域支持的型号](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)。有关当前模型访问行为，请参阅 [Amazon Bedrock 中的简化模型访问](https://aws.amazon.com/blogs/security/simplified-amazon-bedrock-model-access/)。
- AWS 云开发工具包 (AWS CDK) v2 和带有 `Node.js` 的构建主机以及正在运行的 Docker 守护程序。 AWS CDK 在本地构建容器镜像并将其推送到 Amazon ECR，因此 cdk Synth 和 cdk 部署都需要 Docker。如果您自己的计算机无法提供这些选项，[配套存储库](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock) 会涵盖这些选项。
- 您的代理 CLI 及其配置，采用可以复制到映像中的形式。
- 有足够的 AWS Fargate 容量来满足您想要的并发量。 Fargate 按需 vCPU 资源计数配额默认为每个区域 6 个，因此在本文使用 2 个 vCPU 任务大小时，新帐户一次运行三个项目。将每个作业的 vCPU 数乘以目标并发数，并在第一个大批量之前请求增加服务配额。

**注意：** 对于受监管的工作负载，资格是特定于服务的，对于 Amazon Bedrock，资格是特定于模型的。涉及受保护健康信息的使用首先需要 AWS 业务伙伴附录 (BAA)。有关当前位置，请参阅 [AWS HIPAA 符合条件的服务参考](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/)。

推理实际运行的位置是推理配置文件的属性，如果您承担数据驻留义务，这一点很重要。与地理位置相关的配置文件具有固定的目标区域列表，而全局配置文件可以跨商业区域进行路由。当居住地很重要时选择一个地理配置文件，并通过从您呼叫的每个区域调用 GetInferenceProfile 来确认其目标列表，而不是读取配置文件 ID 中的前缀，因为跨区域配置文件可以路由到您自己未启用的区域。

### 步骤一：将agent打包成镜像

在构建时将代理 CLI、其依赖项及其配置放入映像中，并在运行时不安装任何内容。这些容器没有通往包注册表的路径，并且在构建时解析的图像为您提供了字节相同的工作人员和可重现的工件，以便在结果受到质疑时指出。将 CLI 固定到特定版本，而不是安装最新版本，或者相隔一周构建的两个映像将不包含相同的代理。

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

工作脚本是整个包装器。它将项目从 Amazon S3 提取到本地路径，检查账本，运行 CLI，解析输出，上传结果并记录结果。代理看到本地文件，这就是它不需要修改的原因。

### 第 2 步：将代理指向 Amazon Bedrock

对于 Claude Code CLI，一个环境变量可将模型访问从公共 API 终端节点切换到 Amazon Bedrock：

```
CLAUDE_CODE_USE_BEDROCK=1
AWS_REGION=<your-region>
ANTHROPIC_MODEL=<bedrock-inference-profile-id>
CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
```

凭证通过默认 AWS 开发工具包凭证链到达，由 Batch 作业的 IAM 任务角色提供。映像、环境变量或 AWS Secrets Manager 中不存储任何 API 密钥，因为此配置不使用 API 密钥。 IAM 任务角色适合批处理队列：凭据是短暂的，没有任何内容可以轮换或泄漏，并且访问遵循与任务的其余部分相同的策略。 AWS_REGION 在最近的 CLI 版本中是可选的，它会回退到活动配置文件的区域，但容器没有配置文件。第四个变量关闭 CLI 的非必要网络调用：自动更新、遥测、错误报告及其对新版本的检查。在没有互联网路由的子网中，每一个尝试都会失败，这会花费每个容器的启动时间，并在日志中填充与您的工作无关的错误。

将模型固定到特定版本而不是别名。别名解析为 Amazon Bedrock 的 CLI 内置默认值，并且该默认值在版本之间会发生变化。因此，不固定主模型的部署可以在比您预期功能更强或更弱的模型上运行，并按该模型的费率计费。有关当前默认值以及控制它们的变量，请参阅 [Claude Code Amazon Bedrock 文档](https://code.claude.com/docs/en/amazon-bedrock)。在数千种物品中，意外的等级变化会带来高昂的代价，而且未固定的车队会导致结果无法重现。

任务角色需要三个 Amazon Bedrock 操作：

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

请注意这些资源 ARN 中的通配符区域。跨区域推理配置文件可以将请求路由到您调用的区域以外的区域，因此区域固定的 ARN 会产生间歇性的访问拒绝错误，这些错误很难诊断，因为大多数请求都会成功。 bedrock:GetInferenceProfile 操作允许 CLI 将配置文件解析为其支持基础模型。如果没有它，CLI 将使用备用请求形状重试一次，这可以工作，但会为每个模型增加一次往返。您还可能会在代理 CLI 的示例策略中看到 bedrock:ListInferenceProfiles，这里特意将其省略。该操作针对所有资源进行授权，因此授予该操作需要使用通配符资源的单独语句。此模式不需要它：堆栈已部署并在操作被拒绝的情况下运行，并且项目正常完成。首选较窄的策略，并根据 IAM 策略模拟器检查您自己的策略，该模拟器会返回每个操作的决策，而不是让您从失败的运行中推断出一个决策。

在构建映像之前，根据环境检查代理的工具列表。此 VPC 没有通往公共互联网的路由，因此请确认列表中没有任何工具需要它。

每个工作项都是模型的不受信任的输入。应用 Amazon Bedrock Guardrails 在代理对其执行操作之前过滤每个工作项目中的提示攻击和有害内容，并在工作人员记录 `SUCCESS` 之前检查模型输出。护栏的配置独立于计算层，因此添加护栏会更改模型调用，而不是作业定义或分类账。

### 步骤 3：以非交互方式运行 CLI

在打印模式下运行代理并要求结构化输出，因此使用情况和成本以数据形式返回，而不是您必须解析的散文：

```
claude -p "${PROMPT}" \
    --plugin-dir /opt/agent-logic \
    --permission-mode acceptEdits \
    --output-format stream-json \
    --verbose > "$RAW_OUTPUT" 2> "$STDERR_LOG"
```

`--output-format stream-json` 需要打印模式，并且流包括携带令牌计数和运行总成本的最终结果事件。将 stdout 和 stderr 重定向到单独的文件，否则诊断输出将与 JSON 流交错并损坏它。

权限模式是最有可能停止批处理运行的设置，正确的值取决于您的代理执行的操作。 AcceptEdits 模式自动批准文件编辑和文件系统命令的简短列表，但不批准任意 shell 或网络调用。这涵盖了本示例中的代理，它读取输入文件并写入结果，不需要其他任何东西，这就是示例设置它的原因。在依赖您自己的代理之前，请先根据该边界检查您自己的代理。如果它运行 shell 命令或到达网络，请保留在 AcceptEdits 上并添加显式允许的工具列表，或使用 dontAsk（已记录用于计划作业）。在第一次大规模运行之前解决这个问题的原因是，出错时是安静的而不是大声的：在打印模式下，没有人回答权限提示，并且阻止的调用不会使运行失败。 CLI 会在没有工具的情况下继续运行，并且项目完成但缺少工作。

验证您的代理逻辑是否确实已加载，而不是假设已加载。在提示中命名您自己的命令之一确实可以在打印模式下工作，但只有在包含该命令的插件已加载后，并且清单验证失败的插件才不会加载。没有任何声明：运行退出为零，报告没有错误，花费真实的代币，并从模型的常识而不是从代理逻辑回答提示。在一个测试中，返回了一份自信的散文摘要，其中合约调用了一个裸 JSON 对象，这是包装器无法区分真实对象的结果。在映像构建期间验证插件清单，以便打包错误导致一次构建失败，而不是运行中的每个项目失败，并在步骤 7 中保留对输出形状的断言，以防构建检查无法看到的情况。

由于模型是通过作业定义上的环境变量选择的，因此更改模型不需要重建映像。注册新的作业定义修订版，或在提交时传递容器覆盖。

可以非交互式运行、从环境 AWS 凭证链进行身份验证并发出机器可读输出的 CLI 适合这种模式，而基于使用 AWS SDK 的框架构建的代理（例如 Strands Agents）继承了这三者。只能针对提供商自己的端点进行身份验证的 CLI 仍将在容器中运行，但它放弃了使该架构值得构建的两个属性：没有 API 密钥，并且没有互联网出口。

### 步骤 4：大声说出失败的声音

陷入非最终状态的项目比失败的项目更糟糕。如果错误处理程序本身失败，则该项目将无限期地保留在 `PROCESSING` 中，与正在进行的工作无法区分。没有任何警报，批次看起来很健康，当有人计算输出时您就会发现。因此，使用真正的 JSON 序列化器而不是字符串插值来构建错误负载，因为模型输出和堆栈跟踪包含引号和换行符，这些引号和换行符会产生格式错误的 JSON 和失败的状态写入，并保护每个失败路径，以便达到最终状态。记录一个项目失败比记录原因更重要。

更困难的情况是在没有完成工作的情况下报告成功的运行。退出为零、上传结果并写入 `SUCCESS` 行的容器与队列级别的真实容器没有区别，因此请确定您需要哪些工作证据并强制执行。报告的使用是此类信号中最便宜的：零模型调用意味着输出中的任何内容都不是来自模型，无论退出代码说什么。使这些项目失败而不是记录警告。留下状态 `SUCCESS` 的警告是没有人阅读一千个项目的行。

针对节流等瞬态条件添加具有指数退避和抖动的有界重试，并且不重试确定性故障。许多并发容器共享您账户的 Amazon Bedrock 吞吐量，因此在第一个大批量之前检查您的每分钟令牌配额与预期并发数，并将计算环境最大 vCPU 数设置为您的目标并发数乘以每个作业的 vCPU 数以保持该值。在模型调用周围也为工作线程提供较短的超时，因为 AWS Batch 因超过 attemptsDurationSeconds 而终止的作业不会重试，无论重试策略允许多少次尝试。在工作人员自己的超时下，挂起的调用会按照工作人员的条件失败并保持可重试。也捕获 SIGTERM：AWS Batch 在 SIGKILL 之前 30 秒发送它，这足以写入终端行而不是将该项目保留在 `PROCESSING` 中。

### 步骤 5：将每个项目记录在分类帐中

在您的第一个工作版本中添加分类帐。以后关于成本、吞吐量和可靠性的每个问题都取决于您只能在作业运行时收集的数据，而改造它意味着重新运行批次以获得可比较的数字。每项一行，由项 ID 键入：

| **领域** | **目的** |
| --- | --- |
| `item_id`（分区键）|幂等性和查找 |
| `processing_status` | `PROCESSING`、`SUCCESS` 或 `ERROR` |
| `start_timestamp`、`end_timestamp`、`duration_seconds` |吞吐量和延迟 |
| `cost_usd` | CLI 报告的此项目的估计成本 |
| `input_tokens`、`output_tokens` |使用情况明细 |
| `cache_creation_tokens`、`cache_read_tokens` |提示缓存行为 |
| `num_turns` |此项目运行中的模型调用 |
| `model_used` |哪个型号版本产生了此结果 |
| `error_message` |故障原因|
| `output_location` |结果写在哪里 |

显式记录 `model_used`。如果没有它，您就无法确定哪个模型版本产生了给定结果，并且确实会提出这个问题。

在构建成本报告之前，请验证您的使用情况捕获是否完整。在对此模式的一个小型测试中，账本记录了一个项目的 3 个回合，而 Amazon Bedrock 模型调用日志显示同一运行的大约 85 个模型调用，并且令牌列暗示成本比报告的运行总数低 20 倍以上。账本所看到的并没有错：它捕获了顶级结果信封，并且代理的子代理调用从未出现在那里。将报告的总数视为运行本身所看到的内容的权威，将其与标记列的总和进行比较，并调查任何实质性差距。就美元而言，您的账单数据才是事实来源：CLI 在容器内计算其成本数字，而不是读取您的账户，因此在您报告自己团队之外的数字之前，请根据 AWS Cost Explorer 或 AWS 成本和使用情况报告对账本进行核对。可以仅使用元数据而不使用请求或响应负载来启用模型调用日志记录，这使得它在内容敏感时可用。

与成本一起读取缓存列，而不是单独读取。长时间的代理运行每次都会重新读取大量稳定的指令和工具定义上下文，并且缓存读取费用仅为新鲜输入令牌的一小部分，因此大量的缓存读取总数意味着节省。在配套存储库的一次运行中，在三个长度相当的文档中，产生最多输出令牌的项目是三个中最便宜的，因为成本跟踪缓存行为而不是输出量。

尽早设计更多的约束。如果您要处理同一项目两次，要比较两个配置，请使用复合键或命名空间来表示每次运行的项目 ID。仅使用 `item_id`，幂等性检查将默默地跳过每次比较运行并返回原始结果。

除了账本之外，每个阶段转换都会发出一个结构化日志行：

```
{"timestamp":"...","item_id":"...","stage":"analyze",
 "status":"success","elapsed_seconds":247,"message":"..."}
```

在构建控制面板之前选择这些字段名称，因为每个 CloudWatch Logs Insights 查询都依赖于它们。有了分类帐和这些日志行，您可以按状态、每项成本、阶段时间和阶段失败来绘制完成情况。

### 第6步：提交作业并确认结果

将示例项目上传到输入前缀，然后提交：

```
aws batch submit-job \
    --job-name agent-test \
    --job-queue <queue-name> \
    --job-definition <job-definition-name> \
    --container-overrides '{"environment":[{"name":"ITEM_ID","value":"sample-001"}]}' \
    --region <your-region>
```

对于批量运行，使用 `--array-properties size=N` 提交数组作业，并让工作程序根据提交时编写的清单（而不是输入前缀的实时列表）解析其数组索引，以便重新提交将每个索引映射到之前运行的同一项目。

打开输出对象而不是检查它是否存在，并读取分类帐的成本和周转计数而不仅仅是其状态。绿色作业状态意味着容器退出为零，这是关于容器而不是关于工作的声明。然后重新提交相同的项目 ID：第二个作业应该跳过它并这么说。当一切正常时，这两种检查都没有意义，而这两种检查都是找出一切正常时的唯一方法。

谨慎调整任务规模，因为为了节省资金而配置不足往往会导致成本更高。在一项小型测试中，从 512 MB 的一小部分 vCPU 迁移到 8 GB 的 2 个 vCPU，将每个项目的运行时间从大约 20 分钟减少到大约 4 分钟，从而降低了总成本和延迟，因为 Fargate 任务的计费时间要少得多。将推理记录在值旁边，这样以后就不会调低。

### 步骤 7：根据经验选择模型

由于每个项目的成本是按项目而不是按批次报告的，因此模型选择成为一种测量而不是判断调用。首先进行一个小比较。选择从易到难的三到五个代表性项目，为每个变体使用相同的集合，并为每个变体提供自己的项目 ID，以便幂等性不会跳过重新运行。记录每个项目的成本、持续时间、令牌和轮数，检查输出工件而不是信任状态字段，并通过模型调用日志记录确认实际运行的模型。

每个代币的价格并不能预测代理工作负载中的每个项目的成本，因为回合数占主导地位，而回合数是给定模型如何处理特定任务的属性。价格表不会告诉你。用你自己的代表性物品来衡量。

根据两个指标而不是一个指标来判断变体，因为单个状态字段将作业是否运行与工件是否可用混为一谈。一次以异常快的速度和低成本完成的运行很可能放弃了该任务，因为它有效地完成了任务，因此将输出大小和持续时间与已知的良好基线进行比较。无论付出什么代价，描述工作而不是包含工作的结果都是失败的。

## 清理资源

为了避免持续产生费用，请使用 cdk destroy 删除堆栈，然后清空并删除 S3 存储桶、DynamoDB 表、CloudWatch 日志组和仪表板（如果您保留了其中任何一个），并终止构建主机。作为 AWS CDK 资产发布的容器映像位于共享引导存储库中而不是堆栈中，因此 cdk destroy 不会删除它们。单独删除这些映像以及 AWS CDK 自定义资源留下的任何日志组。首先确认 VPC 接口终端节点已消失，因为无论作业是否运行，它们都会按可用区的每个终端节点按小时计费。

## 结论

代理工作负载不需要是交互式的，并且扩展工作负载并不需要意味着重建它。将现有代理 CLI 封装在一个容器中，并使用 AWS Fargate 在 AWS Batch 上为每个工作项目运行一个容器，可为您提供故障隔离、通过提交控制的并行性以及每个项目的成本估算，而 Amazon Bedrock 提供模型访问，无需 API 密钥，也无需到公共互联网的路由。

如果您正在评估此模式，请按顺序做三件事。在优化任何内容之前对每个项目进行核算，将基础设施的成功和输出质量作为单独的指标进行跟踪，并对您自己的代表性项目运行模型比较，而不是从价格表中选择一个层。示例代码（包括 AWS CDK 堆栈和工作线程脚本）可在 [aws-samples 存储库](https://github.com/aws-samples/sample-agentic-batch-processing-bedrock) 中获取。

## 关于作者
