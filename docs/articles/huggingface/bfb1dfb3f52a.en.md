---
vendor: huggingface
title: Arabic ASR with NVIDIA Nemotron 3.5 Transcribe: Why the Prompt Language Matters
original_title: Arabic ASR with NVIDIA Nemotron 3.5 Transcribe: Why the Prompt Language Matters
url: https://huggingface.co/blog/nvidia/nemotron-transcribe-arabic-prompts
date: 2026-12-04
lang: en
captured: 2026-12-19
extractor: readability-v1
status: ok
body_sha: 761b424b52e6
---


# Arabic ASR with NVIDIA Nemotron 3.5 Transcribe: Why the Prompt Language Matters

Enterprise + Article

Published December 18, 2026

If the prompt already says “Use Arabic script only,” does it matter whether it’s written in English or Arabic?

For Arabic transcription, it’s worth testing both. On the 6,189-clip SADA test set, NVIDIA Nemotron 3.5 Transcribe’s word error rate (WER) was **19.9% lower** with the Arabic instruction. Follow-up experiments showed that both instruction language and wording contributed to the improvement.

On one Arabic recording, the English prompt produced text in Tamil script. The Arabic prompt produced a transcript that matched the reference after normalization.

A separate comparison across all six Open Universal Arabic ASR Leaderboard test sets also showed lower error rates with the Arabic instruction, although the English and Arabic runs used different hardware.

## Why does instruction language matter for Arabic ASR?

