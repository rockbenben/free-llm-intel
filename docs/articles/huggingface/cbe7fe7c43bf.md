---
vendor: huggingface
title: VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs
original_title: 
url: https://huggingface.co/blog/qvac/visionpsy2-blog
date: 2026-12-03
lang: zh
captured: 2026-12-04
extractor: readability-v1
translator: mt
status: translated
body_sha: 80d198298245
---

# VisionPsy2：推动设备上 VLM 的 Sub-1B 前沿

团队文章

发布于 2026 年 12 月 3 日

今天，Tether AI Research 很自豪地宣布 VisionPsy2，这是我们的下一代轻量级设备上多模式模型系列。

到目前为止，在边缘设备上运行视觉语言模型意味着在低质量和低性能之间做出选择。小模型很难完成基本任务，甚至 2B-4B 参数模型也会使移动芯片过热、耗尽电池寿命，并引入不可接受的多秒响应延迟。 VisionPsy2 解决了这些问题。

VisionPsy2 推出了两款专为边缘执行而设计的最先进模型：我们的旗舰产品 **VisionPsy2-850M** 和新压缩的**超紧凑型 VisionPsy2-490M**。这些模型建立在广泛增强的训练后和故障分析管道的基础上，再加上有原则的几何深度和词汇修剪，为每个参数的智能设定了新标准。

