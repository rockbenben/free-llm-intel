---
vendor: openai
title: Meet Skydive
original_title: 
url: https://openai.com/index/meet-skydive
date: 2026-09-03
lang: en
captured: 2026-12-16
extractor: readability-v1
status: ok
body_sha: 3dcf96016934
---


December 14, 2026

# Meet Skydive

Use your computer at the speed of thought.

Skydive is a new interface for your computer that turns words into actions. Just tell it what you want, by speaking or typing, and watch it happen in real-time at speeds [**over 10× faster**⁠](https://openai.com/index/meet-skydive/#a-new-era-of-computing)** than ChatGPT’s existing computer use capabilities**. You can access Skydive through the ChatGPT desktop app for macOS.

With Skydive, you can see what’s on your screen and click, type, and navigate through your apps on your desktop. You can watch what it’s doing, give feedback, and change direction as you go. When using Skydive with your voice, you can perform any task on your computer just by talking to it.

Skydive’s speed lets you work at the pace of your ideas. You make the creative decisions while Skydive handles the execution. As you watch your idea take shape, you can jump in at any moment to guide, refine, or take it in an entirely new direction. Skydive can also overlay graphics on top of your screen to tell you what it’s doing, draw simple visuals, or annotate apps while you work together.

This is made possible by recent advancements in computer use speed, accuracy, and alignment from the [GPT‑6 model family](https://openai.com/index/gpt-6-astra/). These breakthroughs allow Skydive to complete complex tasks in a fraction of the time it would take a human.

We’re rolling out Skydive today in the ChatGPT desktop app for macOS to all Pro users outside of the European Economic Area, United Kingdom, and Switzerland, and all Business Premium users globally. We’re working to bring it to Pro users in these areas, and to Windows, soon.

Learn more about Skydive in our livestream

## How Skydive works

To use Skydive for the first time, click on the new icon in the bottom-left corner of the ChatGPT desktop app, to the right of your profile.

![The ChatGPT sidebar showing the Skydive icon and its Open Skydive tooltip.](https://images.ctfassets.net/kftzwdyauwt9/2LaaQFnFdEFT1Zd8U65sKK/8fed9d66c4e8fb2bf42c392b73e89992/skydive-chatgpt-entry-point.png?w=3840&q=90&fm=webp)

After that, you can start a session any time by clicking the Skydive icon in ChatGPT, the same icon in your dock, or by using a keyboard shortcut.

![The Skydive icon in the macOS Dock, with its name displayed above it.](https://images.ctfassets.net/kftzwdyauwt9/5ON8TpNvUDmxxaoyZikbxL/83fc5ad49b8283ebe1a28876ed9550f6/skydive-macos-dock-hover.png?w=3840&q=90&fm=webp)

To start working with Skydive, just tell it what to do. You can type or use your voice for quick, natural collaboration. Skydive can keep up with your pace, and will often start working on the first step of a task while you’re still describing the full request. You can also switch between text and voice during the same session, so you never have to commit to one way of working.

Skydive can also communicate with you using text, drawings, and annotations that show on an overlay on top of your screen. This enables brand new ways of working with software—for example, you could ask Skydive to teach you how to use layer masks in a photo-editing tool, and it can circle where on the screen you should click. It can also respond to you via on-screen text, for faster iteration than turn-by-turn voice. You can even customize how the words show up: just ask Skydive to change the color of the background or text.

You can stop and exit Skydive immediately at any time by clicking the on-screen stop button, hitting the escape key twice, or using the same keyboard shortcut for starting a session.

At launch, all ChatGPT users with access to Skydive will be able to use the feature at Default model speed. ChatGPT Pro 500 users will also gain access to Fastest, which enables even faster speeds at more cost. Skydive will pull from your existing ChatGPT and Codex usage limits when taking an action or while it’s listening—here is how long you could use it on each plan if you spent your entire allowance on Skydive:

- **Pro 100:** 5 hours/week
- **Pro 200:** 10 hours/week
- **Pro 500 (Default):** 25 hours/week
- **Pro 500 (Fastest): **2.7 hours/week
- **Business Premium:** 5 hours/week

For more details, visit the [Help Center](https://help.openai.com/articles/20001745).

You will also be able to customize Skydive’s mouse speed—slow it down to more easily track activity like cursor movement and clicks, or speed it up to let Skydive move your mouse as quickly as possible.

## A new era of computing

Skydive is the fastest way for AI to operate a computer, and it maintains the high accuracy and intelligence expected from our frontier models. To measure action speed, we tested how quickly the model can see new information and click based on what it sees. We found that Skydive’s response time is **17× faster** on our Default tier, or **26× faster** on our Fastest tier, compared to using the same model with existing ChatGPT computer use (GPT‑6.1 Terra on the Fast tier).

To understand how well Skydive performs at getting real work done, we evaluated it on [OSWorld 2.1](https://osworld-v2.xlang.ai/), a benchmark that asks AI to complete tasks in desktop software. We looked at both how long a task takes and whether the task was completed successfully.

While accuracy was similar to that of the same model (GPT‑6.1 Terra) in the existing ChatGPT computer use feature, Skydive takes around 2 minutes per task compared to 11 minutes before—meaning it completed these tasks over 5× faster**.** For context, the reported median human time is 1.6 hours per task.

## How we built this

To make Skydive as fast as possible, we rebuilt every part of our computer use implementation from the ground up. We optimized our inference stack to stream real-time audio and images to the model as fast as possible, and we rebuilt the software that connects the model to your computer with an emphasis on speed and real-time control.

In past iterations of computer use, models would operate in a loop of asking to take a screenshot, sending that screenshot to the model, then asking to take a new screenshot to see what happened after their actions. Skydive instead sends a live video feed of the entire desktop so the model can see the screen continuously, including while actions are running. When talking out loud to Skydive, your voice goes straight into the model as a stream of audio tokens. The images, videos, and audio from the Skydive app are never stored or retained.

![Previous models request a screenshot, receive it, act, then get a new screenshot. Skydive streams live video and audio continuously across three model actions.](https://images.ctfassets.net/kftzwdyauwt9/35OzUnA9owtrPsmfmbPxpu/d9ef0a7d9b3cd5f7edef946549aba5ec/meet-skydive-filmstrip-desktop-light.png?w=3840&q=90&fm=webp)

These updates significantly improve speed, grant the model understanding of the passage of time, and create new opportunities for real-time audio-visual collaboration.

## A faster safety stack, built for Skydive

Because Skydive can operate so quickly, we redesigned our safety systems to keep up. Our safeguards are able to check what Skydive is about to say or do in real time. If something looks unsafe, a safeguard can block the response or stop the action before it happens.

To protect your privacy, we don’t save images or video of your screen or audio from your microphone during use of the Skydive app for any reason. We may retain a transcript of what was prompted or said to Skydive, a text-based summary of what was on screen, and a record of Skydive’s actions if our safety checks flag a concern.

Skydive is made to work alongside you. You can adjust the speed of its cursor or interrupt it—Skydive will always prioritize user inputs over agent inputs, so you can take control at any time by moving your mouse. It will also ask for your review and pause for a few seconds before taking certain actions, like sending a message or permanently deleting files.

You can find more details in the Skydive appendix of the [GPT‑6.1 Terra system card](https://deploymentsafety.openai.com/gpt-6-1-terra/skydive).

## Limitations

Skydive still has to wait for apps and websites to respond just as you do. If a page is slow to load or an app takes a while to render a preview, that may limit how fast Skydive can go. Some apps may also put a limit on how fast users can operate them. We plan to continue refining and improving the product over time.

## Availability

We’re rolling out Skydive today in the ChatGPT desktop app on macOS to all Pro users outside of the European Economic Area, Switzerland, and the United Kingdom, and to all Business Premium users globally.

To try Skydive, update your [ChatGPT desktop app](https://learn.chatgpt.com/docs/app) for Mac to the latest version.

## Looking ahead

For a long time, getting an idea onto a screen has meant knowing which software to open, which buttons to click, and what shortcuts to use. Skydive makes it easier for anyone to navigate a computer and use any software. It accelerates workflows by handling the steps you know by heart, teaching you ones you’ve never tried, and giving you the agency to take control exactly when you want.

Hear more about how Skydive can empower people from Danny Kurtzman and Steve Way—best friends, creatives, and the co-founders of The Good Bad Things, a platform dedicated to rewriting the story of disability. Together, they’re using humor, storytelling, and unapologetic conversations to disrupt the way the world sees disability and show that the future is disabled.




## Keep reading


GPT-6 Astra: A new generation of intelligence

ResearchSep 3, 2026

![oai ironclad cua 1x1](https://images.ctfassets.net/kftzwdyauwt9/23y88t0gUd7FSqVFa9n1uq/6d227695a77e7a2cf3e6607bc69e1cf2/oai_ironclad_cua_1x1.png?w=3840&q=90&fm=webp)

Advancing computer use with Ironclad

PublicationOct 6, 2026

![Previewing Ultrafast mode — clean cover](https://images.ctfassets.net/kftzwdyauwt9/74UiHrTiZoKnbvpopDTG1s/d33291d426eac29a4a5c0563e717376d/previewing-ultrafast-mode--cover-1080x1080-v001.png?w=3840&q=90&fm=webp)

Previewing Ultrafast mode: GPT-5.6 Sol at up to 14X the speed

ProductAug 13, 2026
