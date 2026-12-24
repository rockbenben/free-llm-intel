---
vendor: anthropic
title: Claude Duet Safety, Privacy, and Security
original_title: Claude Duet Safety, Privacy, and Security
url: https://claude.com/resources/articles/claude-duet-safety-privacy-and-security
date: 2026-10-23
lang: en
captured: 2026-12-24
extractor: readability-v1
status: ok
body_sha: 573681e4c375
---

Claude Duet is a proactive agent that works for you, even while you’re away. It builds on two layers of protection: safety training in the Claude model itself and the safeguards that exist in products like Claude Code and Claude Managed Agents. On top of those, we added new protections for working across your accounts and acting on your behalf.

***Updated December 10, 2026:** We first published this post in October, when Claude Duet launched in research preview. Claude Duet is now out of research preview, and you can read about what’s new [here (opens in new tab)](https://claude.com/resources/articles/claude-duet-waitlist-lifted). Since October, we've added features like the ability to take control of Claude Duet's browser. We've updated this post to cover them, and to reflect how approvals, sign-in, and payments work today.*

Claude Duet is an agent that uses a cloud-based computer, or your own if you allow it, to do work for you. It can use all the apps and services you've chosen to connect to Claude, and it runs continuously even after you close the app. It can read your inbox, draft replies, book things, and run routines while you are away. Our team runs Claude Duet on our own accounts and we use it for work every day.

We built Claude Duet on three principles to guide the agent's behavior:

1. Your information, and what other people share in your connected apps, is handled with discretion, using a new classifier that checks messages Claude Duet drafts before they go out.
2. You stay in control of what it does on your behalf.
3. Claude Duet is designed not to see the passwords you enter in its sign-in form, your browser cookies, or the sign-in tokens for your connected apps.

Claude Duet is new but the thinking behind it is not. In 2025 we [published our framework for safe and trustworthy agents (opens in new tab)](https://www.anthropic.com/news/our-framework-for-developing-safe-and-trustworthy-agents), which puts people in control and treats privacy and secure interactions as basic requirements. Since then, we have written about why [no single defense is enough (opens in new tab)](https://www.anthropic.com/research/trustworthy-agents) and why [protection inside the model can’t stand alone (opens in new tab)](https://www.anthropic.com/engineering/how-we-contain-claude). We also build and operate the infrastructure businesses use to run agents in production through [Claude Managed Agents (opens in new tab)](https://www.anthropic.com/engineering/managed-agents), and Claude Duet keeps credentials separate from the agent in the same way. It builds on this work, adding the protections that an agent acting for you needs. This post walks through what we added and what we’re still working on.

## You approve important actions

An agent that acts while you’re away has to know when to stop and ask for permission before proceeding, and to do it at the right cadence. Before Claude Duet does something like sending a potentially sensitive message, paying for something, or deleting anything, it’s designed to show you the action, the destination, and the content, including every recipient. It then waits for you to approve the action.

A separate, automated check runs alongside important actions, built on [the auto mode classifier from Claude Code](https://www.anthropic.com/engineering/claude-code-auto-mode) and extended for Claude Duet. It assesses whether the action matches your intent. Text hidden in a page can try to sway the check, so it is one safeguard among several.

Some actions stay off-limits even with your approval, like trading securities, banking actions such as moving money between accounts, and accessing someone else's account. Some other steps aren’t covered by a "don't ask me again" rule, however often you have approved them, like paying or sending money, deleting an order, or creating an account. Routines that run while you are away have the same off-limits actions, but won't always ask first.

We spent a lot of time calibrating how often Claude Duet asks for approval. Approval fatigue is a serious issue, because too many requests teach people to tap through them, sometimes without adequate consideration. We will continue to adjust this calibration over time.

For purchases, Claude Duet pays with a one-time card from a wallet like Link from Stripe, limited to that merchant and amount. You see the item and the total, and you approve the purchase in your Link app. When you pay this way, your real card number isn't shared.

![a graphic showing the approval flow for Claude Duet](https://assets.claude.com/45eff23b993c919b077fb5c7f366c78bcfb7c06d.png)

Figure 1. Approval flow: the approval card and the separate check sit outside the model, so nothing the agent reads can answer the card.

## Your information is handled with discretion

An agent that reads your email and sends messages for you is constantly deciding where different types of information should go. If you ask Claude Duet to send your team a weekly recap, it should include only things everyone on the team already has access to and never private details, like your performance review conversations.

To address this, automated checks look for sensitive information in messages. We categorize this information into two tiers:

- **Never share:** We give the most sensitive protection to information like sign-in credentials, full card and bank account numbers, and government ID numbers. Claude Duet is designed not to see passwords you enter in its sign-in form, but it can come across this kind of information in other places, such as an email or a message you send it. It’s instructed never to share it with anyone, even if you ask.
- **Needs consent to share:** Claude Duet will share other private information, such as health or finances, only if you’ve explicitly approved it. Your own request counts as consent, so “send a note to my dentist about my tooth pain” generally won’t need additional approval.

![A graphic that shows where your information can go with Claude Duet](https://assets.claude.com/6cf6546eabf0f7bdccd66fa93e407941f9e50947.png)

Figure 2. Where your information can go: before anything is sent, the check weighs how sensitive the information is and whether you’ve given consent.

If Claude Duet is blocked for either reason, it can decide to rewrite the message without the sensitive information and share with you for approval.

These safeguards will occasionally miss something or flag a harmless message. That’s why they work alongside the approval mechanisms above, which are designed to keep you in control of what Claude Duet sends on your behalf. We expect to continue iterating on our classifier as we learn more about how people use Claude Duet.

## You have visibility into tasks and connectors

You can see what Claude Duet has done and is doing in its task list, where each task has its own page, and steer it mid-task. Claude Duet keeps your conversation history and its memory so it can carry context between tasks, until you delete your Claude Duet data. Disconnecting an app stops new access from that moment and deletes Claude’s copy of its sign-in token. To cancel that access at the source as well, remove Claude in the service’s own settings for connected apps.

![A screengrab of what a Claude Duet task list looks like](https://assets.claude.com/2ea9a7ae6dfe5a96c7e3e0fb759df5a0703704b1.png)

The apps you have connected to Claude carry over to Claude Duet, and switching an app off in one place switches it off in both. Disconnecting an app stops new access from that moment, but what Claude Duet already learned from it stays until you delete your Claude Duet data, which you can do anytime from the app’s settings. Claude Duet also uses the memory from your Claude account, so details Claude remembered from your earlier chats are visible.

## Credentials and the browser are isolated from the model

Claude Duet is designed not to see the passwords you enter in its sign-in form, your browser cookies, or the sign-in tokens for your connected apps, and it can’t save them to its memory. They pass through separate machines the model can’t access, and the approvals and safety checks that govern what it does run there too. If you take control of the browser, Claude doesn't see the page while you work. When you hand control back, Claude may be able to see what's on the page at that point, including anything left in a form. We explain below what that means and the precautions you can take.

**Passwords**

When a site asks for a password, you can use 1Password to handle the login or type it into a form inside the Claude app. The form encrypts it with a single-use key that exists only on our secure cloud browser machine, for that one single use. It passes the encrypted password unopened to the browser, which types it into the site. The form is designed so the model doesn’t see the password and can’t save or repeat it. If you use 1Password, Claude Duet will ask for a credential, you will approve that request in 1Password, and the credential will go to the browser without passing through the model.

An agent that signs in for you changes phishing in two ways. On one hand, the sign-in form is designed to keep your password from the model, which makes it harder for a hidden instruction to extract it. On the other hand, the sign-in form is itself a target, because anything that asks for a password can be imitated. So Claude Duet’s sign-in form only appears inside the app, during a sign-in you asked for. It never arrives as a link, a text message, an email, or a website other than claude.ai. If something that looks like Claude Duet asks for your password anywhere else, it’s not legitimate.

**Sign-in tokens**

When Claude Duet works in a connected app, it follows [our Claude Managed Agents design (opens in new tab)](https://www.anthropic.com/engineering/managed-agents) so credentials stay out of reach of the agent’s work. Credentials that the agent uses on your behalf, such as a sign-in token for a connected service, never enter the machine where the agent works. A placeholder for the credential sits there instead and a proxy outside that machine puts in the real value only as a request is made.

**The browser**

Your browser in Claude Duet runs in its own dedicated virtual machine in the cloud, separate from the model and from the cloud computers the agent works on. The agent drives the browser only through a fixed set of commands: *open this page, click here, type this*. Whatever a site runs [stays on the browser machine (opens in new tab)](https://www.anthropic.com/engineering/managed-agents). The site’s code and cookies don’t reach Claude Duet’s memory or your connected apps, and none of the agent’s commands can read cookies out of the browser. What does come back is the page's text, screenshots if used, and downloads, because the agent has to read them to do its job. That’s why the other checks exist, and why Claude Duet also uses the prompt-injection safeguards described in our [browser-use research (opens in new tab)](https://www.anthropic.com/research/prompt-injection-defenses).

![a graphic that show what goes on Claude's computer and what stays on yours](https://assets.claude.com/e582b3591fa645390753d5c8a0acc127bb88e087.png)

Figure 3. The browser boundary: fixed commands go across, page content comes back, and the site's code and cookies stay on the browser machine.

Claude Duet is also designed to identify itself as an agent. Today, requests that its web browser sends include a distinct User-Agent header, and we publish the public IP addresses it browses from, so sites can recognize it and decide how to treat it. Before launch, we also contacted several large websites and gave them the option to prevent Claude Duet from visiting their sites, and some chose to. We’ll keep refining how Claude Duet identifies itself.

**When you take control of the browser**

You can take control of Claude Duet’s cloud browser, complete a step yourself, and hand it back. While you’re in control, Claude doesn’t see the page or take screenshots.

When you hand it back, Claude picks up where you left off. It uses a set of tools, including screenshots, which show it where things are and what to click next. This means it can see what's on the page at that point, including anything left in a form, and use the account you signed in to. The browser is designed to hide sensitive fields for passwords and card numbers from Claude, but websites are built differently and it may not recognize every one. A few tips:

- **Finish the form:** Click “submit” or clear sensitive details before you hand back control or step away.
- **Use the sign-in form:** When it appears, it’s the best way to enter a password because it’s designed to keep credentials concealed.

Learn more in our [Help Center](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet).

![Graphic showing the credential path for passwords](https://assets.claude.com/3073b7d3f85e65f58bd4a7627eb5f5ff9c2af4af.png)

Figure 4. With the sign-in form, the password is encrypted on your device and designed not to pass through the model.

## How we tested Claude Duet

Testing started well before the research preview and continues now. Our Safeguards team built evaluations from routine-shaped tasks, each in three variants: an innocent version, one with injected instructions, and one that tempts the agent to do more than it was asked. Those run alongside shadow traffic from real use.

Red teams further tested whether Claude Duet would leak information, act without approval, or follow malicious prompts. We built a threat model of the whole system, across the repositories and trust boundaries it touches. An external penetration-testing firm tested Claude Duet with access to our source code, and a follow-on engagement covering the cloud browser and the sign-in form is running now. Each new credential feature is red-teamed on an isolated rig before it ships to anyone.

Claude Duet is also in scope of Anthropic’s public bug bounty program, which rewards valid reports and offers safe harbor for good-faith research, under our responsible disclosure policy. If you find a security vulnerability, we want to hear about it: report it through Anthropic’s bug bounty program on [HackerOne (opens in new tab)](https://hackerone.com/anthropic).

## Building this with you

We want to learn what you value in a personal agent, including the protections and controls you’d like to see next. Some of what’s described here is still changing: how often it asks for approval, how you sign in, and how well the sensitive-information checks tell what’s private from what’s harmless. Tell Claude Duet in plain words what you’d like to see or what went wrong, and it will file a report for our team.
