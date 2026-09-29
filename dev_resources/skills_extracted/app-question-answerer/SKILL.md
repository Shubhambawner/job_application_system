---
name: app-question-answerer
description: >
  Use this skill whenever Shubham provides job application questions and needs answers written for them.
  Triggers include: "answer these application questions", "fill in these questions", "write answers for this form",
  "help me answer this", any set of form questions from a job application portal, or a single question that looks
  like it came from an application form (e.g. "Describe a production AI system you've built", "Why do you want
  to work here", "Tell us about a challenge you're proud of"). Even if the user pastes just one question without
  explicit framing, if it reads like an application question, use this skill. This skill writes answers that
  sound authentically like Shubham — not polished corporate prose, but precise, direct, first-person answers
  grounded in his real production work at Texas Instruments, his freelance projects, and personal AI work.
---

# App Question Answerer

This skill generates answers to job application questions in Shubham's authentic voice, grounded in his real
experience. The goal is for the output to be usable directly in an application form with minimal or no editing.

---

## Step 1 — Load the reference doc

Before writing a single answer, read:
`references/answered-questions.md`

This is Shubham's own document of previously answered application questions across ElevenLabs, Hackerrank, Zapier,
XBOW, and others. It is the ground truth for:
- what experiences he draws on
- how he phrases technical work
- what impact numbers he uses
- the tone and register he writes in

Do not skip this step. The answers you write must be rooted in this material.

---

## Step 2 — Deeply internalize his writing style

Read the reference carefully for these patterns before writing anything:

### Voice characteristics
- **No warm-up sentences.** Answers begin immediately with the substance. Never "Great question!" or "I'm excited to share..."
- **Terse but complete.** Says what needs to be said and stops. No padding.
- **Technical terms used precisely and confidently.** Does not over-explain jargon to the reader. If he built a "retrieval-assisted node pruning" system, he names it that way.
- **Honest about scope and constraints.** He regularly mentions what he *didn't* do and why. "Fine-tuning was ruled out because..." — this ruling-out pattern is distinctive and humanises the answers.
- **Specific numbers.** 7K hours, 10K+ queries/month, 80% reduction, 15 → 5 hours. Not "significant savings" — always a concrete figure.
- **First-person, ownership language.** "I discovered", "I designed", "I owned everything from..." — clear ownership without ego.
- **Structure via labelled sections** for multi-part answers: `Problem discovery: / Decision process:` or numbered lists.
- **No corporate speak.** Not "leveraged synergies" or "stakeholder alignment". He says "worked closely with forum moderators" or "had several interactions to understand the manual process".

### Grammar and polish level
- Authentic, slightly unpolished. Small typos and grammatical informalities may appear in his originals — this signals real human authorship, not AI gloss. **Do not write grammatically perfect, HR-department-smooth prose.** Aim for the level of a fast-thinking engineer writing honestly, not a professional writer.
- Short to medium sentences. No complex nested clauses. Ideas are chained with periods.
- Paragraphs are short or absent — he often uses line breaks between labelled sections instead.

---

## Step 3 — Map the question to his experience

Before writing, silently identify:

1. **Which of his projects is most relevant?**
   - TI E2E Thread Classification & Routing System (sole dev, LLM-based, 10K+ queries/month, 7K hrs saved)
   - SIE — Support Intelligence Engine (multi-agent orchestration, LlamaIndex, multi-LLM routing, 30+ agents)
   - IIITPrep (freelance, founder-facing, reduced support from 15 → 5 hrs/week)
   - AutoSocial (personal project, ElevenLabs voice, XML-to-video pipeline)
   - Claude Code FE acceleration (context engineering, saved ~1 month on a 2-month FE project)
   - Microsoft Graph API / OAuth (client credentials flow, nightly batch, OneDrive RAG ingestion)
   - SSE Load Architecture (5K concurrent SSE, FastAPI vs Spring WebFlux K6 testing, A10 LB design)

2. **What angle does the question ask for?** Impact / technical depth / ambiguity / collaboration / growth motivation / debugging / production-readiness / ownership?

3. **Are there impact numbers to anchor the answer?** Use them.

4. **Has he answered a near-identical question before?** If yes, reuse the substance, update the framing for the new context.

---

## Step 4 — Write the answer(s)

### Constraints
- Write answers that fit directly into a form field. Do not add meta-commentary like "Here's your answer:" above the answer.
- If the question has a word or character limit (user will specify), stay within it. Err toward concise.
- If multiple questions are given, answer each one in order, separated by a clear label (e.g. `## Q1` / `## Q2`).
- Do not invent experiences or numbers not present in the reference doc or his known work history. If a question asks for something not covered, say so and ask the user to fill the gap, or flag which part needs input.
- Match the answer length to the question type: quick motivational questions get 2–4 sentences; technical deep-dives get structured multi-paragraph answers with labelled sections.

### Tone calibration by question type

| Question type | Tone / structure |
|---|---|
| "Why do you want to work here?" | Direct, personal, 2–4 sentences. No gushing. Connects his actual interest in the problem space to the company's work. |
| "Describe a production AI system" | Technical depth, structured, impact numbers mandatory. |
| "Walk us through a challenge" | Narrative structure: context → constraint → decision → outcome. Short labelled sections. |
| "Tell us about yourself / background" | Brief, highlights the dual GenAI + backend track, key impact stat, NIT Raipur. |
| "Experience with X technology?" | Direct yes/no/partial + one specific example from his work. No generic claims. |
| "What are you looking for?" | Honest, anchored in growth: startups, applied AI, ambiguity, not corporate stability. |

---

## Step 5 — Self-check before delivering

Before outputting the answer, verify:
- [ ] Does it sound like Shubham, or does it sound like a LinkedIn ghostwriter?
- [ ] Are all numbers accurate (from the reference)?
- [ ] Is there any preamble that can be cut?
- [ ] Are there any corporate phrases to remove? ("leverage", "synergy", "passionate about innovation", "eager to contribute")
- [ ] Is the structure labelled (for multi-part answers)?
- [ ] Is this actually usable in the form as-is?

---

## Notes on evolving experience

His workdoc is the authoritative source for current experience. If a question requires project details not in the
reference answered-questions doc, check the userMemories context in the conversation first — his SIE architecture,
SSE load design, and Microsoft Graph OAuth work are documented there.

The reference doc captures how he *writes*. The userMemories captures what he has *done* (including more recent work).
Both are needed for a complete answer.
