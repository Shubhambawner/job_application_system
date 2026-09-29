---
name: resume-bracket-tailor
description: >
  Use this skill whenever Shubham shares a job description and wants his resume tailored to it.
  Triggers include: "customise the resume for this JD", "tailor my resume", "fill the brackets",
  "ATS keywords for this role", "make me a resume for X", or any time a JD appears with intent to
  apply. The skill analyzes the JD for ATS keyword signals, picks the right base template (BE /
  FullStack / GenAI) via the resume customizer MCP v7, creates a NEW COPY of that template with all
  bracket-marked zones ([ ], [[ ]], [[[ ]]]) filled in a single combined call (never touching the
  original). The output is a finished, ready-to-use Google Doc — not a list of suggested replacement
  strings. Always use this skill when a JD is shared with resume-tailoring intent, even if the user
  doesn't say "brackets" or "ATS" explicitly.
---

# Resume Bracket Tailor

Tailors Shubham's resume to a specific JD end-to-end: picks the right base template, creates a
filled-in copy of it via the resume customizer MCP v7 in one combined call, and verifies the result.
Nothing is handed back as "paste this yourself" text — the doc is delivered finished.

---

## Tool Setup (do this first, every time)

The resume customizer MCP v7 tools are deferred and must be loaded with `tool_search` before use —
call it even if you've used these tools earlier in this same conversation, since tool availability
doesn't persist turn-to-turn the way memory does. Search something like "resume customizer v7".

Tools you'll use: `resume customizer MCP v7:list_documents`, `:get_document_contents` (now takes a
batch of `{name, from, to}` — fetch multiple docs, or a character slice of one, in a single call),
`:copy_template_replace_text_bulk` (copies a template AND applies all bracket edits in one call),
`:replace_text_bulk` (batched edits on an existing doc, e.g. a fix-up after the initial copy).

There is no more single-shot `copy_document` or `replace_text` — those were merged into the bulk
tools above. Don't call them in a loop one bracket at a time; build the full `replacements` array
first and pass it in one call.

---

## Hard Rules (non-negotiable)

- **Never call `replace_text_bulk`, or pass one of these as the `target` of
  `copy_template_replace_text_bulk`: "BE template", "FullStack template", "GenAI template", or
  "workdoc."** These four are read-only source material. Every single edit targets the newly
  created copy and nothing else.
- **Always use `copy_template_replace_text_bulk` to create the doc.** There is no scenario in this
  skill where you edit a template directly.
- **`copy_template_replace_text_bulk` throws if the target name already exists** — it will not
  silently overwrite or duplicate. The thrown error includes the existing doc's full contents and
  metadata (`created_at`, `last_updated_at`). If you hit this despite the Step 7 pre-check (e.g. a
  same-day retry), don't dump the raw contents into chat — just note the existing doc's
  `last_updated_at` to the user and retry with `_v2` appended to the target name.
- **Each `find` in a `replacements` array replaces only its first match**, not every occurrence in
  the document. If a verbatim bracket string genuinely repeats elsewhere in the template, give it
  enough surrounding context (or a separate `replacements` entry) to disambiguate — don't assume
  one entry touches all instances.
- **Never pass an empty string or `null` as a `find` value.** The backend explicitly treats both as
  a guaranteed non-match (`applied: false`) rather than matching everything or matching nothing
  unpredictably — but there's no reason to ever submit one; it just wastes a replacement slot.
- Documents are referenced by **name**, never by ID. Don't hardcode or store a document ID anywhere
  (skill file or memory) — call `list_documents` if you need to confirm what currently exists.
- No fabrication. Every keyword or claim placed into a bracket must trace back to real work in the
  project pool (Step 5) or the live workdoc.
- No bold year claims ("4+ years") — dates in locked content speak for themselves.
- No filler adjectives: "robust", "cutting-edge", "passionate", "dynamic", "seamlessly", "leverage", "delve".
- No em-dashes or en-dashes in any text written into the doc. Straight apostrophes only. No ellipsis character.
- ATS-safe phrasing: write how a person describes their work, not how an AI summarises a resume.

---

## Step 1 — Read the JD and Classify Role Archetype

The JD can arrive in any format, and any of these are equally valid as the *first* thing the user
gives you — text dump and screenshot aren't just fallbacks, they're normal input:

