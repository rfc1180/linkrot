"""Unit tests for linkrot (100% offline with mock fetcher)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Optional, Tuple

from linkrot.cli import main
from linkrot.core import check_paths, extract_links


def mock_fetcher(url: str, timeout: float) -> Tuple[bool, Optional[int], str]:
    if "ok.test" in url:
        return True, 200, "HTTP 200"
    if "gone.test" in url:
        return False, 404, "HTTP 404"
    return False, None, "Connection refused"


class TestLinkRot(unittest.TestCase):
    def test_extract_ignores_code_blocks_anchors_and_example_hosts(self) -> None:
        md = """
# Title

See [Local](guide.md#intro) and [Anchor](#section).
Also [Localhost](http://localhost:8000/api) and [Example](https://example.com/demo).
Bare link: https://ok.test/docs.

```markdown
[Ignored](https://gone.test/in-code-fence)
```

Inline `[ignored](https://gone.test/inline)` text.
"""
        links, ignored = extract_links(md, "README.md")
        targets = [l.target for l in links]
        self.assertEqual(targets, ["guide.md#intro", "https://ok.test/docs"])
        self.assertGreaterEqual(ignored, 3)

    def test_local_and_http_validation_with_mock_fetcher(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "docs" / "real.md").write_text("# Real\n", encoding="utf-8")
            readme = root / "README.md"
            readme.write_text(
                "\n".join(
                    [
                        "[Good Local](docs/real.md#top)",
                        "[Missing Local](docs/missing.md)",
                        "[Good HTTP](https://ok.test/page)",
                        "[Broken HTTP](https://gone.test/dead)",
                    ]
                ),
                encoding="utf-8",
            )

            report = check_paths([root], fetcher=mock_fetcher)
            self.assertEqual(report.files_scanned, 2)
            self.assertEqual(report.ok_count, 2)
            self.assertEqual(len(report.broken), 2)
            broken_targets = sorted(r.target for r in report.broken)
            self.assertEqual(broken_targets, ["docs/missing.md", "https://gone.test/dead"])

    def test_offline_mode_skips_http_and_checks_local(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "valid.md").write_text("# Valid\n", encoding="utf-8")
            (root / "README.md").write_text(
                "[Local](valid.md)\n[Remote](https://gone.test/ignored-offline)\n",
                encoding="utf-8",
            )
            report = check_paths([root], offline=True, fetcher=mock_fetcher)
            self.assertEqual(report.ok_count, 1)
            self.assertEqual(len(report.broken), 0)

    def test_cli_json_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "README.md"
            doc.write_text("[Dead](https://gone.test/404)\n", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main([str(doc), "--json"], fetcher=mock_fetcher)
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["broken"], 1)
            self.assertEqual(payload["broken_links"][0]["status"], 404)

            # Ignoring the broken URL yields exit code 0
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main([str(doc), "--ignore-url", "*gone.test*"], fetcher=mock_fetcher)
            self.assertEqual(rc2, 0)


if __name__ == "__main__":
    unittest.main()
