---
vendor: huggingface
title: 欢迎Qwen 4：尖端智能设备
original_title: 
url: https://huggingface.co/blog/qwen4
date: 2026-12-04
lang: zh
captured: 2026-12-04
extractor: readability-v1
translator: mt
status: translated
body_sha: 2fcd0c09b634
---

#欢迎Qwen 4：尖端智能设备

发布于 2026 年 12 月 4 日

阿里巴巴 Qwen 团队的[**Qwen4-35B-A3B**](https://huggingface.co/Qwen/Qwen4-35B-A3B/) 已在 Hugging Face 上发布！

继 Qwen3.8-Flash-Next 中的架构预览之后，**Qwen4-35B-A3B** 将 Qwen 的完整下一代混合设计投入生产。它是一个原生多模态专家混合 (MoE) 模型，具有 **~35B 主要参数和每个令牌约 3.8B 活动参数** 以及 **~20.5B 每层 N-gram 嵌入 (PLE) 参数**（总共约 56B）。它支持本机**文本、图像和视频**输入、**1M 令牌上下文窗口**，并在 **Apache-2.0** 下获得许可。

我们与 Qwen 团队合作，为 Transformer、llama.cpp、Llama App、vLLM、SGLang、MLX、推理提供程序和推理端点提供 Day-0 支持。这篇文章将介绍该架构的显着特征、如何运行它以及如何针对您自己的任务对其进行微调。

**TL；博士**

- **架构：** 多模式 MoE，具有 256 个路由专家，约 35B 参数，约 3.8B 活动参数，加上约 20.5B 每层 n-gram 嵌入。
- **模态和上下文：** 本机文本、图像和视频输入 → 文本输出，带有 1M 令牌本机上下文窗口。
- **检查点：** BF16、FP8、OMLX、GGUF 量化版本
- **推理：** GGUF 和 OMLX 的多标记预测 (MTP) 起草器，可调整的推理工作水平（“xhigh”、“high”、“low”、“off”）。
- **Day-0 生态系统支持：** 变压器、llama.cpp / Llama 应用程序、vLLM、SGLang、TRL、推理提供程序和推理端点。

## Qwen4 有什么新功能？

[![Qwen4-35B-A3B 架构显示文本和视觉输入、稀疏注意力、门控残差连接和专家路由。"](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-arch.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-arch.png)

Qwen4-35B-A3B 是具有 1M 令牌上下文窗口的多模式专家混合模型。文本解码器重复相同的四层模式十次。前三层使用门控 DeltaNet，它在读取每个标记时更新固定大小的内存。第四个使用 Qwen Sparse Attention (QSA)，它可以让当前 token 从上下文中的任何位置回顾各个 token。为了决定在哪里查找，一个小型索引器将令牌分为四个令牌组，并对它们的键进行平均。对于每个查询，它最多选取 512 个组。然后，注意力层读取这些组中的各个标记，以及最后一个未完成组中的任何标记。这使得它最多可以选择 2,048 个标记，最后最多还有 3 个。

Qwen4-35B-A3B 还改变了信息在层之间移动的方式。每个 token 都以 2,048 维嵌入的四个副本开始。这些成为四个残余流。在每个注意力或 MoE 块之前，学习门将流混合成单个输入。八位选定的专家和共享的专家流程输入并产生一个组合输出。然后，每个流将相同输出的缩放副本添加到其自己的状态。学习门分别为每个流设置比例。
该模型最大的部分之一位于第二解码器层。该层有一个每层嵌入表（PLE），由 20.5B 个参数组成。每个令牌仅读取 PLE 表的 16 行。八个查找对最后两个标记进行编码，另外八个查找对最后三个标记（当前标记和紧邻其之前的两个标记）进行编码。该层将这 16 个嵌入连接成一个，门控它们对每个残差流的贡献，并使用短卷积来混合附近的模式。

该模型采用视觉转换器对图像和视频进行编码。 ViT 将图像读取为 16 × 16 块，并将每组 2 × 2 空间块合并为一个视觉标记，然后将其传递给文本解码器。对于视频，处理器每秒采样 2 帧，并将连续采样的帧分组为对。然后，视觉转换器让每个补丁参与该帧对内的每个其他补丁。

## 基准测试结果

Qwen 团队在模型卡中发布了模型基准，我们在下面的不同任务中挑选了社区最喜欢的模型基准。 Qwen4-35B-A3B 在各种基准测试中都远远超出其尺寸和级别。例如，它可以与更大的 Qwen 3.8 Flash Next 相媲美，甚至在某些任务中更好。

[![“比较 Qwen4-35B-A3B、Qwen3.8-Flash-Next、Qwen3.8-27B 和 Inkling2 Mini 的八个前沿列表基准测试。](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen-frontier-list-benchmarks.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen-frontier-list-benchmarks.png)

## 推理支持

Qwen4-35B-A3B 附带了 Transformer、llama.cpp、vLLM、SGLang、推理提供程序和推理端点的 Day-0 支持。

### 变形金刚

运行模型的最快方法是 `any-to-any` 管道：

```
from transformers import pipeline

pipe = pipeline("image-text-to-text", model="Qwen/Qwen4-35B-A3B", processor="huggingface/Qwen4-35B-A3B-processor", device_map="auto")

messages = [{"role": "user", "content": "Who are you?"}]
outputs = pipe(messages, max_new_tokens=2048, return_full_text=False)
print(outputs[0]["generated_text"])
```

再往下一层，您可以使用汽车类 `AutoModelForMultimodalLM` 和 `AutoProcessor` 加载模型和处理器。您可以直接控制推理工作，它需要四个值（`"xhigh"`、`"high"`、`"low"` 或 `"off”`），如果未提供值，则默认为高。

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

#### **不同模式的推理**

在以下部分中，我们将展示如何在不同模式上运行推理。所有部分的通用设置是加载模型和处理器。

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

**图像和文字**

要使用图像和文本运行推理，您只需将图像添加到消息中并将其传递给 `apply_chat_template`。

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

同样，您也可以将视频添加到消息中并将其传递给 `apply_chat_template`。请注意，您需要安装 `torchcodec` 和 `ffmpeg`。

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

我们还可以提供模型可用来解决请求的工具。这就是你要做的。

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

### 骆驼.cpp

Qwen4-35B-A3B 附带 day-0 llama.cpp 和 Llama 应用程序支持。我们向 Hub 提供了 3 个量化版本，特别是 `Q4_K_M` 4 位、`Q6_K` 6 位和 `Q8_0` 8 位。您可以[在此 GGUF 存储库中](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF) 找到它们。

```
# llama serve  
llama serve -hf ggml-org/Qwen4-35B-A3B-GGUF:Q6_K
```

```
# llama cli  
llama cli -hf ggml-org/Qwen4-35B-A3B-GGUF:Q6_K
```

开箱即用地支持 MTP 推测解码。您只需使用 `--spec-type` 和 `--spec-draft-n-max` 选项来启用它。我们使用 3 个草案代币获得了很好的结果：使用 Q4 Quant 在 Apple Silicon M5 上的生成速度提高了 22%。

```
llama serve -hf ggml-org/Qwen4-35B-A3B-GGUF:Q4_K_M --spec-type draft-mtp --spec-draft-n-max 3
```

### MLX

Qwen4-35B-A3B 在 Apple Silicon 上运行，具有 oMLX 和 mlx-lm。

oMLX 使用自定义 Metal 内核进行 QSA 和门控残差。它还支持图像输入、MTP 和 PLE 卸载到 SSD，并针对 oMLX 和 mlx-lm 优化了 [oQ Quants](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ4e)。

mlx-lm 对语言模型的支持即将进入官方存储库。通过`--chat-template-config '{"reasoning_effort": "low"}'`来改变推理的努力。

```
mlx_lm.generate --model mlx-community/Qwen4-35B-A3B-4bit-text \ 
  --prompt "Explain sparse attention like I am 5" \
  --max-tokens 4096
```

### SGLang 和 vLLM

我们建议访问 [SGLang 文档](https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen4-35B-A3B) 和 [vLLM 文档](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B) 以了解如何在其推理引擎上有效运行模型。

## **Qwen 4 的强化学习用于 TRL 网络防御**

使用 [Qwen4 线束适配器配方](https://huggingface.co/spaces/trl-lib/trl-recipes-qwen4#/harness-adapters/Qwen4-35B-A3B) 训练一个模型，该模型可以对安全警报进行分类并引用每个决策背后的证据。

### 管道

我们将使用 TRL 中的 [`AsyncGRPOTrainer`](https://huggingface.co/docs/trl/en/async_grpo_trainer) 来训练 Qwen4-35B-A3B 来标记漏洞并引用代码库中的证据。

[![“警报分类训练循环，其中带有 LoRA 样本的 Qwen4 进行回复，验证者检查标签和证据，GRPO 更新适配器。](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-alert-triage-training-pipeline.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-alert-triage-training-pipeline.png)

首先，我们**向 Qwen4** 发送一个案例。给它一个经过净化的警报及其证据记录。例如，在多次登录失败且设备数据不完整的情况下，分析师的预期答复可能是升级并引用“A17”等事件。

接下来，我们**对回复进行抽样和评分**。 vLLM 对同一警报的多个回复进行采样。当分类标签和引用符合分析师的标准时，每个回复将获得 1 的奖励，否则获得 0 的奖励。

然后**我们更新适配器。** TRL 的异步 GRPO 训练器使用每组回复中的相对奖励来更新 LoRA 适配器。

最后，我们**评估保留的事件。**为基本模型和保存的适配器提供相同的案例和解码设置。比较分类标签准确性、引文准确性和错过的升级。

### 在 Hugging Face Jobs 上运行管道

将双 GPU 作业和 CUDA 图像与训练器、vLLM 和分类验证器一起使用。该存储桶有一个脚本，可在一个 GPU 上运行 vLLM，并在另一个 GPU 上进行训练。

使用 hf auth login 登录，然后将 `<your-org>` 替换为可写分类运行存储桶的命名空间。乔布斯将模型和分类数据集安装为输入，并安装奖励和检查点的存储桶。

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

使用 hf 作业日志 `JOB_ID` 来跟踪训练并从存储桶中检索保存的检查点。

### 培训奖励和网络评估

每个点都显示在该记录步骤中训练部署的平均奖励。验证者会奖励成功的结果，并因使用较少的工具调用而增加小额奖励。使用保留的 Cyber​​Defense Bench 结果来帮助选择要保留的检查点。

[![“Qwen4-35B-A3B Pi v3 平均通过优化器更新获得的推出奖励，通过更新 122 略有上升趋势。”](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-pi-v3-rollout-reward.png)](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets/resolve/qwen4-pi-v3-rollout-reward.png)

在相同的 12 个 CyberDefense Bench 任务中，基本模型通过了 **4/12**，update-50 适配器通过了 **6/12**，update-100 适配器通过了 **3/12**。即使整体训练奖励呈上升趋势，较早的检查点在此样本上表现最好。

如果您训练自己的适配器，请在集线器上分享！

## 演示

我们将 Qwen4-35B-A3B 与 Pi 编码代理结合使用，并将其与一些技能配对，看看它可以做些什么零样本。

所有 html 文件和视频都可以在[此处](https://huggingface.co/buckets/huggingface-projects/qwen-release-assets) 找到。

**动画视频**

我们请 Qwen 为我们开发的【推测性解码基准测试工具】（https://github.com/merveenoyan/specbench/blob/main/README.md）制作一个介绍视频。它从 Google 汲取了前端设计技能，从 Vercel 汲取了网页动画技能，并构建了一个介绍性视频，您可以在下面找到。

**幻灯片**

我们要求 Qwen4-35B-A3B 做一个演示，提示“制作一个关于 llama app 和 llama.cpp 如何相互关联的教育幻灯片，[这里是文档](https://llama.app/docs/introduction) 在幻灯片的网站上使用类似的品牌”

Qwen 掌握了前端幻灯片技能，并向我们询问了有关密度和受众的后续问题，我们要求它为具有高信息密度的开发人员构建一个幻灯片，它构建了下面的幻灯片。

**实时场景生成**

我们要求 Qwen4-35B-A3B 在没有任何技能的情况下生成电影般的飞越山脉和云层的场景。可以在痕迹中找到提示。

## **总结**

我们很高兴与 Qwen 团队合作推出 Qwen4-35B-A3B，这是一款适合本地安装的高品质中型型号。我们很高兴看到您可以用它做什么，尝试一下并在评论中告诉我们您的想法！

## 本文提到的型号2

我们博客的更多文章

多式联运社区

## 使用句子转换器训练和微调多模态嵌入和重排序模型

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/6317233cc92fd6fee317e030/cJHSvvimr1kqgQfHOjO5n.png)

84

2026 年 4 月 16 日

多式联运社区

## 带有句子Transformer的多模态嵌入和重排序模型

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/6317233cc92fd6fee317e030/cJHSvvimr1kqgQfHOjO5n.png)

75

2026 年 4 月 9 日

### 社区

![](https://huggingface.co/avatars/b3072381d4d1166bb3f4a45b5ae545e5.svg)

JMS1717

大约 9 小时前

Qwen 团队干得好！开始使用这个真的很兴奋

![](https://cdn-avatars.huggingface.co/v1/production/uploads/69dc19b73114e93a4dc92091/b_GQXkVXbc46fHA6ofSUN.png)

红0xx

大约8小时前

Qwen 团队致力于打造良好的开放重量模型 🔥
[![df6207c0a57faf0768f55441abb77546-765569543](https://cdn-uploads.huggingface.co/production/uploads/69dc19b73114e93a4dc92091/Q9LUcw58WZLTJcv_GTHWc.jpeg)](https://cdn-uploads.huggingface.co/production/uploads/69dc19b73114e93a4dc92091/Q9LUcw58WZLTJcv_GTHWc.jpeg)

[![tuff-phonk-2657383648](https://cdn-uploads.huggingface.co/production/uploads/69dc19b73114e93a4dc92091/hOQhuYnJwmZx2i9dN_ki6.gif)](https://cdn-uploads.huggingface.co/production/uploads/69dc19b73114e93a4dc92091/hOQhuYnJwmZx2i9dN_ki6.gif)

![](https://huggingface.co/avatars/8a191b61d12bb1d30234b95a4831b997.svg)

面条

大约 7 小时前

我真的很欣赏与 27B 和 inkling 的比较。伟大的工作，包括我自己在内的很多人都对此感到非常兴奋。

![](https://huggingface.co/avatars/14c8421a666b5a6d152c5ef9586c377c.svg)

加莫利

大约 7 小时前

就其尺寸而言，是一个很棒的模型！

![](https://huggingface.co/avatars/de81f6e786a521e7a6c9ef82c456c757.svg)

杰克杰

大约 3 小时前

Qwen 4 27b 怎么样？

## 本文提到的型号2
