# Responsible AI

AI tools are arriving in public bodies in two forms: assistants that help staff write, summarize and search, and systems that score, sort or recommend decisions about people. Both raise the governance questions this toolkit is built around: what data goes in, for what purpose, who is accountable, how well it works, and who checks.

This page gives two templates for those questions, and connects them to two public reference points.

govkit itself uses no AI. Every check it runs is a written rule that gives the same answer every time, and nothing is sent to a model or an online service.

## Two reference points

**The NIST AI Risk Management Framework.** The [AI RMF 1.0](https://doi.org/10.6028/NIST.AI.100-1) (NIST AI 100-1, January 2023), from the US National Institute of Standards and Technology, is voluntary guidance for managing AI risks across an AI system's life. This page refers to version 1.0; NIST has said it will revise the framework, so check NIST's site for the current version. It is organized in four functions:

| Function | What it asks |
|---|---|
| **Govern** | Are there policies, roles and accountability for AI, and a culture of managing its risks? |
| **Map** | What is the system for, who does it affect, and what could go wrong in this context? |
| **Measure** | How well does it work, for whom, and how are its risks tracked? |
| **Manage** | Are the risks prioritized and acted on, and is there a plan when something goes wrong? |

NIST has also published a [Generative AI Profile](https://doi.org/10.6028/NIST.AI.600-1) (NIST AI 600-1) that applies the framework to chatbots and other generative tools.

**The Government of Canada's Directive on Automated Decision-Making.** The [Directive](https://www.tbs-sct.canada.ca/pol/doc-eng.aspx?id=32592) applies to federal institutions that use automated systems to make, or help make, administrative decisions about people. Before such a system is used, the institution completes an [Algorithmic Impact Assessment](https://www.canada.ca/en/government/system/digital-government/digital-government-innovations/responsible-use-ai/algorithmic-impact-assessment.html), which sets an impact level from I (little to no impact) to IV (very high impact). The safeguards the Directive requires, such as notice, explanation, human involvement in the decision and peer review, increase with the level.

Neither binds an Alberta public body, a municipality or a nonprofit. They are useful because they are public, well thought through, and widely referenced, so a self-assessment built on them can be discussed with confidence. Follow your own organization's and government's AI guidance where it exists.

## The AI use checklist

For staff who want to use an AI tool in their work: a chatbot, a writing assistant, a model that scores or sorts cases. The questions take ten minutes, and are meant to be answered before the tool touches real work.

The template is [`templates/ai-use-checklist.md`](https://github.com/delowarcse/public-sector-data-governance-toolkit/blob/main/templates/ai-use-checklist.md). It covers:

- **The task.** What the tool will do and for whom; whether the work could still be done without it; whether its output informs a person or decides something about a member of the public on its own (if so, complete the self-assessment below).
- **Information going in.** No personal information unless the privacy office approved it in writing; nothing above the tool's approved classification; knowing where the information goes, whether it is stored, and whether the vendor may train on it.
- **What comes out.** A person checks every output; the tool has been tested on examples with known answers; its output has been checked for being worse for some groups of people; facts and citations are checked against their sources.
- **Openness and records.** People are told when AI helped, where guidance says so; prompts and outputs that become part of a decision are kept as records; someone is accountable and the use is reviewed on a set date.

A "no" or "not sure" is a reason to talk to a manager and the privacy office first.

## The algorithmic impact self-assessment

For any system that makes or recommends a decision about a person or a business: who gets a service, in what order, or whose file is reviewed. It is a simplified self-assessment for planning and discussion, modelled on the structure of the Algorithmic Impact Assessment and on the NIST functions. It is not the official assessment that federal institutions must complete.

The template is [`templates/algorithmic-impact-self-assessment.md`](https://github.com/delowarcse/public-sector-data-governance-toolkit/blob/main/templates/algorithmic-impact-self-assessment.md). Its six parts:

1. **The decision.** What the system decides or recommends, who is affected and how many, whether a person reviews each outcome and can overrule it, and whether people can find out a system was used, get an explanation and ask for a review.
2. **Impact.** Six questions scored from 1 (little or none) to 4 (very high): the effect of a wrong outcome on a person's rights, health, income or freedom; how hard it is to reverse; how many people one error could affect; how vulnerable they are; how much the system decides on its own; how hard its outcomes are to explain. The impact level is the highest score, unless a lower one is justified in writing. Levels 1 to 4 correspond in spirit to the Directive's levels I to IV.
3. **Data.** What data trains or feeds the system, whether it holds personal information and whether this use fits the purpose it was collected for, whether its quality has been checked, and whether it under-represents some groups.
4. **Testing and monitoring.** How accuracy was measured, whether it was compared across groups and what the gaps were, and who watches the system in use and what makes them pause it.
5. **Safeguards by impact level.** Notice, explanation on request, and accuracy and bias tests repeated on a schedule at every level; human review of a sample of outcomes at moderate impact, and of every outcome at high and very high impact; independent review before use, and approval by the accountable executive, at high and very high impact; a way to keep working if the system is withdrawn, from moderate impact up.
6. **Decision.** Sign-off by the program owner, the privacy office and the data governance committee.

### Where each part meets the NIST functions

| NIST function | Self-assessment part | Where govkit helps |
|---|---|---|
| Govern | 1, 6: accountability and sign-off | Roles and decision rights in [the governance framework](governance-framework.md) |
| Map | 1, 2: the decision, who it affects, impact | The catalogue and metadata: what the data is, its purpose, its classification |
| Measure | 3, 4: data quality, accuracy across groups | Quality reports, the scanner, the minimization review |
| Manage | 5: safeguards, monitoring, a way back | Gates in a scheduled run, so problems in the data feed are caught |

## Data is the part govkit can check

An AI system is only as sound as the data it learns from and the data it is given. Before data feeds an AI system, the same checks apply as for any other use:

- **Is it described?** Metadata with an owner, a purpose and a lineage says what the data is and where it came from.
- **Is it good enough?** A quality report says how complete, valid, consistent and current it is, and where it falls short.
- **Does it hold personal information, and is this use within the purpose it was collected for?** The scanner and the minimization review answer the first part; the privacy office answers the second. Using personal information for a new purpose such as training a model is the kind of change a privacy impact assessment exists for.
- **Does it represent the people the system will affect?** govkit does not measure this. The self-assessment asks it.

## Using generative AI tools with work information

Three habits prevent most problems:

1. Do not paste personal information, or anything classified above Public, into a tool your organization has not approved for it.
2. Check every output before it is used: facts, figures, citations, and tone.
3. Keep a record when AI helped produce something that becomes part of a decision or a file.