| Format | Action |
|---|---|
| Pasted text | Read directly |
| PDF upload | Read from `/mnt/user-data/uploads/` using `bash_tool` with `pdftotext` |
| Google Drive link | Use `google_drive_fetch` with the doc ID from the link |
| Job posting URL (LinkedIn, Greenhouse, a company careers page, etc.) | Try `web_fetch` on the URL directly; if that doesn't yield the actual JD text, try **one** follow-up `web_search` to locate a fetchable version. Two attempts total, then stop. |
| Screenshot / image | Read visually from the image block in context |

**Don't burn a long chain of searches chasing a stubborn URL.** Job board links are frequently
JS-rendered, gated, or simply not indexed yet, and no amount of creative searching reliably fixes
that. If the direct fetch and the one follow-up search both fail to surface the actual job
description text, stop and tell the user plainly: paste the JD as text, or send a screenshot — both
work fine and are faster than continuing to dig. Don't apologize at length or narrate every attempt
that failed; one short sentence and the ask is enough.

If a different format is unreadable for some other reason, ask the user for it in another format
before proceeding. Do not guess content.

Identify the actual job type — this determines which template you load:

| Archetype | Primary signals | Template to use |
|---|---|---|
| Agentic / GenAI Engineer | "multi-agent", "LLM", "RAG", "agentic", "orchestration", "AI-native" | **GenAI template** |
| ML / Applied AI | "model training", "fine-tuning", "inference", "pipeline", "embeddings" | **GenAI template** |
| Forward Deployed / Solutions Engineer | "customer-facing", "embedded", "end-to-end ownership", "prototype to production", "startup mentality" | **GenAI template** |
| DevRel / Technical Writer | "documentation", "developer experience", "onboarding", "evangelism", "content" | **GenAI template** |
| Backend / Platform Engineer | "scalable APIs", "event-driven", "distributed systems", "microservices", "reliability" | **BE template** |
| Data Engineering | "pipelines", "Kafka", "Airflow", "dbt", "Snowflake", "ETL", "ingestion" | **BE template** |
| Full Stack | "frontend", "components", "React", "Angular", "StencilJS", "UI" | **FullStack template** |

If the JD straddles two archetypes, pick the template whose **locked (non-bracket) content** already
covers more of the JD's core asks — that locked content can't be changed, so it should already fit.
State which template you picked and why in your final summary to the user; don't silently guess on a genuine toss-up — flag it.

---

## Step 2 — Pull Source Material (with staleness cache)

`list_documents` now reports `last_updated_at` (and usually `created_at`) per doc — use that to
avoid re-fetching the workdoc and template content when nothing's changed since your last run.
Note honestly: this mainly skips a redundant round-trip when unchanged, since once content is
actually needed it costs the same tokens whether it comes from a fresh fetch or a cached file —
it's not a way to use less context for content you're actively going to read.

1. Call `list_documents`. You'll need `workdoc` and whichever template Step 1 picked.
2. Read the local cache (if it exists):
   `bash_tool: cat /mnt/skills/user/resume-bracket-tailor/cache/doc_cache.json 2>/dev/null || echo '{}'`
3. For each of the two needed docs, compare the cache entry's `last_updated_at` against what
   `list_documents` just returned. Mark a doc **stale** if it has no cache entry, or its cached
   `last_updated_at` is older than the live value.
4. If anything is stale, fetch all stale docs in **one** `get_document_contents` call —
   `documents: [{name: "workdoc"}, {name: "<template>"}]` (omit `from`/`to` for full text). For
   docs that are *not* stale, just use the cached `contents` directly — don't re-fetch them.
5. Write the cache back (merge into the existing JSON, don't drop entries for docs untouched this
   run): one JSON object keyed by doc name, each value `{last_updated_at, created_at, contents}`.
   Run `mkdir -p /mnt/skills/user/resume-bracket-tailor/cache` first — on a fresh skill install
   this folder won't exist yet, and the write should create it rather than fail.

Use the workdoc content (over the static project pool in Step 5) whenever the two disagree — it's
Shubham's living master source and changes more often than this skill file does. Use the template
content verbatim as your working inventory in the next step; don't paraphrase it from memory.

---

## Step 3 — Parse and Inventory All Brackets

Read the fetched template text in full. Produce a complete inventory before doing anything else:

| # | Location (section + context clue) | Level | Current content (verbatim, including the `[ ]`/`[[ ]]`/`[[[ ]]]` markers) |
|---|---|---|---|
| 1 | Summary | `[[ ]]` | `...` |
| 2 | Skills row 2 | `[ ]` | `...` |
| ... | ... | ... | ... |

