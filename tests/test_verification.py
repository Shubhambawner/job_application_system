import sys
import logging
from pathlib import Path

# Add project root to sys.path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.freellm import freellm, extract_compensation, evaluate_job_listing

logging.basicConfig(level=logging.INFO)

def test_multi_vendor():
    print("=== Testing FreeLLM Multi-Vendor Integration ===")

    # 1. Simple Text Generation
    prompt = "Reply with exactly: 'FreeLLM Multi-Vendor Online!'"
    print("\n[Test 1: Simple Generation]")
    try:
        reply = freellm.generate(prompt)
        print("Generated Reply:", reply)
    except Exception as e:
        print("Generation failed:", e)

    # 2. Compensation Extraction
    jd_sample = """
    We are seeking a Senior AI Engineer.
    Location: San Francisco, CA / Remote
    Compensation: $140,000 - $185,000 per year + equity + 401(k) match.
    Requirements: 5+ years of Python, Playwright, LLM orchestration.
    """
    print("\n[Test 2: Structured Compensation Extraction]")
    try:
        comp = extract_compensation(jd_sample, company="AI Search Corp", role="Senior AI Engineer")
        print("Extracted Compensation:")
        print(f"  Company: {comp.company_name}")
        print(f"  Role: {comp.role_title}")
        print(f"  Min LPA: {comp.min_lpa}")
        print(f"  Max LPA: {comp.max_lpa}")
        print(f"  Avg LPA: {comp.average_lpa}")
        print(f"  Currency: {comp.currency}")
        print(f"  Confidence: {comp.confidence}")
    except Exception as e:
        print("Compensation extraction failed:", e)

    # 3. Filter Evaluation Extraction
    print("\n[Test 3: Structured Filter Evaluation]")
    filter_prompt = """
    Job Title: Founding Full Stack Engineer
    Company: AI Search Corp
    Salary: $160,000
    Criteria: 2-3 years of experience in Python, React, and allow Remote work.
    Candidate meets all criteria.
    """
    try:
        res = evaluate_job_listing(filter_prompt, company="AI Search Corp", title="Founding Full Stack Engineer")
        print("Extracted Evaluation:")
        print(f"  Decision: {res.decision}")
        print(f"  Reason: {res.reason}")
        print(f"  YOE: {res.extracted_yoe}")
        print(f"  Confidence: {res.confidence}")
    except Exception as e:
        print("Filter evaluation failed:", e)

    print("\n=== All Tests Finished ===")

if __name__ == '__main__':
    test_multi_vendor()
