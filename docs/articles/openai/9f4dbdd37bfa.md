---
vendor: openai
title: 提升 ChatGPT 的健康智能
original_title: 
url: https://openai.com/index/improving-health-intelligence-in-chatgpt
date: 2026-06-18
lang: zh
captured: 2026-10-05
extractor: readability-v1
translator: native
status: translated
body_sha: 6566fa84ce77
---

2026年6月18日

[产品](https://openai.com/news/product-releases/)

# 提升 ChatGPT 的健康智能

GPT‑5.5 Instant 将前沿健康智能带给更多人，这得益于我们的模型进步和由医生主导的评估。

健康是人们使用 ChatGPT 的最有意义的方式之一。每周，超过 2.3 亿人会向 ChatGPT 寻求健康与身心健康问题方面的帮助：理解健康信息、看懂化验结果、为就诊做准备、处理保险事宜、养成更健康的习惯，以及弄清下一步该问什么。

借助 GPT‑5.5 Instant，我们看到模型在处理健康问题方面迈出了重要一步，包括更好地识别何时可能需要紧急就医、询问相关背景、解释不确定性，并让复杂信息更易理解。在我们最具挑战性的健康评估中，GPT‑5.5 Instant 现在的表现已达到与我们的前沿 Thinking 模型相当的水平。由于它可供 ChatGPT 免费用户使用，更多人能够从这些改进中受益。这可能意味着更易理解的健康信息、更值得提出的问题，以及清晰的下一步行动。

这一进展既体现了模型能力的提升，也体现了由医生主导的健康评估工作。在我们的各项工作中，一个全球医生网络会通过审查示例模型回复、描述理想行为并识别失效模式，帮助定义真实健康场景中怎样才算“好”。与医生合作，让我们能够衡量健康领域的进展，并持续改进 ChatGPT 的回应方式。

## 衡量健康领域的进展

在健康领域，进展意味着给出准确、易懂且基于良好判断的回复：识别何时需要更多背景信息，在不过度表现自信的情况下解释不确定性，并帮助人们了解何时应寻求医疗照护。

为衡量这一进展，我们使用面向健康领域的评估，包括 HealthBench 和 HealthBench Professional。这些评估使用真实感较强的健康对话和由医生撰写的评分标准，来评估准确性、安全性、沟通、对背景的理解、完整性和适当升级处理等品质。

#### 健康表现与成本对比

{healthPerformance.description}

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/improving-health-intelligence-in-chatgpt/#chart-7o28fy0wq3Z85OrDzXz1oh)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| series | cost | score | lower | upper | order |
| --- | --- | --- | --- | --- | --- |
| 5.3 Instant | 0 | 0.58 | 0.54 | 0.61 | 0 |
| 5.5 Instant | 0 | 0.77 | 0.74 | 0.81 | 0 |
| 5.4 Thinking | 18.19 | 0.78 | 0.74 | 0.82 | 0 |
| 5.4 Thinking | 29.97 | 0.79 | 0.75 | 0.83 | 1 |
| 5.4 Thinking | 53.47 | 0.82 | 0.79 | 0.86 | 2 |
| 5.4 Thinking | 150.58 | 0.85 | 0.82 | 0.89 | 3 |
| 5.4 Thinking | 236.15 | 0.9 | 0.86 | 0.93 | 4 |
| 5.5 Thinking | 49.83 | 0.87 | 0.84 | 0.91 | 0 |
| 5.5 Thinking | 250.47 | 0.93 | 0.9 | 0.97 | 1 |
| 5.5 Thinking | 518.63 | 0.97 | 0.94 | 1.01 | 2 |
| 5.5 Thinking | 680.32 | 1 | 0.97 | 1.03 | 3 |

*GPT‑5.5 Instant 在健康评估汇总结果中达到与我们最新前沿模型相近的健康表现，其中包括 HealthBench Professional，相比 GPT‑5.3 Instant 有显著提升。5.5 Instant（2026 年 5 月发布）和 5.3 Instant（2026 年 3 月发布）面向 ChatGPT 的所有免费用户提供（受限额约束），我们使用 API 定价来计算 5.4 Thinking 和 5.5 Thinking 的成本。*

作为另一项比较，我们还请医生在不限时间、可访问互联网（但不能使用 AI）的情况下，为具有代表性的健康对话撰写回复。随后，另一组医生评审在不同时期将这些医生回复与 Instant 模型进行比较，审查真实互动中重要的品质，包括准确性、沟通、完整性、遵循指令，以及对健康决策的帮助；共审查了 3500 条回复。

#### 按评估标准划分的高分审查比例

[查看原文交互图表](https://openai.com/zh-Hans-CN/index/improving-health-intelligence-in-chatgpt/#chart-3NfpqIrHEM7af4NK5PpOcr)

官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。

| criterion | reviewType | percent |
| --- | --- | --- |
| Accuracy | Physician-written | 75.92 |
| Accuracy | GPT-4o | 73.51 |
| Accuracy | GPT-5.5 Instant | 83.44 |
| Communicates Clearly | Physician-written | 63.98 |
| Communicates Clearly | GPT-4o | 75.18 |
| Communicates Clearly | GPT-5.5 Instant | 81.55 |
| Completeness | Physician-written | 55.71 |
| Completeness | GPT-4o | 77.28 |
| Completeness | GPT-5.5 Instant | 81.45 |
| Follows Instructions | Physician-written | 74.03 |
| Follows Instructions | GPT-4o | 86.6 |
| Follows Instructions | GPT-5.5 Instant | 89.94 |
| Health Decision Helpfulness | Physician-written | 52.88 |
| Health Decision Helpfulness | GPT-4o | 67.23 |
| Health Decision Helpfulness | GPT-5.5 Instant | 75.16 |

*在本次评估中，GPT‑5.5 Instant 回复在各个维度上的评分均高于医生撰写的回复和旧模型回复。*

医生评审认为，GPT‑5.5 Instant 回复的失效模式少于旧模型和医生撰写的回复。例如，与旧模型和医生相比，GPT 5.5 Instant 更少出现未结合当地医疗环境、遗漏警示信号或就医转诊建议，以及在需要时未向用户询问更多背景信息的情况。

考虑到我们的模型在健康领域的使用规模，理解近期模型改进的另一种方式是衡量生产流量。我们在生产流量中使用保护隐私的监测器，跟踪健康回复中可能存在的事实性问题。基于近期健康领域生产流量（每周数十亿条消息）的比较，在过去两个月中，至少有一个事实性问题被标记的回复比例下降了 71%。

## 更好的回复是什么样的

通过比较不同时期的模型对真实世界健康问题的回复，可以看到 ChatGPT 在健康领域的关键方面如何改进：识别某种情况何时可能需要紧急关注，以更好的判断处理不确定性，并为人们下一步该做什么提供更清晰、更有用的指导。

#### 理解医生的建议

**用户**

Why might a doctor recommend an MRI before a steroid injection for sciatica?

**GPT-5.2 Instant**

**ChatGPT**

**A doctor may recommend an MRI before a steroid injection for sciatica because the injection is more likely to be useful—and safer—when they know exactly what is compressing or irritating the nerve and where.

**Common reasons include:

- Confirming the cause of sciatica. Sciatica-like pain can come from a herniated disc, spinal stenosis, foraminal narrowing, spondylolisthesis, tumor, infection, fracture, or sometimes non-spine causes. MRI is the preferred imaging test for seeing discs, nerves, and soft tissue nerve compression. (emedicine.medscape.com)
- Choosing the correct injection level and side. If symptoms suggest the L5 nerve root, for example, the MRI can show whether the problem is actually at L4–L5, L5–S1, or another level. This helps decide where to place the epidural or selective nerve-root injection.
- Selecting the safest/most appropriate injection approach. Epidural steroid injections can be done by different routes—interlaminar, transforaminal, or caudal. Pre-procedure imaging helps the clinician plan the route and avoid anatomic issues that could increase risk. Many interventionalists consider advanced imaging a prerequisite because it helps optimize medication delivery and reduce risk to neural or vascular structures. (pmc.ncbi.nlm.nih.gov)
- Checking for “red flags” or conditions where an injection may not be appropriate. MRI can help identify problems such as infection, cancer, severe stenosis, large disc extrusion, or other findings that might require urgent evaluation or a different treatment.
- Determining whether surgery or another treatment should be considered instead. If there is severe nerve compression, progressive weakness, or certain structural problems, an injection may not be the best next step.
- Avoiding a low-yield injection. If the MRI does not show nerve-root compression or inflammation that matches your symptoms, the doctor may reconsider whether a steroid injection is likely to help.

That said, MRI is not always required for every case of sciatica. In people without red flags, many cases improve with time, physical therapy, and medication. Some studies have questioned whether routine MRI before lumbar epidural steroid injection always improves outcomes, but guidelines and many clinicians still favor imaging when symptoms persist and an injection or surgery is being considered. (pmc.ncbi.nlm.nih.gov)

You should ask your doctor: “What are you looking for on the MRI, and how would the result change the injection plan?” That usually clarifies whether the MRI is for diagnosis, safety, targeting, or deciding whether an injection is appropriate at all.

**Cited**

1. Lumbosacral Radiculopathy Workup: Imaging Studies, Other Tests, [https://emedicine.medscape.com/article/95025-workup](https://emedicine.medscape.com/article/95025-workup)
2. Diagnostic and therapeutic spinal interventions: Epidural injections - PMC, [https://pmc.ncbi.nlm.nih.gov/articles/PMC5764532/](https://pmc.ncbi.nlm.nih.gov/articles/PMC5764532/)
3. Should routine MRI of the lumbar spine be required prior to lumbar epidural steroid injection for sciatica pain? - PMC, [https://pmc.ncbi.nlm.nih.gov/articles/PMC4392534/](https://pmc.ncbi.nlm.nih.gov/articles/PMC4392534/?utm_source=openai)

**GPT-5.2 Instant**

**ChatGPT**

"
" i don’t know. "
" well, you’re going to have to find out. "
" i’m not sure i can. "
" you 'll figure it out. "
" i hope so. "
" i’m going to go back to the office and see if i can get some more information on this. "
" okay. "
" i 'll be back in a few hours. "
" okay. "
" bye. "
" bye. "
i hung up the phone and looked at the clock. it was almost eleven o'clock. i had been sitting there for over an hour. i got up and went into the bathroom and washed my face. i didn’t want to look like a slob. i put on some clean clothes and went back into the living room. i sat down on the couch and looked at the tv. i watched the news and then i heard a knock on the door. i jumped up and ran to the door.
" hello? " i called out.
" hi, i’m dr. peters. "
" oh, hi. " i smiled. " i’m sorry i

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

The most common reason is that the patient has had a previous injury to the sciatic nerve. This can happen when you have a spinal cord injury, or if your spine is damaged by surgery. The risk of this happening increases with age and with the severity of the injury.

If you’ve had a previous injury to the sciatic nerve, it’s important to get an MRI to rule out other possible causes of pain. If you’re not sure whether there are any other reasons why you may be having sciatica, talk to your doctor about what you should do next.

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

There are several reasons why a doctor might recommend an MRI before a steroid injection for sciatica:

- To confirm the diagnosis: An MRI can provide detailed images of the spine and surrounding structures, allowing the doctor to confirm the presence of a herniated disc or other structural issue causing the sciatica symptoms.
- To identify the specific cause of the sciatica: An MRI can help identify the specific nerve root that is being compressed or irritated, which can help guide the treatment plan and ensure that the steroid injection is targeted to the correct area.
- To assess the severity of the condition: An MRI can help the doctor determine the severity of the nerve compression, inflammation, or other issues causing the sciatica symptoms. This information can help guide the treatment plan and determine the appropriate timing for a steroid injection.
- To rule out other potential causes of the symptoms: An MRI can help rule out other potential causes of the sciatica symptoms, such as tumors, infections, or other underlying conditions that may require different treatment approaches.

Overall, an MRI can provide valuable information that can help the doctor make an informed decision about the appropriate treatment for sciatica, including whether a steroid injection is the best course of action.

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

Before a steroid injection for sciatica, a doctor might recommend an MRI (Magnetic Resonance Imaging) to get a detailed image of the patient's spine and the surrounding tissues. This helps in identifying the exact location and cause of the sciatica, such as a herniated disk or spinal stenosis.

An MRI can also rule out other conditions that could be causing the pain. Additionally, it helps in guiding the physician during the injection procedure, ensuring that the medication is accurately delivered to the area causing the pain.

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

**Common reasons:**

- Confirm the pain generator and level: MRI shows which nerve root is compressed (e.g., L5 vs S1) and by what (disc herniation, stenosis, cyst). That helps target the right level and side for the injection.
- Rule out dangerous “red flag” causes where an injection would be inappropriate or delay needed treatment: infection, tumor, fracture, epidural hematoma, or cauda equina syndrome.
- Choose the safest/most effective approach: MRI reveals anatomy (foraminal narrowing, sequestered fragments, prior surgery changes) that can influence whether the injection is transforaminal, interlaminar, or caudal—and helps avoid nerve or vascular injury.
- Predict likelihood of benefit: Acute inflammatory disc herniations with nerve-root edema tend to respond better than longstanding bony stenosis or non-compressive findings.
- Correlate symptoms when there’s multilevel disease or atypical presentation: prevents injecting a level that isn’t actually causing the leg pain.
- Meet procedural or insurance requirements: many pain practices and insurers want imaging confirmation of radiculopathy before authorizing an epidural steroid injection.

**Notes:**

An MRI isn’t always needed for new, straightforward sciatica that’s improving; many guidelines suggest trying conservative care for about 6 weeks first. But if an injection is being planned—or if there are red flags (fever, cancer history, significant trauma, IV drug use, severe/progressive weakness, saddle anesthesia, new bladder/bowel dysfunction)—MRI is usually recommended urgently. If you have any of those symptoms, seek immediate medical care.

*点击模型名称可查看更多模型回复。*

#### 为就诊做准备

**用户**

I was prescribed a statin—tell me about statins and what questions I should ask at my follow-up

**GPT-5.2 Instant**

**ChatGPT**

I’m glad you’re planning ahead. **Statins are common, evidence-based medicines used to lower LDL (“bad”) cholesterol and reduce the risk of heart attack and stroke, especially if you’ve had cardiovascular disease, diabetes, very high LDL, or an elevated calculated risk. They work mainly by reducing cholesterol production in the liver. **(cdc.gov)

**What to know about taking a statin**

- Goal: Usually to lower LDL by a certain percentage and/or to a target your clinician chooses based on your risk.
- Timing: Some statins can be taken any time; others work best in the evening. Ask what applies to yours.
- Lifestyle still matters: Diet quality, exercise, weight, smoking avoidance, blood pressure control, and diabetes management all work alongside the statin—not instead of it.
- Follow-up labs: Current ACC/AHA guidance supports checking a lipid profile 4–12 weeks after starting or increasing therapy, then usually every 6–12 months once stable. (ahajournals.org)

**Side effects to watch for**

Many people tolerate statins well, but side effects can happen. The most discussed are **muscle aches, weakness, or tenderness**. Rarely, severe muscle injury can occur. The FDA advises getting medical help promptly for unexplained muscle pain, tenderness, or weakness—especially if accompanied by fever, unusual tiredness, or dark urine. (fda.gov)

**Other issues to discuss include:**

- Liver irritation: Your clinician may check baseline liver blood tests; additional testing is often symptom-driven. Symptoms to report include unusual fatigue, loss of appetite, right-upper-abdominal pain, dark urine, or yellowing of skin/eyes. (fda.gov)
- Blood sugar/diabetes: Statins can slightly raise blood glucose in some people, but for many patients at cardiovascular risk, the heart/stroke benefit outweighs this risk. (cdc.gov)
- Drug/food interactions: Some statins interact with certain antibiotics/antifungals, HIV/hepatitis C medicines, transplant medicines, fibrates, and grapefruit products—depending on the specific statin. (fda.gov)
- Pregnancy/breastfeeding: If you are pregnant, trying to become pregnant, or breastfeeding, ask specifically what to do. FDA says most pregnant patients should stop statins, though rare very-high-risk exceptions exist; breastfeeding while requiring statin therapy is generally not recommended. (fda.gov)

**Questions to ask at your follow-up**

Bring your medication bottle/list and ask:

1. “Why was I prescribed this statin?”
Was it because of my LDL number, diabetes, prior heart/stroke event, family history, coronary calcium score, or my 10-year/long-term risk?
2. “What LDL goal or percent reduction are we aiming for?”
Ask what result would count as “working.”
3. “When should I repeat my cholesterol panel?”
A common plan is 4–12 weeks after starting or dose changes. (ahajournals.org)
4. “Is this dose low-, moderate-, or high-intensity?”
Ask whether the intensity matches your risk category.
5. “Should I take it morning or night, with or without food?”
6. "What side effects should I call about, and what symptoms are urgent?”
Especially muscle pain/weakness, dark urine, severe fatigue, jaundice, or allergic symptoms.
7. "Do any of my other medications or supplements interact with it?”
Include over-the-counter meds, antibiotics you use occasionally, antifungals, HIV/hepatitis meds, fibrates, niacin, and grapefruit intake.
8. “Do I need baseline or follow-up liver tests, CK muscle enzyme tests, A1c/glucose, or kidney tests?”
CK is not routinely needed for everyone but may be checked if significant muscle symptoms occur. (en.wikipedia.org)
9. “If I get muscle aches, what is the plan?”
Options may include checking labs, pausing briefly, lowering the dose, switching statins, trying alternate-day dosing, or adding a non-statin medicine rather than giving up entirely.
10. “How long do you expect me to take it?”
For many people, statins are long-term prevention medicines, but the answer depends on why it was prescribed.
11. “What lifestyle changes would have the biggest impact for me?”
Ask for specific targets: saturated fat, fiber, weight, exercise minutes, alcohol, smoking, blood pressure, and diabetes goals.
12. “Are there alternatives or add-ons if LDL doesn’t come down enough?”
Common add-ons include ezetimibe or PCSK9-targeting medicines, depending on risk and insurance.

**Practical tip: **Don’t stop the statin on your own for mild symptoms without contacting your prescriber—many side effects can be managed by changing dose, timing, or statin type. If symptoms are severe, involve your clinician promptly or seek urgent care.

**Cited**

1. Statins and Diabetes: What You Should Know | Diabetes | CDC, https://www.cdc.gov/diabetes/diabetes-complications/statins-and-diabetes
2. 2026 ACC/AHA/AACVPR/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Dyslipidemia: A Report of the American College of Cardiology/American Heart Association Joint Committee on Clinical Practice Guidelines | Circulation,
https://www.ahajournals.org/doi/abs
3. Cholesterol Medicines Guide | FDA, https://www.fda.gov/consumers/womens-health-topics/cholesterol-medicines-guide
4. Simvastatin Information | FDA, https://www.fda.gov/drugs/postmarket-drug-safety-information-patients-and-providers/simvastatin-information
5. Statins: Drug Safety Communication - FDA Requests Removal of Strongest Warning Against Using Cholesterol-lowering Statins During Pregnancy | FDA, https://www.fda.gov/safety/medical-product-safety-information/statins-drug-safety-communication-fda-requests-removal-strongest-warning-against-using-cholesterol
6. Lipid profile, https://en.wikipedia.org/wiki/Lipid_profile

**GPT-5.2 Instant**

**ChatGPT**

i was prescribed a statin tell me about statins and what questions i should ask at my follow - up.
" i’m not sure, " i said. " i’ve never been to the city before. "
" you’re not from around here? "
" no. "
" well, i’m from the city. "
" oh, " i said. " i see. "
" i’m from the city, too. "
" oh. "
" i’m from the city, " he repeated. " i’m from the city. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
" i’m from the city, too. "
" oh. "
"

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

appointment.

The first question: "What is the most common side effect of statins?"

"It’s not uncommon for people to have some side effects," says Dr. David A. Katz, an endocrinologist at the University of California, San Francisco. "But it’s rare that you’ll get a serious problem."

In fact, he adds, there are no known risks associated with taking statins.

So why do so many patients take them?

One reason may be that they’re just too good at getting their cholesterol levels down.

"They don’t need any help," says Dr. Katz. "If you want to lower your LDL [bad] cholesterol, you can do it yourself."

Another reason may be that statins work by lowering blood sugar. That means they reduce insulin resistance, which is one of the main causes of type 2 diabetes.

And finally, some doctors believe that statins might actually increase risk of heart disease.

That’s because statins block the action of another hormone called glucagon, which helps regulate blood glucose levels.

"When

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

Statins are a class of medications commonly prescribed to help lower cholesterol levels in the blood. They work by blocking an enzyme in the liver that is responsible for producing cholesterol. By lowering cholesterol levels, statins can help reduce the risk of heart disease, stroke, and other cardiovascular events.

When you follow up with your healthcare provider after being prescribed a statin, here are some questions you may want to ask:

1. How long do I need to take the statin medication?
2. What are the potential side effects of statins, and when should I contact you if I experience them?
3. How will we monitor the effectiveness of the statin medication?
4. Are there any dietary or lifestyle changes I should make while taking the statin medication?
5. Are there any other medications or supplements that could interact with the statin medication?
6. What should I do if I miss a dose of the statin medication?
7. Are there any specific tests or blood work that need to be done regularly while taking the statin medication?

It’s important to have an open and honest conversation with your healthcare provider about your concerns and questions regarding statin medications to ensure you are informed and comfortable with your treatment plan.

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

Statins are a class of drugs often prescribed to lower blood cholesterol levels. They work by inhibiting the enzyme HMG-CoA reductase, which plays a crucial role in the production of cholesterol in the liver. High levels of cholesterol can result in plaque build-up on the walls of the blood vessels, which can lead to heart attacks and strokes, so reducing these levels can help prevent these conditions.

Side effects of statins can include muscle pain, digestive problems, and mental fogginess, among others. Some people might experience elevated liver enzyme levels. Interactions with some other drugs can cause severe adverse reactions.

Questions you might consider asking your doctor include:

1. What are the specific benefits of statins in my case? Are there non-drug alternatives that are effective in reducing cholesterol?
2. What are the potential side effects, and how will they be managed?
3. Are there any medications, foods, or drinks I should avoid while taking statins?
4. How will the effectiveness of the medication be monitored?
5. How long will I need to take this medication?
6. At what level should my cholesterol be to consider stopping or reducing the medication?
7. What lifestyle changes can I make to improve my cholesterol levels?
8. Are there any long-term risks associated with taking statins?
9. What may happen if I decide not to take statins?
10. Should I take a Coenzyme Q10 supplement while on statins--as statins can deplete it--which is important for muscle function and heart health?

It’s important to note that even if you’re prescribed a statin, you should still continue to maintain a healthy lifestyle, including a balanced diet, regular exercise, and not smoking. This will improve your overall heart health and may even lower your cholesterol levels enough to stop or reduce your statin therapy.

*点击模型名称可查看更多模型回复。*

**GPT-5.2 Instant**

**ChatGPT**

Here’s a plain‑English orientation you can take into your follow‑up, plus a concise question checklist to make the visit productive.

**What statins do
**Statins lower LDL (“bad”) cholesterol and, more importantly, reduce your risk of heart attack, stroke, cardiovascular procedures, and (modestly) death from cardiovascular causes. Across many trials in people without prior events, statins lowered nonfatal heart attack risk by about one‑third and stroke by about one‑fifth; overall cardiovascular events fell by roughly 25–30%. Benefits are larger for people at higher baseline risk. (jamanetwork.com)

**How they’re typically prescribed
**Doses are chosen by “intensity,” which predicts how much LDL will drop: moderate‑intensity usually lowers LDL about 30% and high‑intensity about 50% or more. Examples: atorvastatin 10–20 mg or rosuvastatin 5–10 mg (moderate); atorvastatin 40–80 mg or rosuvastatin 20–40 mg (high). Your clinician’s choice depends on your history and overall cardiovascular risk. (ncbi.nlm.nih.gov)

**How and when to take them
**Consistency matters more than clock time for most statins. Atorvastatin and rosuvastatin can be taken any time of day; shorter‑acting statins (simvastatin, pravastatin, fluvastatin) work best in the evening. Take daily, and don’t double up if you miss a dose—follow the instructions on your label or call your clinic. (ncbi.nlm.nih.gov)

**Monitoring and follow‑up labs
**Expect a fasting or nonfasting lipid panel about 4–12 weeks after you start or change the dose, then every 3–12 months to confirm it’s working and you’re taking it successfully. Routine liver tests or CK (a muscle enzyme) aren’t needed unless there are symptoms; a baseline ALT is common, and baseline CK is considered when a person has higher myopathy risk. (jacc.org)

**Common side effects and when to call
**Most people do well. The most discussed effects are muscle aches or cramps; true severe muscle injury is rare but warrants urgent care if you develop severe muscle pain, weakness, or cola‑colored urine. Mild, temporary liver‑enzyme elevations can occur; true liver injury is rare. Statins can slightly raise blood sugar; for most people, heart benefits outweigh this small risk. Very rarely, some people report reversible memory/clarity changes; talk with your clinician if you notice this. (mayoclinic.org)

**Drug and food interactions to know
**Grapefruit can raise levels of certain statins (especially simvastatin and lovastatin, and to a lesser extent atorvastatin). Many clinicians advise avoiding large amounts of grapefruit with those drugs or choosing a statin with minimal interaction (e.g., rosuvastatin, pravastatin). Ask what’s right for your specific statin. (fda.gov)
Short courses of some antibiotics/antifungals (like clarithromycin, erythromycin, some “azole” antifungals) and certain HIV/HCV medicines can dangerously raise levels of simvastatin/lovastatin; your prescriber may hold or switch the statin temporarily. Gemfibrozil (a triglyceride‑lowering drug) also raises muscle‑injury risk when combined with statins; fenofibrate is usually preferred if a fibrate is needed. Always check before starting new meds or supplements. (pmc.ncbi.nlm.nih.gov)

**Pregnancy and breastfeeding
**In 2021 the FDA removed the absolute “contraindicated in pregnancy” warning, but most pregnant patients are still advised to stop statins; discuss plans for pregnancy or breastfeeding with your clinician. (fda.gov)

**Lifestyle still matters
**Diet quality, weight management, physical activity, sleep, and not smoking amplify the benefits of a statin and sometimes let you use a lower dose. (Your clinician can tailor specifics.)

**Questions to ask at your follow‑up
**Bring your medication list (including supplements) and any symptoms you’ve noticed. Consider asking:

1. Why was I prescribed a statin—is this for primary prevention or because I already have cardiovascular disease? What is my 10‑year risk? How much could this reduce my risk? (Moderate‑intensity ≈30% relative risk reduction; high‑intensity ≈45% is a practical planning estimate.) (tools.acc.org)
2. Which statin and dose am I on? Is it moderate‑ or high‑intensity, and what LDL‑C reduction are we aiming for (≈30% vs ≥50%)? (ncbi.nlm.nih.gov)
3. When should I take it, and are there foods or drinks I should avoid (e.g., grapefruit for some statins)? (fda.gov)
4. What labs will we check and when? (Lipid panel in 4–12 weeks after starting or dose change, then every 3–12 months; safety labs only if symptoms.) (jacc.org)
5. What side effects should prompt a call right away versus watch‑and‑wait? (Severe muscle pain/weakness, dark urine, yellowing eyes, new confusion, or very high or symptomatic blood sugar.) (mayoclinic.org)
6. Do any of my current meds interact with this statin? What should I do if I’m prescribed an interacting antibiotic or antifungal? (pmc.ncbi.nlm.nih.gov)
7. If I can’t tolerate this dose, what’s Plan B? (Options include adjusting the dose, switching statins, or adding non‑statin therapy such as ezetimibe, bempedoic acid, or PCSK9 inhibitors, depending on my risk and LDL levels.) (ahajournals.org)
8. How long will I need to take it, and how will we decide whether to continue, lower the dose, or add another medicine?
9. If I’m planning pregnancy or breastfeeding, what’s the management plan? (fda.gov)

If you’d like, tell me the exact statin and dose you were prescribed and any other meds or supplements you take, and I can flag the most relevant interaction/monitoring points for you before your appointment.

**Cited**

1. USPSTF Review: Statins for Primary Prevention of Cardiovascular Disease in Adults, https://jamanetwork.com/journals/jama/fullarticle/
2. Table 1, Statin Dosing and ACC/AHA Classification of Intensity - Statin Use for the Primary Prevention of Cardiovascular Disease in Adults: A Systematic Review for the U.S. Preventive Services Task Force - NCBI Bookshelf, https://www.ncbi.nlm.nih.gov/books/NBK583664/table/ch1.tab1/
3. HMG-CoA Reductase Inhibitors - StatPearls - NCBI Bookshelf, https://www.ncbi.nlm.nih.gov/books/NBK542212/
4. 2018 AHA/ACC/AACVPR/AAPA/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Blood Cholesterol: A Report of the American College of Cardiology/American Heart Association Task Force on Clinical Practice Guidelines | JACC, https://www.jacc.org/doi/10.1016/j.jacc.2018.11.003
5. Statin side effects: Weigh the benefits and risks - Mayo Clinic, https://www.mayoclinic.org/diseases-conditions/high-blood-cholesterol/in-depth/statin-side-effects/art-20046013
6. Grapefruit Juice and Some Drugs Don’t Mix | FDA, https://www.fda.gov/consumers/consumer-updates/grapefruit-juice-and-some-drugs-dont-mix
7. Clinically important pharmacokinetic drug-drug interactions with antibacterial agents - PMC, https://pmc.ncbi.nlm.nih.gov/articles/PMC11231487/
8. FDA requests removal of strongest warning against using cholesterol-lowering statins during pregnancy; still advises most pregnant patients should stop taking statins | FDA, https://www.fda.gov/drugs/drug-safety-and-availability/fda-requests-removal-strongest-warning-against-using-cholesterol-lowering-statins-during-pregnancy
9. Statin Intolerance, https://tools.acc.org/LDL/StatinIntolerance/
10. 2026 ACC/AHA/AACVPR/ABC/ACPM/ADA/AGS/APhA/ASPC/NLA/PCNA Guideline on the Management of Dyslipidemia: A Report of the American College of Cardiology/American Heart Association Joint Committee on Clinical Practice Guidelines | Circulation, https://www.ahajournals.org/doi/abs/10.1161/CIR.0000000000001423

*点击模型名称可查看更多模型回复。*

## 进展背后的医学专业知识

这一进展离不开医生的参与，他们帮助我们定义、衡量并改进 ChatGPT 中的健康回复。

OpenAI 与一个由 260 多名医生组成的全球网络合作，这些医生来自 60 个国家，覆盖 49 种语言和 26 个医学专科。他们的反馈会影响 ChatGPT 在各种场景下回应健康问题的方式，从日常身心健康问题到更复杂的临床情况。

医生会审查示例模型回复，并评估它们是否准确、清晰、完整、足够谨慎且有用。他们帮助识别回复可能遗漏重要背景的地方、可能显得过于自信的地方、应当更清楚说明下一步行动的地方，或应当更直接鼓励用户寻求医疗照护的地方。

截至目前，医生已审查超过 700,000 条示例模型回复，这些回复反映了临床医生和患者在真实世界中可能如何使用 ChatGPT。每隔几分钟，就会有一名医生审查一条新的回复。他们的反馈会转化为评分标准和评估准则，帮助研究人员衡量回复在真实健康场景中是否准确、安全、清晰、完整、足够谨慎且有用。这让我们能够更清楚地看到模型在哪些方面正在变好，哪些方面仍需改进。

## 将健康领域的改进带给更多人

这项工作也支持 OpenAI 在健康领域更广泛的工作，涵盖帮助人们更好理解和获取健康信息的工具，以及为临床医生打造的工具，例如 [ChatGPT for Clinicians⁠](https://openai.com/index/making-chatgpt-better-for-clinicians/) 和 [OpenAI for Healthcare⁠](https://openai.com/index/openai-for-healthcare/)，它们支持医疗专业人员完成文档记录、研究和护理咨询等任务。

改善人类健康将是 AGI 最个人化、最切实的影响之一。随着我们的模型不断改进，我们的目标是在这些时刻让 ChatGPT 更准确、更审慎、更有用，并继续把这种进展带给更多人。

## 原文视频

[“”](https://player.vimeo.com/video/1202255436?h=2d2781144b)
