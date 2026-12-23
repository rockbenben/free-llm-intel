---
vendor: openai
title: Agents SDK 的全新演进
original_title: 
url: https://openai.com/index/the-next-evolution-of-the-agents-sdk
date: 2026-04-15
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: native
status: translated
body_sha: a59dc2295d02
---

2026年4月15日

[产品](https://openai.com/news/product-releases/)

# Agents SDK 的全新演进

新版 Agents SDK 助力开发者打造更具行动力的智能体。这些智能体能够在受控的沙箱环境中执行文件审查、运行指令、编辑代码，并能够胜任长周期、跨阶段的复杂任务

我们正在为 Agents SDK 引入全新功能，旨在为开发者提供一套标准化且易上手的底层架构。这套架构专为 OpenAI 模型量身打造，包含一个模型原生运行框架 (model-native harness)，支持智能体在计算机上跨文件、跨工具作业；同时，它还配套了原生沙箱执行环境，以确保各类任务的运行安全性。

例如，开发者可以为智能体分配一个受控的工作空间、明确的指令集，以及审查证据所需的必要工具：

#### Python

```
1# pip install "openai-agents>=0.14.0"23import asyncio4import tempfile5from pathlib import Path67from agents import Runner8from agents.run import RunConfig9from agents.sandbox import Manifest, SandboxAgent, SandboxRunConfig10from agents.sandbox.entries import LocalDir11from agents.sandbox.sandboxes import UnixLocalSandboxClient121314async def main() -> None:15    with tempfile.TemporaryDirectory() as tmp:16        dataroom = Path(tmp) / "dataroom"17        dataroom.mkdir()18        (dataroom / "metrics.md").write_text(19            """# Annual metrics2021| Year | Revenue | Operating income | Operating cash flow |22| --- | ---: | ---: | ---: |23| FY2025 | $124.3M | $18.6M | $24.1M |24| FY2024 | $98.7M | $12.4M | $17.9M |25""",26            encoding="utf-8",27        )2829        agent = SandboxAgent(30            name="Dataroom Analyst",31            model="gpt-5.4",32            instructions="Answer using only files in data/. Cite source filenames.",33            default_manifest=Manifest(entries={"data": LocalDir(src=dataroom)}),34        )3536        result = await Runner.run(37            agent,38            "Compare FY2025 revenue, operating income, and operating cash flow with FY2024.",39            run_config=RunConfig(40                sandbox=SandboxRunConfig(client=UnixLocalSandboxClient()),41            ),42        )43        print(result.final_output)444546if __name__ == "__main__":47    asyncio.run(main())48
```

开发者若想打造真正实用的智能体，仅凭顶尖模型远不足够。他们还需要一套完备的系统，来支撑智能体执行文件审查、运行指令、编写代码以及跨步骤的长效协作。

然而，现有的系统在从原型开发迈向生产环境的过程中，往往面临各种权衡：模型无关框架虽然灵活，但无法充分释放前沿模型的性能潜力；模型厂商提供的 SDK 虽然与模型契合度更高，但通常对运行框架 (harness) 内部的可见性不足；而托管型智能体 API 虽能简化了部署，却限制了智能体的运行环境及对敏感数据的访问权限。

以下是部分参与新 SDK 测试的客户反馈：

#### Oscar Health

> “升级后的 Agents SDK 让我们得以针对一项关键的临床记录工作流实现自动化，并达到生产级应用的标准。在此之前，其他方案的可靠性始终无法满足这一需求。对我们而言，SDK 的核心优势不仅在于能提取准确的元数据，更在于它能精准识别漫长且复杂的记录中每次‘就诊’的边界。得益于此，我们能够更迅速地掌握患者在特定诊次中的实际情况，从而更高效地满足会员的医疗需求，并显著优化他们的就医体验。”

— Oscar Health

#### Actively

> “GPT-5.4 在各项基准测试中均表现出一致性的提升，包括法律推理、幻觉检测及其他核心能力。我们观察到，长上下文任务有显著改善，这有助于提升我们正在构建的智能体系统在规模化应用中的可靠性。”

— Joel Hron，Thomson Reuters 首席技术官

#### LexisNexis

> “GPT-5.4 是一款卓越的模型。它在提供顶尖推理质量的同时，大幅优化了 Token 效率和延迟，这对于实时智能体工作流至关重要。它在长程规划与执行方面表现尤为出色，而这正是 AI 在工作空间中处理实际业务操作时的核心竞争力。”

— Sarah Sachs，Notion AI 工程负责人

#### FurtherAI

> “GPT-5.4 为我们智能体工作流的长上下文推理能力带来了跨越式提升。在单次查询 40 至 50 万个 Token 的情况下，它能可靠地综合处理海量营收数据集并给出见解，准确执行数据去重，并避免了我们在前代模型中看到的幻觉问题。这带来了更快速、更准确的端到端分析，使我们团队的重心从纠正模型输出转向了优化工作流设计。”

— Arda Bulut，HockeyStack 首席技术官

#### Thomson Reuters

> “GPT-5.4 产出的文本更自然、更具专业法学素养，同时运行速度比以往模型提升了 15%。它展现出极强的意图理解能力，并能根据提供的材料主动标记信息缺失。这可以更迅速地为用户带来深思熟虑且值得信赖的法律分析结果。”

— Jacob Lauritzen，Legora 首席技术官

#### Zoom

> “我们对 GPT-5.4 的早期测试反馈非常积极。它产出的文本更自然、结构性更强，在推理能力以及复杂素材分析能力上均有提升。随着我们构建 AI 来支持现代法律工作的全方位需求，这些领域的进展至关重要。”

— Jonathan Watson，Clio 首席技术官

#### Tomoro AI

> “What stood out immediately was how little code it took to build our code-executing agent—about 6x less than before—which dramatically simplified the implementation. The Agents SDK is also incredibly customizable: we can precisely control which tools and capabilities the agent has access to. This release makes it much easier to build locally, run on the remote provider of your choice, and even switch providers without changing the core workflow.”

— Douglas Adams, Member of Technical Staff, Tomoro AI

## 性能更强劲的智能体循环运行框架

随着今日版本的发布，Agents SDK 运行框架 (harness) 为处理文档、文件和系统的智能体提供了更强的能力。该运行框架目前已集成可配置记忆模块、沙箱感知编排功能、类 Codex 的文件系统工具，以及针对前沿智能体系统常用原语 (primitive) 的标准化集成。

这些原语包括：通过 [MCP⁠（在新窗口中打开）](https://modelcontextprotocol.io) 实现的工具使用、通过[技能 (skill) ⁠（在新窗口中打开）](https://agentskills.io)实现的渐进式功能披露、通过 [AGENTS.md⁠（在新窗口中打开）](https://agents.md) 实现的自定义指令，以及利用 [shell⁠（在新窗口中打开）](https://developers.openai.com/api/docs/guides/tools-shell) 工具执行代码和通过 [apply patch⁠（在新窗口中打开）](https://developers.openai.com/api/docs/guides/tools-apply-patch) 工具编辑文件等。该运行框架将持续吸纳新的智能体模式与原语，旨在让开发者从繁琐的核心架构维护中解脱出来，将精力集中在决定智能体实用性的领域特定逻辑上。

![一个示意图，展示了 Agent SDK 如何连接用户输入、模型和工具，以构建 AI 智能体。](https://images.ctfassets.net/kftzwdyauwt9/62VtxAHiyQDEZeIPR3jJRC/ccef350e099792d7d6a7d9b41b61ac32/AgentSDK_BuildingAgentsWithModels-LightMode-500px.svg?w=3840&q=90)

![一个示意图，展示了如何使用 Agent SDK 结合模型、工具和编排来构建 AI 智能体。](https://images.ctfassets.net/kftzwdyauwt9/75glmB5ZouJGgoRiiALGct/c15cc514db014be5bc7b9dc19a087ea0/AgentSDK_BuildingWithAgentsSDK-LightMode-500px.svg?w=3840&q=90)

此外，该运行框架通过将执行方式与前沿模型的最佳性能模式对齐，帮助开发者进一步释放模型潜力。这种设计使智能体能更贴合模型的“自然运行模式”，从而在执行复杂任务时 — 尤其是那些需要跨多种工具系统协作的工作或长周期任务 — 表现出更卓越的可靠性与性能。

同时，我们深知每款产品都各具特色，很难用统一的模板涵盖。因此，Agents SDK 在设计之初就充分考虑了多样性需求。它为开发者提供了一个既能开箱即用又具备高度灵活性的运行框架，支持开发者根据自身的技术栈轻松定制工具调用、记忆模块及沙箱环境。

## 原生沙箱执行环境

升级后的 Agents SDK 现已原生支持沙箱执行。这意味着智能体可以在受控的计算机环境中运行，并配备任务所需的全部文件、工具及依赖项。

对于许多实用的智能体而言，一个能够安全读写文件、安装依赖、运行代码及调用工具的工作空间至关重要。原生沙箱支持为开发者直接提供了这一执行层，无需再费力自行搭建。

开发者既可以接入自有的沙箱，也能直接使用 SDK 支持的第三方平台，包括 Blaxel、Cloudflare、Daytona、E2B、Modal、Runloop 以及 Vercel。

为了确保环境在不同服务商之间具备可移植性，SDK 还引入了 Manifest 抽象层来定义智能体的工作空间。开发者可以挂载本地文件、定义输出目录，并从 AWS S3、Google Cloud Storage、Azure Blob Storage 及 Cloudflare R2 等存储服务商处导入数据。

这套方案为开发者提供了一种标准化的方式，助力智能体从本地原型平滑过渡到生产部署。同时，它也为模型提供了一个可预测的工作空间：明确输入来源、输出位置，并确保在长周期任务中始终保持作业的井然有序。

![Daytona、E2B、Modal、Cloudflare、Vercel、Blaxel、Runloop 的徽标](https://images.ctfassets.net/kftzwdyauwt9/1Q9fzbRG0Lsfv8neHtwibW/749d6c2f06610c5cd8a81f1824ce9d34/logos-light.png?w=3840&q=90&fm=webp)

## 实现运行框架与算力的解耦，确保安全性、持久性与可扩展性

在设计智能体系统时，必须预先考虑到提示注入 (prompt-injection) 和数据外泄 (exfiltration) 的潜在风险。通过将运行框架与算力环境解耦，可以有效确保凭据等敏感信息不会泄露至执行模型生成代码的环境中。

此外，这种架构还能实现持久化执行。由于智能体的状态已被外部化，即使沙箱容器发生宕机，也不会导致整个任务运行失败。凭借内置的快照 (snapshotting) 与重构 (rehydration) 机制，Agents SDK 可以在原环境失效或过期时，在全新的容器中精准恢复智能体状态，并从最后一个检查点继续运行。

最后，这一设计极大地提升了智能体的可扩展性。在执行任务时，智能体可以灵活调用一个或多个沙箱，仅在必要时激活环境，将子智能体 (sub-agent) 路由至隔离环境中，并通过跨容器的并行作业来显著提升执行效率。

![流程图展示了 Agent SDK 如何使 AI 智能体能够利用额外计算资源来处理更复杂的任务。](https://images.ctfassets.net/kftzwdyauwt9/7B96BmwdCcPwlY5CfQT81V/b327a755f297609d1b37a57f83925ef1/AgentSDK_HarnessWithCompute-LightMode-500px.svg?w=3840&q=90)

![一个示意图，展示了使用 Agent SDK 构建的 AI 智能体如何编排不同的计算系统，使工作负载能够独立运行，同时支持更高级的任务。](https://images.ctfassets.net/kftzwdyauwt9/0CDmKna4q9MihFzOSA6x/1d84c545399ba4487a404beee8864ff3/AgentSDK_HarnessSeparate-LightMode-500px__1_.svg?w=3840&q=90)

## 定价与可用性

Agents SDK 的这些全新功能现已面向所有 API 用户开放。定价方案沿用标准 API 计费模式，根据 Token 使用量及工具调用次数进行结算。

## 未来展望

在 Agents SDK 的持续迭代中，我们将不断拓宽其应用边界，助力开发者以更轻量化的基础设施，将性能更强的智能体投入生产。与此同时，我们将始终保障开发者所需的灵活性与掌控力，确保智能体能够完美契合各类自定义环境。

目前，全新的运行框架与沙箱功能已率先在 Python 版本中上线，TypeScript 支持也已列入发布计划。此外，我们正致力于将包括代码模式和子智能体在内的更多智能体功能引入这两个语言版本。

展望未来，我们希望进一步推动智能体生态的深度融合：通过支持更多的沙箱服务商、提供更丰富的集成方案，以及探索更多元化的接入方式，让开发者能够将 SDK 无缝嵌入其现有的工具链与系统之中。