**Re-read carefully.** Brackets appear across summary, skills rows, and sometimes individual
experience bullets (varies by template — GenAI template has more bracket coverage in experience
than BE template, for instance). Missing even one bracket is a failure. Keep the verbatim text
exact — you'll need it character-for-character as the `find` string in Step 7.

| Marker | Freedom level | Constraint |
|---|---|---|
| `[ ]` | Word/phrase swap | Stay within ±10% of current character count |
| `[[ ]]` | Sentence rewrite | Same length ballpark; full restructure allowed |
| `[[[ ]]]` | Full rewrite | Must fit the same visual space (line count, bullet count) |

**Never touch content outside brackets.** Locked content is already ATS-optimised for its own reasons.

---

## Step 4 — Deep JD Analysis

This is the most important step. Do not rush it.

### 4a — Keyword Tiering

Classify every technical and role keyword from the JD:

**Tier 1 — High-signal, must appear** (in requirements section, repeated 2+ times, or in the job title itself)
These drive ATS match score most. Any Tier 1 keyword not yet in locked content must go into a bracket.

**Tier 2 — Supporting context** (in responsibilities or "nice to have", mentioned once)
Include where it fits naturally. Never force it.

**Tier 3 — Filler / noise** ("fast-paced", "team player", "strong communicator", "collaborative")
Never waste bracket space on these. ATS systems do not score them.

For each Tier 1 keyword: first check if it already appears in locked (non-bracket) content in the
chosen template. If it's already covered, it doesn't need a bracket. Only close actual gaps.

### 4b — Gap Analysis

Produce a mental cross-reference:

```
Tier 1 keyword → already in locked content? → if not, which bracket can absorb it?
```

This is the core work. Don't skip it.

### 4c — Seniority and Framing Signals

- **YOE range in JD**: If 2–5 years, frame Shubham as "early career with production depth" — emphasise ownership and sole-dev signals
- **"Senior" / "Staff" / "Principal"**: Lean into system design framing, org-level impact (20+ BU engineers docs, org-first eval process)
- **"Startup mentality" / "bias to action" / "POD team"**: Emphasise IIITPrep (startup, alone, shipped), sole-dev projects (E2E Classification, Jenkins DB Pipeline), end-to-end ownership language
- **Customer-facing signals** ("customer obsessed", "embedded at customer", "technical face"): Surface IIITPrep outcome + SIE's "7K+ daily enterprise support" framing

---

## Step 5 — Shubham's Project Pool (Reference)

Use this — cross-checked against the live workdoc pulled in Step 2 — to match JD responsibilities to real, citable work:

### Texas Instruments (Jul 2024 – Present, Full-time SE)

**SIE — Enterprise Support Intelligence Engine**
*Stack: Python, LlamaIndex, Kafka, FastAPI, SSE*
- 3-layer architecture: FastAPI SSE proxy → llama-deploy + Kafka → LlamaIndex Workflow workers
- Planner agent orchestrating 10+ parallel sub-agents
- 7-step state machine; 30+ LLM-backed agents across Claude, Gemini, GPT-OSS
- Multi-source RAG (Elasticsearch FAQ, Techdocs, AcronymDB, OrderMgmt, CrossRef, QRP, fuzzy_search)
- asyncio fan-out + num_workers(10) concurrency
- SSE streaming for real-time progress delivery
- Scale: 7K+ enterprise support requests/day
- **Signal for**: Multi-agent orchestration, RAG, LLM integration, streaming APIs, agentic systems, production AI

