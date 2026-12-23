---
vendor: cohere
title: Video intelligence: Make every moment in your video library searchable
original_title: Video intelligence: Make every moment in your video library searchable
url: https://cohere.com/blog/video-intelligence-preview
date: 2026-11-16
lang: en
captured: 2026-11-17
extractor: readability-v1
status: ok
body_sha: 931a20fa8c06
---

Introducing precise, timestamped video retrieval for enterprise search and AI agents.

![White Compass Video Intelligence logo centred on a vibrant abstract background featuring flowing shapes in orange, red, blue and purple.](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/5b9ff3a7e2f137ce76f765d1bde012815b35b350-3840x2160.jpg?auto=format&fit=max&q=80&w=1130)

Enterprises have vast amounts of valuable information locked inside recorded meetings, training videos and media archives. But unlike documents, video remains difficult for AI applications to search and use.

Today, we're introducing Video Intelligence in [Compass](https://www.cohere.com/compass), enabling AI applications and agents to search across video collections, find relevant moments and retrieve timestamped evidence alongside documents.

Compass understands both what's said and what's shown on screen. Instead of returning an hour-long recording, it retrieves the exact moment that answers a question, with a timestamped clip, transcript and visual description.

**We're now recruiting design partners. [Register your interest](https://cohere.com/blog/video-intelligence-preview#form).**

[Watch the original video demo](https://player.mux.com/watch/grMzLab3VucvV7mcar02aTfltt8b75EirfENV4UbExDw)

### Search for moments, not just files

Consider the questions people actually ask of video:

- *When did the team agree to move the launch to Q3?*
- *Where does the presenter explain revenue trends on the whiteboard?*
- *When did a particular player get sent off during the game?*

Answering them takes more than matching keywords in a transcript or scanning individual frames. It takes an understanding of what's said, what's shown and how events unfold over time. A single frame can show a player leaving the pitch, but only the sequence shows they were sent off. A presenter can describe improving KPIs while the chart on screen tells a different story.

Timing matters too. A clip that begins two minutes early, or cuts off before the answer, still leaves someone scrubbing through the footage.

Compass makes video searchable by **meaning**, **context** and **precise moments in time**.

### From raw footage to discoverable intelligence

![Diagram showing how Compass indexes and searches video alongside documents, connecting multiple file types to a unified, permission-governed search experience.](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/0172105b9bdb3830348fadce53ec99b5549d2612-5760x3240.png?auto=format&fit=max&q=80&w=800)

*A single search returns the exact moment in a recording alongside the matching page, slide and sheet from related documents, all drawn from one index that respects what each user is allowed to see.*

Finding the right moment in a video is only part of the challenge. AI applications also need to retrieve that information, verify its source and use it alongside other enterprise knowledge.

Compass brings video into the same retrieval system as documents, with the precision and controls needed for enterprise AI applications.

- **Precise moments, not predefined clips**: Rather than relying on fixed video segments, Compass determines the relevant start and end times at search time, returning the moment that answers the question.
- **Video and documents in one search**: Applications and AI agents can retrieve relevant footage alongside documents, bringing video into enterprise search, RAG and agentic workflows.
- **Evidence you can verify**: Every result links back to the original footage, with timestamps, transcripts and visual descriptions so users can check the source.
- **Built for enterprise requirements**: Permission-aware retrieval ensures users only access authorized content, while configurable fields, model choices and deployment options let organizations adapt the solution to their needs.

[Watch the original video demo](https://player.mux.com/watch/7CyUqXaqvheRIqK5m3Y1pJZuv1GoY7n962QiajJFYPA)

*Connect your agent to the Compass MCP server so it can reason over what's shown on screen, such as slides, charts and demonstrations, not just what's said.*

### Unlock new applications for your video data

Compass makes video accessible to AI applications, including retrieval-augmented generation (RAG) and agentic search. By making spoken and visual content searchable alongside documents, Compass gives your applications and AI agents eyes and ears to reason over new modalities and use information that was previously difficult to access.

**Meetings and enterprise knowledge**: Build AI assistants that surface decisions, forecasts and commitments from recorded meetings, research presentations, earnings calls and analyst briefings. Find exactly when something was discussed and retrieve the relevant clip, rather than searching through hours of recordings.

**Education and training**: Help employees and learners find answers across recorded lectures, onboarding sessions and training libraries. Retrieve the precise explanation relevant to a question, making educational content easier to discover, reference and reuse.

**Sports and media archives**: Search large video libraries for specific plays, players, events, camera angles or visible brands. Accelerate highlight creation, footage discovery, content licensing and sponsor reporting without manually reviewing recordings.

**Legal and compliance**: Find statements, disclosures and other relevant moments across recorded footage. Retrieve timestamped clips with supporting transcripts and visual context, enabling reviewers to locate and verify information against the original source.

[Watch the original video demo](https://player.mux.com/watch/gU01z2fXx4UTXQZOeAUs25iIHrX5erxGiKIptrtkeGdQ)

*Video Intelligence turns recorded meetings into a searchable record of decisions, returning just the minute where something was agreed so anyone can check it against the source.*

### Strong retrieval performance across enterprise video

Good moment retrieval means finding the most relevant moments and identifying precisely where they start and end. We evaluated Compass against seven video embedding models across 11 datasets, including six public benchmarks and five internal enterprise video datasets.

Compass ranks first on average, with an nDCG@10 (how accurately the top ten search results are ranked) **4.4 points** ahead of the strongest alternative. The lead holds up across all three domains, even as the strongest competitor rotates from one domain to the next:

- **Public benchmarks**: 2.4 points ahead of Amazon Nova Multimodal Embeddings, averaged across six widely used open-source moment and video retrieval benchmarks.
- **Sports**: 5.1 points ahead of Gemini Embedding 2 on soccer broadcast footage, where queries look for specific players, teams, and plays.
- **Enterprise knowledge**: 2.0 points ahead of Qwen3-VL-Embedding-8B on business meetings, lectures, and workplace-safety training.

![Comparison table showing Cohere Video Intelligence leading video retrieval accuracy across 11 benchmarks, with an average score of 0.69 against seven competing models.](https://cdn.sanity.io/images/rjtqmwfu/web3-prod/3aec1ed940c70ff606df0b058aba7279dab15173-7680x6720.png?auto=format&fit=max&q=80&w=800)

*Cohere Video Intelligence ranks first across our evaluation suite. Scores are nDCG@10 over 11,133 queries across 11 datasets, including open-source public benchmarks (six datasets), enterprise knowledge (meetings, lectures and safety training; three datasets) and sports (two soccer broadcast datasets).*

### Build with Video Intelligence

We're inviting design partners to test and shape Video Intelligence using real-world workloads.

Partners can deploy in our managed cloud or their own environment, evaluate performance against their own footage and queries, and collaborate directly with our engineering team to inform future development. [Register your interest below](https://cohere.com/blog/video-intelligence-preview#form).

Contributors

By [Luke Ross](https://cohere.com/blog/authors/luke-ross), [Dennis Zhao](https://cohere.com/blog/authors/dennis-zhao), [Timothy Ang](https://cohere.com/blog/authors/timothy-ang)

### Request access

- **Test it on your video library.** Evaluate performance using your own content, queries, and use cases.
- **Work directly with our experts.** Get hands-on support from Cohere’s AI search team.
- **Shape the product roadmap.** Influence future capabilities based on your organization’s needs and experience.
