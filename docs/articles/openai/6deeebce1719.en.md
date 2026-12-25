---
vendor: openai
title: Introducing upgrades to Codex
original_title: Introducing upgrades to Codex
url: https://openai.com/index/introducing-upgrades-to-codex
date: 2025-09-15
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: c929d01dd99b
---

# Introducing upgrades to Codex

Codex just got faster, more reliable, and better at real-time collaboration and tackling tasks independently anywhere you develop—whether via the terminal, IDE, web, or even your phone.

`npm i -g @openai/codex`

![Floating code snippets over a soft blue background with blurred flower shapes, featuring a central status box showing a green ‘Open’ label with +27 additions and -15 deletions.](https://images.ctfassets.net/kftzwdyauwt9/128kENspr4S1MJF0W63MFc/23ad72e043f5688bc7e8dc8f93894397/Codex_Hero_Car_Art_16.9.png?w=3840&q=90&fm=webp)

**Update on September 23, 2025:**  GPT‑5‑Codex is now available to developers using Codex via API key (in addition to being available to developers using Codex via their ChatGPT subscription). GPT‑5 Codex is available at the same price as GPT‑5, and is available in the Responses API only. The underlying model snapshot will be regularly updated. Check out the Codex* [*developer documentation*](http://platform.openai.com/docs/models/gpt-5-codex) *and* [*changelog*](https://developers.openai.com/codex/changelog) *for more details.*

Today, we’re releasing GPT‑5‑Codex—a version of GPT‑5 further optimized for agentic coding in Codex. GPT‑5‑Codex was trained with a focus on real-world software engineering work; it’s equally proficient at quick, interactive sessions and at independently powering through long, complex tasks. Its code review capability can catch critical bugs before they ship. GPT‑5‑Codex is available everywhere you use Codex—it’s the default for cloud tasks and code review, and developers can choose to use it for local tasks via Codex CLI and the IDE extension.

Since we first launched [Codex CLI](https://github.com/openai/codex) in April and [Codex](https://openai.com/index/introducing-codex/) web in May, Codex has steadily evolved into a more effective coding collaborator. Two weeks ago, we unified Codex into a single product experience connected by your ChatGPT account, enabling you to move work seamlessly between your local environment and the cloud without losing context. Codex now works where you develop—in your terminal or IDE, on the web, in GitHub, and even in the ChatGPT iOS app. Codex is included with ChatGPT Plus, Pro, Business, Edu, and Enterprise plans.

With these updates, Codex moves closer to what we’ve been building toward all along—a teammate that understands your context, works alongside you, and reliably takes on work for your team.

## GPT‑5‑Codex

GPT‑5‑Codex is a version of GPT‑5 further optimized for agentic software engineering in Codex. It’s trained on complex, real-world engineering tasks such as building full projects from scratch, adding features and tests, debugging, performing large-scale refactors, and conducting code reviews. It’s more steerable, adheres better to [AGENTS.md](http://agents.md) instructions, and produces higher-quality code—just tell it what you need without writing long instructions on style or code cleanliness.

#### SWE-bench Verified (n=500)

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-1LCbBgodAOsxnmdmqjoMJZ)

Source data.

| Model | Score |
| --- | --- |
|  GPT-5-Codex (high) | 74.50% |
|  GPT-5 (high) | 72.80% |

#### Code refactoring tasks

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-2CZ2KsF2aIrDcBnVAPQ1R)

Source data.

| Model | Score |
| --- | --- |
|  GPT-5 (high) | 33.93% |
|  GPT-5-Codex (high) | 51.34% |

**SWE-bench Verified:** *Historically, including at the time of the GPT‑5 launch, we reported results on 477 SWE-bench Verified tasks because some tasks couldn’t run in our infrastructure. We’ve since fixed this and now report on all 500 tasks.*

**Code refactoring tasks:** *Our code refactoring evaluation contains refactor-style tasks from large, established repositories and includes tasks in Python, Go and even OCaml. An example task is the* [*following pull request from Gitea*](https://github.com/go-gitea/gitea/commit/fd7d83ace60258acf7139c4c787aa8af75b7ba8c) *which changes 232 files and 3,541 lines to thread a ctx variable through the application logic.*

GPT‑5‑Codex adapts how much time it spends thinking more dynamically based on the complexity of the task. The model combines two essential skills for a coding agent: pairing with developers in interactive sessions, and persistent, independent execution on longer tasks. That means Codex will feel snappier on small, well-defined requests or while you are chatting with it, and will work for longer on complex tasks like big refactors. During testing, we’ve seen GPT‑5‑Codex work independently for more than 7 hours at a time on large, complex tasks, iterating on its implementation, fixing test failures, and ultimately delivering a successful implementation.

On OpenAI employee traffic, we see that for the bottom 10% of user turns sorted by model-generated tokens (including hidden reasoning and final output), GPT‑5‑Codex uses 93.7% fewer tokens than GPT‑5. Conversely, for the top 10%, GPT‑5‑Codex thinks more, spending twice as long reasoning, editing and testing code, and iterating.

#### OpenAI employee traffic using Codex CLI

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-28VDQwxm4IGAXTjknEBGrF)

Source chart values (normalized scale; not absolute token counts).

| Percentile | GPT-5 (medium) | GPT-5-Codex (medium) |
| --- | --- | --- |
| 10th percentile | 0.065499 | 0.004109 |
| 30th percentile | 0.128650 | 0.040699 |
| 50th percentile | 0.190334 | 0.131634 |
| 70th percentile | 0.279607 | 0.349704 |
| 90th percentile | 0.494644 | 1.000000 |

GPT‑5‑Codex has been trained specifically for conducting code reviews and finding critical flaws. When reviewing, it navigates your codebase, reasons through dependencies, and runs your code and tests in order to validate correctness. We evaluated code review performance on recent commits from popular open-source repositories. For each commit, experienced software engineers evaluated review comments for correctness and importance. We find that comments by GPT‑5‑Codex are less likely to be incorrect or unimportant, reserving more user attention for critical issues.

#### Incorrect comments

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-2ucjTcQh90XakmVVhVle1i)

Original data and bounds.

| Model | Mean | Lower bound | Upper bound |
| --- | --- | --- | --- |
| GPT-5 (high) | 13.72% | 11.95% | 15.27% |
| GPT-5-Codex (high) | 4.42% | 3.15% | 5.68% |

#### High-impact comments

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-6gVHAEFvZvrob59tV9F6m)