**E2E Thread/Ticket Classification System (sole dev)**
*Stack: Python, FastAPI, Elasticsearch, LLM, Webhooks, Docker, Jenkins, LiteLLM*
- Event-driven webhook ingestion with idempotent fallback pipeline
- Hierarchical multi-stage agentic decisioning engine; RAG-based option pruning at each level
- LiteLLM for model routing across providers
- Benchmark-driven eval framework (org's first repeatable AI eval process)
- Jenkins CI/CD pipeline: build → containerise → push to JFrog Artifactory → deploy with volume-mounted logging
- Scale: 500+ daily queries, 20+ hours/day manual triage reduction, 15% accuracy improvement
- Internal architecture docs + onboarding guides adopted by 20+ BU engineers
- **Signal for**: Sole ownership, agentic classification, eval frameworks, CI/CD, DevRel/docs angle, prompt engineering

**CSP — Unified Customer Support Platform (key contributor)**
*Stack: Java 21, Spring Boot, Oracle DB, Redis, RabbitMQ, StencilJS*
- Ticket lifecycle backend across 3 ticketing systems (E2E, CSC, CPR): payment, order, return workflows
- RabbitMQ async post-actions across multi-node cluster: idempotency + fault tolerance
- Redis Sentinel caching for autocomplete/lookup APIs with configurable TTLs
- Secure file upload: virus scanning, extension spoofing detection, hash-based tamper detection, legacy compat
- ServiceNow scripted APIs (GlideRecord/GlideSystem) for CSM ticket integration
- StencilJS frontend components across 31 support workflows (ag-grid tables, drag-and-drop file upload)
- 3 Python ETL batch processes for legacy ticket sync
- Scale: 80K+ new support tickets/month
- Resolved 5%+ ticket creation/routing failures during hypercare
- **Signal for**: Java/Spring Boot backend, event-driven, distributed systems, full-stack (StencilJS), payments/Razorpay-adjacent

**Jenkins DB Pipeline (sole dev)**
*Stack: Jenkins, Groovy, Docker, JFrog Artifactory, MyBatis Migrations*
- Centralised parameterised pipeline for auditable SQL DDL/DML across Oracle DBs org-wide
- Compliance gates: Jira validation (non-prod) + Launch Request approval (prod)
- Webex/email notifications; PR creation and branch-merge companion pipelines
- **Signal for**: DevOps, CI/CD, data pipeline, infra ownership

**CAAD — Centralised Alert & Autoheal Dashboard (intern → FTE)**
*Stack: FastAPI, AngularJS, Splunk, NewRelic, Icinga*
- Alert injection API, threshold breach config APIs, RBAC layer
- 0.2M+ alerts captured; autoheal for critical ti.com and store APIs
- **Signal for**: Observability, infra, backend APIs, RBAC

### Texas Instruments (Jan 2024 – Jun 2024, Intern)
Contributed to CAAD and AMS (SAP UI5 Fiori); FastAPI alert management services.

### IIITPrep — Freelance (Aug 2023 – Dec 2023)
*Stack: Google Apps Script, OpenAI, RAG, tool-calling, Razorpay, Shiprocket, WooCommerce, PayPal, TutorLMS, AWS EC2, Docker*
- Full agentic email automation: tool-calling loop over payment/shipping/LMS APIs
- Auto-drafted contextual customer support emails; cut 15→5 hrs/week (67% reduction)
- Dockerized deployment to AWS EC2; sole developer
- **Signal for**: Customer-facing, startup ownership, agentic automation, AWS, tool calling, GTM process automation

### AI Kalpa (Jan 2023 – Apr 2023, Intern)
*Stack: Electron, React, Node.js, JWT, IndexedDB, WebSockets*
- Cross-platform DICOM medical image viewer desktop app
- JWT auth, persistent annotations, real-time P2P messaging via WebSockets
- **Signal for**: Desktop apps, cross-platform, healthcare/medtech adjacent

### Deepthought (Feb 2022 – Jun 2022, Intern)
*Stack: Node.js, Express, MongoDB, Razorpay*
- 30+ REST APIs; Razorpay webhook integration; virtual currency system
- 90% build time reduction via process optimisation
- **Signal for**: Payments/fintech, Razorpay, Node.js/Express, early backend

### Personal Projects
**IFEX** — CPU-only CV pipeline: YOLOv8n, InsightFace, DepthAnythingV2, DeepLabV3, OSNet Re-ID, agglomerative clustering. Signal for: ML inference, computer vision, modular pipelines.

**editorbot / ITK agent** — Gemini-based agentic image editing: VLM loop, 47-tool ITK toolkit, SAM integration, explicit Gemini caching (~90% cost reduction). Signal for: GenAI tooling, agent design, Gemini APIs, tool-use patterns, context caching.

---

## Step 6 — Draft Replacement Content (internal working draft)

For each bracket in the inventory, draft exactly one replacement string. This is your working
draft for Step 7 — it gets written into the doc, not pasted into chat as the deliverable.

### Per-level rules

**`[ ]`** — Word/phrase swap
- Stay within ±10% character count of original
- Swap weaker/irrelevant terms for Tier 1 keywords
- Every term must be evidenced in Shubham's actual work
- Example strategic moves: drop `StencilJs` from a GenAI/backend JD (zero signal), add `Kafka` if it's in locked tech-stack bullets already, swap `Vector Search` for `Tool-Use Patterns` if the JD is agent-focused

**`[[ ]]`** — Sentence rewrite
- Full restructure allowed; stay in same length ballpark
- First ~10 words carry the most ATS weight — open with the highest Tier 1 keyword density
- Summary `[[ ]]`: must open with role-archetype alignment word, not generic identity. Lead with what the JD's hiring manager is actually looking for.
- Bullet `[[ ]]`: lead with action verb + outcome, weave Tier 1 keywords into the mechanism

**`[[[ ]]]`** — Full rewrite
- Maximum keyword density within the visual space
- Skills rows: order left-to-right by signal strength (ATS scans left to right too)
- Bullet `[[[ ]]]`: structure as `[action verb] + [what was built] + [mechanism with Tier 1 keywords] + [outcome/scale]`
- Must remain grounded in real experience — no fabrication

---

## Step 7 — Create the Filled Copy in One Call

1. **Build the target document name**: `Shubham_Bawner_{TemplateShort}_{Company}_{YYYYMMDD}`
   - `TemplateShort`: `GenAI` / `BE` / `FullStack` (strip the word "template")
   - `Company`: the hiring company's name from the JD, alphanumeric only — strip spaces and
     punctuation (e.g. "Goldman Sachs" → `GoldmanSachs`, "Rippling" → `Rippling`)
   - `YYYYMMDD`: today's actual date
   - Example: `Shubham_Bawner_GenAI_Barclays_20260621`

2. **Check for collisions using the `list_documents` result from Step 2** — no need to call it
   again. If a doc with that exact name already exists (e.g. a same-day retry), append `_v2`,
   `_v3`, etc.

3. **Build the full `replacements` array** from your Step 3 inventory and Step 6 drafts — one
   `{find, replace}` object per bracket, `find` being the verbatim original text *including* the
   `[ ]`/`[[ ]]`/`[[[ ]]]` markers, `replace` being the final tailored text with markers stripped.

4. **One call does the whole job**:
   `copy_template_replace_text_bulk(source="<chosen template name>", target="<built name>", replacements=[...])`
   - If the target name collides anyway (race condition, or the Step 2 collision check was on stale
     data), this throws with the existing doc's full contents and metadata — see Hard Rules above
     for how to handle it. Append `_v2` and retry; don't dump the contents into chat.
   - The response includes one `{find, applied}` entry per replacement — `applied: false` means
     that exact text wasn't found in the copy (shouldn't happen if Step 3's inventory was read
     verbatim from the same template fetch, but check anyway).

