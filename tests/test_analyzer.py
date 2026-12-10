import tempfile
import unittest
from pathlib import Path

from codeaid.analyzer import analyze_repository
from codeaid.test_runner import DEMO_PROJECT, run_bundled_demo


class TestAnalyzer(unittest.TestCase):
    def test_detects_slop_and_bug_risks_with_zero_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "messy.py").write_text(
                "import sys\n\n"
                "def risky_fn(items=[], list=None):\n"
                "    # Initialize the temporary variable\n"
                "    unused_tmp = 123\n"
                "    try:\n"
                "        return len(items)\n"
                "        dead_val = 99\n"
                "    except Exception:\n"
                "        pass\n"
                "    return dead_val\n\n"
                "def clean_fn(x: int) -> int:\n"
                "    return x + 1\n",
                encoding="utf-8",
            )
            (root / "dups.py").write_text(
                "def calc_a(x: int, flag: bool) -> int:\n"
                "    res = x * 2\n"
                "    if flag:\n"
                "        res += 5\n"
                "    return res\n\n"
                "def calc_b(val: int, active: bool) -> int:\n"
                "    out = val * 2\n"
                "    if active:\n"
                "        out += 5\n"
                "    return out\n",
                encoding="utf-8",
            )
            report = analyze_repository(root)
            by_id = {s.id: s for s in report.segments}

            risky = by_id["messy.py::risky_fn"]
            clean = by_id["messy.py::clean_fn"]
            self.assertGreater(risky.priority_score, clean.priority_score)
            self.assertEqual(clean.priority_tier, "P3")

            codes = {f.code for f in risky.findings}
            self.assertTrue(
                {"mutable_default_arg", "shadowed_builtin", "unused_variable", "unreachable_code", "swallowed_exception"}
                <= codes
            )
            self.assertIn("duplicate_logic", {f.code for f in by_id["dups.py::calc_a"].findings})

    def test_failing_test_traceback_boosts_segment_to_p0(self) -> None:
        tr = run_bundled_demo()
        self.assertFalse(tr.passed)
        report = analyze_repository(DEMO_PROJECT, test_result=tr)

        top = report.segments[0]
        self.assertEqual(top.id, "pricing.py::calculate_checkout_total")
        self.assertEqual(top.priority_tier, "P0")
        self.assertGreaterEqual(top.priority_score, 65)


if __name__ == "__main__":
    unittest.main()
