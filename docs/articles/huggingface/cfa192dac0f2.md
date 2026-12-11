---
vendor: huggingface
title: Phonon TTS 现已支持 15 种语言
original_title: Phonon TTS now speaks 15 languages
url: https://huggingface.co/blog/phonon-15-languages
date: 2026-12-10
lang: zh
captured: 2026-12-11
extractor: readability-v1
translator: mt
status: translated
body_sha: 08cd9a7eb41e
---

# Phonon TTS 现在支持 15 种语言

发布于 2026 年 12 月 10 日

今年 10 月初，[我们发布了 Phonon](https://huggingface.co/blog/phonon-tts)，这是一个在您自己的设备上运行的小型文本转语音 (TTS) 模型。从那时起，[Phonon 模型](https://huggingface.co/collections/gradium/phonon) 在 Hugging Face 上的下载量已超过 100 万次。

社区的反馈非常积极，今天我们很高兴通过 **十种以上语言** 扩展 Phonon 的功能：**🇸🇦 [阿拉伯语](https://huggingface.co/gradium/phonon-40m-ar)、🇳🇱 [荷兰语](https://huggingface.co/gradium/phonon-40m-nl)、🇫🇮 [芬兰语](https://huggingface.co/gradium/phonon-40m-fi)、🇮🇳 [印地语](https://huggingface.co/gradium/phonon-40m-hi)、🇮🇹[意大利语](https://huggingface.co/gradium/phonon-40m-it)、🇯🇵[日语](https://huggingface.co/gradium/phonon-40m-ja)、🇰🇷[韩语](https://huggingface.co/gradium/phonon-40m-ko)、🇳🇴[挪威语](https://huggingface.co/gradium/phonon-40m-no)、 🇵🇱 [波兰语](https://huggingface.co/gradium/phonon-40m-pl) 和 🇸🇪 [瑞典语](https://huggingface.co/gradium/phonon-40m-sv)**。加上英语、法语、德语、西班牙语和葡萄牙语，总共 15 个。

在盲测中，在我们可以测试的每种语言中，本地听众更喜欢 Phonon，而不是我们与之比较的开放设备模型。

## 更自然、更有表现力

为了自然性和表现力，我们将 Phonon 与每种语言的领先设备上模型进行了比较：用于印地语和意大利语的 [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M)、用于阿拉伯语和印地语的tiny-voca 模型、用于阿拉伯语、荷兰语、芬兰语、日语、韩语、波兰语和瑞典语的 [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) 以及用于挪威语的 OmniVoice。为了便于理解，我们将其与 Open TTS 排行榜上的每个模型进行了比较。在对表达性句子的盲测中，母语听众在 10 种语言中的 9 种语言中以 78% 至 97% 的票数选择了 Phonon。在挪威语中，与尺寸约为其 15 倍的 OmniVoice 模型相比，Phonon 赢得了 61% 的选票。与第一个版本一样，新模型比我们与之比较的模型听起来更自然、更具表现力。

以下是每个型号及其听起来如何：

|语言 |型号|听|
| --- | --- | --- |
| 🇸🇦 阿拉伯语 | [梯度/声子-40m-ar](https://huggingface.co/gradium/phonon-40m-ar) |好吧，让我们一起解决这个问题。你的路由器上的小灯还在闪烁吗？ |
| 🇳🇱 荷兰语 | [梯度/声子-40m-nl](https://huggingface.co/gradium/phonon-40m-nl) |即使你死了，你也在这里。一切都很好，这就是接下来发生的事情。 |
| 🇫🇮 芬兰语 | [梯度/声子-40m-fi](https://huggingface.co/gradium/phonon-40m-fi) |你这人怎么回事！我爱你，我非常爱你。 |
| 🇮🇳 印地语 | [梯度/声子-40m-hi](https://huggingface.co/gradium/phonon-40m-hi) | ठीक है, चलिए साथ मिलकर इसे सुलझाते हैं।还有更多吗？ |
| 🇮🇹 意大利语 | [梯度/声子-40m-it](https://huggingface.co/gradium/phonon-40m-it) |根本就拿不到12.所以感觉不像是发过的。 |
| 🇯🇵 日语 | [梯度/声子-40m-ja](https://huggingface.co/gradium/phonon-40m-ja) | 采用されました！月曜日から働き始めます。もう笑颜が止まりません。
| 🇰🇷 韩语 | [梯度/声子-40m-ko](https://huggingface.co/gradium/phonon-40m-ko) | 네，환불은 오늘 아침에 처리됐어요。 사흘 정도 후에 확인하실 수 있을 거예요。 |
| 🇳🇴 挪威语 | [梯度/声子-40m-no](https://huggingface.co/gradium/phonon-40m-no) |屋里有谷仓，头骨里有维尔，长得这么大，值了！ |
| 🇵🇱 波兰语 | [梯度/声子-40m-pl](https://huggingface.co/gradium/phonon-40m-pl) |很难吃，但是太热了，吃不下，我会再吃一次。 |
| 🇸🇪 瑞典语 | [梯度/声子-40m-sv](https://huggingface.co/gradium/phonon-40m-sv) |而且很方便，值得。很难看出当我离开它时发生了什么。 |

## Open TTS 排行榜上的准确性

[开放TTS排行榜](https://huggingface.co/spaces/hf-audio/open_tts_leaderboard)现已涵盖35种语言。它根据清晰度对模型进行排名：它会转录每个模型所说的内容并计算单词错误率。因此，下面的排名衡量的是每个模型说话的清晰度，而上面的听力测试则涵盖自然程度。有一张用于固定语音的表，还有一张用于语音克隆的表，其中模型必须复制参考剪辑的语音。

在十种语言中的九种语言中，声子在固定语音和语音克隆方面均得分第一。总体而言，次优模型通常要大 10-100 倍（OmniVoice 0.6B、Ming-3.0 0.5B、IndexTTS-2.5 0.8B、Qwen3-TTS 1.7B、VoxCPM2 2B、higgs-tts-3 4B）。 Phonon 排名第二的是固定语音的意大利语，Reverb-TTS 的大小约为其 7 倍，以微弱优势领先。

## 小到可以在任何地方运行

每种语言都有自己的大约 40M 参数的模型，因此与第一个版本一样，它可以在手机、笔记本电脑或 CPU 上的浏览​​器选项卡中运行。您可以构建一种离线工作的语音，并以用户的语言保留其所说的内容：手机上的阅读应用程序、智能家居助手、在隧道中保持通话的汽车或任何必须在没有网络的情况下说话的设备。在 MacBook Pro (Apple M5 Pro) 的单核上，它生成语音的速度比实时速度快约 35 倍，第一个音频在约 5 毫秒后发出。每个模型都附带其语言的内置语音和 [gradium/phonon-voices](https://huggingface.co/gradium/phonon-voices) 中的更多语音。与第一个版本一样，模型还可以从简短的录音中克隆声音，或使用您[在 Gradium Studio 中设计](https://studio.gradium.ai) 的声音。

所有十个模型均在 CC BY-NC 4.0 许可证下发布，例如 Phonon 40M：免费用于研究和非商业用途。

## 变形金刚中的声子

当然，新的检查点从第一天起就在《变形金刚》中发挥作用。将 `model_id` 指向您的语言的模型并为其提供该语言的文本：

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

## 尝试一下

您可以在[声子空间]（https://huggingface.co/spaces/gradium/phonon）中听到在您自己的浏览器中运行的新语言。

要在您自己的计算机上运行具有不同运行时的 Phonon，请使用我们为其构建的开源推理引擎 [ptts](https://github.com/gradium-ai/xn-ptts)。它是用 Rust 编写的，不需要 PyTorch。相同的模型在 CPU 上运行（x86、Arm 和浏览器中的 WebAssembly），在 GPU 上运行（通过 CUDA、Metal、Vulkan 和 WebGPU），在 NPU 上运行：Apple 的神经引擎（通过 Core ML）和 Snapdragon（通过 QNN）。

从安装了 [uv](https://docs.astral.sh/uv/) 的终端：

```
uvx ptts --lang it --model hf://gradium/phonon-40m-it \
  "Ciao, sono Phonon e adesso parlo anche italiano." -o ciao.wav
```

对于其他语言，更改 `--lang` (ar, nl, fi, hi, it, ja, ko, no, pl, sv) 和 `--model`。

来自 Python，`pip install ptts` 之后：

```
import ptts

tts = ptts.TTS("hf://gradium/phonon-40m-ko", lang="ko")
tts.save("annyeong.wav", "안녕하세요, 저는 포논이에요. 이제 한국어로도 말할 수 있어요.")
```

`ptts` 还具有 Web 应用程序包（npm 上的 `phonon-tts`）、iPhone 和 Mac 应用程序 (Swift)、Android、Rust 和 C、具有 OpenAI 兼容 API 的 Docker 映像，以及为其语音助手提供本地语音的 Home Assistant 应用程序。 [自述文件](https://github.com/gradium-ai/xn-ptts) 每个都有一个快速入门。

看到第一组声子模型的反应和社区项目真是太棒了，我们很高兴看到您下一步构建什么🚀

## 本文提到的型号 10

## 本文提到的空格2

## 本文提到的集合1

我们博客的更多文章

音频语音排行榜

## Voice Code Bench 加入 Open ASR 排行榜

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/no-auth/L3yfatfMr91H6Bw8G16Kl.png)
- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/6384db7fb2906edaf835a91d/MOTXxaOmjlTZ8wONYifnD.jpeg)

10

2026 年 12 月 2 日

音频语音排行榜

## 埃及语和尼日利亚英语加入 Open ASR 排行榜

- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/6384db7fb2906edaf835a91d/MOTXxaOmjlTZ8wONYifnD.jpeg)
- ![](https://huggingface.co/avatars/d380b48d9b44431a5376b465daf057fb.svg)
- ![](https://cdn-avatars.huggingface.co/v1/production/uploads/64d5eff05900b6d111c9e1ad/hGnt9yx6LyQP5a2MBpXGg.jpeg)

12

2026 年 11 月 6 日

### 社区

![](https://cdn-avatars.huggingface.co/v1/production/uploads/69d7086245818ca6ea11eb3b/DbA8U0yLq4spZU9zfe1Rs.jpeg)

乔布洛马

大约 17 小时前

那是巨大的！荣誉！很棒的小模型，听起来很自然 (en)，即使在边缘/CPU 上也非常快。我仍然使用 pocket-tts 的唯一原因是我不热衷于将我的样本上传到网站。

## 本文提到的型号 10

## 本文提到的空格2

## 本文提到的集合1
