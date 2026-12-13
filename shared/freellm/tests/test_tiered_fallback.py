import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.freellm import freellm, ModelTier, extract_compensation, evaluate_job_listing


class TestTieredFreeLLM(unittest.TestCase):

    def test_model_tier_enum_parsing(self):
        self.assertEqual(ModelTier.from_value("1"), ModelTier.HIGH)
        self.assertEqual(ModelTier.from_value("high"), ModelTier.HIGH)
        self.assertEqual(ModelTier.from_value("medium"), ModelTier.MEDIUM)
        self.assertEqual(ModelTier.from_value("2"), ModelTier.MEDIUM)
        self.assertEqual(ModelTier.from_value("fast"), ModelTier.FAST)
        self.assertEqual(ModelTier.from_value("3"), ModelTier.FAST)
        self.assertEqual(ModelTier.from_value("dumber"), ModelTier.FAST)

    def test_endpoint_tier_partitioning(self):
        high_eps = freellm._build_tier_endpoints(ModelTier.HIGH)
        med_eps = freellm._build_tier_endpoints(ModelTier.MEDIUM)
        fast_eps = freellm._build_tier_endpoints(ModelTier.FAST)

        self.assertTrue(len(high_eps) > 0, "High tier must have endpoints")
        self.assertTrue(len(med_eps) > 0, "Medium tier must have endpoints")
        self.assertTrue(len(fast_eps) > 0, "Fast tier must have endpoints")

        for ep in high_eps:
            self.assertEqual(ep["tier"], ModelTier.HIGH)
        for ep in med_eps:
            self.assertEqual(ep["tier"], ModelTier.MEDIUM)
        for ep in fast_eps:
            self.assertEqual(ep["tier"], ModelTier.FAST)

    def test_cascade_endpoint_ordering(self):
        # High cascades through High -> Medium -> Fast
        cascade_high = freellm._get_cascading_endpoints(start_tier=ModelTier.HIGH)
        tiers_in_order = [ep["tier"] for ep in cascade_high]
        first_high = tiers_in_order.index(ModelTier.HIGH)
        first_med = tiers_in_order.index(ModelTier.MEDIUM)
        first_fast = tiers_in_order.index(ModelTier.FAST)
        self.assertTrue(first_high < first_med < first_fast)

        # Medium cascades through Medium -> Fast
        cascade_med = freellm._get_cascading_endpoints(start_tier=ModelTier.MEDIUM)
        self.assertNotIn(ModelTier.HIGH, [ep["tier"] for ep in cascade_med])
        self.assertIn(ModelTier.MEDIUM, [ep["tier"] for ep in cascade_med])
        self.assertIn(ModelTier.FAST, [ep["tier"] for ep in cascade_med])

        # Exact tier restriction
        exact_high = freellm._get_cascading_endpoints(start_tier=ModelTier.HIGH, exact_tier=True)
        self.assertTrue(all(ep["tier"] == ModelTier.HIGH for ep in exact_high))

    def test_live_generation_high_tier(self):
        reply = freellm.generate("Say hello in exactly 2 words.", tier=ModelTier.HIGH)
        self.assertTrue(len(reply) > 0)

    def test_live_structured_extraction_medium_tier(self):
        comp = extract_compensation(
            "Frontend Engineer at Swiggy. Salary is 24 LPA.",
            company="Swiggy",
            role="Frontend Engineer",
            tier=ModelTier.MEDIUM
        )
        self.assertEqual(comp.company_name, "Swiggy")
        self.assertIsNotNone(comp.max_lpa or comp.min_lpa or comp.average_lpa)


if __name__ == "__main__":
    unittest.main()
