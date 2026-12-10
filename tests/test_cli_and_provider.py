import contextlib
import io
import json
import py_compile
import tempfile
import unittest
from pathlib import Path

from codeaid.cli import main
from codeaid.provider import ProviderConfig, request_diagnosis
from codeaid.analyzer import analyze_repository
from codeaid.packer import pack_context
from codeaid.test_runner import DEMO_PROJECT


class TestCliAndProvider(unittest.TestCase):
    def test_cli_scan_json_and_pack_demo(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["scan", str(DEMO_PROJECT), "--json", "--top", "3"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload["segments"]), 3)
        self.assertGreater(payload["total_findings"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "prompt.md"
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = main(["pack", str(DEMO_PROJECT), "--run-tests", "--out", str(out_file)])
            self.assertEqual(rc2, 0)
            self.assertTrue(out_file.exists())
            self.assertIn("calculate_checkout_total", out_file.read_text(encoding="utf-8"))

    def test_offline_provider_returns_graceful_message(self) -> None:
        report = analyze_repository(DEMO_PROJECT)
        packed = pack_context(report, top_k=1)
        resp = request_diagnosis(packed, config=ProviderConfig(api_key="", base_url="x", model="y"))
        self.assertFalse(resp.ok)
        self.assertEqual(resp.mode, "offline")
        self.assertIn("Nebius API key is not configured", resp.content)

    def test_cli_gui_report_demo_json(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["gui-report", "--demo", "--run-tests", "--top-k", "2", "--budget", "900"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["is_demo"])
        self.assertTrue(payload["test_result"]["ran"])
        self.assertFalse(payload["test_result"]["passed"])
        self.assertGreater(len(payload["segments"]), 0)
        self.assertIn("code", payload["segments"][0])
        self.assertIn("prompt", payload["packed"])
        self.assertGreater(payload["packed"]["packed_tokens"], 0)

    def test_app_py_compiles(self) -> None:
        app_path = Path(__file__).resolve().parent.parent / "app.py"
        py_compile.compile(str(app_path), doraise=True)


if __name__ == "__main__":
    unittest.main()