[Nemotron 3.5 Transcribe](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B) is an instruction-following speech model. As described in the [technical report](https://research.nvidia.com/labs/nemotron/files/NVIDIA-Nemotron-3.5-Transcribe-Technical-Report.pdf), the model combines a speech encoder that turns audio into embeddings and a language model that generates the transcript from those embeddings and the user's text instruction. The instruction can ask for verbatim text, a cleaned written form, translation, speaker labels, or other output styles. It is therefore part of the transcription configuration.

Arabic makes that relationship easy to observe. Speech varies across Modern Standard Arabic (MSA) and regional dialects, while a reference transcript also reflects choices about spelling, disfluencies, numbers, and code-switching. A wrong writing system is visible immediately, but subtler differences require a fixed scorer. The [Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard) provides six test sets drawn from SADA, Common Voice 18.0, MASC clean and noisy, MGB-2, and Casablanca. The manifests used in this evaluation contain 46,757 clips, roughly 60 hours of audio.

## How much does an Arabic instruction help on the same audio?

The matched comparison evaluated all 6,189 clips in the SADA test set under two instructions. The audio, model weights, decoding settings, and scorer stayed fixed; only the instruction changed. Full inference and scoring details appear in Measurement and reproducibility notes.

**English instruction**

> Audio transcription. Language: as spoken. Wording: verbatim, including fillers and repetitions. Formatting: punctuation and capitalization. Output: transcript only. Use Arabic script only.

**Arabic instruction**

> فرّغ هذا التسجيل الصوتي كما نُطق حرفياً، باللهجة العربية المنطوقة (فصحى أو عامية)، بالحروف العربية. لا تترجم ولا تصحح الكلام. أخرج النص فقط.

The Arabic instruction asks for a verbatim transcript in the spoken Arabic variety, using Arabic letters, without translation or correction. The paired results were:

| Prompt | WER | CER | Predominantly non-Arabic outputs |
| --- | --- | --- | --- |
| English | 56.55% | 38.00% | 2,317 of 6,189 |
| Arabic | 45.27% | 24.85% | 422 of 6,189 |

The WER improvement was 11.28 percentage points.

In the initial comparison, predominantly non-Arabic outputs fell from 2,317 to 422 clips. For this count, a nonempty output with letters is predominantly non-Arabic when fewer than half its letters use Arabic script. Pairing each clip’s two predictions shows where the WER gain came from (Figure 1).

[![Of the 11.28-point WER decrease, 9.24 points came from clips that switched to Arabic script, 1.82 from clips with Arabic script under both prompts, and 0.22 from other transitions.](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/bi3vrKCfIqpDyhHeJgnVR.png)](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/bi3vrKCfIqpDyhHeJgnVR.png)

*Figure 1. Contributions to the 11.28-point WER decrease. On 1,900 clips, the English prompt produced predominantly non-Arabic text and the Arabic prompt produced Arabic script; those clips contributed 9.24 points. The 3,835 clips with Arabic-script output under both prompts contributed 1.82 points. The remaining 454 clips contributed about 0.22 points net. Clips that switched to Arabic script account for most of the gain; accuracy also improved overall across clips with Arabic-script output under both prompts.*

The opening clip is one of those transitions. The saved predictions are:

**Reference:** هذا معناه انك انسان ضعيف وخواف

**English-prompt output:** அதன் எனக் தான் தவிர் குவாஸ்.

**Arabic-prompt output:** هذا معناه إنك إنسان ضعيف وخواف.

The English instruction explicitly requested Arabic script, yet its outputs on some clips used Tamil, Devanagari, Latin, Cyrillic, or other writing systems. The two instructions also differ in wording, so this comparison alone cannot separate the effect of instruction language from the effect of content.

## Is it the instruction language or the wording?

To distinguish those factors, the next test translated the English instruction into Arabic and the Arabic instruction into English. This created a two-by-two comparison on the same SADA clips: each row keeps the requested content approximately fixed, while the columns change the instruction language. The translations preserve the intended instructions as closely as possible, although no translation preserves every nuance.

| Instruction content | English WER / CER | Arabic WER / CER |
| --- | --- | --- |
| Original English prompt content | 56.55% / 38.00% | 46.08% / 25.33% |
| Original Arabic prompt content | 51.17% / 33.10% | 45.27% / 24.85% |

With the original English instruction content, switching the prompt language to Arabic lowered WER by 10.47 points. With the other instruction content, switching from English to Arabic lowered WER by 5.90 points. The 4.57-point difference between these effects (95% source-recording resampling interval: 3.38 to 5.62 points) is an interaction: the effect of prompt language depended on the wording.

Wording also mattered within a language. In English, the second instruction's content lowered WER by 5.38 points. In Arabic, the content difference was 0.81 points. No single number describes a universal benefit from Arabic instructions; the result applies to these prompts and this test set.

## Where do prompt effects appear in the model?

The model architecture helps locate the effect. The audio passes through a Parallel Expert Encoder: an ASR branch processes the acoustic features while a frozen diarization branch supplies speaker activity. A projection maps the combined frames into the language model's embedding space. Those projected frames replace an audio placeholder in the user turn. The Nemotron 3.5 Lightning language model then reads the text instruction and audio embeddings in one sequence and predicts the transcript token by token.

[![The encoder produced identical audio embeddings for eight clips under both prompts. In a separate test, the first script-bearing token was Arabic on 62% of clips with the English prompt and 93% with the Arabic prompt.](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/rWUFflQeIjUkVJOa7gCOM.png)](https://cdn-uploads.huggingface.co/production/uploads/69d3b8f1ff3dcb003329920a/rWUFflQeIjUkVJOa7gCOM.png)

*Figure 2. Simplified experimental view of the model architecture described in the technical report. In eight inspected clips, the encoder output and audio embeddings entering the language model were identical under both prompts. The bars show the script class of the first chosen token carrying script information in a separate 6,189-clip probe; preceding script-neutral tokens were skipped, and tokenizer bytes were used to classify partial UTF-8 prefixes.*

For those eight clips, the encoder output was bitwise identical under the English and Arabic prompts, as were the embeddings inserted at the audio positions of the language model input. The prompts also changed the surrounding text and may have shifted the audio embeddings' token positions. Once the language model processed each sequence, its hidden states at the audio positions differed. This locates the observed divergence after audio encoding for those clips; it does not isolate a particular instruction feature or internal circuit.

A separate probe examined the first chosen token carrying script information, skipping earlier script-neutral tokens and using tokenizer bytes to classify partial UTF-8 prefixes. With the English prompt, that token was classified as Arabic on 3,825 SADA clips and Tamil on 590. With the Arabic prompt, Arabic was first on 5,767 clips and Tamil on 178. These counts closely track the scripts of the completed transcripts. On clips where the English prompt yielded a predominantly non-Arabic transcript, Arabic candidates often did not appear among the returned top 20 tokens; Arabic candidates within those lists accounted for a mean 3% of probability mass. The probe shows that the script difference was often visible at the first script-bearing generation step. The returned top 20 do not measure probability assigned to Arabic tokens outside that list.

Together, these observations suggest that the instruction influences how the language model renders the encoded audio, with differences visible from the first script-bearing token. They do not establish how the model internally represents the spoken language.

## Does naming Arabic in an English prompt help?

Would explicitly naming Arabic in English produce a similar gain? Two English alternatives were tested on all 6,189 SADA clips while model and inference settings stayed unchanged. One was simply “Transcribe this Arabic audio.” The other kept the original prompt but replaced “Language: as spoken” with “Language: Arabic.”

| Prompt | WER | CER | Tamil-script outputs |
| --- | --- | --- | --- |
| Original English | 56.55% | 38.00% | 585 |
| “Transcribe this Arabic audio.” | 54.24% | 35.22% | 336 |
| Original English with “Language: Arabic” | 57.51% | 37.89% | 507 |
| Arabic instruction | 45.27% | 24.85% | 172 |

The short English request lowered WER by 2.31 points relative to the original English instruction; the Arabic instruction lowered it by a further 8.97 points. Changing only the language field to “Arabic” did not improve WER.

## What else affects script choice?

Additional probes tested how language identification, decoding constraints, and message placement affected script choice.

### Language identification showed a similar Tamil association

Under an English request to name the spoken language, the model answered “Tamil” for 714 SADA clips. That included 428 of the 585 clips that the original English transcription prompt rendered in Tamil script. The identification prompt was also in English, so the result could share the same prompt sensitivity. It shows the Tamil association recurring across tasks; it does not independently prove that the audio was recognized as Tamil.

### Testing an Arabic-only decoding constraint

A decoding constraint blocked tokens containing non-Arabic letters while still allowing digits, punctuation, and whitespace. Applied to the original English prompt, this increased WER from 56.55% to 75.85%. On 1,267 clips, the output had no letters at all; many responses used allowed symbols or ran to the length limit. In this experiment, restricting the available script did not improve transcription accuracy.

### Message placement and dialect hints changed less

Moving the Arabic instruction from the user message to the system message reduced Tamil-script outputs from 172 to 32, while WER rose from 45.27% to 47.93%. Other wrong-script responses rose, as did generation-limit hits from 21 to 57. Specifying a Saudi dialect for every SADA clip increased WER by 0.23 points; using each clip's annotated dialect lowered it by 0.04 points. Using each Casablanca clip's country label as a dialect hint lowered that set's WER by 0.60 points. These controls did not reproduce the larger gain from the Arabic user instruction.

## Does the gain hold across six Arabic test sets?

The matched experiment measured the effect of changing the instruction on one dataset under a shared inference setup. The Arabic instruction was then run across all six test sets. For comparison, earlier English-prompt predictions were rescored with the same pinned scorer. This six-set comparison uses different inference runs and hardware for English and Arabic, so it is broader evidence of a pattern rather than a second fully matched prompt experiment.

| Test set | Clips | Earlier English WER / CER | Arabic WER / CER |
| --- | --- | --- | --- |
| SADA | 6,189 | 56.41% / 37.85% | 45.27% / 24.85% |
| Common Voice 18 | 10,471 | 12.39% / 4.58% | 11.75% / 4.05% |
| MASC clean | 8,612 | 23.55% / 8.93% | 19.47% / 5.15% |
| MASC noisy | 9,394 | 37.26% / 16.07% | 32.14% / 11.17% |
| MGB-2 | 5,365 | 14.50% / 6.25% | 13.38% / 5.43% |
| Casablanca | 6,726 | 71.92% / 40.85% | 63.32% / 29.27% |
| **Unweighted six-set mean** | **46,757** | **36.01% / 19.09%** | **30.89% / 13.32%** |

Both metrics decreased on every set. The mean WER fell by 5.12 points and CER by 5.77 points. The mean is an unweighted average of the six corpus-level scores, not one score pooled over all clips. The 56.41% English SADA result here comes from the earlier run; the 56.55% result above comes from the matched rerun.

The Open Universal Arabic ASR Leaderboard has listed Nemotron 3.5 Transcribe since November 25, 2026. As of December 9, 2026, its [public entry](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard/blob/main/app.py) reports 37.55% mean WER and 20.80% mean CER. The 30.89% WER and 13.32% CER reported in this post come from our separate Arabic-instruction evaluation. Nemotron 3.5 Transcribe is a general-purpose multilingual transcription model, and models built specifically for Arabic report lower averages on that leaderboard. If prompt testing leaves an accuracy gap on your target dialect or domain, consider fine-tuning. The resources at the end of this post include a Saudi-dialect fine-tuning walkthrough.

## Benchmark coverage and regional performance

The six test sets cover different types of Arabic speech, from read sentences in Common Voice 18 and YouTube recordings in MASC to broadcast speech in MGB-2, Saudi television programs in SADA, and TV series in Casablanca.

SADA provides speaker-dialect labels, while Casablanca covers eight country groups across North Africa, Egypt, the Levant, and the Arabian Peninsula.

Aggregate scores can mask differences in transcription accuracy across regional speech varieties. For example, with the Arabic instruction, WER on Casablanca was 63.32% overall and 43.97% on the 825 clips labeled Egypt.

### SADA: results by speaker-dialect label

| Speaker-dialect label | Clips | English WER | Arabic WER |
| --- | --- | --- | --- |
| Najdi | 1,703 | 52.44% | 40.56% |
| Khaliji | 1,150 | 67.00% | 53.11% |
| Hijazi | 809 | 56.66% | 42.04% |

### Casablanca: results by country label

As in the six-set comparison, Casablanca uses the earlier English run and a separate Arabic run on different hardware.

| Country label | Clips | Earlier English WER | Arabic WER |
| --- | --- | --- | --- |
| Algeria | 843 | 103.71% | 86.10% |
| Egypt | 825 | 49.55% | 43.97% |
| Jordan | 848 | 43.69% | 37.06% |
| Mauritania | 948 | 95.69% | 85.61% |
| Morocco | 1,045 | 94.76% | 87.26% |
| Palestine | 667 | 54.16% | 48.11% |
| UAE | 813 | 62.37% | 52.03% |
| Yemen | 737 | 64.97% | 58.70% |

Differences between groups can reflect speech content and recording conditions as well as dialect. WER can exceed 100% when insertions push the error count above the reference word count.

These results come with limits. The evaluation uses six published benchmark test sets, and SADA, the set used for the matched comparison, is weighted toward Najdi, Khaliji, and Hijazi speech. Casablanca had the highest WER of the six test sets with the Arabic instruction, at 63.32%. The instructions tested are a small sample of the instructions developers could write.

## How the scores are computed

We score all conditions with the leaderboard’s [unmodified `eval.py` at commit `070341f8`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/070341f8f49fddd723a3f4c40340a543b86eeb26/eval.py). Before comparison, the scorer applies the same normalization to references and predictions: removing specified punctuation and Arabic diacritics, normalizing selected hamza and alef forms, converting Eastern Arabic digits to Western digits, and joining a standalone و to the following word. For example, إلى and الى become equivalent. Latin letters remain in the comparison, including code-switched text. Within each test set, WER divides the total word errors across all clips by the total number of reference words.

## Measurement and reproducibility notes

The matched comparison ran on one NVIDIA DGX Station GB300 with [BF16 checkpoint revision `9d8cd6b7`](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B/tree/9d8cd6b79bfdd427b6558a5fdbf76fcaf8c75341), vLLM 0.32.0, the [NeMo Speech plugin at commit `2ed70ab`](https://github.com/NVIDIA-NeMo/Speech/commit/2ed70aba1104df1940af0d6a0b811d3e255f3053), 16 kHz audio, temperature 0, and reasoning disabled. Both instructions appeared in the user message before the audio. Requests alternated in blocks; all 6,189 clips completed under both instructions without failed or missing requests.

Scores use the unmodified leaderboard scorer at commit [`070341f8`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/070341f8f49fddd723a3f4c40340a543b86eeb26/eval.py), which normalizes reference and prediction text before computing corpus-level WER and CER. For every condition, decoded outputs passed through the model card’s generation-loop guardrail before scoring. The guardrail collapses long exact repeated sequences.

Resampling source recordings while keeping both prompts’ predictions paired gave a 95% bootstrap interval of **9.94–12.65 percentage points** for the WER improvement. This estimates uncertainty from the recording sample; it does not measure variation from rerunning inference.

## What the experiments establish

Across the prompt experiments, translating the original instruction into Arabic captured most of the prompt gain (10.47 of the 11.28 WER points on SADA); simply naming Arabic in English did not. For the eight inspected clips, the audio encoder supplied identical representations under both instructions, while the language model's hidden states differed. In a separate test, we saw the prompt’s effect as early as the first script-bearing token. The difference appears inside the language model, but these tests do not fully explain why.

The gain from Arabic instructions was unexpected because training used English instruction prompts, apart from context-biasing keywords.

The broader six-set comparison showed the same direction of improvement on each set, although its runs and hardware differed. For instruction-following speech models, the instruction belongs in the evaluation protocol alongside the decoder and scorer. For the Arabic speech evaluated here, testing target-language instructions alongside English revealed substantial accuracy gains without changing the model weights. The size of that benefit should be measured for the prompts and speech used in each deployment.

In practice, when using Nemotron 3.5 Transcribe for Arabic audio, start with the Arabic instruction above and keep it in the user message, before the audio. Do not rely on naming Arabic inside an English instruction or on blocking non-Arabic tokens at decoding time; neither recovered the gain in these tests. Then score your English and Arabic instructions on a representative sample of your own audio with a fixed scorer, such as the leaderboard's `eval.py`, before choosing one.

## Get started

Nemotron 3.5 Transcribe is available as an open-weight model on Hugging Face. To test an Arabic instruction on your own audio, and to go further on a specific dialect, start with these resources:

- Download the weights from the [NVIDIA Nemotron 3.5 Transcribe model card](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B), which also documents the generation-loop guardrail used in these experiments.
- Read the [Nemotron 3.5 Transcribe technical report](https://research.nvidia.com/labs/nemotron/files/NVIDIA-Nemotron-3.5-Transcribe-Technical-Report.pdf) for architecture and evaluation details.
- See the model's other instruction modes, including translation and speaker-attributed transcription, in the [NVIDIA Nemotron 3.5 Transcribe and Granary v2 launch blog](https://huggingface.co/blog/nvidia/nemotron-transcribe-granary).
- Score your own runs with the leaderboard's [`eval.py`](https://github.com/Natural-Language-Processing-Elm/open_universal_arabic_asr_leaderboard/blob/main/eval.py) and compare models on the [Open Universal Arabic ASR Leaderboard](https://huggingface.co/spaces/elmresearchcenter/open_universal_arabic_asr_leaderboard).
- Adapt a model to Saudi dialects with [Fine-Tuning NVIDIA Nemotron for Saudi Arabic Dialects](https://developer.nvidia.com/blog/fine-tuning-nvidia-nemotron-for-saudi-arabic-dialects-with-a-path-to-other-languages/), a NeMo workflow for Nemotron 3.5 ASR that uses SADA.
- Apply the same approach to other dialects and domains with [How to Fine-Tune Nemotron 3.5 ASR for Your Language, Domain, or Accent](https://huggingface.co/blog/nvidia/fine-tuning-nemotron-35-asr).

## Models mentioned in this article 1

## Spaces mentioned in this article 1

More from this author

## Fine-Tuning NVIDIA Nemotron 3.5 Decision for Model Handoff in Agents

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/65df9200dc3292a8983e5017/Vs5FPVCH-VZBipV3qKTuy.png)

16

December 17, 2026

## NVIDIA Kumo-Labs Tabular Language Prediction Model Brings Tabular In-Context Learning to LLMs

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/65df9200dc3292a8983e5017/Vs5FPVCH-VZBipV3qKTuy.png)

50

December 15, 2026

### Community

## Models mentioned in this article 1

## Spaces mentioned in this article 1
