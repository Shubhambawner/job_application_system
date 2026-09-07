import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, Any, List

# Ensure parent path resolution
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import litellm
from shared.freellm import freellm, ModelTier, extract_compensation, evaluate_job_listing

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("FreeLLMAudit")


def audit_tier_endpoints(tier: ModelTier) -> List[Dict[str, Any]]:
    """Audits each endpoint individually within a tier."""
    endpoints = freellm._build_tier_endpoints(tier)
    results = []

    print(f"\n========================================================")
    print(f"  AUDITING TIER: {tier.value.upper()} (Found {len(endpoints)} endpoints)")
    print(f"========================================================")

    for ep in endpoints:
        provider = ep["provider"]
        model = ep["model"]
        api_key = ep["api_key"]
        masked_key = api_key[:8] + "..." + api_key[-4:] if len(api_key) > 12 else "***"

        print(f"\n--> Probing: {model} ({provider}) | Key: {masked_key}")
        t0 = time.time()
        status = "UNKNOWN"
        latency = 0.0
        output_snippet = ""
        error_msg = ""

        try:
            res = litellm.completion(
                model=model,
                messages=[{"role": "user", "content": "Respond with 'TIER_AUDIT_OK' in 3 words."}],
                api_key=api_key,
                temperature=0.1,
                max_tokens=25
            )
            latency = time.time() - t0
            content = res.choices[0].message.content.strip()
            output_snippet = content[:60]
            status = "HEALTHY"
            print(f"    Status: HEALTHY (Latency: {latency:.2f}s) | Output: {output_snippet}")
        except Exception as e:
            latency = time.time() - t0
            status = "FAILED"
            error_msg = str(e)
            print(f"    Status: FAILED (Latency: {latency:.2f}s) | Error: {error_msg[:120]}")

        results.append({
            "tier": tier.value,
            "provider": provider,
            "model": model,
            "status": status,
            "latency_sec": round(latency, 2),
            "output": output_snippet,
            "error": error_msg
        })

    return results


def audit_cascading_fallbacks():
    """Tests that the downward cascading mechanism works across all 3 tiers."""
    print(f"\n========================================================")
    print(f"  AUDITING TIERED CASCADING EXECUTION")
    print(f"========================================================")

    # 1. Tier 1 (HIGH) Test
    print("\n[Test 1: Starting at Tier 1 (HIGH)]")
    t0 = time.time()
    try:
        reply_high = freellm.generate("Explain polymorphism in 10 words.", tier=ModelTier.HIGH)
        print(f"  Tier 1 Result ({time.time() - t0:.2f}s): {reply_high}")
    except Exception as e:
        print("  Tier 1 Failed:", e)

    # 2. Tier 2 (MEDIUM) Test
    print("\n[Test 2: Starting at Tier 2 (MEDIUM)]")
    t0 = time.time()
    try:
        reply_med = freellm.generate("Explain polymorphism in 10 words.", tier=ModelTier.MEDIUM)
        print(f"  Tier 2 Result ({time.time() - t0:.2f}s): {reply_med}")
    except Exception as e:
        print("  Tier 2 Failed:", e)

    # 3. Tier 3 (FAST) Test
    print("\n[Test 3: Starting at Tier 3 (FAST)]")
    t0 = time.time()
    try:
        reply_fast = freellm.generate("Explain polymorphism in 10 words.", tier=ModelTier.FAST)
        print(f"  Tier 3 Result ({time.time() - t0:.2f}s): {reply_fast}")
    except Exception as e:
        print("  Tier 3 Failed:", e)

    # 4. Structured Extraction with Tier Selection
    print("\n[Test 4: Structured Compensation Extraction via Tier 1]")
    comp = extract_compensation(
        "Senior Backend Developer at Razorpay. Compensation range is 28 to 36 LPA.",
        company="Razorpay",
        role="Senior Backend Developer",
        tier=ModelTier.HIGH
    )
    print(f"  Extracted: {comp.company_name} | {comp.min_lpa}-{comp.max_lpa} LPA (Confidence: {comp.confidence})")


def run_full_audit():
    print("********************************************************")
    print("        FreeLLM Comprehensive Multi-Tier Audit          ")
    print("********************************************************")

    all_results = []
    for tier in [ModelTier.HIGH, ModelTier.MEDIUM, ModelTier.FAST]:
        all_results.extend(audit_tier_endpoints(tier))

    audit_cascading_fallbacks()

    print("\n========================================================")
    print("                   FINAL AUDIT SUMMARY                  ")
    print("========================================================")
    print(f"{'Tier':<8} | {'Provider':<10} | {'Model':<35} | {'Status':<9} | {'Latency':<8}")
    print("-" * 78)
    for r in all_results:
        print(f"{r['tier'].upper():<8} | {r['provider']:<10} | {r['model'][:35]:<35} | {r['status']:<9} | {r['latency_sec']}s")
    print("========================================================")


if __name__ == "__main__":
    run_full_audit()
