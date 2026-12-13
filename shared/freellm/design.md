# FreeLLM Architecture & Tiered Multi-Vendor System

## 1. Overview & Core Philosophy
FreeLLM provides a robust, zero-token-spend LLM inference tier for the Job Application System. It abstracts multiple free/freemium model vendors into a unified client with automatic key rotation, rate-limit resilience, parameter normalization, and a 3-tier capability cascade.

- **Zero Cost**: Routes entirely through free provider tiers.
- **Resilient Fallback**: If an endpoint is rate-limited, overloaded, or errors, it cascades seamlessly down through model tiers without interrupting system operations.
- **Provider Agnostic**: Unified LiteLLM abstraction with automatic unsupported parameter dropping (`litellm.drop_params = True`).

---

## 2. The 3-Tier Classification Hierarchy

FreeLLM segments all available models into three distinct capability tiers:

### Level 1: HIGH Tier (`ModelTier.HIGH`)
* **Class Benchmark**: Gemini-3.6 Lite / Claude Haiku 4.5 class.
* **Capabilities**: Deep reasoning, complex multi-criteria evaluation, nuanced context parsing, instruction following.
* **Primary Use Case**: Job fit evaluation, complex job description reasoning, edge-case compensation analysis.
* **Active Endpoints**:
  - `cohere/command-r-plus`
  - `cohere/command-r`
  - `mistral/open-mixtral-8x7b`
  - `openrouter/nvidia/nemotron-3-super-120b-a12b:free`
  - `openrouter/google/gemma-4-26b-a4b-it:free`

### Level 2: MEDIUM Tier (`ModelTier.MEDIUM`)
* **Class Benchmark**: GPT OSS level.
* **Capabilities**: High reliability for structured data extraction (JSON schemas), summarization, solid workhorse performance.
* **Primary Use Case**: Structured compensation extraction, company metadata parsing, field extraction.
* **Active Endpoints**:
  - `mistral/open-mistral-7b` (Sub-second response, outstanding JSON conformity)
  - `openrouter/openrouter/free`
  - `cerebras/gpt-oss-120b` (Standby / Card-activation required)
  - `cerebras/qwen-3.8-27b` (Standby / Card-activation required)
  - `openrouter/meta-llama/llama-3.3-70b-instruct:free`

### Level 3: FAST Tier (`ModelTier.FAST`)
* **Class Benchmark**: Ultra-lightweight / speed-first class ("Dumb" / fast triage).
* **Capabilities**: Sub-second latencies, low resource consumption, basic keyword extraction, initial triage.
* **Primary Use Case**: Rapid boolean screening, high-volume filtering, fallback when higher tiers are exhausted.
* **Active Endpoints**:
  - `cohere/command-light` (~0.5s latency)
  - `mistral/mistral-tiny` (~0.4s latency)
  - `openrouter/meta-llama/llama-3.1-8b-instruct:free`

---

## 3. Automatic Downward Cascading Fallback

The unified client (`FreeLLMClient`) executes a priority cascade:
1. When a caller requests `ModelTier.HIGH`, the client constructs the candidate pool:
   `[HIGH endpoints] -> [MEDIUM endpoints] -> [FAST endpoints]`
2. If `exact_tier=True` is passed, the client restricts execution strictly to the designated tier without downward spillover.
3. For each model in the sequence, the client handles transient HTTP errors (429, 500, 503, 504), logging warnings and instantly pivoting to the next available endpoint.

---

## 4. Parameter Normalization
Certain provider APIs (notably Cohere) reject `response_format={'type': 'json_object'}`. FreeLLM guarantees seamless cross-vendor compatibility via:
1. `litellm.drop_params = True`: LiteLLM automatically strips parameters unsupported by the target model endpoint.
2. Explicit prompt-level JSON schema injection and robust fallback markdown regex extraction in `client.py`.

---

## 5. Directory Structure & Verification Suite

All FreeLLM files and tests are fully consolidated inside `shared/freellm/`:

```
shared/freellm/
├── __init__.py            # Clean exports: freellm, ModelTier, extract_compensation, evaluate_job_listing
├── client.py              # Unified FreeLLMClient with 3-tier cascade & error handling
├── config.py              # Provider key discovery & environment configuration
├── extractor.py           # Structured extraction schemas & domain helper methods
├── audit.py               # Live latency & endpoint health audit script
├── tests/
│   ├── test_tiered_fallback.py   # Unit tests for tier enum, cascade order, live generation & extraction
│   └── test_verification.py     # Multi-vendor integration verification
└── .env                   # Local provider credentials (OPENROUTER, MISTRAL, COHERE, CEREBRAS)
```