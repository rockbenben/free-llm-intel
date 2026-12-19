---
vendor: huggingface
title: 使用 NVIDIA Nemotron 3.5 Transcribe 进行阿拉伯语 ASR：提示词语言为何重要
original_title: Arabic ASR with NVIDIA Nemotron 3.5 Transcribe: Why the Prompt Language Matters
url: https://huggingface.co/blog/nvidia/nemotron-transcribe-arabic-prompts
date: 2026-12-18
lang: zh
captured: 2026-12-19
extractor: readability-v1
translator: agent
status: translated
body_sha: 0e4f7867c52b
---

# 使用 NVIDIA Nemotron 3.5 Transcribe 进行阿拉伯语 ASR：提示词语言为何重要

企业 + 文章

发布于 2026 年 12 月 18 日

如果提示已经写明“仅使用阿拉伯文字”，那么这条指令用英语写还是用阿拉伯语写，结果会有差别吗？

做阿拉伯语转写时，两种写法都值得试一试。在包含 6,189 个片段的 SADA 测试集上，使用阿拉伯语指令时，NVIDIA Nemotron 3.5 Transcribe 的词错误率（WER）**降低了 19.9%**。后续实验表明，准确率的改善既与指令所用语言有关，也与具体措辞有关。

对同一段阿拉伯语录音，英文提示生成了泰米尔文字。阿拉伯语提示生成的转写文本经过归一化后与参考文本一致。

另一项针对 Open Universal Arabic ASR Leaderboard 全部六个测试集的比较也显示，使用阿拉伯语指令时错误率较低，不过英文和阿拉伯语两次运行使用了不同的硬件。

## 为什么指令语言会影响阿拉伯语 ASR？

