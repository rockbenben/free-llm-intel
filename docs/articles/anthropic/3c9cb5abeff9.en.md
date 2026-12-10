---
vendor: anthropic
title: Claude Tag is now generally available in Slack
original_title: Claude Tag is now generally available in Slack
url: https://claude.com/resources/articles/claude-tag-generally-available-in-slack
date: 2026-12-09
lang: en
captured: 2026-12-10
extractor: readability-v1
status: ok
body_sha: 9599c38b2629
---

![Mila asks @Claude in Slack to sum up the week's feedback, and Claude replies with a finished checklist](https://assets.claude.com/2d4ad15aee741526041fa24df17a825b7e721d37.png)

Claude Tag is now generally available in Slack, so you can tag **@Claude** in a thread and hand it work where your team already chats.

When you invite Claude to a channel, it can understand conversations and threads, so it can jump in or take on work without needing anyone to explain the larger context. Claude participates like another member of the team and adapts as new messages come in, so your team can steer it together or it can pick up where somebody left off.

Today, more than 20,000 organizations in over 100 countries use Claude Tag each week, and they have new capabilities and admin controls we've added since its initial [beta (opens in new tab)](https://www.anthropic.com/news/introducing-claude-tag) release in June. Users can let Claude use their [personal connectors (opens in new tab)](https://claude.com/docs/claude-tag/concepts/personal-connectors) for their own requests and add it to group DMs. Admins can now turn Claude Tag on in [Slack Connect channels (opens in new tab)](https://claude.com/changelog/claude-tag-slack-connect). On Enterprise, admins also get delegated administration and the [Claude Tag API (opens in new tab)](https://claude.com/changelog/claude-tag-api), in beta, to manage Claude Tag and its access.

## What teams get done in a thread

Claude decides when to step in based on the channel's recent messages, its memory, and the instructions your team gives it. It keeps notes for each channel that members can correct, so over time it builds up context on how your team works and draws on it to decide whether to [join in untagged (opens in new tab)](https://claude.com/changelog/claude-tag-reads-the-channel). To turn that off, set the channel to Only when @-mentioned.

With specific instructions, given simply by talking to it, Claude can take on more behaviors and roles unique to your organization. An engineering team with GitHub connected can report a bug and [get a draft pull request back (opens in new tab)](https://claude.com/resources/articles/claude-tag-guide-for-startups). With a warehouse like Snowflake connected, anyone in the channel can ask a data question in plain language and [get a query and a chart (opens in new tab)](https://claude.com/resources/articles/self-service-data-analytics-in-slack-how-anthropic-deploys-claude-tag-for-ad-hoc-questions), the way our own teams do.

![Theo asks @Claude in Slack for weekly signups, and Claude replies with a bar chart up four weeks in a row](https://assets.claude.com/c1d6c7c8e49ddc9d0a9ed0dd6c574e5eeb8608fd.png)

Many teams have set up Claude to be their first responders for triaging and investigating on-call alerts, bug reports, and support requests. About four in five of its incident investigations start without anyone tagging it.

Once you [set it up to watch your alerts (opens in new tab)](https://claude.com/docs/claude-tag/admins/setup-oncall), Claude can investigate with the tools you’ve connected, and when it picks up an alert it typically replies in under a minute.

“Our teams are using Claude Tag to move from a production alert in Slack to investigation, a pull request, human review, and ultimately resolution,” said Alex Devkar, SVP of Engineering and Analytics at Carvana. Alert volume in its retail science channel [dropped 56% (opens in new tab)](https://claude.com/customers/carvana) as Claude helped teams address recurring root causes rather than clear the same alerts over and over.

When roughly 44 tests on one of our own new services at Anthropic stopped running, Claude [traced it to a feature flag (opens in new tab)](https://claude.com/resources/articles/ai-ci-cd-on-call) turned on that morning and confirmed the error rate was back to baseline once the team reverted it.

## Roll it out with control and visibility

![Assign access table giving #eng-oncall and #incidents read-only monitoring access](https://assets.claude.com/22fa64d14946379153dbc4b5f754024ee181830a.png)

Claude starts with no access of its own to your external systems, and admins choose which channels share each connector they add. The first credential saved for a service on the connectors tab applies across all of Slack. Each member can also connect their own accounts, like a calendar, drive, or a CRM, so Claude can do more for them. Claude can be set up to work in channels under [its own service accounts (opens in new tab)](https://claude.com/resources/articles/agent-identity-access-model) that show in each tool's audit log, and anything it does with a member's own connectors is recorded under that member's name.

Anthropic-hosted channel sessions run in a sandbox, and the credentials admins add aren't placed in it. By default, Claude can search public channels it isn't in. An Owner can limit that search access, and search doesn't include private channels.

Anyone in the paired workspace can tag Claude until an Owner [limits it (opens in new tab)](https://claude.com/docs/claude-tag/admins/restrict-access), and it stays off in guest and Slack Connect channels until an admin turns it on. A permission checker in channels can also flag or stop an action Claude is about to take.

Adding Claude to Slack has no per-seat charge, and work in channels and group DMs bills by usage under [spend limits (opens in new tab)](https://claude.ai/admin-settings/usage/claude-tag) where available. One-to-one DMs from a connected account bill to that person's seat, outside those limits.

![Spend against an org-wide limit and per-channel limits, with #eng-oncall near its limit](https://assets.claude.com/b0c88c2a4f09b887f90cd69a92c7134ae23e1919.png)

## Getting started

Claude Tag is available on Team and Enterprise plans. An Owner [sets up Claude Tag and turns it on (opens in new tab)](https://claude.ai/admin-settings/claude-tag) by pairing your workspace and setting a spend limit. Team plans buy usage credits first.

Claude Tag isn't available to organizations with zero data retention, customer-managed encryption keys, or the HIPAA configuration for Claude Code and Cowork, and it doesn't support data residency. It isn't covered by the BAA, so it's only for work that doesn't involve protected health information. The [Help Center (opens in new tab)](https://support.claude.com/en/articles/15594475-what-is-claude-tag) and [security and data docs (opens in new tab)](https://claude.com/docs/claude-tag/concepts/security-and-data) cover the details.

Start with a busy triage or on-call channel: add Claude there and tag it on the next request.

Article

Dec 9, 2026

### Keep agents working while they wait for tools

Claude Platform Claude Managed Agents

Article

Dec 9, 2026

### Find and build on artifacts your coworkers share

A new Explore page helps your team find what coworkers share, plus a public page for ideas

Claude apps

Article

Dec 9, 2026

### Claude Enterprise supports Microsoft Purview sensitivity labels (MIP)

Claude Enterprise Claude apps

Article

Dec 8, 2026

### Workload Authorization Grant: an open standard for secure agent access

Claude Managed Agents Claude Tag

## Transform how your organization operates with Claude

[See pricing](https://claude.com/pricing#api)[Contact sales](https://claude.com/contact-sales)

### Get the developer newsletter

Product updates, how-tos, community spotlights, and more. Delivered monthly to your inbox.

Please provide your email address if you'd like to receive our monthly developer newsletter. You can unsubscribe at any time.