|资源 |它是什么 |链接 |
| --- | --- | --- |
| **🏆 VisionPsy2-850M** |注重品质~850M旗舰机型。在所有评估低于 4B 的 VLM 中总体排名第一 | [打开模型卡](https://huggingface.co/qvac/VisionPsy2-850M) |
| **⚡ VisionPsy2-490M** |通过 2 符号测试深度剪枝、MLP 宽度剪枝和词汇手术创建的超紧凑 ~490M 模型。在低于 0.5B 的队列中排名第一。 | [打开模型卡](https://huggingface.co/qvac/VisionPsy2-490M) |
| **📦 GGUF 权重** |量化（Q4、Q8）构建用于 llama.cpp 和 QVAC SDK 中的设备上部署。 | [VisionPsy2-850M-GGUF](https://huggingface.co/qvac/VisionPsy2-850M-GGUF) · [VisionPsy2-490M-GGUF](https://huggingface.co/qvac/VisionPsy2-490M-GGUF) |
| **🐙 GitHub 存储库** |跨 Transformers、vLLM、llama.cpp 和 QVAC sdk 的部署脚本和运行时。 | [tether-ai-research/qvac-visionpsy2](https://github.com/tether-ai-research/qvac-visionpsy2) |

## **主要亮点**

- **VisionPsy2-850M 的性能远超其重量：** 我们的旗舰型号 VisionPsy2-850M 在 26 个多模态基准测试中的平均值为 **69.30**，这是我们评估的低于 4B 参数的所有 VLM 的最高分。它的性能优于高达 5.3 倍大小的模型，包括 Qwen3.5-2B (2.4 倍)、LFM3-VL-2B (2.3 倍)、LFM2.5-VL-3B (3.7 倍)、Ministral-3-3B (4.5 倍) 和 Gemma4-E4B (5.3 倍)，并且在参数减少 5.6 倍时与 InternVL3.5-4B 相当。
- **您可以在手机上运行的功能最强大的 VLM：** VisionPsy2-850M 在 Galaxy S26+² 上使用 1.2 GB 内存，可在 4 秒内给出答案，而具有同等精度的每个型号的速度要慢 1.8–3.9 倍，并且需要多 1.5–3.9 倍的内存。 VisionPsy2-490M 保持了 88% 的性能，同时响应速度提高了 23%（2.9 秒），内存减少了 36%（0.8 GB）。
- **剪枝至 490M，仍然领先于其 0.8B 源：** 使用深度、MLP 宽度和词汇剪枝，然后进行基于蒸馏的恢复，我们削减了 44% 的 [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) 参数，得到的 VisionPsy2-490M 得分仍然高于原始得分（60.98 vs 59.70）。它的性能优于我们评估的所有竞争 VLM（高达 1.1B）以及高达 7 倍大小的模型。
- **两种型号均大幅领先其重量级别：** VisionPsy2-850M 和 VisionPsy2-490M 的得分均比同类尺寸的次优 VLM 高 9 分以上。
- **一代的飞跃，现在多图像和多转弯：** 在与我们之前的 VisionPsy-Nano-460M 相似的尺寸下，VisionPsy2-490M 的平均得分高出 9 分，VisionPsy2-850M 将增益扩大到 17 分以上。这两种模型在跨多个图像推理和保持对齐、多轮对话方面都是 VisionPsy 系列的新模型，VisionPsy2-850M 在对齐方面的得分高于 Qwen3.5-4B（该模型是其尺寸的 5.5 倍）。
- **专为真正的设备上任务而构建：** VisionPsy2-850M 可以与 2B 模型（DocVQA 上为 95.6，ChartQA 上为 81.2）一样读取图像中的文档、图表和文本，比大多数高达 4B 的模型（MM-IFEval 上为 58.4）更好地遵循详细说明，并且很少生成不存在的对象（PO​​PE 上为 88.1）。
- **开放并在任何地方运行，从手机到服务器：** 两种模型均在 Apache 2.0 下发布，并在安全张量和 GGUF 中提供开放权重，用于研究和教育目的。它们在服务器上的 Transformers 和 vLLM 以及设备上的 llama.cpp 和 QVAC SDK 中开箱即用。

## **版权投诉**

我们将针对侵犯版权的通知采取适当的行动。如果您认为您的作品被以侵犯您知识产权的方式使用或复制，请发送电子邮件至 [data-apps@tether.io](mailto:data-apps@tether.io)，指明并描述受版权保护的作品和涉嫌侵权的内容，以提交侵权通知。

## **更广阔的视野**

以 VisionPsy2、Tether Data、S.A. de C.V. 为基础构建（“Tether AI Research”、“我们”、“我们的”）正在努力实现一个基本原则：视觉智能应该存在于图像所在的地方，就在用户自己的设备上。

摄像头图像、屏幕截图、文档和 ID 代表了我们一些最敏感的数据。 VisionPsy2 表明，sub-1B 模型可以在本地处理这些信息，而无需将单个图像发送到云端。我们将 VisionPsy 视为本地 AI 的感知层：

- **物理硬件：** 使手机、可穿戴设备和机器人能够实时解释世界，其中隐私、延迟和低功耗都是不容协商的。
- **自主代理：** 使本地代理能够读取屏幕、导航用户界面并代表用户采取操作。

[![image5](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)

*图 1：模型大小与 26 个视觉语言基准的总体得分。 VisionPsy2 建立了一个积极的新帕累托前沿，将先前架构的绿色阴影包络线扩展至 4B。*

[![image6](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)

*图 2：26 个多模式基准的平均得分。显示的每个较大型号的得分均低于 VisionPsy2-850M。*

# VisionPsy2 的领先地位：核心能力领域

为了对现实世界的多模式功能进行精细、严格的评估，我们将扩展的评估套件构建为涵盖 26 个标准化基准的四个核心领域：(1) 文档理解和 OCR，(2) 视觉感知，(3) 推理和知识，以及 (4) 指令跟踪和可靠性。所有基准测试均使用我们统一的 VLMEvalKit 管道进行相同的评估，并以 Qwen3.6-27B 作为开放式问题的评委。

|能力领域|评估基准| VisionPsy2-850M | VisionPsy2-490M | Qwen3.5-2B | Qwen3.5-0.8B |
| --- | --- | --- | --- | --- | --- |
|文档理解和 OCR | TextVQA、DocVQA、InfoVQA、ChartQA、OCRBench、OCRBench_v2、OmniDoc、CCOCR | **77.8** | 68.1 | 68.1 77.3 | 77.3 70.1 | 70.1
|视觉感知| MMBench v1.1、MME-P、SEEDBench、RealWorldQA、BLINK、MME-RealWorld、MUIRBench、MMIU | **67.5** | 61.5 | 61.5 66.3 | 66.3 57.8 | 57.8
|推理与知识| MMStar、MME-C、MMMU、AI2D、ScienceQA、MathVista、MMVet、BabyVision | **63.6** | 51.9 | 51.9 64.3 | 64.3 51.0 | 51.0
|指令遵循和可靠性 | MM-IFEval、POPE (F1) | **73.2** | 67.6 | 67.6 70.4 | 70.4 62.7 | 62.7
| **总体归一化平均值** | **所有 26 个评估基准的平均值** | **69.30** | **60.98** | **69.25** | **59.70** |

*表 1：跨核心领域的标准化能力得分（0-100 分）。 VisionPsy2-850M 甚至优于 Qwen3.5-2B，Qwen3.5-2B 是我们在文档理解和 OCR、视觉感知以及指令跟踪和可靠性方面进行后训练的基本模型系列中较大的 2B 层。计算总体平均值时，MME 感知和 MME 认知将被平均为单个 MME 分数*

有关所有 26 个公共基准的详尽的基准细分，请参阅我们的模型卡：[qvac/VisionPsy2-850M](https://huggingface.co/qvac/VisionPsy2-850M) 和 [qvac/VisionPsy2-490M](https://huggingface.co/qvac/VisionPsy2-490M)。

[![image4](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)

*图 3：超紧凑型 VisionPsy2-490M 与 ~0.45B–0.5B 边缘同类产品的性能细分。*

# **深入的优势分析**

对我们的 26 个基准评估套件的严格检查揭示了几个独特的技术优势，这解释了为什么 VisionPsy2 相对于其参数范围表现如此有效：

## **1.文档理解和密集 OCR：设备上的云级保真度**

历史上，当遇到密集的文档扫描、复杂的收据、技术图表和任意的信息图表时，小型模型就会崩溃。 VisionPsy2-850M 在文档理解和 OCR 方面的平均能力得分高达 77.78，超过了低于 4B 参数的所有模型。主要结果包括：

· **DocVQA (95.55%)：** DocVQA 达到 95.55% 的准确率，几乎匹配 Qwen3.5-2B (95.83%) 并击败 InternVL3.5-2B (91.94%)。

· **ChartQA (81.20%)：** ChartQA 得分 81.20%，超过 Qwen3.5-2B (79.84%)、MiniCPM-V-4.7 (75.88%) 和 InternVL3.5-1B (79.00%)。

· **OmniDocBench (70.80%)：** 在 OmniDocBench（一项艰苦的全页布局和表格提取测试）上，VisionPsy2-850M 得分为 70.80%，超过 Qwen3.5-2B (66.20%)、InternVL3.5-4B (67.50%) 和 AndesVL-4B (62.00%)。

· **OCRBench (87.50%)：** OCRBench 达到 87.50%（OCRBench_v2 得分 49.43%），建立了低对比度、旋转和倾斜文本的可靠读取。

## **2.科学推理和知识基础**

视觉推理需要将外部世界知识与紧密的空间和图表基础相结合。 VisionPsy2-850M 在推理和知识方面获得了前所未有的 63.55 分，大大超过了 0.8B-1B 的同行：

· **ScienceQA (88.89%)：** ScienceQA 达到 88.89%，击败了 Qwen3.5-0.8B (73.38%)、InternVL3.5-1B (83.74%) 和 FastVLM-0.5B (84.68%)。

· **MathVista (68.70%)：** 在 MathVista 上得分为 68.70%，超过了 2B+ 模型，包括 LFM2.5-VL-3B (67.50%)、InternVL3.5-2B (63.20%) 和 Ministral-3-3B (62.10%)。

· **AI2D图推理（79.27%）：** AI2D科学图推理达到79.27%，超出Qwen3.5-0.8B（66.71%）+12.56分。

## **3。视觉感知和细粒度物体基础**

紧凑型 VLM 经常产生物体存在的幻觉或错误识别微妙的空间关系。在视觉感知（平均 67.49）中，VisionPsy2-850M 领先 Qwen3.5-2B（66.33）、MiniCPM-V-4.7-1B（65.03）和 InternVL3.5-1B（55.8）：

· **MME 基准：** MME 感知得分为 79.69，MME 认知得分为 89.20，在两个维度上均优于 Qwen3.5-2B (77.99 / 67.59)、Qwen3.5-0.8B (66.91 / 60.09) 和 InternVL3.5-1B (68.61 / 64.87)。

· **RealWorldQA (70.98%)：** RealWorldQA 达到 70.98%，证实了动态现实环境中强大的场景理解。

· **POPE (88.07 F1)：** 高 POPE 分数 (88.07 F1) 证实了对抗性视觉查询下对物体幻觉的极端抵抗力。

## **4。指令遵循和输出可靠性**

在 MM-IFEval 上，严格对多部分、否定和结构化格式约束的遵守情况进行评分（例如，“仅以 JSON 格式回复”、“将响应限制为恰好两个句子”、“以单词 X 开头”），VisionPsy2-850M 得分为 58.35%。这明显击败了 Qwen3.5-2B (52.10%)、InternVL3.5-2B (44.73%) 和 AndesVL-2B (34.29%) 等较大型号。该模型避免了常见的边缘故障模式，例如输出杂乱、JSON 截断和重复的厄运循环。

# **超越标准 SFT：VisionPsy2 的训练后流程**

VisionPsy2-850M 和 VisionPsy2-490M 均基于 Qwen3.5-0.8B 基础构建，并以非思考模式运行，具有相同的图像预处理、视觉令牌预算和聊天模板。在我们的 26 个基准套件上实现 +9.6 点跳跃 - 将 VisionPsy2-850M 提升至 69.30（在参数不到一半的情况下，在 69.25 上优于 Qwen3.5-2B），并将超紧凑型 VisionPsy2-490M 提升至 60.98（领先于未修剪的 Qwen3.5-0.8B 基线 59.70）- 需要移动超出标准监督微调。

在这两种模型中，我们的训练后配方结合了三个核心支柱：

- 来自同族2B老师的Logit级知识蒸馏（BiLD），突破了亚1B模型的早期SFT平台。
- 通过任务向量合并结合多轮专家强化学习（GRPO），在不同视觉能力上积累收益，而不会发生灾难性干扰。
- 通过能力重播和锚点实现符合策略的人类对齐，提供可靠的多轮助理行为，而不会削弱视觉推理。

虽然基本原则是共享的，但每个模型都使用适合其参数预算的定制管道。

## 1.VisionPsy2-850M 训练后

VisionPsy2-850M保留了完整的Qwen3.5-0.8B架构。其培训后流程分三个阶段进行：

- **知识蒸馏 SFT 和重量汤：** 简单监督的微调平台在 1B 级以下快速。因此，每个 SFT 阶段都将辅助标记上的交叉熵损失与来自 [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) 的 top-8 BiLD logit 蒸馏配对，轻轻地调整视觉编码器，同时将更高的学习率应用于投影仪和语言主干。我们首先训练从 [Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3)、[FineVision](https://huggingface.co/datasets/HuggingFaceM4/FineVision) 和 [MM-IFInstruct-23k](https://huggingface.co/datasets/ChrisDing1105/MMIF-23k) 中提取的通用 2.52M 行主干。在此基础上，我们通过四种精心设计的配方训练八个专业 SFT 手臂，将 30% 的主干重播与 70% 的目标真实图像、合成和思维链数据混合在一起，并将它们组合成统一重量的汤（总共约 750 万个样本）。由此产生的汤的表现优于每个单独的手臂，将我们的内部基准开发平均值从 58.88（库存）提高到 64.60。
- **多轮专家 GRPO 和任务向量合并：** 为了超越监督模仿，我们使用 pass@8 提示过滤在多轮中运行大约 40 次简短的 GRPO 专家运行，因此训练重点关注模型显示部分能力的示例。奖励与每个领域相匹配：OCR转录（编辑距离）、关键信息提取（ANLS）、表格（TEDS）、边界框（IoU）以及精确答案数学或科学的严格程序验证器； [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) 作为LLM法官，负责严格的指令遵循和开放式视觉描述。我们不是链接长的连续强化学习运行，而是从同一检查点并行训练专家，并将他们的任务向量合并回基础。由于并行专家的移动方向几乎是正交的，合并可以保留他们的收益，同时平均运行噪声，将我们的内部开发平均值从 64.60 提高到 68.85。
- **通过 On-Policy DPO 和 Alignment GRPO 实现人类对齐：** 为了评估现实世界的助手行为，我们构建了 AlignEval，这是一个针对持有的 FineVision 图像的内部 3,262 项英文和中文基准，由独立法官 (Qwen3.6-27B) 对 15 种行为进行评分，包括 QVAC VisionPsy2 身份、拒绝虚假前提、澄清不明确的请求（通过明确的双提示进行平衡，以防止过度拒绝）、抵制阿谀奉承和多轮一致性。从 68.85 能力检查点 (AlignScore 46.9) 开始，我们运行两个基于模型自身的通过和失败响应以及最小风格编辑构建的策略 DPO 阶段，然后将它们合并（达到 AlignScore 55.3 和 69.18 开发平均值）。接下来，我们进行四轮对齐 GRPO 混合对齐提示，并具有功能重播和循环、提示泄漏和身份错误的自动检测器。最终的 VisionPsy2-850M 的 AlignScore 达到 67.7，高于库存 Qwen3.5-0.8B 的 43.0，领先于 Qwen3.5-4B (59.7)，同时保持完整的基准强度（26 基准套件上的 69.30）。

## 2.VisionPsy2-490M 训练后

VisionPsy2-490M 后训练从下面的结构压缩管道生成的压缩、词汇修剪的 490M 架构（16 个解码器层、精简的 MLP 宽度和以拉丁语为重点的词汇）开始。由于低于 0.5B 的模型对分布转移和离策略监管更加敏感，因此每个阶段都针对紧凑容量进行了调整：

- **BiLD KD-SFT 主干、定向退火和 TIES 合并：** 从具有冻结嵌入的压缩 490M 模型开始，我们从 [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) 训练一个 2.52M 行 BiLD logit-distilled 主干 - 490M 管道中最大的性能飞跃 - 接下来是针对密集文档解析（OCR、表格、手写和 JSON KIE）、收据和表格、多图像推理以及印刷数学和科学。然后，我们从主要 SFT 检查点分支出六个单修复退火，并在任务向量上使用 [TIES 合并](https://arxiv.org/abs/2306.01708) 组合其中五个（涵盖指令跟踪、识别、数学和场景文本）。
- **轻型同策略 DPO 和五轮专家 GRPO：** 接下来，我们在 38.7k 拒绝采样 MM-IFInstruct 对上应用同策略 DPO 的单次轻型传递，以提高约束遵守情况，而不会引入冗长的内容。从那里，我们执行五轮专业 GRPO，包括 pass@8 提示过滤和附加任务向量合并、目标指令跟踪、程序推理、严格输出格式、开放生成、视觉知识、读取然后计算文档数学、计数和校准命名（奖励准确的描述，而不是猜测实体的名称）。正如 850M 模型一样，并行专业向量几乎保持正交（余弦相似度 0.05-0.10），从而能够在所有五轮中实现干净的合并。
- **与能力锚点的轻触策略对齐：** 为了对齐 490M 模型而不损害其多模态准确性，我们通过从 490M 检查点对每个提示采样四个响应并让 [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) 判断和轻微完善最佳候选者，生成了约 10.5k 策略偏好对。为了保留文档到 Markdown 的解析并防止是/否偏差，我们将这些偏好示例与功能锚行（通过 NLL 术语将模型锚定到其先前答案）和平衡的是/否锚池配对。最后的光对准过程将 AlignScore 从 33.1 提升至 45.0，超越了 Qwen3.5-0.8B (43.0)，而平均基准分数仅约 0.2 分，从而产生了已发布的 VisionPsy2-490M（26 个基准测试中的 60.98）。

## **修剪和压缩：Engineering VisionPsy2-490M**

该版本的重大突破之一是 VisionPsy2-490M。我们没有在数十亿个令牌上从头开始训练低于 0.5B 的模型（这通常会导致容量表示不足），而是通过使用数学原理的多级管道压缩 Qwen3.5-0.8B 来创建 VisionPsy2-490M：通过 2 符号测试进行渐进几何深度修剪、仅结构化 MLP 宽度修剪和词汇手术，通过分阶段 logit 和隐藏状态恢复蒸馏来稳定。

## 1. 通过 2 符号检验进行几何深度剪枝

传统的深度修剪方法搜索对残差流影响最小的“空闲”层。虽然大型 3B-13B 模型包含许多近身份层，但有能力的 sub-1B 模型具有较少的空闲计算；每一层都会主动转换表示形式，经常以耦合的“推拉”对的形式起作用，其中一层向前推进，下一层则纠正或限制它。切除修正层会使所有下游块的轨迹不平衡。

在 Pre-Norm 解码器（LayerNorm/RMSNorm）中，每个块根据 hi+1=hi+Δih_{i+1} = h_i + \Delta_i 更新残差流，其中向量 Δi\Delta_i 表示第 ii 层贡献的方向更新（“步骤”）。因为对于任何正尺度 λ>0\lambda > 0，归一化满足 N(λh)=N(h)N(\lambda h) = N(h)，因此后续块仅检查流的方向 (h^i=hi/∥hi∥)(\hat{h}_i = h_i / \Vert h_i \Vert)，而不检查其长度。我们的选择规则不是测量变换大小，而是在单个前向传递中评估跨视觉标记的两个无参数几何条件：

- **测试 A（轨迹曲率和反转）：** 第 ii 层是否会逆转第 i−1i-1 层所采取的步骤？我们测量连续更新之间的方向对齐：cos⁡(Δi−1,Δi)<0\cos(\Delta_{i-1}, \Delta_i) < 0。如果连续更新共享一个标题 (cos⁡>0)(\cos > 0)，相邻层可以通过延长其步长来吸收切除的块。如果更新点相反 (cos⁡<0)(\cos < 0)，则这两层充当不可分割的步进校正单元；删除校正会使所有下游层的先前步骤得不到补偿。
- **测试 B（径向流取消）：** 第二层是否取消流中已经积累的信息？沿着归一化流 (Δi⋅h^i)(\Delta_i \cdot \hat{h}_i) 投影更新可以揭示它是增强还是减少累积的特征。当为正时，该层建立在先前的表示之上。当为负值(rˉi<0)(\bar{r}_i < 0)时，该层主动取消早期层或视觉编码器写入的特征；删除它会导致不需要的表示持续到最终读数。

零余弦是两个测试的自然、无阈值边界。零违规 (vi=0)(v_i = 0) 的层被指定为自由层，它们既不会反转其前任层，也不会取消累积的流内容，从而可以安全地删除它们。当目标剪枝超出自由层预算时，候选层按 (vi,bi,−rˉi)(v_i, b_i, -\bar{r}_i) 按字典顺序排列，优先考虑避免全局流取消而不是局部步骤反转。校准在一次前向传递中执行超过 2,000 个样本，梯度计算为零。剪枝按阶梯逐步执行：24L → 20L → 18L → 16L，在每个中间阶段恢复网络。

## 2. 宽度修剪：仅 MLP 中间压缩

为了在深度剪枝之外压缩网络，我们严格在前馈 MLP 的中间维度上执行结构化宽度剪枝，使多头注意力和门控 DeltaNet 线性注意力头完全不受影响。由于 MLP 块包含约 53% 的解码器参数（即每层 3×dintermediate×dhidden3 \times d_{\text{intermediate}} \times d_{\text{hidden}}），修剪中间神经元可以吸收大量参数减少，同时保持多头注意力路由和令牌交互完好无损。

## **3。词汇手术：消除嵌入膨胀**

在现代小型 VLM 中，语言骨干分词器经常分配大量词汇（例如 152k 到 248k 分词），旨在实现通用网络规模的多语言覆盖。在 1B 参数下的模型中，这些超大嵌入和 LM-head 矩阵消耗了总权重的惊人比例（通常占总参数数的 30-45%！）。

在深度修剪之后，我们执行真正的结构词汇手术：（1）我们根据字符的 Unicode 脚本对每个基本 BPE 标记进行分类。 (2) 我们保留所有特殊/添加的标记、字节片段、数字、标点符号、空格、表情符号、ASCII 英语和拉丁语扩展标记，同时修剪我们的目标边缘 VLM 部署不需要的纯非拉丁标记（CJK、阿拉伯语、西里尔语、梵文、韩文等）。 (3) 我们将幸存的 token 重新索引为连续的 token ID，重建绑定的嵌入矩阵，更新 tokenizer 合并，并重写配置映射。这项手术安全地将模型参数从 594M 缩小到 490M，并且英语视觉推理基准没有明显下降。

# **真实世界的移动硬件效率**

如果在消费者手机上受到限制或停滞，在纸面上表现出色的小规模视觉语言模型就毫无用处。我们直接对三大移动硬件旗舰产品的 VisionPsy2-850M 和 VisionPsy2-490M 进行了分析：谷歌 Pixel 11 Pro (Tensor)、三星 Galaxy S26+ (Snapdragon) 和苹果 iPhone 17 (A 系列/NPU)。使用标准化 llama.cpp 运行时引擎以两种输入分辨率（512x512 和 2048x1024）进行测试。

[![性能前沿](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)

*图 4：回答时间（第一个令牌 + 128 个输出令牌）与 Samsung Galaxy S26+（512×512 分辨率）的总体基准分数。 VisionPsy2-850M 的响应速度比 Qwen3.5-2B 快 2.5 倍，同时精度也超过它。*

|型号|参数| TTFT（iPhone 17）| TTFT（Galaxy S26+）|峰值 RSS (512) |峰值 RSS (2048) |解码TPS（银河）|
| --- | --- | --- | --- | --- | --- | --- |
| **VisionPsy2-490M** | **0.49B** | **0.17 秒** | **1.86 秒** | **776 MiB** | **998 MiB** | **120.5 托克/秒** |
| **VisionPsy2-850M** | **0.85B** | 0.22 秒 | 2.08 秒 | 1,209 MiB | 1,209 MiB 1,429 MiB | 1,429 MiB 74.9 托克/秒 |
|实习生VL3.5-1B | 1.06B | 1.06B 2.03 秒 | 27.22 秒 | 1,981 MiB | 1,981 MiB 1,996 MiB | 1,996 MiB 41.6 托克/秒 |
| Qwen3.5-2B | 2.02B | 2.02B 0.53 秒 | 5.93 秒 | 2,685 MiB | 2,685 MiB 3,001 MiB | 36.5 托克/秒 |
| Gemma4-E2B-it | Gemma4-E2B-it | 2.30B | 2.30B 0.47 秒 | 4.04 秒 | 4,753 MiB | 4,753 MiB 5,237 MiB | 5,237 MiB 21.0 托克/秒 |

*表 2：旗舰智能手机的设备端移动基准。 VisionPsy2-490M 采用低于 1GB 的内存，确保与后台应用程序稳定共存。*

# **模型架构和技术规格**

|物业 | VisionPsy2-850M | VisionPsy2-490M |
| --- | --- | --- |
| **开发人员/实验室** | Tether 人工智能研究* | Tether 人工智能研究* |
| **参数** |总计约 8.5 亿 |总计约 4.9 亿（深度 + 宽度 + 词汇修剪）|
| **语言骨干** | Qwen3.5骨干|通过深度和宽度+词汇手术修剪的Qwen3.5模型|
| **压缩方法** |无（完整基础）| 2-Sign测试深度剪枝+宽度剪枝+词汇手术|
| **上下文长度** | 131,072 个代币 | 131,072 个代币 |

** 对 Tether AI Research 的引用是对 Tether Data, S.A. de C.V. 的引用*

# **快速入门和部署指南**

VisionPsy2-850M 和 VisionPsy2-490M 均直接与标准 Hugging Face Transformers API 配合使用。有关使用 `transformers`、vLLM、`llama.cpp` 或 QVAC SDK 的详细推理脚本和要求，请参阅 [qvac-visionpsy2 Github 存储库](https://github.com/tether-ai-research/qvac-visionpsy2)。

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

VisionPsy2 模型的发布用于高效边缘视觉语言系统的研究和教育探索。它们旨在帮助研究人员和学生在硬件预算紧张的情况下研究设备上的多模式任务，包括本地视觉问答、基于摄像头的辅助感知、密集文档和图表理解以及私有边缘机器人。

## **限制**

· **安全关键免责声明：** 不适用于未经人工验证的自主安全关键医疗诊断或高风险法律自动化。

## 引文

```
@misc{visionpsy2_2026,
  title  = {VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs},
  author = {Tether Data, S.A. de C.V. dba Tether AI Research},
  year   = {2026},
  note   = {Tether AI Technical Report & Release Document}
}
```

## **参考文献**

[1] Yadav, P.、Tam, D.、Choshen, L.、Raffel, C. 和 Bansal, M.“TIES 合并：解决合并模型时的干扰”。神经信息处理系统的进展 36 (NeurIPS 2023), 2023。 [https://arxiv.org/abs/2306.01708](https://arxiv.org/abs/2306.01708)

[2] 英伟达。 “Nemotron-图像训练-v3。”Hugging Face数据集卡，2026 年。[https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3)

[3] Wiedmann，L.等人。 “FineVision：开放数据就是您所需要的。” arXiv 预印本 arXiv:2510.17269, 2025。 [https://arxiv.org/abs/2510.17269](https://arxiv.org/abs/2510.17269)

[4]Qwen团队. “Qwen3.6-27B。”Hugging Face模型卡，2026 年。[https://huggingface.co/Qwen/Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B)

[5] Rafailov, R.、Sharma, A.、Mitchell, E.、Ermon, S.、Manning, C. D. 和 Finn, C.“直接偏好优化：你的语言模型实际上是一个奖励模型。”神经信息处理系统的进展 36 (NeurIPS 2023), 2023。 [https://arxiv.org/abs/2305.18290](https://arxiv.org/abs/2305.18290)

## 评估脚注

- 1 所有模型均在非思考模式下使用相同的工具、提示和设置进行内部评估。同类比较使用每个型号系列的最新版本。总体平均权重 MME-感知和 MME-认知各占一半。
- ² Galaxy S26+，llama.cpp Q4_0 GGUF 适用于所有型号，单张 512×512 图像。回答时间 = 第一个令牌的时间 + 128 / 解码吞吐量。内存是峰值驻留集大小。 “可比精度”= 平均值高于 66 的型号（Qwen3.5-2B、LFM3-VL-2B、LFM2.5-VL-3B、MiniCPM-V-4.7-1B）。
- ³ AlignEval，我们的内部对齐基准：3,262 个项目，涵盖语气、拒绝不可行的请求、虚假前提、阿谀奉承、多回合和格式遵循，由LLM法官评分 (Qwen3.6-27B)。

## 本文提到的型号7

## 本文提到的数据集3

该作者的更多内容

## BotPsy：具有数十亿参数代理语言模型的设备上个人助理

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

34

2026 年 11 月 11 日

## QVAC TranscribePsy：最先进的设备上多语言语音识别

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

8

2026 年 10 月 14 日

### 社区

![](https://cdn-avatars.huggingface.co/v1/production/uploads/noauth/-VRlbP5P8UmkFVNsSAJlu.jpeg)

塔尼亚亨特

大约 12 小时前

> 到目前为止，在边缘设备上运行视觉语言模型意味着在低质量或低性能之间做出选择。小模型很难完成基本任务，甚至 thugtv 2B-4B 参数模型也会使移动芯片过热、耗尽电池寿命，并引入不可接受的多秒响应延迟。 VisionPsy2 解决了这些问题。

### VisionPsy2：推动设备上 VLM 的 Sub-1B 前沿

随着越来越多的人寻找直接在手机和边缘设备上运行 AI 的方法，轻量级视觉语言模型的开发变得越来越重要……由 Tether AI Research 推出的 VisionPsy2 通过关注性能、效率和实际日常使用，在这个方向上迈出了有趣的一步。传统上，较小的视觉语言模型很难提供可靠的结果，而较大的模型通常需要太多的处理能力，消耗大量电池寿命，并造成明显的响应延迟......VisionPsy2 旨在通过为设备带来多模态 AI 功能来解决这些限制，而无需严重依赖基于云的处理。

VisionPsy2 最有趣的方面之一是它的两个紧凑模型版本，VisionPsy2-850M 和 VisionPsy2-490M...这两个模型在设计时都考虑到了边缘执行，使其适用于计算资源有限的环境。根据公告，开发过程包括改进的训练后和故障分析流程，以及几何深度和词汇修剪技术……这些改进旨在使模型更加强大，同时将参数数量保持在 10 亿以下。对于有兴趣构建无需强大硬件即可理解图像和文本的应用程序的开发人员来说，这种方法可能特别有用。

VisionPsy2 之所以值得关注，是因为它专注于让先进的多模态技术更容易获得和实用……该项目不是简单地增加模型大小来提高性能，而是探索仔细的优化和模型压缩如何以更少的资源提供更好的结果。这可能为移动应用、离线人工智能助手、图像理解和其他设备上体验开辟新的可能性……看看 VisionPsy2-850M 和 VisionPsy2-490M 在实际测试中的表现将会很有趣，特别是在准确性、响应速度、内存使用和电池消耗方面。总体而言，VisionPsy2 代表了将强大的视觉语言模型引入小型设备的一项有趣的发展。

## 本文提到的型号7

## 本文提到的数据集3
