# FreeLLM

A resilient, zero-token-spend multi-vendor inference client and structured extraction toolkit with automatic 3-tier capability classification and downward cascading fallback.

## Key Features

- **Zero Paid Token Spend**: Built exclusively on free and freemium provider API tiers.
- **Multi-Vendor Redundancy**: Aggregates OpenRouter, Mistral AI, Cohere, and Cerebras Cloud.
- **3-Tier Capability Hierarchy**:
  - **Level 1 (HIGH)**: Gemini-3.6 Lite / Claude Haiku 4.5 class (`cohere/command-r-plus`, `cohere/command-r`, `mistral/open-mixtral-8x7b`, `openrouter/nvidia/nemotron-3-super-120b-a12b:free`).
  - **Level 2 (MEDIUM)**: GPT OSS class workhorses (`mistral/open-mistral-7b`, `openrouter/openrouter/free`, `cerebras`).
  - **Level 3 (FAST)**: Lightweight speed-first triage (`cohere/command-light`, `mistral/mistral-tiny`, `openrouter/meta-llama/llama-3.1-8b-instruct:free`).
- **Automatic Downward Cascading**: Gracefully falls back from Level 1 $\to$ Level 2 $\to$ Level 3 upon HTTP 429 rate limits, downtime, or transient endpoint errors.
- **Parameter Normalization**: Handles cross-vendor discrepancies automatically (`litellm.drop_params = True`) for endpoints that reject `response_format={"type": "json_object"}`.

## Quickstart

```bash
# 1. Clone repo
git clone https://github.com/Shubhambawner/freellm.git
cd freellm

# 2. Copy environment template
cp .env.example .env
# Fill in your free provider API keys in .env

# 3. Install dependencies
pip install litellm pydantic httpx pytest
```

## Usage

### High-Tier Reasoning & Generation
```python
from freellm import freellm, ModelTier

response = freellm.chat_completion(
    messages=[
        {"role": "system", "content": "You are an expert technical evaluator."},
        {"role": "user", "content": "Summarize the architectural trade-offs of event-driven vs polling systems."}
    ],
    tier=ModelTier.HIGH
)
print(response)
```

### Structured Data Extraction
```python
from freellm import extract_compensation, ModelTier

comp = extract_compensation(
    "Target base compensation is 25 - 35 LPA plus performance equity.",
    tier=ModelTier.MEDIUM
)
print(f"Min: {comp.min_lpa} LPA, Max: {comp.max_lpa} LPA, Currency: {comp.currency}")
```

## Running Tests & Audits

```bash
# Run unit test suite
pytest tests/test_tiered_fallback.py -v

# Run live endpoint health and latency audit
python audit.py
```
