---
vendor: together_ai
title: Together AI 增加了对 GPU 集群的原生 SkyPilot 支持
original_title: Together AI adds native SkyPilot support for GPU Clusters
url: https://www.together.ai/blog/skypilot-gpu-clusters
date: 2026-12-21
lang: zh
captured: 2026-12-23
extractor: readability-v1
translator: agent
status: translated
body_sha: 8b24d1fab890
---

GPU 集群

发布于 2026 年 12 月 21 日

# Together AI 增加了对 GPU 集群的原生 SkyPilot 支持

只需一条命令，即可将 Together GPU 集群接入 SkyPilot，并在几分钟内完成训练、强化学习、批量推理和模型服务的启动。

- 作者：Vinamra Jain（Together AI）、Romil Bhardwaj（SkyPilot）、Hope Wang（SkyPilot）
- 本文链接：[Together GPU 集群](https://www.together.ai/gpu-clusters)[Together AI：SkyPilot 集成](https://docs.together.ai/docs/skypilot-on-gpu-clusters)[SkyPilot：Together AI 安装指南](https://docs.skypilot.ai/en/latest/getting-started/installation.html#together-ai)[SkyPilot：示例库](https://docs.skypilot.ai/en/latest/examples/index.html)

摘要

- **一条命令完成连接。** Together CLI 通过一条命令写入集群的 kubeconfig 上下文，SkyPilot 便可在该集群上调度 Pod。
- **一行配置启用 InfiniBand。** 在 SkyPilot 任务中设置 network_tier: best，即可为多节点作业提供 InfiniBand 设备及相应的 NCCL 设置。
- **gpt-oss 微调方案。** SkyPilot 的四种方案可直接在 Together 集群上运行，涵盖双 H100 上的 LoRA 微调到四个配备 8×H200 的节点上的全量微调。
- **使用 SkyPilot Pools 进行批量推理。** 资源池保持工作节点就绪，预先安装所需库并下载模型，然后从队列分发作业。

我们很高兴地宣布，Together GPU 集群现已原生支持 [SkyPilot](https://skypilot.ai/)。前沿 AI 团队现在只需一条命令，就能将 Together 集群接入 SkyPilot，并在数分钟内在其上运行训练、强化学习、批量推理与模型服务。

[SkyPilot](https://skypilot.ai/) 是一个 AI 平台，将分散的计算资源整合为统一资源池，并提供高级调度、可观测性与治理能力。顶尖 AI 团队利用它管理训练和推理服务基础设施，部署规模已超过 10,000 块 GPU。

Together AI 是一个 AI 原生云平台：由 FlashAttention 和 Together Kernel Collection 背后的研究团队打造，为推理、模型定制和预训练提供全栈服务。Together GPU 集群提供托管式和自助式前沿 GPU 算力，支持从 NVIDIA H100 到 B300 的 GPU、InfiniBand、托管 Kubernetes 或 Slurm，以及规模为 8 至 4,000 多块 GPU 的按需、预留或可抢占算力。

Together AI 与 SkyPilot 为前沿 AI 团队提供可在几分钟内完成调配的 GPU 算力，并允许团队通过一个界面运行其使用的所有集群与云平台中的算力。

## 为什么选择 SkyPilot + Together AI

AI 团队会在所有能够获得算力的地方获取资源：跨越超大规模云服务商及新兴云平台的多个集群，每个集群都有自己的配置。研究人员将时间耗费在逐个配置集群上，预留的 GPU 也在作业间隙处于闲置状态。

### 为什么 SkyPilot 用户在 Together AI 上运行任务

Together GPU 集群可通过控制台、CLI、API 或 Terraform 自助使用，并为 SkyPilot 工作负载提供以下能力：

- **经过验证的前沿 GPU。** 每个节点均在集群交付前通过验收测试，因此 SkyPilot 的首个作业即可在经过验证的硬件上运行。Together GPU 集群提供 NVIDIA H100 至 B300 GPU、InfiniBand 和共享存储。持续的健康检查可发现故障节点，自动节点修复机制会修复或更换这些节点，保障持续数天的训练顺利进行。
- **托管式编排与附加组件。** 每个集群均配备托管 Kubernetes 或 Slurm，预装 GPU 与 InfiniBand 驱动程序。你可以按需启用附加组件，包括自动扩缩容、用于模型服务端点的 Ingress、用于缓存模型和数据集的 Together Storage Accelerator（TSA）、提供可观测性的内置 Grafana 仪表盘，以及通过身份提供商进行 OIDC 登录。
- **单个集群内的灵活算力。** 可在同一个集群内混用标准节点和可抢占节点（可抢占节点享受 50% 折扣），也可预留最长 90 天的算力，以较低价格支持稳定运行的工作负载。

### 为什么 Together AI 客户使用 SkyPilot

- **更高的 GPU 利用率。** 团队配额、排队及优先级机制可保持预留 GPU 的利用率，自动停止功能则把闲置 GPU 交给队列中的下一个作业。你还可以在多个团队之间及训练、推理之间共享同一集群。参数搜索、评估和批量推理等可容忍中断的作业，可在 Together 的可抢占节点上以标准价格的一半运行，关键工作则保留在标准节点上。
- **更快获得实际价值，无需学习 Kubernetes 或 Slurm。** 新 Together 集群完成调配后几分钟即可运行首个作业。同一份 SkyPilot YAML 可从单块 GPU 扩展至多节点 InfiniBand 训练，而无需编写 Kubernetes 清单。
- **一个平台管理全部算力。** 在多个地区拥有 Together 集群的团队可以将其作为统一资源池使用。SkyPilot 将每个作业发送到拥有空闲 GPU 的集群，当某个地区的资源用满时，会切换至其他地区。Together 集群也可以与组织拥有的所有其他集群和云平台一起通过统一界面管理。SkyPilot 采用 BYOC（自带云）模式：工作负载、代码和数据均保留在自己的集群中。

## 工作原理

SkyPilot 通过 kubeconfig 上下文接入 Together GPU 集群。Together CLI 将该上下文写入 `~/.kube/config`，SkyPilot 即可在此上下文对应的集群上调度 Pod。

```
uv pip install "skypilot[kubernetes]"
tg clusters get-credentials [CLUSTER_ID] --set-default-context
sky check k8s
```

此后，任务的 `infra` 字段决定其运行位置：`k8s` 使用当前的 kubeconfig 上下文，`k8s/my-together-context` 则固定使用某个特定集群。切换服务提供商时，任务的其他部分无需修改，因此[示例库](https://docs.skypilot.ai/en/latest/examples/index.html)可以跨服务提供商移植。已在其他环境中使用 SkyPilot 的团队，可以在不修改工作负载的情况下将其迁移至 Together。

### 示例 1：一行配置启用 InfiniBand

Together 集群已为 Kubernetes 配置好 InfiniBand：预装 NVIDIA 网络 Operator 与 RDMA 设备插件，并在交付集群前验证网络。SkyPilot 通过其在各个服务提供商上通用的字段提供 InfiniBand 支持：

```
resources:
  accelerators: H100:8
  image_id: docker:nvcr.io/nvidia/pytorch:24.07-py3
  network_tier: best

num_nodes: 2
```

‍`network_tier: best` 会向每个服务提供商请求其高性能网络。在 Together 上，这意味着使用 InfiniBand 设备及相应的 NCCL 设置，因此同一个任务文件可在任意集群上获得合适的网络配置。完整示例见[在 Together AI 上使用 SkyPilot 启用 InfiniBand](https://docs.skypilot.ai/en/latest/examples/performance/together_infiniband.html)。

```
sky launch -c infiniband nccl_network_tier.yaml
```

在两个各配备 8×H100 的节点上运行 NCCL all-reduce（截至 2026 年 12 月 17 日）：

| 大小 (B) | 时间 (us) | algbw (GB/s) | busbw (GB/s) |
| --- | --- | --- | --- |
| 536870912 | 2407.5 | 222.99 | 418.12 |
| 1073741824 | 4524.3 | 237.33 | 444.99 |
| 2147483648 | 8787.5 | 244.38 | 458.21 |
| 4294967296 | 17327 | 247.88 | 464.77 |
| 8589934592 | 34462 | 249.26 | 467.36 |

平均总线带宽为 451 GB/s。示例还包含 `nccl_no_ib.yaml`，可在以太网上运行同一测试以供对比。

### 示例 2：微调 gpt-oss

[gpt-oss 微调方案](https://docs.skypilot.ai/en/latest/examples/training/gpt-oss-finetuning.html)可直接在 Together 集群上运行：

```
git clone https://github.com/skypilot-org/skypilot.git
cd skypilot/llm/gpt-oss-finetuning
```

最小配置是在两块 H100 上对 gpt-oss-20b 进行 LoRA 微调：

```
sky launch -c gpt-oss-20b-lora gpt-oss-20b-lora.yaml --infra k8s
```

同一目录中的方案还可扩展至在四个各配备 8×H200 的节点上对 gpt-oss-120b 进行全量微调：

```
sky launch -c gpt-oss-120b-sft gpt-oss-120b-sft.yaml --infra k8s
```

该方案提供四种配置：

- `gpt-oss-20b-lora.yaml`（1 个节点，2× H100）
- `gpt-oss-20b-sft.yaml`（1 个节点，8× H100）
- `gpt-oss-120b-lora.yaml`（1 个节点，8× H100）
- `gpt-oss-120b-sft.yaml`（4 个节点，8× H200）

这些方案会在每个节点上从 Hugging Face 下载权重。在 Together GPU 集群上，Together Storage Accelerator（TSA）可以在集群内部缓存模型下载内容，以便重复下载时无需再访问 Hugging Face。有关配置方法，请参阅 [TSA 文档](https://docs.together.ai/docs/storage-accelerator)。

每种方案均将检查点写入 `/checkpoints` 并可从该路径恢复训练。若要在集群关闭后保留检查点，请按照 [SkyPilot 卷文档](https://docs.skypilot.ai/en/latest/reference/volumes.html)的说明，在该路径挂载存储桶或 Together 共享卷。

通过 `sky status` 和 `sky logs <cluster-name>` 监控运行情况，通过 `sky down <cluster-name>` 释放 GPU。

### 示例 3：使用 SkyPilot Pools 进行批量推理

离线推理、评估和数据处理等批量作业通常需要花费与计算本身相当的时间进行环境准备。[SkyPilot Pool](https://docs.skypilot.ai/en/latest/examples/pools.html) 让一组工作节点保持就绪，预装所需库并下载模型，然后从队列为它们分发作业。无需构建容器镜像，也无需为每个作业重复初始化。

[此示例](https://github.com/skypilot-org/skypilot/tree/master/examples/pools_batch_inference)通过 vLLM 上的 gpt-oss-20b 对 IMDB 电影评论进行分类。创建一个包含两个 H100 工作节点的资源池：

```
cd skypilot/examples/pools_batch_inference
sky jobs pool apply -p text-classify pool.yaml
```

然后将数据集划分为 10 个作业。SkyPilot 在已预热的工作节点上同时运行两个作业，并将其余作业排入队列：

```
sky jobs launch -p text-classify --num-jobs 10 classify.yaml
sky jobs queue
```

请注意，该示例默认将结果保存至云存储桶。若希望将结果保留在工作节点上，请遵循 README 中的“no bucket”步骤。相同的资源池定义可在其他任何集群上运行，`sky jobs queue` 会统一显示所有集群中的作业。在 Together GPU 集群上，Together Storage Accelerator（TSA）可在集群内缓存模型下载内容，因此新的工作节点无需再次从 Hugging Face 下载。

使用 `sky jobs pool down text-classify` 释放 GPU。

## 几分钟内开始使用

对于管理大规模 GPU 集群的团队，[SkyPilot Platform](https://skypilot.ai/platform) 提供托管式控制平面，支持团队及配额管理、SSO、RBAC 和高可用性。

## 文档

- [Together AI：SkyPilot 集成](https://docs.together.ai/docs/skypilot-on-gpu-clusters)
- [SkyPilot：Together AI 安装指南](https://docs.skypilot.ai/en/latest/getting-started/installation.html#together-ai)
- [SkyPilot：示例库](https://docs.skypilot.ai/en/latest/examples/index.html)

Together GPU 集群

在 Together GPU 集群上运行 SkyPilot

只需一条命令，即可将集群接入 SkyPilot，并在其上运行训练、强化学习、批量推理与模型服务。

探索 GPU 集群

## 相关文章
