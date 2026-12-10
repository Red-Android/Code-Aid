import tempfile
import unittest
from pathlib import Path

from codeaid.segmenter import redact_secrets, segment_repository


class TestSegmenter(unittest.TestCase):
    def test_splits_functions_classes_and_ignores_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("NEBIUS_API_KEY=supersecretvalue123\n", encoding="utf-8")
            (root / "service.py").write_text(
                "import os\n\n"
                "def greet(name: str) -> str:\n"
                "    return f'hi {name}'\n\n"
                "class Box:\n"
                "    def open(self) -> None:\n"
                "        pass\n",
                encoding="utf-8",
            )
            segs, total_files, skipped, total_tokens, parse_errors = segment_repository(root)

            self.assertEqual(total_files, 1)
            self.assertGreaterEqual(skipped, 1)
            self.assertGreater(total_tokens, 0)
            self.assertEqual(parse_errors, [])
            ids = {s.id for s in segs}
            self.assertIn("service.py::greet", ids)
            self.assertIn("service.py::Box.open", ids)

    def test_preserves_syntax_error_and_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "broken.py").write_text("def oops(:\n    pass\n", encoding="utf-8")
            segs, _, _, _, parse_errors = segment_repository(root)

            self.assertEqual(len(parse_errors), 1)
            self.assertEqual(segs[0].name, "<syntax_error>")

        masked = redact_secrets('API_KEY = "sk-proj-1234567890abcdef12345"')
        self.assertNotIn("sk-proj-1234567890abcdef12345", masked)
        self.assertIn("[REDACTED]", masked)


if __name__ == "__main__":
    unittest.main()
