---
vendor: openrouter
title: LLM API Key Leaked? What to Do Now
original_title: LLM API Key Leaked? What to Do Now
url: https://openrouter.ai/blog/tutorials/llm-api-key-leaked
date: 2026-12-08
lang: en
captured: 2026-12-08
extractor: readability-v1
status: ok
body_sha: e9ff359a2d0f
---

# LLM API Key Leaked? What to Do Now

OpenRouter ·12/8/2026

![LLM API Key Leaked? What to Do Now](https://openrouter.ai/blog/images/llm-api-key-leaked.png)![LLM API Key Leaked? What to Do Now](https://openrouter.ai/blog/images/llm-api-key-leaked-dark.png)

If your LLM API key leaked in a public repository, a client-side bundle, or a deployment log, anyone holding that string can spend your credits until the key stops working. On OpenRouter, a key with no credit limit can spend your entire balance, including any auto top-ups.

The fix takes minutes. Disable the key, check what it spent, move your apps to a new key, then give every key a credit limit and an expiry so the next leak stops at a cap you chose. If the key is still live, start at step 1. To cap your other keys, skip to step 4.

## Tl;dr

- Disable the exposed key first. It’s reversible and stops requests at once.
- Filter the Activity page by API key to see what it spent, and export that before you archive the key.
- Create a replacement key with a credit limit (limit and limit_reset) and an expiry (expires_at), and update your environment variables.
- A capped key returns HTTP 402 when its remaining limit can’t cover a request, and HTTP 403 once the limit is fully used. A disabled or deleted key returns HTTP 401.
- Set a maximum key lifetime and a workspace budget, then audit the rest of your keys on the Security settings page.

![Diagram of the four-step leaked API key response: disable key, audit spend, rotate credentials, and add spend limits and expiry.](https://openrouter.ai/blog/images/llm-api-key-leaked-checklist.png)

## What happens if your API key gets leaked?

Whoever holds a leaked key can send inference requests billed to your account until the key is disabled, deleted, expired or stopped by a spend limit. Our [authentication docs](https://openrouter.ai/docs/api-reference/authentication) put it plainly. “A key with no limit lets a leaked key or a runaway agent spend your entire balance, including any auto top-ups.”

[Keys created for you during onboarding](https://openrouter.ai/docs/api-reference/authentication) get a $100 credit limit and expire after 180 days. When a key reaches its limit, we reject its requests until you raise the limit or it resets.

After a security disclosure on October 21, 2026, Railway [told its users](https://blog.railway.com/p/security-disclosure-recommendation-check-for-unexpected-openrouter-usage) to disable any OpenRouter key that may have been exposed, review Activity and redeploy with a new key. The steps below follow that order.

## 1. Disable or delete the key to stop someone using it

Open the Key safety tab in [Security settings](https://openrouter.ai/docs/guides/overview/auth/security-settings). Each key row has disable and archive actions, and you can act on several keys at once. Disabling is reversible. Archiving is permanent and asks you to type archive to confirm. Disable first, and archive once you’ve exported the key’s history in step 2.

With a [management key](https://openrouter.ai/docs/guides/overview/auth/management-api-keys), send [`PATCH /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/update-an-api-key) with `"disabled": true` to disable a key, or [`DELETE /api/v1/keys/{hash}`](https://openrouter.ai/docs/api/api-reference/api-keys/delete-an-api-key) to delete it.

To confirm the key is blocked, send one request with it. Our [errors docs](https://openrouter.ai/docs/api_reference/errors-and-debugging) list a disabled key under HTTP 401, the same code as an invalid key. On October 30, 2026, we sent a request with a key that doesn’t exist, which is what a deleted key looks like, and it failed with HTTP 401.

```
{"error":{"message":"User not found.","code":401}}
```

We didn’t capture the response body for a disabled key for this post. Confirm the response status is HTTP 401 rather than a 400, 429, or 5xx error, which can fail for reasons unrelated to the key. If the old key still returns completions or a non-401 error, check that you disabled the right key and retest.

## 2. Check what the leaked key spent

On the [Activity page](https://openrouter.ai/docs/guides/features/activity), filter by API key over the time the key was exposed. Look for models you don’t use, spend at hours your services don’t run and apps you don’t recognize.

Select View logs on any card to open [Logs](https://openrouter.ai/docs/guides/features/logs) with the same filters. Each generation shows the model, provider, tokens and cost. Prompt text appears only if Input & Output Logging was already on.

Export the evidence before you archive the key. Set the grouping to API Key, open a metric card, then choose Export to… in the options menu for a CSV or PDF covering 1 hour, 1 day, 1 month or 1 year ([Activity Export cookbook](https://openrouter.ai/docs/cookbook/administration/activity-export)). With a management key, [POST /api/v1/analytics/query](https://openrouter.ai/docs/api/api-reference/analytics/query-analytics-data) can filter usage by the key’s hash.

## 3. Create a new key and move your apps to it

The [API Key Rotation cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-rotation) keeps both keys valid during a planned switch and deletes the old key last. For a leaked key, reverse the order. A few minutes of downtime costs less than an exposed key, so disable first, then deploy the replacement.

With a management key, [POST /api/v1/keys](https://openrouter.ai/docs/api/api-reference/api-keys/create-a-new-api-key) takes these fields.

- name, from 1 to 256 characters.
- `limit`, the credit limit in US dollars.
- limit_reset, set to daily, weekly or monthly. Resets happen at midnight UTC, and weeks run Monday to Sunday.
- expires_at, an ISO 8601 UTC timestamp that must include seconds, such as 2027-06-30T23:59:59Z.

The plaintext key is returned only once. Store it in an environment variable or a secrets manager, never in your codebase. You can’t add an expiry to an existing key, because the update endpoint has no expires_at field, so older keys need replacing.

**4. Set a spend limit and an expiry on every key**

We recommend a credit limit on every key. Combine it with an expiry and the account-level controls below.

| Setting | Where to set it | What it does |
| --- | --- | --- |
| Credit limit with a reset | Key settings, or limit and limit_reset | Stops the key at the limit each day, week or month. Returns 402 when the remaining limit can’t cover a request, and 403 once the limit is fully used |
| Expiry | expires_at when you create the key | The key stops working on that date |
| Maximum key lifetime | Privacy settings | Rejects requests from keys that never expire or that expire later than the maximum lifetime, including existing keys and OAuth keys |
| Workspace budget | Workspace budgets | A daily, weekly, monthly or lifetime cap on the workspace’s total spend. Returns 403 when reached |
| IP allowlist (Enterprise) | Security settings | Rejects inference requests from other IP addresses with a 403. Doesn’t apply to management keys |
| Secrets preset of the Sensitive Info guardrail | Guardrails | Detects OpenRouter keys (sk-or-v1- plus 64 hex characters) and other secrets in prompts, then redacts or blocks with a 403 |

A maximum key lifetime applies to keys you already have, so rotate any key that never expires before you turn it on, or those requests start failing.

On October 30, 2026, we called `GET /api/v1/key` on a key with a $0.02 limit, in a workspace with a $100 daily budget.

```
{"data":{"limit":0.02,"limit_reset":null,"limit_remaining":0.0001263,"usage":0.0198737,
"expires_at":"2026-11-04T19:35:30.039Z",
"budgets":[{"scope":"workspace","limit_usd":100,"reset_interval":"daily"},
{"scope":"key_limit","limit_usd":0.02,"spend_usd":0.0198737}]}}
```

One call returns the key’s limit, what’s left, its expiry and every budget that applies. We charge a request when it finishes, so usage leaves out requests that are still running.

Next we asked the same key, with $0.0001 left, for up to 800 output tokens on anthropic/claude-sonnet-5.5. We returned HTTP 402 (message trimmed).

```
{"error":{"message":"This request requires more credits, or fewer max_tokens. You requested up to 800 tokens, but can only afford 12. ...","code":402,"metadata":{"limit_source":"openrouter_key_limit","remedy_hint":"Raise or remove this API key's usage limit at https://openrouter.ai/settings/keys, or use a key without a limit."}}}
```

The request was rejected before it reached a model, and `limit_source` names the cap that stopped it. Once the limit is fully used, the [limits docs](https://openrouter.ai/docs/api_reference/limits) say the same `openrouter_key_limit` source comes back with HTTP 403 instead. We didn’t measure that case. The docs list `openrouter_credits` and `openrouter_in_flight_budget` as other 402 sources, and workspace and guardrail budgets as other 403 sources.

For agent and CI keys that share a workspace, the [Capping Shared Agent Keys guide](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) pairs a workspace budget with a credit limit on each key.

## 5. Find how the API key leaked and close the gap

Check the usual sources, such as a committed .env file, front-end code, a CI or deployment log, and a key pasted into a prompt. Never ship a key in client-side code. Proxy browser and mobile requests through your own server. Removing a GitHub commit doesn’t un-leak a key, because forks and clones may still hold it.

To stop keys reaching prompts, turn on the [Secrets preset](https://openrouter.ai/docs/guides/features/guardrails/secret-formats), which matches the sk-or-v1- format and redacts it as [SECRET:openrouter-api-key]. We didn’t test this guardrail or the IP allowlist for this post.

Then [audit](https://openrouter.ai/blog/insights/ai-governance-checklist/) the rest of your account. The Overview tab of Security settings flags keys with No spend limit, Never expires, Never used or idle 90+ days and Safe to remove. Key safety also flags limits of $1,000 or more and expiries over 365 days out. In code, the [API Key Audit cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-audit) reads limit, expires_at, last_used_at and usage from GET /api/v1/keys.

## Conclusion

Disable the key, export what it spent, then rotate to a key with a credit limit and an expiry. The next time a key leaks, it hits its cap and returns a 402 or 403 with `openrouter_key_limit` instead of spending your balance. A workspace budget caps what all your keys spend together, and a maximum key lifetime limits how long any key stays valid. If you use BYOK provider keys, provider-billed inference falls outside these caps by default—enable **Include BYOK spend** (or set `include_byok_in_budgets: true` via the management API) on your workspace budget and guardrails so BYOK usage counts toward those limits too. Set these controls before the next leak.

## Frequently asked questions

### Will OpenRouter tell me if my key leaks?

When we detect it, yes. We’re a GitHub secret scanning partner and use other methods to detect exposed keys, and if we determine that your key is compromised, we send you an email. Don’t wait for one. A key in a private log or a client bundle won’t always be found, so disable any key you think is exposed.

### Should I disable or delete the key?

Disable it first. It stops the key at once and can be reversed if a production service still depends on it. Then export the key’s activity and confirm your apps run on the replacement. Archive the old key in the dashboard, or delete it through the API with a management key. Both are permanent, so do this last.

### Can I get my money back for a leaked key’s usage?

Our documentation doesn’t cover refunds for spend on a leaked key, so contact OpenRouter support. Before you do, export the key’s activity for the exposure window as a CSV or PDF from the Activity page, and note when you disabled the key. That record lets you pick out the requests you didn’t make.

### How do I stop someone using my API key?

Disable the key in your key settings, or send a PATCH request with “disabled”: true using a management key. Requests with that key then fail instead of spending your credits. Replace it with a new key that has a credit limit and an expiry, so a future leak stops at a cap you set.

## Next steps

- Review your keys on the Security settings page, and read the [Security settings docs](https://openrouter.ai/docs/guides/overview/auth/security-settings).
- Automate rotation with the [API Key Rotation cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-rotation) and checks with the [API Key Audit cookbook](https://openrouter.ai/docs/cookbook/administration/api-key-audit).
- Read the [limits docs](https://openrouter.ai/docs/api_reference/limits) to see every error a capped key can return.
- If you’re cleaning up keys for a team, work through the [AI governance checklist](https://openrouter.ai/blog/insights/ai-governance-checklist/).
