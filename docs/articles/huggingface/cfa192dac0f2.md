---
vendor: huggingface
title: Phonon TTS 现已支持 15 种语言
original_title: Phonon TTS now speaks 15 languages
url: https://huggingface.co/blog/phonon-15-languages
date: 2026-12-10
lang: zh
captured: 2026-12-24
extractor: readability-v1
translator: agent
status: translated
body_sha: ecb093246499
---

[查看原始视频](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/hero.mp4)

今年 10 月，我们[发布了 Phonon](https://huggingface.co/blog/phonon-tts)，一个可在你自己的设备上运行的小型 text-to-speech（TTS）模型。此后 [Phonon 系列模型](https://huggingface.co/collections/gradium/phonon) 在 Hugging Face 上的下载量已突破 100 万次。

社区的反馈非常积极，今天我们很高兴为 Phonon 的能力再添**十种语言**：**🇸🇦 [阿拉伯语](https://huggingface.co/gradium/phonon-40m-ar)、🇳🇱 [荷兰语](https://huggingface.co/gradium/phonon-40m-nl)、🇫🇮 [芬兰语](https://huggingface.co/gradium/phonon-40m-fi)、🇮🇳 [印地语](https://huggingface.co/gradium/phonon-40m-hi)、🇮🇹 [意大利语](https://huggingface.co/gradium/phonon-40m-it)、🇯🇵 [日语](https://huggingface.co/gradium/phonon-40m-ja)、🇰🇷 [韩语](https://huggingface.co/gradium/phonon-40m-ko)、🇳🇴 [挪威语](https://huggingface.co/gradium/phonon-40m-no)、🇵🇱 [波兰语](https://huggingface.co/gradium/phonon-40m-pl) 和 🇸🇪 [瑞典语](https://huggingface.co/gradium/phonon-40m-sv)**。加上英语、法语、德语、西班牙语和葡萄牙语，总共 15 种。

在盲测中，凡是我们能测的语言，母语听者都更偏好 Phonon，而非我们用来对比的开放端侧模型。

## 更自然、更富表现力

在自然度与表现力方面，我们把 Phonon 与各语言领先的端侧模型做了对比：[Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) 用于印地语和意大利语，tiny-voca 系列模型用于阿拉伯语和印地语，[Supertonic 3](https://huggingface.co/Supertone/supertonic-3) 用于阿拉伯语、荷兰语、芬兰语、日语、韩语、波兰语和瑞典语，OmniVoice 用于挪威语。在可懂度方面，我们与 Open TTS Leaderboard 上的每一个模型做了对比。在表现力句子的盲测中，十种语言里有九种，母语听者把 78% 到 97% 的票投给了 Phonon。挪威语上，对手是参数量约为其 15 倍的 OmniVoice，Phonon 仍拿下 61% 的票。和首个版本一样，新模型听起来比我们用来对比的模型更自然、更富表现力。

下面是每个模型及其声音：

| 语言 | 模型 | 试听 |
| --- | --- | --- |
| 🇸🇦 阿拉伯语 | [gradium/phonon-40m-ar](https://huggingface.co/gradium/phonon-40m-ar) | حسنًا، دعنا نحل المشكلة معًا. هل ما زال الضوء الصغير على جهاز الراوتر يومض؟ [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-ar.mp3) |
| 🇳🇱 荷兰语 | [gradium/phonon-40m-nl](https://huggingface.co/gradium/phonon-40m-nl) | Haal even diep adem, ik ben er voor je. Ik keur het zelf goed, dan kun je het vandaag nog ophalen. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-nl.mp3) |
| 🇫🇮 芬兰语 | [gradium/phonon-40m-fi](https://huggingface.co/gradium/phonon-40m-fi) | Sain sen työpaikan! Aloitan maanantaina, enkä voi lakata hymyilemästä. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-fi.mp3) |
| 🇮🇳 印地语 | [gradium/phonon-40m-hi](https://huggingface.co/gradium/phonon-40m-hi) | ठीक है, चलिए साथ मिलकर इसे सुलझाते हैं। क्या राउटर की छोटी लाइट अभी भी ब्लिंक कर रही है? [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-hi.mp3) |
| 🇮🇹 意大利语 | [gradium/phonon-40m-it](https://huggingface.co/gradium/phonon-40m-it) | Non sarà disponibile fino al 12. So che non è quello che sperava di sentirsi dire. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-it.mp3) |
| 🇯🇵 日语 | [gradium/phonon-40m-ja](https://huggingface.co/gradium/phonon-40m-ja) | 採用されました！月曜日から働き始めます。もう笑顔が止まりません。 [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-ja.mp3) |
| 🇰🇷 韩语 | [gradium/phonon-40m-ko](https://huggingface.co/gradium/phonon-40m-ko) | 네, 환불은 오늘 아침에 처리됐어요. 사흘 정도 후에 확인하실 수 있을 거예요. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-ko.mp3) |
| 🇳🇴 挪威语 | [gradium/phonon-40m-no](https://huggingface.co/gradium/phonon-40m-no) | Vi skal ha barn, og vi ville at du skulle være den første som fikk vite det! [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-no.mp3) |
| 🇵🇱 波兰语 | [gradium/phonon-40m-pl](https://huggingface.co/gradium/phonon-40m-pl) | Szczerze mówiąc, chyba powinniśmy po prostu zamówić pizzę i dać sobie na dziś spokój. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-pl.mp3) |
| 🇸🇪 瑞典语 | [gradium/phonon-40m-sv](https://huggingface.co/gradium/phonon-40m-sv) | Andas lugnt, jag finns här. Jag godkänner det själv så att du kan hämta det i dag. [原始音频链接](https://huggingface.co/datasets/gradium/phonon-blog-assets/resolve/main/phonon-15-languages/sample-sv.mp3) |

## 在 Open TTS 排行榜上的准确率

[Open TTS Leaderboard](https://huggingface.co/spaces/hf-audio/open_tts_leaderboard) 现在覆盖 35 种语言。它按可懂度给模型排名：把每个模型说的话转写成文字，计算词错误率。所以下面的名次衡量的是每个模型说得有多清楚，而上面的听测覆盖的是自然度。固定音色一张表，声音克隆一张表——后者要求模型复制参考片段的音色。

在十种语言里的九种中，Phonon 在固定音色和声音克隆两项都排第一。总体来看，次优模型通常大 10–100 倍（OmniVoice 0.6B、Ming-3.0 0.5B、IndexTTS-2.5 0.8B、Qwen3-TTS 1.7B、VoxCPM2 2B、higgs-tts-3 4B）。Phonon 唯一排第二的项是固定音色下的意大利语，那里参数量约为其 7 倍的 Reverb-TTS 以极小差距领先。

## 小到可以在任何地方运行

每种语言都有自己约 40M 参数的模型，所以和首个版本一样，它能在手机、笔记本或浏览器标签页里用 CPU 运行。你可以用用户的母语构建一个离线可用、所说内容依然私密的音色：手机上的朗读应用、智能家居助手、进了隧道还在说话的车机，或者任何必须无网发声的设备。在 MacBook Pro（Apple M5 Pro）的单核上，它生成语音的速度约为实时的 35 倍，第一段音频约 5 毫秒后出来。每个模型都自带一个该语言的音色，更多音色在 [gradium/phonon-voices](https://huggingface.co/gradium/phonon-voices)。和首个版本一样，这些模型也能从一段短录音克隆音色，或者使用你在 [Gradium Studio 中设计](https://studio.gradium.ai)的音色。

十个模型全部以 CC BY-NC 4.0 许可发布，与 Phonon 40M 相同：研究和非商业用途免费。

## 🤗 Transformers 里的 Phonon

当然，新的 checkpoint 从第一天起就能在 Transformers 里使用。把 `model_id` 指向你所用语言的模型，然后喂给它该语言的文本：

```
pip install -U "transformers>=5.21"
```

```
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file
from transformers import AutoModelForTextToWaveform, AutoProcessor

model_id = "gradium/phonon-40m-sv"
processor = AutoProcessor.from_pretrained(model_id)
model = AutoModelForTextToWaveform.from_pretrained(model_id)

voice_path = hf_hub_download(model_id, "default-voice.safetensors")
voice = load_file(voice_path)["speaker_wavs"][0].T.float()

conversation = [
    {
        "role": "user",
        "content": [
            {"type": "audio"},
            {"type": "text", "text": "Hej, jag heter Phonon och nu talar jag svenska också."},
        ],
    }
]

inputs = processor.apply_chat_template(
    conversation,
    tokenize=True,
    return_dict=True,
    add_generation_prompt=True,
    processor_kwargs={"audio_prompt_latents": [voice]},
).to(model.device)

outputs = model.generate(**inputs)

audio = processor.decode(outputs.audio_latents, outputs.audio_latents_mask)
processor.save_audio(audio, "hej.wav")
```

## 试一试

在 [Phonon Space](https://huggingface.co/spaces/gradium/phonon) 里，你可以在自己的浏览器中听到这些新语言跑起来。

要在自己的机器上用不同运行时跑 Phonon，可以用 [ptts](https://github.com/gradium-ai/xn-ptts)——我们为它写的开源推理引擎。它用 Rust 写成，不需要 PyTorch。同一批模型可以跑在 CPU 上（x86、Arm，以及浏览器里的 WebAssembly），可以通过 CUDA、Metal、Vulkan 和 WebGPU 跑在 GPU 上，也可以跑在 NPU 上：Apple 的 Neural Engine 走 Core ML，Snapdragon 走 QNN。

在终端里，需先安装 [uv](https://docs.astral.sh/uv/)：

```
uvx ptts --lang it --model hf://gradium/phonon-40m-it \
  "Ciao, sono Phonon e adesso parlo anche italiano." -o ciao.wav
```

其他语言请改 `--lang`（ar、nl、fi、hi、it、ja、ko、no、pl、sv）与 `--model`。

在 Python 里，需先 `pip install ptts`：

```
import ptts

tts = ptts.TTS("hf://gradium/phonon-40m-ko", lang="ko")
tts.save("annyeong.wav", "안녕하세요, 저는 포논이에요. 이제 한국어로도 말할 수 있어요.")
```

`ptts` 还为 Web 应用（npm 上的 `phonon-tts`）、iPhone 与 Mac 应用（Swift）、Android、Rust 与 C 提供包，另有一个带 OpenAI 兼容 API 的 Docker 镜像，以及一个能让其语音助手用上本地音色的 Home Assistant 应用。[README](https://github.com/gradium-ai/xn-ptts) 里每种都有快速上手。

看到第一批 Phonon 模型带来的反响和社区项目，感觉非常棒；我们也很期待你接下来会做出什么 🚀
