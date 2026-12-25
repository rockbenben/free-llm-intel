---
vendor: openai
title: Using thousands of AI agents to uncover new leads in biological data
original_title:
url: https://openai.com/index/scaling-ai-research-for-complex-biological-data
date: 2026-10-21
lang: en
captured: 2026-12-25
extractor: readability-v1
status: ok
body_sha: 0a90c1f834dc
---

# Using thousands of AI agents to uncover new leads in biological data

How OpenAI, PerturbAI, and Scripps Research used distributed AI agents to help scientists identify promising research leads in data from millions of brain cells

[Read the paper](https://www.biorxiv.org/content/10.64898/2026.10.15.759436v1)

*See how OpenAI, PerturbAI, and Scripps Research deployed thousands of AI agents in parallel to identify promising biological connections in complex data from millions of brain cells.*

*Video credit: PerturbAI.*

What if scientists could uncover new clues about Alzheimer’s and Parkinson’s in minutes instead of months? Working together, OpenAI, [PerturbAI](http://perturb.ai), and [Scripps Research](http://scripps.edu) used [thousands of AI agents powered by GPT‑Rosalind](https://www.biorxiv.org/content/10.64898/2026.10.15.759436v1) to analyze and interpret existing experimental data from [millions of mouse brain cells](https://huggingface.co/datasets/perturbai/wholebrain_crispr_atlas) in just 32 minutes. The agents connected the effects of gene disruptions with findings from scientific literature, uncovering unexpected biological connections that can help scientists understand disease and identify research directions for new treatments. The work shows how AI can help researchers explore more of what large biological experiments reveal.

Modern experiments generate far more data than scientists can thoroughly investigate. Researchers can now alter thousands of genes and measure their effects across millions of cells. But understanding what these results mean for human disease requires connecting complex experimental findings with decades of scattered scientific knowledge. This is where AI can help scientists uncover promising leads that might otherwise be missed.

> “We build cell atlases so that other scientists can make discoveries we haven’t imagined yet. AI could help more researchers explore these resources and turn unexpected observations into new questions to test.”

—Sarah Teichmann, Ph.D., Chair in Stem Cell Medicine at the University of Cambridge and founding co-chair of the Human Cell Atlas

The team divided the analysis among thousands of AI agents powered by GPT‑Rosalind, an approach we call distributed biological reasoning. The agents examined a [whole-brain CRISPR atlas](https://www.biorxiv.org/content/10.64898/2026.03.16.711480v1), a dataset showing how gene disruptions affect different types of cells across the mouse brain. Each agent investigated a gene disruption, analyzed cellular responses, searched scientific literature, and proposed explanations for the results. Their reports were combined into a reasoning atlas linking genes, cellular effects, relevant publications, and possible biological mechanisms.

The research team estimated that comparable human analysis and literature review, conducted one perturbation at a time, would take months to a year. The agents reproduced findings from human analyses while uncovering additional leads. Their assessments of novelty and scientific value also aligned with judgments from blinded human experts. These findings help prioritize further experiments needed to test the proposed biological mechanisms.

Some of these insights point to new leads for understanding brain disease. The agents identified unexpected differences in how two disease-linked genes affect brain cells differently, as well as a potential connection between cholesterol regulation and neurodegeneration. These findings could help scientists investigate how disease develops and where future treatments might intervene.

> “Sometimes the clues are already there, scattered across different fields—we just haven’t connected them. The possible link between neuronal function and cholesterol metabolism shows how those pieces, once brought together, can give us a new way to think about disease biology.”

—Tomasz Nowakowski, Ph.D., associate professor of neurological surgery at UCSF

Researchers can begin exploring these findings today. The reasoning atlas is [available](https://github.com/jinlabneurogenomics/distributed_agent), allowing scientists to compare related genes, investigate unexpected responses, and identify promising leads to pursue. New discoveries often emerge when researchers from different fields bring their expertise together and connect familiar ideas in unexpected ways. AI can significantly scale these connections by linking new data with knowledge scattered across disciplines. The opportunity goes beyond analyzing data faster. By combining AI with experimental biology, human expertise, and scientific literature, we can help scientists turn more of their data into testable ideas.

## Big experiments, unexpected clues

Some of an experiment’s most interesting clues lie outside the story scientists set out to investigate. In a dataset spanning thousands of perturbations, those clues can be easy to miss.

The agents identified an unexpected difference between Tsc1 and Tsc2, two genes that work together to control mTOR, a major regulator of cell growth, metabolism, and aging. Disrupting either gene had similar effects in several groups of neurons. But in the cerebellum, which helps coordinate movement, Tsc2 disruption altered the activity of dozens of genes involved in neuronal communication, while Tsc1 disruption produced little change.

That difference may be relevant to human disease. In people with tuberous sclerosis, abnormalities in the cerebellum are strongly linked to TSC2 mutations. While medicines that reduce mTOR activity can treat certain brain tumors and seizures, learning and behavioral difficulties associated with the disease remain challenging to address. The agents pinpointed a specific group of neurons and cellular changes worth investigating: which changes might existing medicines correct, and which might point to new treatment approaches? This gives researchers a more specific set of questions to test in the lab.

## Divide the work, deepen the reasoning

Could a single agent given the entire dataset do just as well as thousands of agents working in parallel? We tested this while keeping the model and resources fixed. As the workload grew, the single agent searched less of the literature, citing only 11 references at the largest workload, while the distributed agents cited more than 700 references. Human experts also preferred the distributed-agent interpretations.

Scientists have limited time and often focus on the strongest signals in their data. Distributed agents can help examine a wider range of responses, including subtle or unexpected ones, and connect them with relevant scientific literature. Running the agents in parallel allows many perturbations to be investigated at once. This helps scientists explore more of what an experiment contains and identify promising leads that might otherwise be missed.

#### Literature retrieved as workload increases

Mean literature reference counts across three seed tracks at each workload; error bars show the standard error of the mean. Workload categories are equally spaced. At 893 perturbations, distributed agents cite 7,586 references and the single agent averages 10.6667. The three distributed endpoint observations reuse the same full target set.

[View original interactive chart](https://openai.com/index/scaling-ai-research-for-complex-biological-data/#literature-retrieved-as-workload-increases)

Original data, not a recomputed chart.

| perturbations | seriesLabel | references | lower | upper |
| --- | --- | --- | --- | --- |
| 1 | Distributed agents | 8.333333333333334 | 7.666666666666667 | 9 |
| 1 | Single agent | 4.333333333333333 | 3.451416229645136 | 5.21525043702153 |
| 3 | Distributed agents | 23 | 21.47247476834805 | 24.52752523165195 |
| 3 | Single agent | 8 | 6.845299461620749 | 9.154700538379252 |
| 10 | Distributed agents | 87.66666666666667 | 83.82247913510975 | 91.5108541982236 |
| 10 | Single agent | 12 | 9.918334000533868 | 14.08166599946613 |
| 30 | Distributed agents | 253.6666666666667 | 246.7786738934094 | 260.5546594399239 |
| 30 | Single agent | 14 | 9.95854811567262 | 18.04145188432738 |
| 100 | Distributed agents | 845.3333333333334 | 832.4190862481264 | 858.2475804185403 |
| 100 | Single agent | 9.333333333333334 | 8.666666666666668 | 10 |
| 205 | Distributed agents | 1738 | 1727.496032495608 | 1748.503967504392 |
| 205 | Single agent | 14 | 11.91833400053387 | 16.08166599946613 |
| 500 | Distributed agents | 4277 | 4275.472474768348 | 4278.527525231652 |
| 500 | Single agent | 8 | 7 | 9 |
| 893 | Distributed agents | 7586 | 7586 | 7586 |
| 893 | Single agent | 10.66666666666667 | 10.33333333333333 | 11 |

*Archive note: The source prose and caption say “more than 700”; the original chart labels 7,586 references at 893 perturbations. Both are retained as published.*

*At the largest workload, distributed agents cited more than 700 references, compared with 11 for a single agent.*

## Finding the next experiment worth doing

A finding becomes more valuable when it points to an experiment worth doing. The agents found one such lead in *DCTN1*, a gene whose mutations cause Perry syndrome, a neurodegenerative disease with Parkinson-like symptoms.

DCTN1 is involved in moving cargo inside neurons. In the whole-brain CRISPR atlas, disrupting Dctn1 increased the expression of genes involved in making cholesterol. The agents connected this observation with research suggesting that problems with cholesterol transport may cause cells to make more cholesterol. This raised a question for follow-up experiments: could DCTN1 disruption change how cholesterol is distributed within neurons, and could those changes contribute to neurodegeneration? If so, could restoring normal cholesterol distribution help protect neurons?

Human experts also considered this hypothesis novel, consequential and worth following up on. This example shows how connecting an unexpected result with existing knowledge can turn a clue into a testable idea, and potentially a new direction for treating disease.

#### Mean human priority per report

Human priority scores for 40 reports: Top n=20, Middle n=10, Lower n=10. Each filled dot is the report mean of assessable reviewer ratings on a 1–5 scale; horizontal offsets separate overlapping dots. Boxes show inclusive quartiles and medians; whiskers end at observed values within 1.5 times the interquartile range. All observations, including outliers, are shown.

[View original interactive chart](https://openai.com/index/scaling-ai-research-for-complex-biological-data/#mean-human-priority-per-report)

Original data, not a recomputed chart.

| label | n | low | q1 | median | q3 | high |
| --- | --- | --- | --- | --- | --- | --- |
| Top | 20 | 2 | 2.666666666666667 | 3 | 3.75 | 4.5 |
| Middle | 10 | 2.333333333333333 | 2.416666666666667 | 2.666666666666667 | 2.666666666666667 | 3 |
| Lower | 10 | 2 | 2.333333333333333 | 2.583333333333333 | 2.916666666666667 | 3 |

#### Human two-choice preference

[View original interactive chart](https://openai.com/index/scaling-ai-research-for-complex-biological-data/#human-two-choice-preference)

Original data, not a recomputed chart.

| display | percentage | percentageLabel | countLabel | color |
| --- | --- | --- | --- | --- |
| Single agent | 16.66666666666667 | 17% | (n=10) | theme4_blue |
| Tie | 8.333333333333334 | 8% | (n=5) | theme3_gray |
| Distributed agent | 75 | 75% | (n=45) | theme2_blue |

In blinded comparisons, human experts preferred distributed-agent reports over single-agent reports 75% of the time.

Scientists remain at the center of discovery. By uncovering more promising leads, AI can help researchers decide which ideas to pursue, design experiments, and interpret results. The goal is to turn more of the information in biological experiments into knowledge that, over time, can help guide the development of better medicines.

## Original videos

[Reasoning atlas of biological findings](https://player.vimeo.com/video/1237313920?h=0c81b1925b)
