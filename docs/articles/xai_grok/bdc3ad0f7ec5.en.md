---
vendor: xai_grok
title: Custom Voices
original_title: Custom Voices
url: https://x.ai/news/grok-custom-voices
date: 2026-04-30
lang: en
captured: 2026-10-05
extractor: readability-v1
status: ok
body_sha: ea629fdcd3da
---

Your voice. Your brand. Clone a voice from a short recording and use it across Grok Text to Speech and Voice Agent APIs.

[Listen to the original announcement](https://data.x.ai/releases/custom-voices-announcement-v2.mp3)

Today, we're introducing **Custom Voices**. Clone your voice from a few seconds of audio and use it instantly across [Grok Text to Speech](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog) and [Voice Agent APIs](https://docs.grok.com/developers/model-capabilities/audio/speech-to-speech?campaign=custom-voices-blog).

The official page demonstrates original and cloned audio from Tyler, a SpaceX broadcast host.

## [Use cases](https://grok.com/news/grok-custom-voices#use-cases)

Custom Voices unlock a new class of applications.

Live support example: a caller asks about a delivered but missing order, and the agent looks it up, finds it at the front desk, and offers to have it held.

### Brand voice agents

Give your customer support agent a consistent, recognizable voice that matches your brand identity, not a generic preset.

### Content creators

Narrate videos, podcasts, and social posts in your own voice at scale, without re-recording every time.

### Accessibility

Create personalized voices for individuals who have lost the ability to speak, preserving their vocal identity.

### Multilingual teams

Deliver your CEO's keynote in every major language — naturally in English, Spanish, French, German, Chinese, Japanese, and more.

### Gaming and entertainment

Bring characters to life with unique voices without scheduling studio time for every line of dialogue.

### Podcasts and audiobook narration

Make your narrative engaging. Turn scripts into full audiobooks narrated in your own voice, chapter by chapter, without stepping into a studio.



## [Custom Voices](https://grok.com/news/grok-custom-voices#custom-voices)

**Clone your voice in under two minutes. Use it everywhere.**

Record about a minute of natural speech in the [xAI console](https://console.x.ai/team/default/voice/voice-library?campaign=custom-voices-blog&utm_source=website&utm_medium=referral&utm_campaign=custom-voices-blog). Our pipeline verifies you're the voice owner, processes your recording, and delivers a production-ready voice model, all in under two minutes. Your custom voice inherits every TTS capability: [speech tags](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog), multilingual output, and both REST and WebSocket streaming.

Read a passphrase aloud to confirm your identity.

Custom voices work everywhere our built-in voices do. Pass the `voice_id` to any [TTS endpoint](https://docs.grok.com/developers/model-capabilities/audio/text-to-speech?campaign=custom-voices-blog) or use it with the [Voice Agent API](https://docs.grok.com/developers/model-capabilities/audio/speech-to-speech?campaign=custom-voices-blog) for real-time conversational agents.

There is no extra charge to use Text to Speech or Voice Agent APIs with custom voices.

## [Voice safety](https://grok.com/news/grok-custom-voices#voice-safety)

Every custom voice goes through a two-stage verification process before it can be created. First, the speaker reads a verification phrase that our STT engine transcribes and matches in real time, confirming intent and presence. Then we compute speaker embeddings from the verification clip and the full recording to confirm they belong to the same person.

You can't clone a voice from a pre-existing recording, and you can't clone someone else's voice.

### Passphrase check

Read a verification phrase aloud. Our STT engine transcribes and matches it in real time, verifying your consent and presence.

### Speaker similarity

Speaker embeddings from the passphrase and the full recording are compared to confirm they belong to the same person.

[Clone your voice](https://console.x.ai/team/default/voice/voice-library?campaign=custom-voices-blog&utm_source=website&utm_medium=referral&utm_campaign=custom-voices-blog)
