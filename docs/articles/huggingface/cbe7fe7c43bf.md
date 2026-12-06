---
vendor: huggingface
title: VisionPsy2：推进端侧 VLM 的十亿参数以下能力前沿
original_title: VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs
url: https://huggingface.co/blog/qvac/visionpsy2-blog
date: 2026-12-03
lang: zh
captured: 2026-12-06
extractor: readability-v1
translator: agent
status: translated
body_sha: b7f7df7b8ce1
---

# VisionPsy2：推进端侧 VLM 的十亿参数以下能力前沿

团队文章

发布于 2026 年 12 月 3 日

今天，Tether AI Research 自豪地宣布推出 VisionPsy2，这是我们新一代的轻量级端侧多模态模型家族。

在此之前，在边缘设备上运行视觉语言模型，意味着必须在效果差与运行性能差之间二选一。小模型连基础任务都难以胜任，而即使是 2B–4B 参数的模型，也会让移动芯片过热、迅速耗尽电量，并带来难以接受的数秒响应延迟。VisionPsy2 解决了这些问题。

VisionPsy2 带来了两个专为边缘执行而设计的先进模型：旗舰 **VisionPsy2-850M**，以及经过全新压缩的**超紧凑 VisionPsy2-490M**。它们以全面增强的后训练与失败分析流水线为基础，结合具有严谨依据的几何深度剪枝和词表剪枝，为单位参数所能承载的智能水平树立了新标准。

