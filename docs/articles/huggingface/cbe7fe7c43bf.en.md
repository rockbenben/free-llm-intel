---
vendor: huggingface
title: VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs
original_title: 
url: https://huggingface.co/blog/qvac/visionpsy2-blog
date: 2026-03-02
lang: en
captured: 2026-12-04
extractor: readability-v1
status: ok
body_sha: 7f1c5beb1be8
---


# VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs

Team Article

Published December 3, 2026

Today, Tether AI Research is proud to announce VisionPsy2, the next generation of our lightweight, on-device multimodal model family.

Until now, running vision-language models on edge devices meant choosing between poor quality or poor performance. Small models struggle with basic tasks and even 2B–4B parameter models overheat mobile chips, drain battery life, and introduce unacceptable multi-second response delays. VisionPsy2 solves these problems.

VisionPsy2 introduces two state-of-the-art models engineered specifically for edge execution: our flagship **VisionPsy2-850M** and our newly compressed, **ultra-compact VisionPsy2-490M**. Built upon an extensively enhanced post-training and failure-analysis pipeline, coupled with principled geometric depth and vocabulary pruning, these models set a new standard for intelligence per parameter.

| Resource | What it is | Link |
| --- | --- | --- |
| **🏆 VisionPsy2-850M** | Quality-focused ~850M flagship model. #1 rank overall across all evaluated VLMs below 4B | [Open the model card](https://huggingface.co/qvac/VisionPsy2-850M) |
| **⚡ VisionPsy2-490M** | Ultra-compact ~490M model created via 2-Sign Test depth pruning, MLP width pruning, and vocab surgery. #1 in sub-0.5B cohort. | [Open the model card](https://huggingface.co/qvac/VisionPsy2-490M) |
| **📦 GGUF weights** | Quantized (Q4, Q8) builds for on-device deployment in llama.cpp and the QVAC SDK. | [VisionPsy2-850M-GGUF](https://huggingface.co/qvac/VisionPsy2-850M-GGUF) · [VisionPsy2-490M-GGUF](https://huggingface.co/qvac/VisionPsy2-490M-GGUF) |
| **🐙 GitHub Repository** | Deployment scripts and runtimes across Transformers, vLLM, llama.cpp, and QVAC sdk. | [tether-ai-research/qvac-visionpsy2](https://github.com/tether-ai-research/qvac-visionpsy2) |

## **Key Highlights**

- **VisionPsy2-850M punches far above its weight:** Our flagship model VisionPsy2-850M averages **69.30** across 26 multimodal benchmarks¹, the highest score of any VLM below 4B parameters we evaluated. It outperforms models up to 5.3× its size, including Qwen3.5-2B (2.4x), LFM3-VL-2B (2.3x), LFM2.5-VL-3B (3.7x), Ministral-3-3B (4.5x) and Gemma4-E4B (5.3×), and performs on par with InternVL3.5-4B at 5.6× fewer parameters.
- **The most capable VLM you can run on a phone:** VisionPsy2-850M answers in under 4 seconds using 1.2 GB of memory on a Galaxy S26+², while every model of comparable accuracy is 1.8–3.9x slower and needs 1.5–3.9x more memory. VisionPsy2-490M keeps 88% of its performance while answering 23% faster (2.9 s) with 36% less memory (0.8 GB).
- **Pruned to 490M, still ahead of its 0.8B source:** Using depth, MLP width and vocabulary pruning, followed by distillation-based recovery, we cut 44% of [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B)'s parameters, and the resulting VisionPsy2-490M still scores higher than the original (60.98 vs 59.70). It outperforms every competing VLM up to 1.1B we evaluated, as well as models up to 7x its size.
- **Both models lead their weight class by a significant margin:** VisionPsy2-850M and VisionPsy2-490M each score more than 9 points above the next-best VLM of similar size.
- **A generational leap, now multi-image and multi-turn:** At a similar size as our previous VisionPsy-Nano-460M, VisionPsy2-490M scores 9 points higher on average, and VisionPsy2-850M extends the gain to more than 17 points. Both models are new to the VisionPsy family in reasoning across multiple images and holding aligned, multi-turn conversations, with VisionPsy2-850M scoring higher on alignment than Qwen3.5-4B, a model 5.5x its size³.
- **Built for real on-device tasks:** VisionPsy2-850M reads documents, charts and text in images on par with 2B models (95.6 on DocVQA, 81.2 on ChartQA), follows detailed instructions better than most models up to 4B (58.4 on MM-IFEval), and rarely makes up objects that aren’t there (88.1 on POPE).
- **Open and runs everywhere, from phone to server:** Both models are released under Apache 2.0 with open weights in safetensors and GGUF for research and educational purposes. They run out of the box in Transformers and vLLM on servers, and in llama.cpp and the QVAC SDK on device.

## **Copyright Complaints**

We will take appropriate actions in response to notice of copyright infringement. If you believe your work has been used or copied in a manner that infringes upon your intellectual property rights, please email [data-apps@tether.io](mailto:data-apps@tether.io) identifying and describing both the copyrighted work and alleged infringing content to file a notice of infringement.

## **Broader Vision**

Building on VisionPsy2, Tether Data, S.A. de C.V. (“Tether AI Research”, “we”, “our”) is working toward a basic principle: visual intelligence should live where the images are, right on the user’s own device.

Camera feeds, screenshots, documents and IDs represent some of our most sensitive data. VisionPsy2 shows that a sub-1B model can process this information locally, without sending a single image to the cloud. We view VisionPsy as the perception layer of local AI:

- **Physical Hardware:** Enabling phones, wearables, and robots to interpret the world in real time, where privacy, latency and low power consumption are non-negotiable.
- **Autonomous Agents:** Giving local agents the ability to read screens, navigate user interfaces, and take action on the user’s behalf.

[![image5](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/vGU3H2a5ByPAPd_kUlT1E.png)

*Figure 1: Model size vs. overall score across 26 vision-language benchmarks. VisionPsy2 establishes an aggressive new Pareto frontier, expanding the green shaded envelope over prior architectures up to 4B.*

[![image6](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/QoEYf7fnmy3zUq2HuEonR.png)

*Figure 2: Average score over 26 multimodal benchmarks. Every larger model shown scores below VisionPsy2-850M.*

# Where VisionPsy2 Leads: Core Capability Areas

To provide a granular, rigorous evaluation of real-world multimodal capabilities, we structured our expanded evaluation suite into four core domains spanning 26 standardized benchmarks: (1) Document Understanding & OCR, (2) Visual Perception, (3) Reasoning & Knowledge, and (4) Instruction Following & Reliability. All benchmarks are evaluated identically using our unified VLMEvalKit pipeline with Qwen3.6-27B serving as the judge for open-ended questions.

| Capability Area | Evaluated Benchmarks | VisionPsy2-850M | VisionPsy2-490M | Qwen3.5-2B | Qwen3.5-0.8B |
| --- | --- | --- | --- | --- | --- |
| Document Understanding & OCR | TextVQA, DocVQA, InfoVQA, ChartQA, OCRBench, OCRBench_v2, OmniDoc, CCOCR | **77.8** | 68.1 | 77.3 | 70.1 |
| Visual Perception | MMBench v1.1, MME-P, SEEDBench, RealWorldQA, BLINK, MME-RealWorld, MUIRBench, MMIU | **67.5** | 61.5 | 66.3 | 57.8 |
| Reasoning & Knowledge | MMStar, MME-C, MMMU, AI2D, ScienceQA, MathVista, MMVet, BabyVision | **63.6** | 51.9 | 64.3 | 51.0 |
| Instruction Following & Reliability | MM-IFEval, POPE (F1) | **73.2** | 67.6 | 70.4 | 62.7 |
| **Overall Normalized Average** | **Mean across all 26 evaluation benchmarks** | **69.30** | **60.98** | **69.25** | **59.70** |

*Table 1: Normalized capability scores (0–100 scale) across core domains. VisionPsy2-850M even outperforms Qwen3.5-2B, the larger 2B tier of the base model family we post-trained in Document Understanding & OCR, Visual Perception, and Instruction Following & Reliability. MME Perception and MME Cognition are averaged into a single MME score when computing the overall average*

For the exhaustive, benchmark-by-benchmark breakdown across all 26 public benchmarks, see our model cards at [qvac/VisionPsy2-850M](https://huggingface.co/qvac/VisionPsy2-850M) and [qvac/VisionPsy2-490M](https://huggingface.co/qvac/VisionPsy2-490M).

[![image4](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/UM-M7Fy_HxXHGmdEo-j4F.png)

*Figure 3: Performance breakdown for the ultra-compact VisionPsy2-490M against the ~0.45B–0.5B edge cohort.*

# **In-Depth Strengths Analysis**

A rigorous inspection of our 26-benchmark evaluation suite reveals several distinct technical advantages that explain why VisionPsy2 performs so effectively relative to its parameter scale:

## **1. Document Understanding & Dense OCR: Cloud-Level Fidelity on Device**

Small models historically crumble when presented with dense document scans, complex receipts, technical charts, and arbitrary infographics. VisionPsy2-850M scores a remarkable 77.78 capability average in Document Understanding & OCR, outscoring every model below 4B parameters. Key results include:

· **DocVQA (95.55%):** DocVQA reaches 95.55% accuracy, nearly matching Qwen3.5-2B (95.83%) and beating InternVL3.5-2B (91.94%).

· **ChartQA (81.20%):** ChartQA scores 81.20%, surpassing Qwen3.5-2B (79.84%), MiniCPM-V-4.7 (75.88%), and InternVL3.5-1B (79.00%).

· **OmniDocBench (70.80%):** On OmniDocBench, a grueling full-page layout and table extraction test, VisionPsy2-850M scores 70.80%, outstripping Qwen3.5-2B (66.20%), InternVL3.5-4B (67.50%), and AndesVL-4B (62.00%).

· **OCRBench (87.50%):** OCRBench reaches 87.50% (and OCRBench_v2 scores 49.43%), establishing reliable reading of low-contrast, rotated, and skewed text.

## **2. Scientific Reasoning & Knowledge Grounding**

Visual reasoning requires integrating external world knowledge with tight spatial and diagrammatic grounding. VisionPsy2-850M registers an unprecedented 63.55 capability score in Reasoning & Knowledge, dramatically outpacing its 0.8B–1B peers:

· **ScienceQA (88.89%):** Reaches 88.89% on ScienceQA, demolishing Qwen3.5-0.8B (73.38%), InternVL3.5-1B (83.74%), and FastVLM-0.5B (84.68%).

· **MathVista (68.70%):** Scores 68.70% on MathVista, outpacing 2B+ models including LFM2.5-VL-3B (67.50%), InternVL3.5-2B (63.20%), and Ministral-3-3B (62.10%).

· **AI2D Diagram Reasoning (79.27%):** Reaches 79.27% on AI2D science diagram reasoning, exceeding Qwen3.5-0.8B (66.71%) by +12.56 points.

## **3. Visual Perception & Fine-Grained Object Grounding**

Compact VLMs frequently hallucinate object presence or misidentify subtle spatial relations. In Visual Perception (67.49 average), VisionPsy2-850M leads Qwen3.5-2B (66.33), MiniCPM-V-4.7-1B (65.03), and InternVL3.5-1B (55.8):

· **MME Benchmark:** Achieves 79.69 on MME Perception and 89.20 on MME Cognition, outscoring Qwen3.5-2B (77.99 / 67.59), Qwen3.5-0.8B (66.91 / 60.09), and InternVL3.5-1B (68.61 / 64.87) across both dimensions.

· **RealWorldQA (70.98%):** RealWorldQA reaches 70.98%, confirming robust scene understanding in dynamic real-world environments.

· **POPE (88.07 F1):** High POPE score (88.07 F1) confirms extreme resistance to object hallucination under adversarial visual queries.

## **4. Instruction Following & Output Reliability**

On MM-IFEval, which strictly grades adherence to multi-part, negative, and structured formatting constraints (e.g., 'reply in JSON only', 'limit response to exactly two sentences', 'start with word X'), VisionPsy2-850M scores 58.35%. This soundly beats larger models including Qwen3.5-2B (52.10%), InternVL3.5-2B (44.73%), and AndesVL-2B (34.29%). The model avoids common edge failure modes such as output rambling, JSON truncation, and repetitive doom-loops.

# **Beyond Standard SFT: The Post-Training Pipeline for VisionPsy2**

Both VisionPsy2-850M and VisionPsy2-490M are built on the Qwen3.5-0.8B foundation and run in non-thinking mode with identical image preprocessing, visual-token budgets, and chat templates. Achieving a +9.6-point jump on our 26-benchmark suite - lifting VisionPsy2-850M to 69.30 (outperforming Qwen3.5-2B at 69.25 with less than half the parameters) and bringing the ultra-compact VisionPsy2-490M to 60.98 (ahead of the unpruned Qwen3.5-0.8B baseline at 59.70) - required moving beyond standard supervised fine-tuning.

Across both models, our post-training recipe combines three core pillars:

- Logit-level knowledge distillation (BiLD) from a same-family 2B teacher to break past the early SFT plateau of sub-1B models.
- Multi-round specialist reinforcement learning (GRPO) combined via task-vector merging, accumulating gains across diverse visual capabilities without catastrophic interference.
- On-policy human alignment with capability replay and anchors, delivering reliable multi-turn assistant behavior without eroding visual reasoning.

While the underlying principles are shared, each model uses a tailored pipeline suited to its parameter budget.

## 1. VisionPsy2-850M Post-Training

VisionPsy2-850M retains the full Qwen3.5-0.8B architecture. Its post-training pipeline proceeds in three stages:

- **Knowledge-Distilled SFT & Weight Souping:** Plain supervised fine-tuning plateaus quickly at sub-1B scale. Every SFT stage therefore pairs cross-entropy loss on assistant tokens with top-8 BiLD logit distillation from [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B), gently adapting the vision encoder while applying higher learning rates to the projector and language backbone. We first train a general 2.52M-row trunk drawn from [Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3), [FineVision](https://huggingface.co/datasets/HuggingFaceM4/FineVision), and [MM-IFInstruct-23k](https://huggingface.co/datasets/ChrisDing1105/MMIF-23k). From there, we train eight specialist SFT arms across four curated recipes, blending 30% trunk replay with 70% targeted real-image, synthetic, and chain-of-thought data, and combine them into a uniform weight soup (~7.5M total samples seen). The resulting soup outperforms every individual arm, lifting our internal benchmark development average from 58.88 (stock) to 64.60.
- **Multi-Round Specialist GRPO & Task-Vector Merging:** To push beyond supervised imitation, we run roughly 40 short GRPO specialist runs across multiple rounds, using pass@8 prompt filtering so training focuses on examples where the model shows partial competence. Rewards are matched to each domain: strict programmatic verifiers for OCR transcription (edit distance), key-information extraction (ANLS), tables (TEDS), bounding boxes (IoU), and exact-answer math or science; and [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) as an LLM judge for constraint-heavy instruction following and open-ended visual descriptions. Rather than chaining long sequential RL runs, we train specialists in parallel from the same checkpoint and merge their task vectors back into the base. Because parallel specialists move in nearly orthogonal directions, merging preserves their gains while averaging out run noise, lifting our internal development average from 64.60 to 68.85.
- **Human Alignment via On-Policy DPO & Alignment GRPO:** To evaluate real-world assistant behavior, we built AlignEval, an in-house 3,262-item English and Chinese benchmark on held-out FineVision images, graded by an independent judge (Qwen3.6-27B) across 15 behaviors including QVAC VisionPsy2 identity, rejecting false premises, clarifying ambiguous requests (balanced by clear twin prompts to prevent over-refusal), resisting sycophancy, and multi-turn consistency. Starting from the 68.85 capability checkpoint (AlignScore 46.9), we run two on-policy DPO stages built from the model's own passing and failing responses plus minimal stylistic edits, then merge them (reaching AlignScore 55.3 and 69.18 dev average). We follow this with four rounds of alignment GRPO mixing alignment prompts with capability replay and automated detectors for loops, prompt leaks, and identity errors. The final VisionPsy2-850M reaches an AlignScore of 67.7, up from 43.0 on stock Qwen3.5-0.8B and ahead of Qwen3.5-4B (59.7), while maintaining full benchmark strength (69.30 on the 26-benchmark suite).

## 2. VisionPsy2-490M Post-Training

VisionPsy2-490M post-training starts from the compressed, vocabulary-trimmed 490M architecture (16 decoder layers, slimmed MLP width, and Latin-focused vocabulary) produced by the structural compression pipeline below. Because sub-0.5B models are far more sensitive to distribution shift and off-policy supervision, each stage is adapted for compact capacity:

- **BiLD KD-SFT Trunk, Targeted Anneals & TIES Merging:** Starting from the compressed 490M model with frozen embeddings, we train a 2.52M-row BiLD logit-distilled trunk from [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) - the single largest performance leap in the 490M pipeline - followed by sequential annealing stages targeting dense document parsing (OCR, tables, handwriting, and JSON KIE), receipts and forms, multi-image reasoning, and printed math and science. We then branch six single-fix anneals from the lead SFT checkpoint and combine five of them (covering instruction following, recognition, math, and scene text) using [TIES merging](https://arxiv.org/abs/2306.01708) on task vectors.
- **Light On-Policy DPO & Five Rounds of Specialist GRPO:** Next, we apply a single light pass of on-policy DPO on 38.7k rejection-sampled MM-IFInstruct pairs to sharpen constraint adherence without introducing verbosity. From there, we execute five rounds of specialist GRPO with pass@8 prompt filtering and additive task-vector merges, targeting instruction following, programmatic reasoning, strict output formatting, open generation, visual knowledge, read-then-compute document math, counting, and calibrated naming (rewarding accurate descriptions over guessing an entity's name). Just as with the 850M model, parallel specialist vectors remained nearly orthogonal (cosine similarity 0.05-0.10), enabling clean merges across all five rounds.
- **Light-Touch On-Policy Alignment with Capability Anchors:** To align the 490M model without eroding its multimodal accuracy, we generated ~10.5k on-policy preference pairs by sampling four responses per prompt from the 490M checkpoint and having [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B) judge and lightly polish the best candidate. To preserve document-to-Markdown parsing and prevent yes/no bias, we paired these preference examples with capability anchor rows (anchoring the model to its prior answers via the NLL term) and a balanced yes/no anchor pool. This final light alignment pass lifts AlignScore from 33.1 to 45.0, surpassing stock Qwen3.5-0.8B (43.0), at a cost of only ~0.2 points in average benchmark score, yielding the released VisionPsy2-490M (60.98 across 26 benchmarks).

## **Pruning & Compression: Engineering VisionPsy2-490M**

One of the major breakthroughs of this release is VisionPsy2-490M. Rather than training a sub-0.5B model from scratch on billions of tokens, which often results in under-capacity representations, we created VisionPsy2-490M by compressing Qwen3.5-0.8B using a mathematically principled multi-stage pipeline: progressive geometric depth pruning via the 2-Sign Test, structured MLP-only width pruning, and vocabulary surgery, stabilized with staged logit and hidden-state recovery distillation.

## 1. Geometric Depth Pruning via the 2-Sign Test

Traditional depth-pruning methods search for 'idle' layers that change the residual stream the least. While large 3B–13B models contain many near-identity layers, capable sub-1B models have lesser idle computation; every layer actively transforms the representation, frequently acting in coupled 'push-pull' pairs where one layer steps forward and the next corrects or restrains it. Excising a corrective layer unbalances the trajectory for all downstream blocks.

In Pre-Norm decoders (LayerNorm/RMSNorm), each block updates the residual stream according to hi+1=hi+Δih_{i+1} = h_i + \Delta_i, where the vector Δi\Delta_i represents the directional update (the 'step') contributed by layer ii. Because normalization satisfies N(λh)=N(h)N(\lambda h) = N(h) for any positive scale λ>0\lambda > 0, subsequent blocks inspect only the direction of the stream (h^i=hi/∥hi∥)(\hat{h}_i = h_i / \Vert h_i \Vert), never its length. Rather than measuring transformation size, our selection rule evaluates two parameter-free geometric conditions across visual tokens in a single forward pass:

- **Test A (Trajectory Curvature & Reversal):** Does layer ii turn back against the step taken by layer i−1i-1? We measure directional alignment between consecutive updates: cos⁡(Δi−1,Δi)<0\cos(\Delta_{i-1}, \Delta_i) < 0. If consecutive updates share a heading (cos⁡>0)(\cos > 0), adjacent layers can absorb an excised block by lengthening their step. If an update points in opposition (cos⁡<0)(\cos < 0), the two layers act as an indivisible step-and-correction unit; deleting the correction leaves the prior step uncompensated for all downstream layers.
- **Test B (Radial Stream Cancellation):** Does layer ii cancel information already accumulated in the stream? Projecting an update along the normalized stream (Δi⋅h^i)(\Delta_i \cdot \hat{h}_i) reveals whether it reinforces or subtracts accumulated features. When positive, the layer builds upon previous representations. When negative (rˉi<0)(\bar{r}_i < 0), the layer actively cancels features written by earlier layers or the vision encoder; removing it causes unwanted representations to persist through to the final readout.

Zero cosine is the natural, threshold-free boundary for both tests. Layers with zero violations (vi=0)(v_i = 0) are designated free layers—they neither reverse their predecessor nor cancel accumulated stream content, making them safe to remove. When target pruning exceeds the free layer budget, candidate layers are ranked lexicographically by (vi,bi,−rˉi)(v_i, b_i, -\bar{r}_i), prioritizing avoiding global stream cancellations over local step reversals. Calibration executes in a single forward pass over 2,000 samples with zero gradient computation. Pruning is executed progressively in a stepped ladder: 24L → 20L → 18L → 16L, recovering the network at each intermediate stage.

## 2. Width Pruning: MLP-Only Intermediate Compression

To compress the network beyond depth pruning, we execute structured width pruning strictly on the intermediate dimensions of the feed-forward MLPs, leaving multi-head attention and Gated DeltaNet linear-attention heads completely untouched. Because the MLP blocks contain ~53% of decoder parameters (i.e., 3×dintermediate×dhidden3 \times d_{\text{intermediate}} \times d_{\text{hidden}} per layer), pruning intermediate neurons absorbs substantial parameter reduction while maintaining multi-head attention routing and token interactions intact.

## **3. Vocabulary Surgery: Eliminating Embedding Bloat**

In modern small VLMs, language backbone tokenizers frequently allocate massive vocabularies (e.g. 152k to 248k tokens) designed for universal web-scale multilingual coverage. In models under 1B parameters, these oversized embedding and LM-head matrices consume an alarming fraction of total weights (often 30–45% of total parameter count!).

Following depth pruning, we perform a true structural vocabulary surgery: (1) We classify every base-BPE token by the Unicode script of its characters. (2) We retain all special/added tokens, byte fragments, numerical digits, punctuation, whitespace, emoji, ASCII English, and Latin-extended tokens, while pruning pure non-Latin tokens (CJK, Arabic, Cyrillic, Devanagari, Hangul, etc.) not needed for our targeted edge VLM deployment. (3) We re-index surviving tokens into contiguous token IDs, rebuild the tied embedding matrix, update tokenizer merges, and rewrite configuration mappings. This surgery safely shrinks the model from 594M down to 490M parameters with no measurable degradation on English visual reasoning benchmarks.

# **Real-World Mobile Hardware Efficiency**

A small-scale vision language model that excels on paper is useless if it throttles or stalls on consumer phones. We profiled VisionPsy2-850M and VisionPsy2-490M directly across three major mobile hardware flagships: Google Pixel 11 Pro (Tensor), Samsung Galaxy S26+ (Snapdragon), and Apple iPhone 17 (A-series / NPU). Tests were conducted using standardized llama.cpp runtime engines at two input resolutions, 512x512 and 2048x1024.

[![performanceFrontier](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)](https://cdn-uploads.huggingface.co/production/uploads/6a512bc901d52eda49267fb8/TUEtHoK5MZ1S83gi4ldbe.png)

*Figure 4: Time to answer (first token + 128 output tokens) vs. overall benchmark score on Samsung Galaxy S26+ (512×512 resolution). VisionPsy2-850M answers 2.5× faster than Qwen3.5-2B while surpassing it in accuracy.*

| Model | Params | TTFT (iPhone 17) | TTFT (Galaxy S26+) | Peak RSS (512) | Peak RSS (2048) | Decode TPS (Galaxy) |
| --- | --- | --- | --- | --- | --- | --- |
| **VisionPsy2-490M** | **0.49B** | **0.17 s** | **1.86 s** | **776 MiB** | **998 MiB** | **120.5 tok/s** |
| **VisionPsy2-850M** | **0.85B** | 0.22 s | 2.08 s | 1,209 MiB | 1,429 MiB | 74.9 tok/s |
| InternVL3.5-1B | 1.06B | 2.03 s | 27.22 s | 1,981 MiB | 1,996 MiB | 41.6 tok/s |
| Qwen3.5-2B | 2.02B | 0.53 s | 5.93 s | 2,685 MiB | 3,001 MiB | 36.5 tok/s |
| Gemma4-E2B-it | 2.30B | 0.47 s | 4.04 s | 4,753 MiB | 5,237 MiB | 21.0 tok/s |

*Table 2: On-device mobile benchmarks across flagship smartphones. VisionPsy2-490M operates with sub-1GB memory, ensuring stable coexistence with background apps.*

# **Model Architecture & Technical Specifications**

| Property | VisionPsy2-850M | VisionPsy2-490M |
| --- | --- | --- |
| **Developer / Lab** | Tether AI Research* | Tether AI Research* |
| **Parameters** | ~850 Million Total | ~490 Million Total (Depth + Width + Vocab Pruned) |
| **Language Backbone** | Qwen3.5 Backbone | Qwen3.5 model pruned by Depth & Width + Vocab Surgery |
| **Compression Method** | None (Full Foundation) | 2-Sign Test Depth Pruning + Width Pruning + Vocab Surgery |
| **Context Length** | 131,072 tokens | 131,072 tokens |

** References to Tether AI Research are references to Tether Data, S.A. de C.V.*

# **Quickstart & Deployment Guide**

Both VisionPsy2-850M and VisionPsy2-490M work directly with the standard Hugging Face Transformers API. For detailed inference scripts and requirements using `transformers`, vLLM, `llama.cpp`, or the QVAC SDK, refer to the [qvac-visionpsy2 Github repository](https://github.com/tether-ai-research/qvac-visionpsy2).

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

## **Intended Use**

VisionPsy2 models are released for research and educational exploration into efficient edge vision-language systems. They are intended to help researchers and students investigate on-device multimodal tasks under tight hardware budgets, including local visual question answering, camera-based assistive perception, dense document and chart understanding, and private edge robotics.

## **Limitations**

· **Safety-critical disclaimer:** Not intended for autonomous safety-critical medical diagnosis or high-stakes legal automation without human verification.

## Citation

```
@misc{visionpsy2_2026,
  title  = {VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs},
  author = {Tether Data, S.A. de C.V. dba Tether AI Research},
  year   = {2026},
  note   = {Tether AI Technical Report & Release Document}
}
```

## **References**

[1] Yadav, P., Tam, D., Choshen, L., Raffel, C., and Bansal, M. "TIES-Merging: Resolving Interference When Merging Models." Advances in Neural Information Processing Systems 36 (NeurIPS 2023), 2023. [https://arxiv.org/abs/2306.01708](https://arxiv.org/abs/2306.01708)

[2] NVIDIA. "Nemotron-Image-Training-v3." Hugging Face dataset card, 2026. [https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3](https://huggingface.co/datasets/nvidia/Nemotron-Image-Training-v3)

[3] Wiedmann, L. et al. "FineVision: Open Data Is All You Need." arXiv preprint arXiv:2510.17269, 2025. [https://arxiv.org/abs/2510.17269](https://arxiv.org/abs/2510.17269)

[4] Qwen Team. "Qwen3.6-27B." Hugging Face model card, 2026. [https://huggingface.co/Qwen/Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B)

[5] Rafailov, R., Sharma, A., Mitchell, E., Ermon, S., Manning, C. D., and Finn, C. "Direct Preference Optimization: Your Language Model Is Secretly a Reward Model." Advances in Neural Information Processing Systems 36 (NeurIPS 2023), 2023. [https://arxiv.org/abs/2305.18290](https://arxiv.org/abs/2305.18290)

## Evaluation Footnotes

- ¹ All models evaluated in-house with the same harness, prompts and settings, in non-thinking mode. In-class comparisons use the latest release of each model family. The overall average weights MME-Perception and MME-Cognition at half each.
- ² Galaxy S26+, llama.cpp Q4_0 GGUF for all models, single 512×512 image. Time to answer = time to first token + 128 / decode throughput. Memory is the peak resident set size. "Comparable accuracy" = models averaging above 66 (Qwen3.5-2B, LFM3-VL-2B, LFM2.5-VL-3B, MiniCPM-V-4.7-1B).
- ³ AlignEval, our in-house alignment benchmark: 3,262 items covering tone, refusal of infeasible requests, false premises, sycophancy, multi-turn and format following, scored by an LLM judge (Qwen3.6-27B).

## Models mentioned in this article 7

## Datasets mentioned in this article 3

More from this author

## BotPsy: On-Device Personal Assistant with a Sub-Billion-Parameter Agentic Language Model

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

34

November 11, 2026

## QVAC TranscribePsy: State-of-the-Art On-Device Multilingual Speech Recognition

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/68d540a9b913fd49b5e41e0b/ooEaWBPmchmGPmfjyAXEr.png)

8

October 14, 2026

### Community

![](https://cdn-avatars.huggingface.co/v1/production/uploads/noauth/-VRlbP5P8UmkFVNsSAJlu.jpeg)

taniyahunter

about 12 hours ago

> Until now, running vision-language models on edge devices meant choosing between poor quality or poor performance. Small models struggle with basic tasks and even thugtv 2B–4B parameter models overheat mobile chips, drain battery life, and introduce unacceptable multi-second response delays. VisionPsy2 solves these problems.

### VisionPsy2: Pushing the Sub-1B Frontier for On-Device VLMs

The development of lightweight vision-language models is becoming increasingly important as more people look for ways to run AI directly on their mobile phones and edge devices... VisionPsy2, introduced by Tether AI Research, takes an interesting step in this direction by focusing on performance, efficiency, and practical everyday use. Traditionally, smaller vision-language models have struggled to deliver reliable results, while larger models often require too much processing power, consume significant battery life, and create noticeable response delays... VisionPsy2 aims to address these limitations by bringing multimodal AI capabilities to devices without depending heavily on cloud-based processing.

One of the most interesting aspects of VisionPsy2 is its two compact model versions, VisionPsy2-850M and VisionPsy2-490M... Both models are designed with edge execution in mind, making them suitable for environments where computing resources are limited. According to the announcement, the development process includes an improved post-training and failure-analysis pipeline, along with geometric depth and vocabulary pruning techniques... These improvements are intended to make the models more capable while keeping their parameter counts below one billion. This approach could be particularly useful for developers interested in building applications that can understand both images and text without requiring powerful hardware.

What makes VisionPsy2 worth following is its focus on making advanced multimodal technology more accessible and practical... Instead of simply increasing model size to improve performance, the project explores how careful optimisation and model compression can deliver better results with fewer resources. This could open up new possibilities for mobile applications, offline AI assistants, image understanding, and other on-device experiences... It will be interesting to see how VisionPsy2-850M and VisionPsy2-490M perform in real-world testing, particularly in terms of accuracy, response speed, memory usage, and battery consumption. Overall, VisionPsy2 represents an interesting development in the effort to bring capable vision-language models to smaller devices.

## Models mentioned in this article 7

## Datasets mentioned in this article 3