5. **If any `applied: false` appears** (and the `find` wasn't intentionally empty/null, which you
   shouldn't be submitting anyway per Hard Rules): don't re-fetch the whole document to debug it.
   Call `get_document_contents` on the new copy with a tight `from`/`to` range around roughly where
   that content should sit, confirm what's actually there, fix the `find` string, and retry just
   that one entry via `replace_text_bulk`.

---

## Step 8 — Report to the User

Do not paste a wall of full replacement strings as the deliverable — the doc itself is the
deliverable. Instead give:

1. **Confirmation**: doc name, and which template it was built from (with a one-line reason if the
   archetype call was a close one).
2. **Compact change log** — built from the `applied` results returned in Step 7, one line per
   bracket, not the full text:

   | Location | Level | What changed |
   |---|---|---|
   | Summary | `[[ ]]` | Reframed to lead with multi-agent orchestration |
   | Skills row 2 | `[ ]` | Swapped StencilJs → Kafka |

3. **Net effect summary** (3–5 sentences): which Tier 1 gaps are now closed; any Tier 1 keywords
   that couldn't be naturally inserted (so Shubham knows what's still missing); one tactical flag if
   relevant (a locked bullet that already covers something strongly; a project from the pool that
   would strengthen the resume but isn't available in this template's locked content).
4. Remind that the original template is untouched — this is a fresh, standalone copy.
5. **Share the PDF link** — always provide the resume as a direct PDF download link, not the Google
   Docs edit URL. Construct it by replacing `/edit?usp=drivesdk` (or any trailing path after the doc
   ID) with `/export?format=pdf`:
   - Doc URL pattern: `https://docs.google.com/document/d/{DOC_ID}/edit?usp=drivesdk`
   - PDF link to share: `https://docs.google.com/document/d/{DOC_ID}/export?format=pdf`
   - Present this as a markdown hyperlink labelled with the doc name, e.g.:
     `[Shubham_Bawner_GenAI_KPMG_20260629](https://docs.google.com/document/d/.../export?format=pdf)`
   - Never share the raw `/edit` URL as the primary deliverable link.