Original data and bounds.

| Model | Mean | Lower bound | Upper bound |
| --- | --- | --- | --- |
| GPT-5 (high) | 39.38% | 37.17% | 41.81% |
| GPT-5-Codex (high) | 52.37% | 49.53% | 55.21% |

#### Comments per PR (avg)

[Original chart](https://openai.com/index/introducing-upgrades-to-codex/#chart-3QvsqFekHtchoU0hatHzVE)

Original data and bounds.

| Model | Mean | Lower bound | Upper bound |
| --- | --- | --- | --- |
| GPT-5 (high) | 1.322 | 1.269 | 1.374 |
| GPT-5-Codex (high) | 0.927 | 0.883 | 0.968 |

GPT‑5‑Codex is a reliable partner on front-end tasks. In addition to creating aesthetic desktop apps, GPT‑5‑Codex also shows significant improvements in human preference evaluations when creating mobile websites. When working in the cloud, it can look at images or screenshots you provide as input, visually inspect its progress, and display screenshots of its work to you.

GPT‑5‑Codex was purpose-built for Codex CLI, the Codex IDE extension, the Codex cloud environment, and working in GitHub, and also supports versatile tool use. Unlike GPT‑5, which is a general-purpose model, we recommend using GPT‑5‑Codex only for agentic coding tasks in Codex or Codex-like environments.

## Updates to Codex

We also recently made some updates to make Codex a better pair programmer, with a revamped Codex CLI and the new Codex IDE extension.

### Codex CLI

Codex CLI is open-source, and community feedback over the last few months has been invaluable in shaping its evolution. With this feedback, we’ve rebuilt Codex CLI around agentic coding workflows to harness our models into more capable and reliable partners. You can now attach and share images—screenshots, wireframes, and diagrams—right in the CLI to build shared context on design decisions and get exactly what you want. When doing more complex work, Codex now tracks progress with a to-do list, and includes tools like web search and MCP for connecting to external systems, with more accurate tool use overall.

The terminal UI has also been upgraded: tool calls and diffs are better formatted and easier to follow. Approval modes are simplified to three levels: read-only with explicit approvals, auto with full workspace access but requiring approvals outside the workspace, and full access with the ability to read files anywhere and run commands with network access. It also supports compacting conversation state to make longer sessions easier to manage.

Check out the [Codex CLI quickstart](https://developers.openai.com/codex/cli) to learn more.

### The Codex IDE extension

Codex meets you where you already work, including in your IDE. The IDE extension brings the Codex agent into VS Code, Cursor, and other VS Code forks, so that you can seamlessly preview local changes and edit code with Codex. When you use Codex in your IDE, you can write shorter prompts and get faster results because Codex can use context like the files you’ve opened or the code you’ve selected.

The Codex IDE extension also lets you move work smoothly between the cloud and your local environment. You can create new cloud tasks, track in‑progress work, and review completed tasks without leaving your editor. To make finishing touches, you can open cloud tasks in your IDE, and Codex maintains context. Learn more on how to get the most out of the IDE extension in the [quickstart](https://developers.openai.com/codex/ide).

### Codex cloud

In addition to Codex CLI, the new IDE extension and GitHub integration bring the Codex cloud agent closer to developer workflows so you can now delegate tasks without switching away from your editor or GitHub.

Behind the scenes, we’ve also been continuously improving cloud infrastructure performance. By caching containers, we’ve slashed the median completion time for new tasks and follow-ups by 90%. Codex also now automatically sets up its own environment by scanning for common setup scripts and executing them, and with configurable internet access can run commands like pip install to fetch dependencies as needed at runtime.

Like in the CLI and IDE extension, you can now use images to share frontend design specs or explain UI bugs. As it builds for you, Codex can spin up its own browser, look at what it built, iterate, and attach a screenshot of the result to the task and GitHub PR. For more details, check out the [docs](https://developers.openai.com/codex/cloud).

### Code review

Codex also now includes code review capabilities trained to catch critical flaws. Unlike static analysis tools, it matches the stated intent of a PR to the actual diff, reasons over the entire codebase and dependencies, and executes code and tests to validate behavior. Only the most thorough human reviewers put this level of effort into every PR they review, so Codex fills the gap—helping teams find problems earlier, reduce reviewer load, and ship with more confidence.

Once turned on for a GitHub repo, Codex automatically reviews PRs as they move from draft to ready, posting its analysis on the PR. If it recommends edits, you can stay in the same thread and ask Codex to implement them. You can also explicitly ask for a review by mentioning “@codex review” in a PR, and give it extra guidance like “@codex review for security vulnerabilities” or “@codex review for outdated dependencies”. Check out [the quickstart](https://developers.openai.com/codex/cloud/code-review) to learn how to set up code review for your repos.

At OpenAI, Codex now reviews the vast majority of our PRs, catching hundreds of issues every day—often before a human review begins. It’s been key to letting the Codex team move fast with greater confidence.

### How developers are using Codex

#### Cisco Meraki

> “I needed to update a codebase owned by another team for a feature release. [...] With Codex, I offloaded the refactoring and test generation while focusing on other priorities. It produced high-quality, fully tested code that I could quickly hand back — keeping the feature on schedule without adding risk.”

Tres Wong-Godfrey, Tech Lead at Cisco Meraki

#### Duolingo

> “Codex performed best in our backend Python code-review benchmark. It was the only one to catch tricky backward compatibility issues and consistently found the hard bugs that other bots missed.”

Aaron Wang, Senior Software Engineer at Duolingo

#### Ramp

> “Codex caught a real active bug that other code review tools missed. It clearly puts thought into reviews and finds complex issues. Precision and value are high per caught bug and I’m actually pretty impressed!”

Austin Ray, AI Dev X Team Lead at Ramp

#### Vanta

> “Codex keeps me in flow. Instead of leaving TODOs behind, I just fire off a cloud task, keep coding, and it comes back as a patch I can review. My new loop is simple: describe my intent, kick off Codex, and keep moving, with the results showing up as clean diffs I can tweak.”

Kevin Royer, Senior AI/ML Engineer at Vanta

#### Virgin Atlantic

> “During planning and development, the Extension can be tuned to the right level of reasoning, and its ability to utilise MCP allows the right tools to be called directly from engineers' IDEs. That means Codex isn’t only writing code, it’s actively shaping solutions alongside the team, from early design & communication through to implementation.”

Richard Masters, VP Data & AI at Virgin Atlantic

#### Gap

> "Codex CLI fits naturally into our development workflows at Gap Inc. It consistently delivers on implementing features from business specifications, improving test coverage for our established codebases, and tackling those small but time-consuming tasks that break developer focus—this means we can ship features faster to our brands and customers. It’s the kind of tool that makes you rethink what’s possible when AI actually understands your codebase."

Jonathon Lacher, Agentic SDLC lead at Gap Inc.

## Building safe and trustworthy AI agents

We’re building Codex with a focus on protecting code and data from exfiltration, and guarding against misuse. By default, Codex runs in a sandboxed environment with [network access](https://platform.openai.com/docs/codex/agent-network) disabled, whether locally or in the cloud. This helps ensure Codex can’t take harmful actions on your computer, and reduces the risk of prompt injections from untrusted sources.

Codex can ask for permission before potentially dangerous actions and is trained to run commands to verify its outputs. Developers can customize security settings to match their risk tolerance. In the cloud, you can limit network access to trusted domains. In the CLI and IDE extension, developers can approve commands to run with full access or allow the agent to use web search and connect to MCP servers. This can expand capabilities of the agent while increasing the risks–learn more about how to securely operate and manage Codex [here](https://developers.openai.com/codex/security).

We always encourage developers to review the agent’s work before making changes or deploying to production. Codex provides citations, terminal logs, and test results with each task to help with this. While Codex code reviews help reduce the risk of dangerous issues being deployed to production, whether created by humans or agents, we always recommend using Codex as an additional reviewer—not a replacement for human reviews.

Consistent with our approach to GPT‑5, we have decided to treat GPT‑5‑Codex as High capability in the Biological and Chemical domains, and have implemented safeguards to minimize the associated risks. Read more about our assessments and robust safety approach in the [system card addendum](https://openai.com/index/gpt-5-system-card-addendum-gpt-5-codex/).

## Pricing and availability

Codex is included with ChatGPT Plus, Pro, Business, Edu, and Enterprise plans. Usage scales with your plan: Plus, Edu and Business seats can cover a few focused coding sessions each week, while Pro can support a full workweek across multiple projects.

Business plans can purchase credits to enable developers to go beyond their included limits, while Enterprise plans provide a shared credit pool so you only pay for what your developers use. Learn more about usage limits in ChatGPT [here](https://developers.openai.com/codex/pricing).

For developers using Codex CLI via API key, we plan to make GPT‑5‑Codex available in the API soon.

Codex is becoming the coding partner we’ve always envisioned—one that’s faster, more reliable, and deeply integrated into the tools you already use. We’re excited to see what you build with it and will keep improving Codex to make it an even better teammate for your most ambitious projects.

## Original videos

[View original video 1](https://player.vimeo.com/video/1118191410?h=a7eb9525d6)

[View original video 2](https://player.vimeo.com/video/1118191460?h=c6f44ce190)

[View original video 3](https://player.vimeo.com/video/1118189319?h=92c2f03497)

[View original video 4](https://player.vimeo.com/video/1118191055?h=f2f01d3514)