| 资源 | 说明 | 链接 |
| --- | --- | --- |
| **🏆 VisionPsy2-850M** | 注重效果的约 850M 旗舰模型。在所有参与评测、参数量低于 4B 的 VLM 中综合排名第一 | [打开模型卡](https://huggingface.co/qvac/VisionPsy2-850M) |
| **⚡ VisionPsy2-490M** | 通过 2-Sign Test 深度剪枝、MLP 宽度剪枝和词表精简构建的约 490M 超紧凑模型。在低于 0.5B 的组别中排名第一。 | [打开模型卡](https://huggingface.co/qvac/VisionPsy2-490M) |
| **📦 GGUF 权重** | 用于在 llama.cpp 和 QVAC SDK 中进行端侧部署的量化版本（Q4、Q8）。 | [VisionPsy2-850M-GGUF](https://huggingface.co/qvac/VisionPsy2-850M-GGUF) · [VisionPsy2-490M-GGUF](https://huggingface.co/qvac/VisionPsy2-490M-GGUF) |
| **🐙 GitHub 仓库** | 适用于 Transformers、vLLM、llama.cpp 和 QVAC sdk 的部署脚本与运行时。 | [tether-ai-research/qvac-visionpsy2](https://github.com/tether-ai-research/qvac-visionpsy2) |

## **核心亮点**

- **VisionPsy2-850M 的实力远超其体量：**旗舰模型 VisionPsy2-850M 在 26 项多模态 benchmark¹ 上平均得分为 **69.30**，是我们评测的所有低于 4B 参数的 VLM 中的最高分。它胜过体量最高达其 5.3 倍的模型，包括 Qwen3.5-2B（2.4 倍）、LFM3-VL-2B（2.3 倍）、LFM2.5-VL-3B（3.7 倍）、Ministral-3-3B（4.5 倍）和 Gemma4-E4B（5.3 倍），并以约为 InternVL3.5-4B 的 1/5.6 的参数量，达到与之相当的表现。
- **能在手机上运行的最强 VLM：**VisionPsy2-850M 在 Galaxy S26+² 上仅占用 1.2 GB 内存，不到 4 秒即可作答；相比之下，准确率相当的所有模型作答耗时均为它的 1.8–3.9 倍，内存需求则为它的 1.5–3.9 倍。VisionPsy2-490M 保留了其 88% 的效果，作答却快了 23%（2.9 秒），内存占用也少了 36%（0.8 GB）。
- **剪枝至 490M，仍领先于其 0.8B 源模型：**通过深度、MLP 宽度及词表剪枝，再用蒸馏恢复能力，我们削减了 [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) 的 44% 参数，得到的 VisionPsy2-490M 得分仍高于原模型（60.98 对 59.70）。它胜过我们评测的所有不超过 1.1B 的竞争 VLM，也胜过体量最高达其 7 倍的模型。
- **两个模型均大幅领先各自参数量级：**VisionPsy2-850M 和 VisionPsy2-490M 的得分，都比同等体量中排名第二的 VLM 高出 9 分以上。
- **跨代跃升，如今支持多图与多轮：**VisionPsy2-490M 与上一代 VisionPsy-Nano-460M 体量接近，平均得分却高了 9 分；VisionPsy2-850M 则将这一增幅扩大到 17 分以上。两个模型都首次为 VisionPsy 家族带来跨多张图像推理和经对齐的多轮对话能力，其中 VisionPsy2-850M 的对齐得分甚至超过了体量为其 5.5 倍的 Qwen3.5-4B³。
- **为真实端侧任务打造：**VisionPsy2-850M 读取文档、图表及图中文字的能力可与 2B 模型媲美（DocVQA 得分 95.6，ChartQA 得分 81.2）；对详细指令的遵循能力优于大多数不超过 4B 的模型（MM-IFEval 得分 58.4），并且很少凭空编造并不存在的物体（POPE 得分 88.1）。
- **开放且处处可运行，从手机到服务器：**两个模型均以 Apache 2.0 许可发布，提供 safetensors 和 GGUF 格式的开放权重，用于研究和教育。它们在服务器上可直接通过 Transformers 和 vLLM 运行，在端侧可通过 llama.cpp 和 QVAC SDK 运行。

## **版权投诉**

我们会针对版权侵权通知采取适当措施。如果您认为自己的作品被以侵犯知识产权的方式使用或复制，请发送电子邮件至 [data-apps@tether.io](mailto:data-apps@tether.io)，指明并描述受版权保护的作品以及涉嫌侵权的内容，以提交侵权通知。

## **更广阔的愿景**

以 VisionPsy2 为基础，Tether Data, S.A. de C.V.（“Tether AI Research”“我们”“我们的”）正在践行一个基本原则：视觉智能应当驻留在图像所在之处，也就是用户自己的设备上。

摄像头画面、屏幕截图、文档和身份证件，都是我们最敏感的数据之一。VisionPsy2 表明，低于 1B 参数的模型也能在本地处理这些信息，无需向云端发送任何一张图像。我们将 VisionPsy 视为本地 AI 的感知层：

- **实体硬件：**让手机、可穿戴设备和机器人实时理解世界，在这些场景中，隐私、延迟和低功耗都不容妥协。
- **自主 agent：**赋予本地 agent 读取屏幕、操作用户界面和代表用户执行操作的能力。

[![image5](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)

*图 1：模型体量与 26 项视觉语言 benchmark 综合得分的关系。VisionPsy2 建立了一条显著推进的 Pareto 前沿，相比以往不超过 4B 的架构，扩展了图中绿色阴影覆盖的范围。*

[![image6](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)

*图 2：26 项多模态 benchmark 的平均得分。图中每个体量更大的模型，得分都低于 VisionPsy2-850M。*

# VisionPsy2 的领先领域：核心能力维度

为了细致、严谨地评估真实世界中的多模态能力，我们将扩展后的评测套件组织为四个核心领域，覆盖 26 项标准化 benchmark：（1）文档理解与 OCR，（2）视觉感知，（3）推理与知识，（4）指令遵循与可靠性。所有 benchmark 均使用统一的 VLMEvalKit 流水线，以相同方式评测，开放式问题则由 Qwen3.6-27B 担任评判模型。

| 能力领域 | 评测的 benchmark | VisionPsy2-850M | VisionPsy2-490M | Qwen3.5-2B | Qwen3.5-0.8B |
| --- | --- | --- | --- | --- | --- |
| 文档理解与 OCR | TextVQA, DocVQA, InfoVQA, ChartQA, OCRBench, OCRBench_v2, OmniDoc, CCOCR | **77.8** | 68.1 | 77.3 | 70.1 |
| 视觉感知 | MMBench v1.1, MME-P, SEEDBench, RealWorldQA, BLINK, MME-RealWorld, MUIRBench, MMIU | **67.5** | 61.5 | 66.3 | 57.8 |
| 推理与知识 | MMStar, MME-C, MMMU, AI2D, ScienceQA, MathVista, MMVet, BabyVision | **63.6** | 51.9 | 64.3 | 51.0 |
| 指令遵循与可靠性 | MM-IFEval, POPE (F1) | **73.2** | 67.6 | 70.4 | 62.7 |
| **归一化总平均分** | **全部 26 项评测 benchmark 的平均值** | **69.30** | **60.98** | **69.25** | **59.70** |

*表 1：各核心领域的归一化能力得分（0–100 分）。在文档理解与 OCR、视觉感知、指令遵循与可靠性方面，VisionPsy2-850M 甚至胜过 Qwen3.5-2B，后者是我们用于后训练的基础模型家族中体量更大的 2B 档模型。计算总平均分时，将 MME Perception 和 MME Cognition 平均为单一 MME 分数。*

有关全部 26 项公开 benchmark 的逐项完整结果，请参阅模型卡 [qvac/VisionPsy2-850M](https://huggingface.co/qvac/VisionPsy2-850M) 和 [qvac/VisionPsy2-490M](https://huggingface.co/qvac/VisionPsy2-490M)。

[![image4](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)

*图 3：超紧凑 VisionPsy2-490M 与约 0.45B–0.5B 的端侧模型组别之间的性能细分对比。*

# **优势深度分析**

严谨审视我们由 26 项 benchmark 组成的评测套件，可以发现几项鲜明的技术优势，解释了 VisionPsy2 为何能以如此少的参数取得如此出色的表现：

## **1. 文档理解与密集 OCR：在端侧实现云端级保真度**

过去，小模型在面对密集的文档扫描件、复杂收据、技术图表和各式信息图时往往不堪重负。VisionPsy2-850M 在文档理解与 OCR 领域取得了出色的 77.78 平均能力分，超过所有低于 4B 参数的模型。主要结果包括：

· **DocVQA（95.55%）：**DocVQA 准确率达 95.55%，几乎追平 Qwen3.5-2B（95.83%），并胜过 InternVL3.5-2B（91.94%）。

· **ChartQA（81.20%）：**ChartQA 得分为 81.20%，超过 Qwen3.5-2B（79.84%）、MiniCPM-V-4.7（75.88%）和 InternVL3.5-1B（79.00%）。

· **OmniDocBench（70.80%）：**在要求极高的整页版面和表格提取测试 OmniDocBench 上，VisionPsy2-850M 得分为 70.80%，超过 Qwen3.5-2B（66.20%）、InternVL3.5-4B（67.50%）和 AndesVL-4B（62.00%）。

· **OCRBench（87.50%）：**OCRBench 得分达 87.50%（OCRBench_v2 得分为 49.43%），表明它能可靠地读取低对比度、旋转和倾斜的文字。

## **2. 科学推理与知识关联**

视觉推理需要将外部世界知识与精确的空间和图示关联结合起来。VisionPsy2-850M 在推理与知识方面取得了前所未有的 63.55 能力分，大幅领先其 0.8B–1B 同级模型：

· **ScienceQA（88.89%）：**ScienceQA 得分达 88.89%，大幅超过 Qwen3.5-0.8B（73.38%）、InternVL3.5-1B（83.74%）和 FastVLM-0.5B（84.68%）。

· **MathVista（68.70%）：**MathVista 得分为 68.70%，超过包括 LFM2.5-VL-3B（67.50%）、InternVL3.5-2B（63.20%）和 Ministral-3-3B（62.10%）在内的 2B 以上模型。

· **AI2D 图示推理（79.27%）：**在 AI2D 科学图示推理中达到 79.27%，比 Qwen3.5-0.8B（66.71%）高出 12.56 分。

## **3. 视觉感知与细粒度物体定位**

紧凑型 VLM 经常会幻觉出不存在的物体，或误判细微的空间关系。在视觉感知方面（平均分 67.49），VisionPsy2-850M 领先于 Qwen3.5-2B（66.33）、MiniCPM-V-4.7-1B（65.03）和 InternVL3.5-1B（55.8）：

· **MME benchmark：**在 MME Perception 和 MME Cognition 上分别取得 79.69 和 89.20，两项均超过 Qwen3.5-2B（77.99 / 67.59）、Qwen3.5-0.8B（66.91 / 60.09）和 InternVL3.5-1B（68.61 / 64.87）。

· **RealWorldQA（70.98%）：**RealWorldQA 得分达 70.98%，验证了其对动态真实环境中场景理解的稳健性。

· **POPE（88.07 F1）：**较高的 POPE 得分（88.07 F1）证实，在对抗性视觉提问下，模型也能极强地抵御物体幻觉。

## **4. 指令遵循与输出可靠性**

MM-IFEval 严格评判模型是否遵守多部分约束、否定约束和结构化格式约束（例如“只用 JSON 回复”“将回答严格限制为两句话”“以词语 X 开头”），VisionPsy2-850M 在该测试中得分为 58.35%。这一成绩明显胜过 Qwen3.5-2B（52.10%）、InternVL3.5-2B（44.73%）和 AndesVL-2B（34.29%）等更大的模型。该模型避免了端侧常见的失败模式，例如输出冗长散漫、JSON 截断以及反复重复的死循环。

# **超越标准 SFT：VisionPsy2 的后训练流水线**

VisionPsy2-850M 和 VisionPsy2-490M 均以 Qwen3.5-0.8B 为基础构建，在非思考模式下运行，并使用相同的图像预处理、视觉 token 预算和聊天模板。要在我们的 26 项 benchmark 套件中实现 9.6 分的提升——将 VisionPsy2-850M 推至 69.30（以不到一半的参数量超过得分 69.25 的 Qwen3.5-2B），并使超紧凑 VisionPsy2-490M 达到 60.98（领先于未剪枝、得分 59.70 的 Qwen3.5-0.8B 基线）——就必须超越标准的监督微调。

两个模型的后训练方案都结合了三大支柱：

- 从同家族的 2B 教师模型进行 logit 级知识蒸馏（BiLD），突破低于 1B 的模型早期便出现的 SFT 平台期。
- 通过 task-vector merging 结合多轮专用强化学习（GRPO），累积多种视觉能力的增益，同时避免灾难性干扰。
- 配合能力回放和锚点的 on-policy 人类对齐，在不损害视觉推理的前提下，提供可靠的多轮助手行为。

虽然底层原则相同，但每个模型都使用了适合其参数预算的定制流水线。

## 1. VisionPsy2-850M 后训练

VisionPsy2-850M 保留了完整的 Qwen3.5-0.8B 架构。其后训练流水线分为三个阶段：

- **知识蒸馏 SFT 与 Weight Souping：**在低于 1B 的规模下，单纯的监督微调很快便会进入平台期。因此，每个 SFT 阶段都将 assistant token 上的交叉熵损失与来自 [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) 的 top-8 BiLD logit 蒸馏相结合，温和地调整视觉编码器，同时对 projector 和语言骨干使用更高的学习率。我们先使用从 [Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3)、[FineVision](https://huggingface.co/datasets/HuggingFaceM4/FineVision) 和 [MM-IFInstruct-23k](https://huggingface.co/datasets/ChrisDing1105/MMIF-23k) 中提取的 252 万条数据，训练一个通用主干。在此基础上，按四种精心设计的数据配方训练八条专用 SFT 分支，混合 30% 的主干数据回放和 70% 的针对性真实图像、合成数据及思维链数据，再将它们融合为均匀的 weight soup（总计见过约 750 万个样本）。融合后的模型胜过每个单独分支，将我们的内部开发 benchmark 平均分从 58.88（原始模型）提高到 64.60。
- **多轮专用 GRPO 与 Task-Vector Merging：**为了超越监督模仿，我们分多轮执行约 40 次短程专用 GRPO 训练，使用 pass@8 prompt 筛选，让训练集中于模型已表现出部分能力的样本。奖励按领域匹配：OCR 转录使用严格的程序化验证器（编辑距离），关键信息提取使用 ANLS，表格使用 TEDS，边界框使用 IoU，数学或科学题则验证精确答案；对约束密集的指令遵循和开放式视觉描述，则由 [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) 充当 LLM 评判模型。我们没有串接长时间的顺序 RL 训练，而是从同一 checkpoint 并行训练专用模型，再将其 task vector 合并回基模型。由于各并行专用模型的更新方向近乎正交，合并既保留了各自的增益，也平均消除了训练噪声，将内部开发平均分从 64.60 提高到 68.85。
- **通过 On-Policy DPO 与对齐 GRPO 实现人类对齐：**为了评估真实助手行为，我们基于留出的 FineVision 图像构建了 AlignEval。这是一项内部英语和中文 benchmark，共含 3,262 道题，由独立评判模型 Qwen3.6-27B 从 15 种行为进行评分，包括 QVAC VisionPsy2 身份、拒绝错误前提、澄清含糊请求（以明确的成对 prompt 平衡，防止过度拒绝）、抵制谄媚以及多轮一致性。我们从能力分为 68.85 的 checkpoint（AlignScore 为 46.9）出发，利用模型自身通过与未通过评判的回答，辅以最小限度的风格修改，执行两个 on-policy DPO 阶段后将其合并（达到 AlignScore 55.3、开发平均分 69.18）。随后再进行四轮对齐 GRPO，将对齐 prompt 与能力回放，以及用于检测循环、prompt 泄露和身份错误的自动检测器相结合。最终 VisionPsy2-850M 的 AlignScore 达到 67.7，高于原始 Qwen3.5-0.8B 的 43.0，也领先于 Qwen3.5-4B（59.7），同时完整保留 benchmark 实力（26 项 benchmark 套件得分 69.30）。

## 2. VisionPsy2-490M 后训练

VisionPsy2-490M 的后训练从下文结构压缩流水线生成的 490M 架构开始；该架构已完成压缩和词表裁剪，具有 16 个 decoder 层、缩窄的 MLP 宽度，以及以 Latin 字符为主的词表。由于低于 0.5B 的模型对分布偏移和 off-policy 监督敏感得多，我们针对其有限容量调整了每个阶段：

- **BiLD KD-SFT 主干、定向退火与 TIES Merging：**从冻结 embedding 的压缩后 490M 模型开始，我们使用 [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) 的 BiLD logit 蒸馏，训练含 252 万条数据的主干——这是 490M 流水线中最大的一次性能跃升。随后依次进行退火阶段，针对密集文档解析（OCR、表格、手写文本及 JSON KIE）、收据与表单、多图推理，以及印刷体数学与科学内容优化。之后从领先的 SFT checkpoint 分出六条各修复一个问题的退火分支，并使用针对 task vector 的 [TIES merging](https://arxiv.org/abs/2306.01708)，将其中五条分支合并，覆盖指令遵循、识别、数学和场景文字。
- **轻量 On-Policy DPO 与五轮专用 GRPO：**接下来，我们对通过拒绝采样得到的 3.87 万对 MM-IFInstruct 数据执行单次轻量 on-policy DPO，在不引入冗长输出的前提下强化约束遵循。随后，利用 pass@8 prompt 筛选和加法式 task-vector 合并，执行五轮专用 GRPO，针对指令遵循、程序化推理、严格输出格式、开放式生成、视觉知识、先读取再计算的文档数学、计数及校准命名（奖励准确描述，而非猜测实体名称）进行优化。与 850M 模型一样，并行的专用向量保持近乎正交（余弦相似度 0.05–0.10），使五轮训练都能干净地合并。
- **带能力锚点的轻量 On-Policy 对齐：**为了在不损害多模态准确率的情况下对齐 490M 模型，我们从 490M checkpoint 为每个 prompt 采样四个回答，再由 [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) 评判并轻微润色最佳候选，生成约 1.05 万对 on-policy 偏好数据。为了保留文档转 Markdown 的解析能力并防止是/否偏差，我们为这些偏好样本配套加入能力锚点数据（通过 NLL 项将模型锚定于其先前答案），以及均衡的是/否锚点池。最后这次轻量对齐将 AlignScore 从 33.1 提高到 45.0，超过原始 Qwen3.5-0.8B（43.0），而 benchmark 平均分仅损失约 0.2 分，最终得到发布的 VisionPsy2-490M（26 项 benchmark 得分 60.98）。

## **剪枝与压缩：打造 VisionPsy2-490M**

本次发布的一大突破是 VisionPsy2-490M。我们没有用数十亿 token 从头训练一个低于 0.5B 的模型——那往往会造成表示容量不足——而是使用具有数学依据的多阶段流水线压缩 Qwen3.5-0.8B，构建了 VisionPsy2-490M：通过 2-Sign Test 渐进地进行几何深度剪枝，执行仅针对 MLP 的结构化宽度剪枝，以及词表精简，并通过分阶段的 logit 与 hidden-state 恢复蒸馏来稳定模型。

## 1. 通过 2-Sign Test 进行几何深度剪枝

传统深度剪枝方法会寻找对 residual stream 改动最小的“空闲”层。大型 3B–13B 模型包含许多近似恒等变换的层，但有能力的低于 1B 模型空闲计算较少；每一层都在主动变换表示，而且常以耦合的“推拉”对运作，一层迈步向前，下一层则进行修正或约束。移除修正层，会使所有下游 block 的轨迹失衡。

在 Pre-Norm decoder（LayerNorm/RMSNorm）中，每个 block 按照 hi+1=hi+Δih_{i+1} = h_i + \Delta_i 更新 residual stream，其中向量 Δi\Delta_i 表示第 ii 层贡献的方向性更新（即“步长”）。由于对任意正缩放因子 λ>0\lambda > 0，归一化都满足 N(λh)=N(h)N(\lambda h) = N(h)，后续 block 只会查看 stream 的方向 (h^i=hi/∥hi∥)(\hat{h}_i = h_i / \Vert h_i \Vert)，而不看其长度。我们的选择规则不衡量变换的大小，而是在单次前向传播中，对视觉 token 评估两个无需参数的几何条件：

- **Test A（轨迹曲率与反向）：**第 ii 层是否转向，与第 i−1i-1 层迈出的步子相反？我们衡量连续更新之间的方向一致性：cos⁡(Δi−1,Δi)<0\cos(\Delta_{i-1}, \Delta_i) < 0。如果连续更新方向相同 (cos⁡>0)(\cos > 0)，相邻层就能通过加大步长来吸收被移除 block 的作用。如果某次更新指向相反方向 (cos⁡<0)(\cos < 0)，这两层便构成不可分割的“迈步与修正”单元；删除修正部分后，对所有下游层而言，前一步都将得不到补偿。
- **Test B（径向 stream 抵消）：**第 ii 层是否抵消了 stream 中已累积的信息？将更新投影到归一化 stream 上 (Δi⋅h^i)(\Delta_i \cdot \hat{h}_i)，便可看出它是在强化还是削减已累积的特征。为正时，该层在先前表示的基础上继续构建；为负时 (rˉi<0)(\bar{r}_i < 0)，该层会主动抵消先前层或视觉编码器写入的特征，移除它会让不需要的表示一直保留到最终读出。

余弦值为零，是两项测试天然且无需设定阈值的分界。零次违规的层 (vi=0)(v_i = 0) 被指定为 free layers——它们既不逆转前一层的方向，也不抵消 stream 中累积的内容，因此可以安全移除。当目标剪枝数量超出 free layer 预算时，候选层按 (vi,bi,−rˉi)(v_i, b_i, -\bar{r}_i) 进行字典序排序，优先避免全局 stream 抵消，其次才是局部步长反向。校准只需对 2,000 个样本进行单次前向传播，不涉及任何梯度计算。剪枝按阶梯渐进执行：24L → 20L → 18L → 16L，并在每个中间阶段恢复网络。

## 2. 宽度剪枝：仅压缩 MLP 中间维度

为了在深度剪枝之外进一步压缩网络，我们严格只对前馈 MLP 的中间维度执行结构化宽度剪枝，完全不改动 multi-head attention 和 Gated DeltaNet linear-attention head。由于 MLP block 包含约 53% 的 decoder 参数（即每层 3×dintermediate×dhidden3 \times d_{\text{intermediate}} \times d_{\text{hidden}}），剪去中间神经元能实现大幅参数削减，同时完整保留 multi-head attention 的路由和 token 交互。

## **3. 词表精简：消除 Embedding 膨胀**

在现代小型 VLM 中，语言骨干的 tokenizer 通常会分配庞大的词表（例如 15.2 万至 24.8 万个 token），以实现面向整个网络规模的通用多语言覆盖。在低于 1B 参数的模型中，这些过大的 embedding 和 LM-head 矩阵占据了惊人比例的总权重（往往达到总参数量的 30–45%！）。

深度剪枝后，我们会执行真正的结构化词表精简：（1）按字符的 Unicode script 对每个基础 BPE token 分类。（2）保留全部特殊/新增 token、字节片段、数字、标点、空白、emoji、ASCII English 和 Latin-extended token，剪去目标端侧 VLM 部署不需要的纯非 Latin token（CJK、Arabic、Cyrillic、Devanagari、Hangul 等）。（3）为保留的 token 重新分配连续的 token ID，重建绑定的 embedding 矩阵，更新 tokenizer merges，并重写配置映射。这一操作将模型参数从 594M 安全缩减到 490M，在英语视觉推理 benchmark 上未出现可测量的退化。

# **真实移动硬件上的效率**

小型视觉语言模型即便纸面成绩优异，如果在消费级手机上降频或卡住，也毫无用处。我们直接在三款主流旗舰移动硬件上分析了 VisionPsy2-850M 和 VisionPsy2-490M 的性能：Google Pixel 11 Pro（Tensor）、Samsung Galaxy S26+（Snapdragon）以及 Apple iPhone 17（A-series / NPU）。测试使用标准化的 llama.cpp 运行时引擎，在 512x512 和 2048x1024 两种输入分辨率下进行。

[![performanceFrontier](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)

*图 4：Samsung Galaxy S26+ 上的作答耗时（首个 token + 128 个输出 token）与 benchmark 综合得分的关系（512×512 分辨率）。VisionPsy2-850M 的作答速度为 Qwen3.5-2B 的 2.5 倍，准确率还更高。*

| 模型 | 参数量 | TTFT（iPhone 17） | TTFT（Galaxy S26+） | 峰值 RSS（512） | 峰值 RSS（2048） | 解码 TPS（Galaxy） |
| --- | --- | --- | --- | --- | --- | --- |
| **VisionPsy2-490M** | **0.49B** | **0.17 s** | **1.86 s** | **776 MiB** | **998 MiB** | **120.5 tok/s** |
| **VisionPsy2-850M** | **0.85B** | 0.22 s | 2.08 s | 1,209 MiB | 1,429 MiB | 74.9 tok/s |
| InternVL3.5-1B | 1.06B | 2.03 s | 27.22 s | 1,981 MiB | 1,996 MiB | 41.6 tok/s |
| Qwen3.5-2B | 2.02B | 0.53 s | 5.93 s | 2,685 MiB | 3,001 MiB | 36.5 tok/s |
| Gemma4-E2B-it | 2.30B | 0.47 s | 4.04 s | 4,753 MiB | 5,237 MiB | 21.0 tok/s |

*表 2：各旗舰智能手机上的端侧移动 benchmark。VisionPsy2-490M 的运行内存低于 1 GB，确保能够与后台应用稳定共存。*

# **模型架构与技术规格**

| 属性 | VisionPsy2-850M | VisionPsy2-490M |
| --- | --- | --- |
| **开发者 / 实验室** | Tether AI Research* | Tether AI Research* |
| **参数量** | 总计约 8.5 亿 | 总计约 4.9 亿（经过深度 + 宽度 + 词表剪枝） |
| **语言骨干** | Qwen3.5 骨干 | 经过深度、宽度剪枝及词表精简的 Qwen3.5 模型 |
| **压缩方法** | 无（完整基础模型） | 2-Sign Test 深度剪枝 + 宽度剪枝 + 词表精简 |
| **上下文长度** | 131,072 tokens | 131,072 tokens |

** 文中提到的 Tether AI Research 均指 Tether Data, S.A. de C.V。*

# **快速上手与部署指南**

VisionPsy2-850M 和 VisionPsy2-490M 均可直接使用标准 Hugging Face Transformers API。有关通过 `transformers`、vLLM、`llama.cpp` 或 QVAC SDK 使用模型的详细推理脚本和要求，请参阅 [qvac-visionpsy2 GitHub 仓库](https://github.com/tether-ai-research/qvac-visionpsy2)。

```
import torch
from transformers import AutoModelForImageTextToText, AutoProcessor

model_id = "qvac/VisionPsy2-850M"  # or "qvac/VisionPsy2-490M"
processor = AutoProcessor.from_pretrained(model_id)
model = AutoModelForImageTextToText.from_pretrained(model_id, dtype=torch.bfloat16, device_map="auto")

messages = [{"role": "user", "content": [
    {"type": "image", "path": "sample_document.png"},
    {"type": "text", "text": "Describe this image."},
]}]
inputs = processor.apply_chat_template(
    messages, add_generation_prompt=True, tokenize=True, return_dict=True,
    return_tensors="pt", enable_thinking=False,
).to(model.device)

out = model.generate(**inputs, max_new_tokens=256, do_sample=False)
print(processor.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True))
```

## **预期用途**

VisionPsy2 模型面向高效边缘视觉语言系统的研究与教学探索而发布，旨在帮助研究人员和学生在严格的硬件预算下研究端侧多模态任务，包括本地视觉问答、基于摄像头的辅助感知、密集文档与图表理解，以及保护隐私的边缘机器人应用。

## **局限性**

· **安全关键场景免责声明：**在未经人工核验的情况下，不适用于自主执行安全关键的医疗诊断或高风险法律自动化。

## 引用

```
@misc{visionpsy2_2026,
  title  = {VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs},
  author = {Tether Data, S.A. de C.V. dba Tether AI Research},
  year   = {2026},
  note   = {Tether AI Technical Report & Release Document}
}
```

## **参考文献**

[1] Yadav, P., Tam, D., Choshen, L., Raffel, C., and Bansal, M.《TIES-Merging：解决模型合并时的干扰》。Advances in Neural Information Processing Systems 36（NeurIPS 2023），2023。[https://arxiv.org/abs/2306.01708](https://arxiv.org/abs/2306.01708)

[2] NVIDIA.《Nemotron-Image-Training-v3》。Hugging Face 数据集卡，2026。[https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3)

[3] Wiedmann, L. 等。《FineVision：开放数据已足够》。arXiv 预印本 arXiv:2510.17269，2025。[https://arxiv.org/abs/2510.17269](https://arxiv.org/abs/2510.17269)

[4] Qwen Team.《Qwen3.6-27B》。Hugging Face 模型卡，2026。[https://huggingface.co/Qwen/Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B)

[5] Rafailov, R., Sharma, A., Mitchell, E., Ermon, S., Manning, C. D., and Finn, C.《Direct Preference Optimization：你的语言模型其实是一个奖励模型》。Advances in Neural Information Processing Systems 36（NeurIPS 2023），2023。[https://arxiv.org/abs/2305.18290](https://arxiv.org/abs/2305.18290)

## 评测脚注

- ¹ 所有模型均在内部使用相同的 harness、prompt 和设置，在非思考模式下评测。同级别比较采用各模型家族的最新版本。计算总平均分时，MME-Perception 和 MME-Cognition 各计一半权重。
- ² Galaxy S26+，所有模型均使用 llama.cpp Q4_0 GGUF，输入为一张 512×512 图像。作答耗时 = 首个 token 耗时 + 128 / 解码吞吐量。内存为峰值驻留集大小。“准确率相当”指平均分高于 66 的模型（Qwen3.5-2B、LFM3-VL-2B、LFM2.5-VL-3B、MiniCPM-V-4.7-1B）。
- ³ AlignEval 是我们的内部对齐 benchmark：包含 3,262 道题，涵盖语气、拒绝不可行请求、错误前提、谄媚、多轮对话及格式遵循，由 LLM 评判模型 Qwen3.6-27B 评分。

## 本文提及的模型 7

## 本文提及的数据集 3

该作者的更多文章

## BotPsy：采用十亿参数以下 Agentic Language Model 的端侧个人助手

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

34

2026 年 11 月 11 日

## QVAC TranscribePsy：先进的端侧多语言语音识别

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

8

2026 年 10 月 14 日

### 社区

![](https://cdn-avatars.huggingface.co/v1/production/uploads/noauth/-VRlbP5P8UmkFVNsSAJlu.jpeg)

taniyahunter

约 12 小时前

> 在此之前，在边缘设备上运行视觉语言模型，意味着必须在效果差与运行性能差之间二选一。小模型连基础任务都难以胜任，而即使是 thugtv 2B–4B 参数的模型，也会让移动芯片过热、迅速耗尽电量，并带来难以接受的数秒响应延迟。VisionPsy2 解决了这些问题。

### VisionPsy2：推进端侧 VLM 的十亿参数以下能力前沿

随着越来越多的人希望直接在手机和边缘设备上运行 AI，轻量级视觉语言模型的开发也变得日益重要……Tether AI Research 推出的 VisionPsy2 注重性能、效率和实际日常使用，在这一方向上迈出了有意思的一步。传统上，较小的视觉语言模型难以提供可靠结果，而较大的模型往往需要过多处理能力、消耗大量电量，并造成明显的响应延迟……VisionPsy2 旨在通过将多模态 AI 能力带到设备上来解决这些局限，而不必严重依赖云端处理。

VisionPsy2 最引人关注的方面之一，是 VisionPsy2-850M 和 VisionPsy2-490M 这两个紧凑的模型版本……两个模型都以边缘执行为设计目标，适合计算资源有限的环境。根据公告，开发流程包括改进的后训练与失败分析流水线，以及几何深度剪枝和词表剪枝技术……这些改进旨在让模型更有能力，同时将参数量保持在十亿以下。这种方法对于希望构建既能理解图像又能理解文本、却不需要强大硬件的应用的开发者来说，可能尤其实用。

VisionPsy2 值得关注之处，在于它致力于让先进多模态技术更易获取、更为实用……该项目并非仅通过扩大模型来提升性能，而是探索如何借助精细优化和模型压缩，以更少资源取得更好结果。这可能为移动应用、离线 AI 助手、图像理解及其他端侧体验带来新的可能……VisionPsy2-850M 和 VisionPsy2-490M 在真实测试中的表现值得期待，尤其是准确率、响应速度、内存占用和电量消耗方面。总体而言，VisionPsy2 是将强大的视觉语言模型带到小型设备上的一次有意思的进展。

## 本文提及的模型 7

## 本文提及的数据集 3
