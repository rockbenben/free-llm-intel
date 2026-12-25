---
vendor: huggingface
title: 欢迎 Qwen 4：端侧前沿智能
original_title: Welcome Qwen 4: Cutting-edge intelligence on-device
url: https://huggingface.co/blog/qwen4
date: 2026-12-04
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: efacfc99cff1
---

# 欢迎 Qwen 4：端侧前沿智能


Alibaba Qwen 团队的 [**Qwen4-35B-A3B**](https://huggingface.co/Qwen/Qwen4-35B-A3B/) 已在 Hugging Face 发布！

继 Qwen3.8-Flash-Next 中的架构预览之后，**Qwen4-35B-A3B** 将 Qwen 完整的下一代混合架构设计带入生产应用。这是一款原生多模态 Mixture-of-Experts（MoE）模型，拥有**约 35B 主体参数，每个 token 激活约 3.8B 参数**，另有**约 20.5B 的 Per-Layer N-gram Embedding（PLE）参数**（合计约 56B）。它原生支持**文本、图像和视频**输入，具有 **1M token 上下文窗口**，采用 **Apache-2.0** 许可证。

我们与 Qwen 团队合作，让 transformers、llama.cpp、Llama App、vLLM、SGLang、MLX、Inference Providers 和 Inference Endpoints 在发布首日就提供支持。本文将介绍其架构的主要特点、运行方法，以及如何针对自己的任务进行微调。

**要点速览**

- **架构：** 多模态 MoE，拥有 256 个路由专家，约 35B 参数，其中约 3.8B 为激活参数，另有约 20.5B 的逐层 n-gram embedding 参数。
- **模态与上下文：** 原生支持文本、图像和视频输入 → 文本输出，原生上下文窗口为 1M token。
- **Checkpoint：** BF16、FP8、OMLX、GGUF 量化版本。
- **推理：** 为 GGUF 和 OMLX 提供 Multi-Token Prediction（MTP）草稿模型，reasoning_effort 支持可调档位（"xhigh"、"high"、"low"、"off"）。
- **发布首日生态支持：** transformers、llama.cpp / Llama App、vLLM、SGLang、TRL、Inference Providers 和 Inference Endpoints。

## Qwen4 有哪些新变化？

[![Qwen4-35B-A3B 架构，展示文本与视觉输入、sparse attention、门控残差连接和专家路由。"](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-arch.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-arch.png)

Qwen4-35B-A3B 是一款上下文窗口为 1M token 的多模态 Mixture-of-Experts 模型。文本 decoder 将同一组四层结构重复十次。前三层使用 Gated DeltaNet，每读取一个 token 就更新一份固定大小的记忆。第四层使用 Qwen Sparse Attention（QSA），让当前 token 能够回看上下文任意位置的单个 token。为决定关注哪些位置，一个小型 indexer 将 token 按每四个一组划分，并对每组的 key 取平均值。对于每个 query，它最多选择 512 组。随后 attention 层读取这些组内的各个 token，以及最后一个尚未凑满的组中的所有 token。这样最多会选出 2,048 个 token，末尾再额外读取至多三个。

Qwen4-35B-A3B 还改变了信息在层间流动的方式。每个 token 最初都有四份 2,048 维 embedding 副本，它们形成四条 residual stream。在每个 attention 或 MoE block 之前，可学习的 gate 将这些 stream 混合成单个输入。八个被选中的专家与共享专家处理该输入，并产生一个合并输出。随后，每条 stream 都将这同一个输出的缩放副本加到自身状态上。可学习的 gate 会为每条 stream 分别设定缩放系数。
模型中规模最大的部分之一位于第二个 decoder 层。该层拥有一张包含 20.5B 参数的逐层 embedding 表（PLE）。每个 token 只读取 PLE 表中的 16 行。其中八次查表编码最近两个 token，另外八次查表编码最近三个 token（当前 token 及紧邻其前的两个 token）。这一层将这 16 个 embedding 拼接为一个，通过 gate 调节它们对各条 residual stream 的贡献，再用短卷积混入邻近的模式。

模型使用 vision transformer 编码图像和视频。ViT 将图像读入为 16 × 16 的 patch，并把每组 2 × 2 的空间 patch 合并成一个视觉 token，交给文本 decoder。对于视频，processor 每秒采样 2 帧，再将连续采样的帧两两分组。随后，vision transformer 让每个 patch 都能关注该帧对内的所有其他 patch。

## 基准测试结果

Qwen 团队已在 model card 中公布模型基准测试结果。下面我们从不同任务中挑选了社区关注的测试。Qwen4-35B-A3B 在多项基准上的表现远超其规模和级别。例如，它可以媲美大得多的 Qwen 3.8 Flash Next，甚至在某些任务上表现更好。

[!["八项 Frontier List 基准测试，对比 Qwen4-35B-A3B、Qwen3.8-Flash-Next、Qwen3.8-27B 和 Inkling2 Mini。](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen-frontier-list-benchmarks.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen-frontier-list-benchmarks.png)

## 推理支持

Qwen4-35B-A3B 在发布首日即获 transformers、llama.cpp、vLLM、SGLang、Inference Providers 和 Inference Endpoints 支持。

### Transformers

运行模型最快的方式是使用 `any-to-any` pipeline：

```
from transformers import pipeline

pipe = pipeline("image-text-to-text", model="Qwen/Qwen4-35B-A3B", processor="huggingface/Qwen4-35B-A3B-processor", device_map="auto")

messages = [{"role": "user", "content": "Who are you?"}]
outputs = pipe(messages, max_new_tokens=2048, return_full_text=False)
print(outputs[0]["generated_text"])
```

再深入一层，可以使用 auto 类 `AutoModelForMultimodalLM` 和 `AutoProcessor` 加载模型和 processor。你可以直接控制推理投入程度，它接受四个值（`"xhigh"`、`"high"`、`"low"` 或 `"off”`），未提供值时默认为 high。

```
from transformers import AutoModelForMultimodalLM, AutoProcessor

model_id = "Qwen/Qwen4-35B-A3B"

processor = AutoProcessor.from_pretrained("huggingface/Qwen4-35B-A3B-processor")
model = AutoModelForMultimodalLM.from_pretrained(
    model_id,
    device_map="auto"
)

messages = [{"role": "user", "content": "Who are you?"}]
inputs = processor.apply_chat_template(
    messages,
    add_generation_prompt=True,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    reasoning_effort="off", # "xhigh", "high", "low", or "off
).to(model.device)


outputs = model.generate(**inputs, max_new_tokens=512)
print(processor.batch_decode(outputs, skip_special_tokens=True))
```

#### **不同模态的推理**

接下来几节将展示如何针对不同模态进行推理。各节共同的准备步骤是加载模型和 processor。

```
from transformers import AutoModelForMultimodalLM, AutoProcessor

model_id = "Qwen/Qwen4-35B-A3B"

processor = AutoProcessor.from_pretrained("huggingface/Qwen4-35B-A3B-processor")
model = AutoModelForMultimodalLM.from_pretrained(
    model_id,
    device_map="auto"
)
```

**纯文本推理**

```
messages = [
    {"role": "system", "content": "You should only answer with a number."},
    {"role": "user", "content": "What is 17 * 23?"},
]

inputs = processor.apply_chat_template(
    messages,
    add_generation_prompt=True,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    reasoning_effort="off", # "xhigh", "high", "low", or "off
).to(model.device)


outputs = model.generate(**inputs, max_new_tokens=512)
print(processor.batch_decode(outputs, skip_special_tokens=True))
```

**图像与文本**

要对图像与文本进行推理，只需将图像加入消息，再将消息传给 `apply_chat_template`。

```
messages = [
    {
    "role": "user",
    "content": [
        {"type": "image", "image": "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/llama.cpp/pills.jpg"},
        {"type": "text", "text": "Do the components of these drugs interact with each other?"},
    ],
    }
]

inputs = processor.apply_chat_template(
    messages,
    add_generation_prompt=True,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    reasoning_effort="off", 
).to(model.device)

outputs = model.generate(**inputs, max_new_tokens=512)
print(processor.batch_decode(outputs, skip_special_tokens=True))
```

**视频推理**

同样，也可以将视频加入消息，再将消息传给 `apply_chat_template`。请注意，需要安装 `torchcodec` 和 `ffmpeg`。

```
messages = [
    {
        "role": "user",
        "content": [
            {"type": "video", "video": "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/llama.cpp/pf.mp4"},
            {"type": "text", "text": "What is this video about?"},
        ],
    }
]

inputs = processor.apply_chat_template(
    messages,
    add_generation_prompt=True,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    reasoning_effort="off",
).to(model.device)


outputs = model.generate(**inputs, max_new_tokens=512)
print(processor.batch_decode(outputs, skip_special_tokens=True))
```

**工具调用**

我们还可以提供工具，让模型借助工具完成请求。具体做法如下。

```
def get_current_temperature(location: str, unit: str):
    """
    Get the current temperature at a location.

    Args:
        location: The location to get the temperature for, in the format "City, Country"
        unit: The unit to return the temperature in. (choices: ["celsius", "fahrenheit"])
    """
    return 22.0  # A real function would call a weather API here

messages = [{"role": "user", "content": "Hey, what's the temperature in Paris right now?"}]
inputs = processor.apply_chat_template(
    messages,
    tools=[get_current_temperature],
    add_generation_prompt=True,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
    reasoning_effort="off", 
).to(model.device)


outputs = model.generate(**inputs, max_new_tokens=512)
print(processor.batch_decode(outputs, skip_special_tokens=True))
```

### llama.cpp

Qwen4-35B-A3B 在发布首日即获 llama.cpp 和 Llama App 支持。我们在 Hub 上提供了 3 个量化版本，分别是 4-bit 的 `Q4_K_M`、6-bit 的 `Q6_K` 和 8-bit 的 `Q8_0`，可在[这个 GGUF 仓库](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF)中找到。

```
# llama serve  
llama serve -hf ggml-org/Qwen4-35B-A3B-GGUF:Q6_K
```

```
# llama cli  
llama cli -hf ggml-org/Qwen4-35B-A3B-GGUF:Q6_K
```

MTP speculative decoding 开箱即用，只需通过 `--spec-type` 和 `--spec-draft-n-max` 选项启用。我们使用 3 个 draft token 时取得了很好的效果：在 Apple Silicon M5 上运行 Q4 量化版，生成速度提高了 22%。

```
llama serve -hf ggml-org/Qwen4-35B-A3B-GGUF:Q4_K_M --spec-type draft-mtp --spec-draft-n-max 3
```

### MLX

Qwen4-35B-A3B 可通过 oMLX 和 mlx-lm 在 Apple Silicon 上运行。

oMLX 为 QSA 和门控残差使用定制 Metal kernel。它还支持图像输入、MTP，以及将 PLE offload 到 SSD；[oQ 量化版本](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ4e)已针对 oMLX 和 mlx-lm 优化。

mlx-lm 对该语言模型的支持正在进入官方仓库。传入 `--chat-template-config '{"reasoning_effort": "low"}'` 可更改推理投入程度。

```
mlx_lm.generate --model mlx-community/Qwen4-35B-A3B-4bit-text \ 
  --prompt "Explain sparse attention like I am 5" \
  --max-tokens 4096
```

### SGLang 和 vLLM

Qwen4-35B-A3B 可以通过 vLLM 和 SGLang 的专用 `qwen4` 镜像运行。下面的配方在一块 NVIDIA H200 141GB 上运行 BF16 checkpoint，启用 MTP 投机解码（2 个候选 token），并开启工具调用和推理。更多配方请参阅 [vLLM 文档](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B)和 [SGLang 文档](https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen4-35B-A3B)。

#### vLLM

```
docker run --gpus all --shm-size 16g -p 8000:8000 \
    -v ~/.cache/huggingface:/root/.cache/huggingface \
    -e HF_TOKEN \
    vllm/vllm-openai:qwen4 \
    --model Qwen/Qwen4-35B-A3B \
    --trust-remote-code \
    --max-model-len auto \
    --kv-cache-dtype nvfp4 \
    --attention-config.indexer_kv_dtype fp8 \
    --enable-auto-tool-choice \
    --tool-call-parser qwen4 \
    --reasoning-parser qwen4 \
    --speculative-config '{"method": "mtp", "num_speculative_tokens": 2, "index_share_for_mtp_iteration": true}'
```

在我们的基准中，这套配置的单请求生成速度约为每秒 330 token（首 token 延迟约 90 ms），64 个并发请求时服务器持续输出约每秒 2,660 token。

#### SGLang

```
docker run --gpus all --shm-size 16g -p 30000:30000 \
    -v ~/.cache/huggingface:/root/.cache/huggingface \
    -e HF_TOKEN \
    lmsysorg/sglang:qwen4 \
    python3 -m sglang.launch_server \
    --model-path Qwen/Qwen4-35B-A3B \
    --host 0.0.0.0 \
    --port 30000 \
    --trust-remote-code \
    --qsa-indexer-dtype fp8_e4m3 \
    --linear-attn-prefill-backend flashinfer \
    --linear-attn-decode-backend flashinfer \
    --linear-attn-verify-backend triton \
    --mamba-ssm-dtype bfloat16 \
    --tool-call-parser qwen4 \
    --reasoning-parser qwen4 \
    --speculative-algorithm NEXTN \
    --speculative-num-steps 2 \
    --speculative-eagle-topk 1 \
    --speculative-num-draft-tokens 3
```

在我们的基准中，这套配置的单请求生成速度约为每秒 260 token（首 token 延迟约 80 ms），64 个并发请求时服务器持续输出约每秒 2,180 token。

两种服务器均提供 OpenAI 兼容 API，因此可以发送包含文本、图像或视频输入的 Chat Completions 请求，并通过 `chat_template_kwargs` 调整推理投入程度（`xhigh`、`high`、`low` 或 `off`；SGLang 使用 30000 端口）：

```
curl http://localhost:8000/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{
        "model": "Qwen/Qwen4-35B-A3B",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "What do you see in this image?"},
                    {"type": "image_url", "image_url": {"url": "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/transformers/rabbit.png"}}
                ]
            }
        ],
        "max_tokens": 1024,
        "chat_template_kwargs": {"reasoning_effort": "low"}
    }'
```

## **使用 TRL 对 Qwen 4 进行面向网络防御的强化学习**

使用 [Qwen4 harness-adapter 配方](https://huggingface.co/spaces/trl-lib/trl-recipes-qwen4#/harness-adapters/Qwen4-35B-A3B)，可以训练一个对安全告警进行分流研判、并为每项决策引用证据的模型。

### 流水线

我们将使用 TRL 的 [`AsyncGRPOTrainer`](https://huggingface.co/docs/trl/en/async_grpo_trainer)，训练 Qwen4-35B-A3B 标记漏洞并引用代码库中的证据。

[!["告警分流研判训练循环：带有 LoRA 的 Qwen4 采样生成回复，verifier 检查标签和证据，GRPO 更新 adapter。](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-alert-triage-training-pipeline.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-alert-triage-training-pipeline.png)

首先，**向 Qwen4 发送一个案例**，给它一条经过脱敏的告警及其证据记录。例如，在反复登录失败且设备数据不完整的案例中，分析师期望的回复可能是将事件上报，并引用“A17”等事件。

接下来，**对回复进行采样和评分**。vLLM 为同一条告警采样生成多个回复。如果回复的分流研判标签和引用符合分析师的标准，则获得 1 分奖励，否则为 0 分。

然后，**更新 adapter。** TRL 的异步 GRPO trainer 使用每组回复内部的相对奖励来更新 LoRA adapter。

最后，**评估留出的事件。** 向基础模型和已保存的 adapter 提供相同的案例，使用相同的解码设置，比较分流研判标签准确率、引用准确率，以及漏报的上报事件。

### 在 Hugging Face Jobs 上运行流水线

使用双 GPU Job，以及包含 trainer、vLLM 和分流研判 verifier 的 CUDA 镜像。bucket 中有一个脚本，可在一块 GPU 上运行 vLLM，在另一块 GPU 上进行训练。

使用 hf auth login 登录，然后将 `<your-org>` 替换为你具有写入权限的 triage-runs bucket 所在的命名空间。Jobs 会挂载模型和分流研判数据集作为输入，并挂载 bucket 用于存放奖励和 checkpoint。

```
hf jobs run --name qwen4-alert-triage \
  --flavor h200x2 --timeout 3h \
  --secrets HF_TOKEN \
  --volume hf://Qwen/qwen4-35b-a3b:/model \
  --volume hf://datasets/burtenshaw/alert-triage:/triage \
  --volume 'hf://buckets/<your-org>/triage-runs:/outputs' \
  ghcr.io/openenv/qwen4-triage:latest \
  /opt/qwen4/train-triage /model /triage /outputs
```

使用 hf jobs logs `JOB_ID` 跟踪训练，并从 bucket 获取保存的 checkpoint。

### 训练奖励与网络安全评估

每个数据点表示在该日志记录步骤评分的训练 rollout 的平均奖励。verifier 会奖励成功完成任务的结果，并对较少的工具调用给予少量额外奖励。可借助留出的 CyberDefense Bench 测试结果，选择保留哪个 checkpoint。

[!["Qwen4-35B-A3B Pi v3 的平均 rollout 奖励随 optimizer 更新次数的变化，截至第 122 次更新呈略微上升趋势。"](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-pi-v3-rollout-reward.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-pi-v3-rollout-reward.png)

在相同的 12 项留出 CyberDefense Bench 任务中，基础模型通过了 **4/12**，第 50 次更新的 adapter 通过了 **6/12**，第 100 次更新的 adapter 通过了 **3/12**。尽管总体训练奖励呈上升趋势，但在这个样本上，较早的 checkpoint 表现最好。

如果你训练了自己的 adapter，欢迎在 Hub 上分享！

## 演示

我们将 Qwen4-35B-A3B 与 Pi coding agent 结合，并配上一些 skill，看看它在 zero-shot 情况下能做些什么。

所有 html 文件和视频都可以在[这里](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets)找到。

**动画视频**

我们请 Qwen 为自己开发的一款 [speculative decoding 基准测试工具](https://github.com/merveenoyan/specbench/blob/main/README.md)制作介绍视频。它采用了 Google 的前端设计 skill 和 Vercel 的网页动画 skill，制作了下方的介绍视频。

[观看原始视频](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/specbench-vid.mp4)

**幻灯片**

我们只给了 Qwen4-35B-A3B 这样一条提示，让它制作演示文稿：“制作一套教学幻灯片，介绍 llama app 和 llama.cpp 之间的关系，[文档在这里](https://llama.app/docs/introduction)，幻灯片使用与网站相似的品牌风格。”

Qwen 采用了 frontend-slides skill，并进一步询问信息密度与受众。我们让它为开发者制作一套信息密度较高的幻灯片，它便制作出了下方的幻灯片。

[观看原始视频](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/llama-cpp-app.mp4)

**实时场景生成**

我们让 Qwen4-35B-A3B 在不使用任何 skill 的情况下，生成一段以电影镜头般的视角飞越山峦与云海的场景。提示词可在 trace 中找到。

[观看原始视频](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/flight.mp4)

## 云端部署

### AWS SageMaker AI

可以使用 Hugging Face 为 SageMaker 提供的 vLLM 容器（`public.ecr.aws/huggingface/huggingface/hubcap:vllm-qwen4`）在 Amazon SageMaker AI 上部署 Qwen4-35B-A3B，该容器从 `SM_VLLM_*` 环境变量中读取 vLLM 参数。由于 SageMaker AI 仅从私有 Amazon ECR 仓库拉取镜像，需要为 Amazon ECR Public 创建拉取缓存规则（每个区域一次），并在自己的账户中缓存镜像：

```
aws ecr create-pull-through-cache-rule \
    --ecr-repository-prefix ecr-public \
    --upstream-registry-url public.ecr.aws \
    --region us-east-1

aws ecr batch-get-image \
    --repository-name ecr-public/huggingface/huggingface/hubcap \
    --image-ids imageTag=vllm-qwen4 \
    --region us-east-1
```

缓存镜像需要几分钟，并且需要创建 Amazon ECR 仓库和拉取缓存规则的权限。

下面的配方在 `ml.p5.4xlarge` 实例（1 块 NVIDIA H100 80GB）上运行 FP8 checkpoint。由于 LMCache 不支持 Qwen4-35B-A3B 的混合注意力层，因此将其禁用：

```
import json
import os

import boto3

region = "us-east-1"
name = "qwen4-35b-a3b"

sagemaker = boto3.client("sagemaker", region_name=region)
account_id = boto3.client("sts").get_caller_identity()["Account"]

sagemaker.create_model(
    ModelName=name,
    ExecutionRoleArn=os.getenv("SAGEMAKER_ROLE_ARN"),
    PrimaryContainer={
        "Image": f"{account_id}.dkr.ecr.{region}.amazonaws.com/ecr-public/huggingface/huggingface/hubcap:vllm-qwen4",
        "Environment": {
            "HF_ENABLE_LMCACHE": "0",
            "SM_VLLM_MODEL": "Qwen/Qwen4-35B-A3B-FP8",
            "SM_VLLM_TRUST_REMOTE_CODE": "true",
            "SM_VLLM_MAX_MODEL_LEN": "auto",
            "SM_VLLM_KV_CACHE_DTYPE": "nvfp4",
            "SM_VLLM_ENABLE_AUTO_TOOL_CHOICE": "true",
            "SM_VLLM_TOOL_CALL_PARSER": "qwen4",
            "SM_VLLM_REASONING_PARSER": "qwen4",
            "SM_VLLM_SPECULATIVE_CONFIG": json.dumps({"method": "mtp", "num_speculative_tokens": 2, "index_share_for_mtp_iteration": True}),
        },
    },
)

sagemaker.create_endpoint_config(
    EndpointConfigName=name,
    ProductionVariants=[
        {
            "VariantName": "AllTraffic",
            "ModelName": name,
            "InstanceType": "ml.p5.4xlarge",
            "InitialInstanceCount": 1,
            "ContainerStartupHealthCheckTimeoutInSeconds": 1800,
        }
    ],
)

sagemaker.create_endpoint(EndpointName=name, EndpointConfigName=name)
sagemaker.get_waiter("endpoint_in_service").wait(EndpointName=name)
```

### Google Cloud

你可以使用 [Hugging Face 为 Google Cloud 提供的 vLLM 容器](https://github.com/huggingface/gcloud-containers)，在 [Gemini Enterprise Agent Platform](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/open-models/vllm/use-vllm)（原 Vertex AI）上部署 Qwen4-35B-A3B。下面的配方在 `a3-highgpu-2g` 实例（2 块 NVIDIA H100 80GB）上运行上述 vLLM 配置。

```
pip install google-cloud-aiplatform openai --upgrade
```

```
import os

from google.cloud import aiplatform

aiplatform.init(project=os.getenv("PROJECT_ID"), location="us-central1")

model = aiplatform.Model.upload(
    display_name="qwen4-35b-a3b",
    serving_container_image_uri="us-docker.pkg.dev/huggingface-public/containers/vllm:qwen4",
    serving_container_args=[
        "--model=Qwen/Qwen4-35B-A3B",
        "--trust-remote-code",
        "--max-model-len=auto",
        "--kv-cache-dtype=nvfp4",
        "--attention-config.indexer_kv_dtype=fp8",
        "--enable-auto-tool-choice",
        "--tool-call-parser=qwen4",
        "--reasoning-parser=qwen4",
        '--speculative-config={"method": "mtp", "num_speculative_tokens": 2, "index_share_for_mtp_iteration": true}',
        "--tensor-parallel-size=2",
    ],
    serving_container_invoke_route_prefix="/*",
    serving_container_shared_memory_size_mb=192 * 1024,  # weights are downloaded to /dev/shm
    serving_container_deployment_timeout=3600,
)

endpoint = aiplatform.Endpoint.create(display_name="qwen4-35b-a3b", dedicated_endpoint_enabled=True)

model.deploy(
    endpoint=endpoint,
    machine_type="a3-highgpu-2g",
    accelerator_type="NVIDIA_H100_80GB",
    accelerator_count=2,
    deploy_request_timeout=3600,
)
```

部署完成后，向专用端点发送 OpenAI 兼容请求：

```
import google.auth
from google.auth.transport.requests import Request
from openai import OpenAI

credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
credentials.refresh(Request())

client = OpenAI(
    base_url=f"https://{endpoint.dedicated_endpoint_dns}/v1/{endpoint.resource_name}/invoke/v1",
    api_key=credentials.token,
)

response = client.chat.completions.create(
    model="Qwen/Qwen4-35B-A3B",
    messages=[{"role": "user", "content": "Explain sparse attention like I am 5"}],
    extra_body={"chat_template_kwargs": {"reasoning_effort": "low"}},
)
print(response.choices[0].message.content)
```

使用结束后，通过 `endpoint.delete(force=True)` 和 `model.delete()` 删除资源，以停止支付实例费用。

### Microsoft Foundry

[Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) 和 [Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) 都已加入 [Microsoft Foundry](https://ai.azure.com/nextgen) 上的 Hugging Face 合集，因此可以在自己的 Azure 订阅中部署到托管计算资源上，使用 vLLM 和 OpenAI 兼容 API。

你可以在 [Microsoft Foundry](https://ai.azure.com/nextgen)（Discover > Models，按 Hugging Face 筛选）上部署，也可以使用 Azure SDK for Python 或 [`hf azure`](https://github.com/huggingface/hf-azure) CLI 扩展，前提是已有 Microsoft Foundry 资源。下方配方在一块 NVIDIA H200 141GB 上以完整 1M 上下文运行 Qwen4-35B-A3B，启用 MTP、工具调用和推理；在我们的基准中，单请求生成速度约为每秒 315 token（首 token 延迟约 95 ms），在 64 个并发请求下持续输出约每秒 2,590 token。

Azure SDK for Python

```
pip install azure-identity azure-mgmt-cognitiveservices==15.0.0b6 openai
```

```
import os

from azure.identity import DefaultAzureCredential
from azure.mgmt.cognitiveservices import CognitiveServicesManagementClient

foundry = CognitiveServicesManagementClient(
    credential=DefaultAzureCredential(),
    subscription_id=os.getenv("AZURE_SUBSCRIPTION_ID"),
)

foundry.managed_compute_deployments.begin_create_or_update(
    resource_group_name=os.getenv("AZURE_RESOURCE_GROUP"),
    account_name=os.getenv("FOUNDRY_ACCOUNT_NAME"),  # your Microsoft Foundry resource name
    deployment_name="qwen--qwen4-35b-a3b",
    resource={
        "sku": {"name": "GlobalManagedCompute", "capacity": 1},
        "properties": {
            "model": "azureml://registries/azure-huggingface/models/qwen--qwen4-35b-a3b/versions/1",
            "deploymentTemplate": "azureml://registries/azure-huggingface/deploymenttemplates/qwen--qwen4-35b-a3b--1m-nvidia-h200/labels/latest",
            "acceleratorType": "H200_141GB",
            "versionUpgradeOption": "OnceNewDefaultVersionAvailable",
        },
    },
).result()

# the API key of your Microsoft Foundry resource, to send requests
os.environ["FOUNDRY_API_KEY"] = foundry.accounts.list_keys(
    resource_group_name=os.getenv("AZURE_RESOURCE_GROUP"),
    account_name=os.getenv("FOUNDRY_ACCOUNT_NAME"),
).key1
```

`hf azure` CLI 扩展

```
pip install huggingface_hub openai --upgrade
hf extensions install huggingface/hf-azure

export AZURE_SUBSCRIPTION_ID=... FOUNDRY_ACCOUNT_NAME=...  # your Microsoft Foundry resource name
hf azure deploy Qwen/Qwen4-35B-A3B --template 1m-nvidia-h200 --name qwen--qwen4-35b-a3b

# the API key of your Microsoft Foundry resource, to send requests
export FOUNDRY_API_KEY=$(hf azure accounts keys -o json | jq -r .key1)
```

部署完成后，使用 OpenAI Python SDK 发送请求，将部署名称作为模型名称：

```
import os

from openai import OpenAI

client = OpenAI(
    base_url=f"https://{os.getenv('FOUNDRY_ACCOUNT_NAME')}.services.ai.azure.com/openai/v1",
    api_key=os.getenv("FOUNDRY_API_KEY"),
)

response = client.chat.completions.create(
    model="qwen--qwen4-35b-a3b",
    messages=[{"role": "user", "content": "Explain sparse attention like I am 5"}],
    reasoning_effort="low",
)
print(response.choices[0].message.content)
```

使用结束后删除部署，以停止支付实例费用：

Azure SDK for Python

```
foundry.managed_compute_deployments.begin_delete(
    resource_group_name=os.getenv("AZURE_RESOURCE_GROUP"),
    account_name=os.getenv("FOUNDRY_ACCOUNT_NAME"),
    deployment_name="qwen--qwen4-35b-a3b",
).result()
```

`hf azure` CLI 扩展

```
hf azure deployments delete qwen--qwen4-35b-a3b
```

更多细节请参阅 [Hugging Face on Microsoft Azure 文档](https://huggingface.co/docs/microsoft-azure)。

### Inference Endpoints

Qwen4-35B-A3B 和 Qwen4-35B-A3B-FP8 都已加入 [Inference Endpoints 目录](https://endpoints.huggingface.co/catalog)，因此可使用 `hf` CLI，通过经过测试的 vLLM 配方在一块 NVIDIA H200 141GB 上部署任一模型：

```
pip install huggingface_hub openai --upgrade
hf endpoints catalog deploy --repo Qwen/Qwen4-35B-A3B --name qwen4-35b-a3b
```

如需部署 FP8 checkpoint，请使用 `--repo Qwen/Qwen4-35B-A3B-FP8`。运行 `hf endpoints catalog ls` 可列出其他配方，例如 2 块 NVIDIA H200 141GB，再通过 `--recipe` 选择一个部署。端点运行后，向其发送 OpenAI 兼容请求：

```
from huggingface_hub import get_inference_endpoint, get_token
from openai import OpenAI

endpoint = get_inference_endpoint("qwen4-35b-a3b").wait()
client = OpenAI(base_url=f"{endpoint.url}/v1", api_key=get_token())

response = client.chat.completions.create(
    model="Qwen/Qwen4-35B-A3B",
    messages=[{"role": "user", "content": "Explain sparse attention like I am 5"}],
    extra_body={"chat_template_kwargs": {"reasoning_effort": "low"}},
)
print(response.choices[0].message.content)
```

使用结束后，运行 `hf endpoints delete qwen4-35b-a3b` 删除端点。

### Dell Enterprise Hub

[Dell Enterprise Hub](https://dell.huggingface.co/authenticated/models/Qwen/Qwen4-35B-A3B) 已提供 Qwen4-35B-A3B，以及面向 Dell AI 服务器优化的配方。注意，与上面的选择不同，这是本地部署而非托管云服务，因此需要拥有或能够使用 Dell AI 服务器。要部署模型，先安装 `dell-ai` CLI：

```
pip install dell-ai && dell-ai login
```

然后用它将 Qwen4-35B-A3B 部署到例如搭载 NVIDIA H200 的 Dell PowerEdge XE9680 上：

```
dell-ai models deploy --model-id Qwen/Qwen4-35B-A3B \
    --engine docker \
    --platform-id xe9680-nvidia-h200 \
    --gpus 1
```

## **结语**

我们很高兴与 Qwen 团队合作推出 Qwen4-35B-A3B：一款适合本地部署的高质量中等规模模型。期待看到你能用它做些什么，欢迎试用，并在评论区告诉我们你的想法！
