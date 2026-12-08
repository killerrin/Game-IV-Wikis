import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".wiki-preview"


class ArchiveConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = subprocess.run(
            [sys.executable, str(ROOT / "convert_wikis.py")],
            cwd=ROOT, capture_output=True, text=True,
        )

    def page(self, name):
        self.assertEqual(self.result.returncode, 0, self.result.stderr)
        return (OUTPUT / "docs" / name).read_text(encoding="utf-8")

    def test_home_table_links_to_local_wikis(self):
        markup = self.page("home/pages/1.md")
        self.assertIn("<table", markup)
        self.assertIn("../../eotiv/pages/1.md", markup)
        self.assertIn("../../fotv/pages/1.md", markup)
        self.assertIn("{ width=\"250\" }](http://www.killerrin.com)", markup)

    def test_infobox_preserves_nested_links_and_upload(self):
        markup = self.page("eotiv/pages/3.md")
        self.assertIn("Head of Government", markup)
        self.assertIn("UnaniFlag.png", markup)
        self.assertIn("#Unani_Humans", markup)

    def test_redirect_retains_a_local_destination(self):
        markup = self.page("eotiv/pages/1029.md")
        self.assertIn("[Unanian Empire (U.E)](3.md)", markup)

    def test_preview_omits_review_namespaces_and_inventories_them(self):
        self.page("index.md")
        report = json.loads((OUTPUT / "report.json").read_text(encoding="utf-8"))
        self.assertFalse((OUTPUT / "docs/eotiv/pages/2.md").exists())
        self.assertTrue(any(
            page["wiki"] == "eotiv" and page["id"] == 2
            for page in report["review_pages"]
        ))


if __name__ == "__main__":
    unittest.main()