[Nemotron 3.5 Transcribe](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B) 是一款遵循指令的语音模型。正如[技术报告](https://research.nvidia.com/labs/nemotron/files/NVIDIA-Nemotron-3.5-Transcribe-Technical-Report.pdf)所述，该模型结合了一个将音频转换为嵌入的语音编码器，以及一个根据这些嵌入和用户文本指令生成转写文本的语言模型。指令可以要求逐字转写、整理后的书面形式、翻译、说话人标签或其他输出风格。因此，指令也是转写配置的一部分。

阿拉伯语让这种关系很容易观察到。语音在现代标准阿拉伯语（MSA）和地区方言之间有所不同，而参考转写文本也体现了关于拼写、口语中的停顿、重复等不流利现象、数字和语码转换的选择。使用错误的文字系统会立刻显现出来，但更细微的差异则需要统一的评分器。[Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) 提供了六个测试集，分别来自 SADA、Common Voice 18.0、MASC clean 和 noisy、MGB-2 以及 Casablanca。本次评估所用清单包含 46,757 个片段，音频总时长约 60 小时。

## 阿拉伯语指令对相同音频有多大帮助？

这项配对比较在两种指令下评估了 SADA 测试集中的全部 6,189 个片段。音频、模型权重、解码设置和评分器均保持不变；只有指令有所变化。完整的推理和评分细节见“测量与可复现性说明”。

**英文指令**

> Audio transcription. Language: as spoken. Wording: verbatim, including fillers and repetitions. Formatting: punctuation and capitalization. Output: transcript only. Use Arabic script only.

**阿拉伯语指令**

> فرّغ هذا التسجيل الصوتي كما نُطق حرفياً، باللهجة العربية المنطوقة (فصحى أو عامية)، بالحروف العربية. لا تترجم ولا تصحح الكلام. أخرج النص فقط.

阿拉伯语指令要求使用阿拉伯字母，按口语中的阿拉伯语变体逐字转写，不进行翻译或纠正。配对结果如下：

| 提示 | WER | CER | 以非阿拉伯文字为主的输出 |
| --- | --- | --- | --- |
| 英文 | 56.55% | 38.00% | 6,189 个中的 2,317 个 |
| 阿拉伯语 | 45.27% | 24.85% | 6,189 个中的 422 个 |

WER 降低了 11.28 个百分点。

在初始比较中，以非阿拉伯文字为主的输出从 2,317 个片段降至 422 个。此处，如果非空输出包含字母，且其中使用阿拉伯文字的字母不到一半，就会被视为以非阿拉伯文字为主。将每个片段的两种预测结果配对，可以看出 WER 的提升来自哪里（图 1）。

[![WER 降低的 11.28 个百分点中，9.24 个百分点来自切换为阿拉伯文字的片段，1.82 个百分点来自两种提示下都使用阿拉伯文字的片段，另有 0.22 个百分点来自其他变化。](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/bi3vrKCfIqpDyhHeJgnVR.png)](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/bi3vrKCfIqpDyhHeJgnVR.png)

*图 1. WER 降低 11.28 个百分点的构成。在 1,900 个片段中，英文提示生成了以非阿拉伯文字为主的文本，而阿拉伯语提示生成了阿拉伯文字；这些片段贡献了 9.24 个百分点。两种提示下都生成阿拉伯文字的 3,835 个片段贡献了 1.82 个百分点。其余 454 个片段净贡献约 0.22 个百分点。切换为阿拉伯文字的片段贡献了大部分提升；在两种提示下都生成阿拉伯文字的片段中，整体准确率也有所提高。*

开头提到的片段就是这种转换的一个例子。保存的预测结果如下：

**参考文本：** هذا معناه انك انسان ضعيف وخواف

**英文提示输出：** அதன் எனக் தான் தவிர் குவாஸ்.

**阿拉伯语提示输出：** هذا معناه إنك إنسان ضعيف وخواف.

英文指令明确要求使用阿拉伯文字，但在一些片段上，模型输出却使用了泰米尔文、天城文、拉丁字母、西里尔字母或其他文字系统。这两种指令的措辞也不同，因此仅凭这项比较无法区分指令语言和指令内容各自带来的影响。

## 影响来自指令语言还是措辞？

为了区分这两个因素，下一项测试将英文指令翻译成阿拉伯语，并将阿拉伯语指令翻译成英语。这样便可在相同的 SADA 片段上进行 2×2 比较：每一行大致固定所要求的内容，而各列则改变指令语言。翻译尽可能保留了原指令的意图，但任何翻译都无法保留所有细微差别。

| 指令内容 | 英文 WER / CER | 阿拉伯语 WER / CER |
| --- | --- | --- |
| 原英文提示内容 | 56.55% / 38.00% | 46.08% / 25.33% |
| 原阿拉伯语提示内容 | 51.17% / 33.10% | 45.27% / 24.85% |

在原英文指令内容下，将提示语言切换为阿拉伯语后，WER 降低了 10.47 个百分点。在另一种指令内容下，将语言从英语切换为阿拉伯语后，WER 降低了 5.90 个百分点。这两种效果相差 4.57 个百分点（95% 的源录音重采样区间：3.38 至 5.62 个百分点），构成一种交互效应：提示语言的影响取决于措辞。

同一种语言内部，措辞也会产生影响。在英语中，第二种指令的内容使 WER 降低了 5.38 个百分点。在阿拉伯语中，内容差异带来的变化为 0.81 个百分点。没有任何单一数值可以概括阿拉伯语指令普遍带来的好处；结果仅适用于这些提示和这个测试集。

## 提示效应在模型的哪个环节出现？

模型架构有助于定位这种影响。音频会经过 Parallel Expert Encoder：一个 ASR 分支处理声学特征，而一个冻结的说话人分段（diarization）分支提供说话人活动信息。一个投影层将合并后的帧映射到语言模型的嵌入空间。这些投影后的帧会替换用户消息中的音频占位符。随后，Nemotron 3.5 Lightning 语言模型会在同一序列中读取文本指令和音频嵌入，并逐个 token 预测转写文本。

[![在两种提示下，编码器对八个片段生成了完全相同的音频嵌入。另一项测试中，英文提示下有 62% 的片段，其首个携带文字系统信息的 token 为阿拉伯语；阿拉伯语提示下这一比例为 93%。](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/rWUFflQeIjUkVJOa7gCOM.png)](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/rWUFflQeIjUkVJOa7gCOM.png)

*图 2. 根据技术报告中描述的模型架构绘制的简化实验示意图。在检查的八个片段中，两种提示下编码器输出以及进入语言模型的音频嵌入完全相同。柱状图展示了另一项 6,189 个片段探测中，首个携带文字系统信息的选定 token 所属的文字类别；跳过了此前不含文字系统信息的 token，并使用 tokenizer 字节对部分 UTF-8 前缀进行分类。*

对于这八个片段，英语和阿拉伯语提示下的编码器输出逐位相同，插入语言模型输入音频位置的嵌入也相同。提示还改变了周围的文本，可能也改变了音频嵌入对应的 token 位置。语言模型处理每个序列后，其音频位置的隐藏状态出现了差异。这表明，对于这些片段，观察到的分歧出现在音频编码之后；但这并不能确定某个特定指令特征或内部回路的作用。

另一项探测考察了首个携带文字系统信息的选定 token：跳过更早的不含文字系统信息的 token，并使用 tokenizer 字节对部分 UTF-8 前缀进行分类。在英文提示下，3,825 个 SADA 片段的首个此类 token 被判定为阿拉伯语，590 个被判定为泰米尔文。在阿拉伯语提示下，5,767 个片段中首个此类 token 为阿拉伯语，178 个为泰米尔文。这些计数与最终转写文本所用的文字系统高度吻合。在英文提示生成的转写文本以非阿拉伯文字为主的片段中，返回的 top 20 token 中往往没有阿拉伯语候选项；这些列表中的阿拉伯语候选项平均占 3% 的概率质量。这项探测显示，文字系统的差异通常在首次生成携带文字系统信息的 token 时就已显现。返回的 top 20 并不能衡量该列表之外的阿拉伯文字 token 所获得的概率。

综合来看，这些观察结果表明，指令会影响语言模型如何将编码后的音频转写成文字，且差异从首个携带文字系统信息的 token 开始显现。但它们无法证明模型在内部如何表示口语。

## 在英文提示中注明阿拉伯语有帮助吗？

如果在英文中明确注明阿拉伯语，能否获得类似的提升？在模型和推理设置保持不变的情况下，对全部 6,189 个 SADA 片段测试了两种英文替代提示。一种仅为“Transcribe this Arabic audio.”。另一种保留原提示，只将“Language: as spoken”替换为“Language: Arabic”。

| 提示 | WER | CER | 泰米尔文字输出 |
| --- | --- | --- | --- |
| 原英文提示 | 56.55% | 38.00% | 585 |
| “Transcribe this Arabic audio.” | 54.24% | 35.22% | 336 |
| 原英文提示，使用“Language: Arabic” | 57.51% | 37.89% | 507 |
| 阿拉伯语指令 | 45.27% | 24.85% | 172 |

与原英文指令相比，简短的英文请求使 WER 降低了 2.31 个百分点；阿拉伯语指令又使 WER 进一步降低了 8.97 个百分点。仅将语言字段改为“Arabic”并未改善 WER。

## 还有哪些因素会影响文字系统的选择？

其他探测测试了语言识别、解码约束和消息位置对文字系统选择的影响。

### 语言识别显示出类似的泰米尔文关联

在要求模型用英语说出所听到的语言时，它对 714 个 SADA 片段回答“泰米尔语”。其中包括原英文转写提示将 585 个片段转写为泰米尔文字时对应的 428 个片段。语言识别提示同样使用英语，因此结果可能受到相同提示敏感性的影响。这表明泰米尔文关联在不同任务中反复出现；但它并不能独立证明音频被识别为泰米尔语。

### 测试仅允许阿拉伯文字的解码约束

一项解码约束屏蔽了包含非阿拉伯字母的 token，同时仍允许数字、标点和空格。将该约束应用于原英文提示后，WER 从 56.55% 上升至 75.85%。在 1,267 个片段中，输出完全不含字母；许多回答使用了允许的符号，或一直生成到长度上限。在这项实验中，限制可用文字系统并未提高转写准确率。

### 消息位置和方言提示的影响较小

将阿拉伯语指令从用户消息移到系统消息后，泰米尔文字输出从 172 次降至 32 次，而 WER 从 45.27% 升至 47.93%。使用其他错误文字系统的输出有所增加，触及生成长度上限的次数也从 21 次升至 57 次。为每段 SADA 音频指定沙特方言，使 WER 增加了 0.23 个百分点；使用每段音频标注的方言，则使 WER 降低了 0.04 个百分点。将每段 Casablanca 音频的国家标签用作方言提示，使该数据集的 WER 降低了 0.60 个百分点。这些控制措施都未能复现阿拉伯语用户指令带来的较大提升。

## 这一提升在六个阿拉伯语测试集上是否成立？

匹配实验在统一推理设置下，测量了更改指令对一个数据集的影响。随后，我们在全部六个测试集上运行了阿拉伯语指令。作为对比，我们使用同一固定版本的评分器，重新评分了此前采用英文提示生成的预测结果。这项六数据集对比中，英文和阿拉伯语使用了不同的推理运行和硬件，因此它提供的是更广泛的趋势证据，而非第二次完全匹配的提示实验。

| 测试集 | 音频片段数 | 先前英文 WER / CER | 阿拉伯语 WER / CER |
| --- | --- | --- | --- |
| SADA | 6,189 | 56.41% / 37.85% | 45.27% / 24.85% |
| Common Voice 18 | 10,471 | 12.39% / 4.58% | 11.75% / 4.05% |
| MASC clean | 8,612 | 23.55% / 8.93% | 19.47% / 5.15% |
| MASC noisy | 9,394 | 37.26% / 16.07% | 32.14% / 11.17% |
| MGB-2 | 5,365 | 14.50% / 6.25% | 13.38% / 5.43% |
| Casablanca | 6,726 | 71.92% / 40.85% | 63.32% / 29.27% |
| **六个测试集的非加权平均值** | **46,757** | **36.01% / 19.09%** | **30.89% / 13.32%** |

所有测试集上的两项指标均有所下降。平均 WER 降低了 5.12 个百分点，CER 降低了 5.77 个百分点。此处的平均值是六个语料库层面分数的非加权平均值，并非汇总所有音频片段后计算出的单一分数。这里的英文 SADA 结果 56.41% 来自先前的运行；上文的 56.55% 则来自匹配重跑。

Open Universal Arabic ASR Leaderboard 自 2026 年 11 月 25 日 起收录 Nemotron 3.5 Transcribe。截至 2026 年 12 月 9 日，其[公开条目](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard/blob/main/app.py)报告的平均 WER 为 37.55%，平均 CER 为 20.80%。本文报告的 WER 30.89% 和 CER 13.32% 来自我们单独进行的阿拉伯语指令评估。Nemotron 3.5 Transcribe 是一款通用多语言转录模型，而排行榜上专为阿拉伯语构建的模型报告了更低的平均分。如果提示测试后，模型在你的目标方言或领域上仍存在准确率差距，可以考虑微调。本文末尾的资源中包含沙特方言微调教程。

## 基准覆盖范围与地区表现

这六个测试集涵盖不同类型的阿拉伯语语音，包括 Common Voice 18 中的朗读句子、MASC 中的 YouTube 录音、MGB-2 中的广播语音、SADA 中的沙特电视节目，以及 Casablanca 中的电视剧。

SADA 提供说话人方言标签；Casablanca 则涵盖北非、埃及、黎凡特和阿拉伯半岛的八个国家组。

汇总分数可能会掩盖不同地区语音变体之间的转录准确率差异。例如，在使用阿拉伯语指令时，Casablanca 的整体 WER 为 63.32%，而标注为埃及的 825 段音频 WER 为 43.97%。

### SADA：按说话人方言标签划分的结果

| 说话人方言标签 | 音频片段数 | 英文 WER | 阿拉伯语 WER |
| --- | --- | --- | --- |
| Najdi | 1,703 | 52.44% | 40.56% |
| Khaliji | 1,150 | 67.00% | 53.11% |
| Hijazi | 809 | 56.66% | 42.04% |

### Casablanca：按国家标签划分的结果

与六数据集对比一样，Casablanca 的英文结果来自先前的运行，阿拉伯语结果则来自在不同硬件上的单独运行。

| 国家标签 | 音频片段数 | 先前英文 WER | 阿拉伯语 WER |
| --- | --- | --- | --- |
| Algeria | 843 | 103.71% | 86.10% |
| Egypt | 825 | 49.55% | 43.97% |
| Jordan | 848 | 43.69% | 37.06% |
| Mauritania | 948 | 95.69% | 85.61% |
| Morocco | 1,045 | 94.76% | 87.26% |
| Palestine | 667 | 54.16% | 48.11% |
| UAE | 813 | 62.37% | 52.03% |
| Yemen | 737 | 64.97% | 58.70% |

不同组之间的差异可能既与语音内容和录音条件有关，也与方言有关。当插入错误使错误数超过参考文本的词数时，WER 可能会超过 100%。

这些结果也有局限性。评估使用了六个已发布基准的测试集；用于匹配对比的 SADA 主要包含 Najdi、Khaliji 和 Hijazi 语音。在使用阿拉伯语指令时，Casablanca 的 WER 在六个测试集中最高，为 63.32%。本次测试的指令只是开发者可能编写的众多指令中的少量样本。

## 分数的计算方式

所有条件的评分均使用排行榜中[未经修改的 `eval.py`，提交版本为 `070341f8`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/070341f8f49fddd723a3f4c40340a543b86eeb26/eval.py)。在比较之前，评分器会对参考文本和预测文本应用相同的规范化处理：移除指定标点和阿拉伯语变音符号，规范化特定的 hamza 和 alef 形式，将东阿拉伯数字转换为西阿拉伯数字，并把单独出现的 و 与后续单词连写。例如，إلى 和 الى 会被视为相同。比较时会保留拉丁字母，包括语码混用文本。对于每个测试集，WER 是所有音频片段的词错误总数除以参考文本总词数。

## 测量与可复现性说明

匹配对比运行在一台 NVIDIA DGX Station GB300 上，使用 [BF16 checkpoint 修订版本 `9d8cd6b7`](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B/tree/9d8cd6b79bfdd427b6558a5fdbf76fcaf8c75341)、vLLM 0.32.0、[NeMo Speech 插件的提交版本 `2ed70ab`](https://github.com/NVIDIA-NeMo/Speech/commit/2ed70aba1104df1940af0d6a0b811d3e255f3053)、16 kHz 音频、温度 0，并关闭了模型的思考模式。两种指令都放在音频之前的用户消息中。请求按批次交替运行；全部 6,189 段音频均在两种指令下完成处理，没有失败或缺失的请求。

评分使用的是排行榜中未经修改、提交版本为 [`070341f8`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/070341f8f49fddd723a3f4c40340a543b86eeb26/eval.py) 的评分器。它会先规范化参考文本和预测文本，再计算语料库层面的 WER 和 CER。在所有条件下，解码输出在评分前均通过了模型卡中的生成循环护栏。该机制会合并长串完全重复的序列。

对源录音进行重采样，并保持两种提示对应的预测结果配对后，WER 改善幅度的 95% bootstrap 区间为 **9.94–12.65 个百分点**。这估计的是录音样本带来的不确定性，并不衡量重新运行推理产生的变化。

## 实验结果说明了什么

在提示实验中，将原始指令翻译成阿拉伯语，取得了大部分提示带来的提升（SADA 上 11.28 个 WER 百分点中的 10.47 个）；仅用英文指出目标语言是阿拉伯语则没有效果。对检查过的八段音频，在两种指令下，音频编码器生成的表示完全相同，而语言模型的隐藏状态则有所不同。在另一项独立测试中，我们发现提示的影响最早可追溯到第一个包含带有文字系统信息的 token。差异似乎出现在语言模型内部，但这些测试无法充分解释其原因。

阿拉伯语指令带来的提升出乎意料，因为除上下文偏置关键词外，训练使用的都是英文指令提示。

更广泛的六数据集对比显示，每个测试集上的表现改善方向一致，不过这些测试使用了不同的运行和硬件。对于遵循指令的语音模型，指令应与解码器和评分器一样，纳入评估流程。对于本次评估的阿拉伯语语音，在英文指令之外测试目标语言指令，无需更改模型权重也能显著提高准确率。实际部署时，应针对所用提示和语音测量这一收益的幅度。

在实际使用中，如果要用 Nemotron 3.5 Transcribe 处理阿拉伯语音频，可以从上面的阿拉伯语指令开始，并将其放在音频之前的用户消息中。不要依赖在英文指令中提及阿拉伯语，也不要在解码时屏蔽非阿拉伯文字 token；这两种方法在这些测试中都没有带来相同的提升。之后，应使用统一的评分器（例如排行榜的 `eval.py`），在具有代表性的自有音频样本上评估英文和阿拉伯语指令，再做选择。

## 开始使用

Nemotron 3.5 Transcribe 是一款可在 Hugging Face 上获取的开放权重模型。要在自有音频上测试阿拉伯语指令，或进一步适配特定方言，可以从以下资源入手：

- 从 [NVIDIA Nemotron 3.5 Transcribe 模型卡](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B)下载权重。模型卡也介绍了本实验使用的生成循环护栏。
- 阅读 [Nemotron 3.5 Transcribe 技术报告](https://research.nvidia.com/labs/nemotron/files/NVIDIA-Nemotron-3.5-Transcribe-Technical-Report.pdf)，了解架构和评估细节。
- 在 [NVIDIA Nemotron 3.5 Transcribe 与 Granary v2 发布文章](https://huggingface.co/blog/nvidia/nemotron-transcribe-granary)中查看模型的其他指令模式，包括翻译和带说话人归属信息的转录。
- 使用排行榜的 [`eval.py`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/main/eval.py)评估自有运行结果，并在 [Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard)上比较模型。
- 通过 [Fine-Tuning NVIDIA Nemotron for Saudi Arabic Dialects](https://developer.nvidia.com/blog/fine-tuning-nvidia-nemotron-for-saudi-arabic-dialects-with-a-path-to-other-languages/)将模型适配沙特方言。这是一套面向 Nemotron 3.5 ASR、使用 SADA 的 NeMo 工作流。
- 通过 [How to Fine-Tune Nemotron 3.5 ASR for Your Language, Domain, or Accent](https://huggingface.co/blog/nvidia/fine-tuning-nemotron-35-asr)，将同样的方法用于其他方言和领域。

## 本文提及的模型 1

## 本文提及的 Spaces 1

来自这位作者的更多内容

## 微调 NVIDIA Nemotron 3.5 Decision：用于 Agent 中的模型交接

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/65df9200dc3292a8983e5017/Vs5FPVCH-VZBipV3qKTuy.png)

16

2026 年 12 月 17 日

## NVIDIA Kumo-Labs 表格语言预测模型将表格上下文学习带入 LLM

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/65df9200dc3292a8983e5017/Vs5FPVCH-VZBipV3qKTuy.png)

50

2026 年 12 月 15 日

### 社区

## 本文提及的模型 1

## 本文提及的 Spaces 1
