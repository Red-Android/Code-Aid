import unittest

from codeaid.analyzer import analyze_repository
from codeaid.packer import pack_context
from codeaid.test_runner import DEMO_PROJECT, run_bundled_demo


class TestPacker(unittest.TestCase):
    def test_packs_only_top_segments_and_signature_stubs(self) -> None:
        tr = run_bundled_demo()
        report = analyze_repository(DEMO_PROJECT, test_result=tr)
        packed = pack_context(report, top_k=1, token_budget=700)

        self.assertEqual(len(packed.selected_segments), 1)
        self.assertEqual(packed.selected_segments[0].id, "pricing.py::calculate_checkout_total")

        # Dependency signature stub for is_positive_amount should be included without full body
        stub_ids = {stub.id for stub in packed.dependency_stubs}
        self.assertIn("validators.py::is_positive_amount", stub_ids)
        self.assertGreater(packed.reduction_pct, 35.0)
        self.assertIn("Surgical Debug & Slop-Removal Request", packed.prompt)


if __name__ == "__main__":
    unittest.main()
