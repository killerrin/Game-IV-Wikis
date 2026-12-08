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

    def test_renamed_titles_resolve_without_standalone_pages(self):
        self.page("index.md")
        for alias in ("1029", "512", "607", "608"):
            self.assertFalse((OUTPUT / f"docs/eotiv/pages/{alias}.md").exists())
        report = json.loads((OUTPUT / "report.json").read_text(encoding="utf-8"))
        expected = {1029: 3, 512: 72, 607: 578, 608: 578}
        aliases = {entry["id"]: entry["destination"]["id"] for entry in report["omitted_aliases"]
                   if entry["wiki"] == "eotiv" and entry["id"] in expected}
        self.assertEqual(aliases, expected)

    def test_reviewed_edolas_links_use_existing_articles_and_sections(self):
        markup = self.page("eotiv/pages/229.md")
        self.assertIn("[BDW](30.md#History)", markup)
        self.assertIn("[ADW](30.md#History)", markup)
        markup = self.page("eotiv/pages/30.md")
        self.assertIn("[Air Trecks](78.md)", markup)
        self.assertIn("[Galactic Threats](88.md)", markup)

    def test_reviewed_section_links_target_existing_content(self):
        self.assertIn('id="Mana"', self.page("eotiv/pages/107.md"))
        self.assertIn('id="Personal_AI"', self.page("eotiv/pages/170.md"))
        self.assertIn(
            "[Great Human War](856.md#The_Great_Human_War)",
            self.page("eotiv/pages/759.md"),
        )
        report = json.loads((OUTPUT / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [entry["target"] for entry in report["issues"]["unresolved_section"]],
            ["Galactic Network#Private Network"],
        )

    def test_discussions_are_linked_from_their_subjects(self):
        self.assertIn("[Discussion](476.md)", self.page("eotiv/pages/274.md"))
        self.assertIn("[Article](274.md)", self.page("eotiv/pages/476.md"))
        self.assertIn("small retcon", self.page("eotiv/pages/476.md"))
        self.assertIn("[File](795.md)", self.page("eotiv/pages/798.md"))

    def test_public_discussions_omit_contact_details_and_empty_pages(self):
        markup = self.page("eotiv/pages/431.md")
        self.assertIn("July 2013 Outage", markup)
        self.assertIn("[contact detail removed]", markup)
        self.assertFalse("add me on skype" in markup.lower())
        self.assertFalse((OUTPUT / "docs/eotiv/pages/430.md").exists())
        self.assertFalse((OUTPUT / "docs/eotiv/pages/513.md").exists())

    def test_preview_omits_review_namespaces_and_inventories_them(self):
        self.page("index.md")
        report = json.loads((OUTPUT / "report.json").read_text(encoding="utf-8"))
        self.assertFalse((OUTPUT / "docs/eotiv/pages/2.md").exists())
        self.assertTrue(any(
            page["wiki"] == "eotiv" and page["id"] == 2
            for page in report["review_pages"]
        ))

    def test_wiki_indexes_link_to_their_available_sections(self):
        eotiv = self.page("eotiv/index.md")
        self.assertIn('[Archived main page](pages/1.md)', eotiv)
        for heading in ("Articles", "Categories", "Files", "Help", "Discussions"):
            self.assertIn(f"[{heading}](#{heading.lower()})", eotiv)
            self.assertIn(f"## {heading} {{#{heading.lower()}}}", eotiv)
        self.assertIn("(pages/476.md)", eotiv)
        self.assertNotIn("[Discussions](#discussions)", self.page("fotv/index.md"))

    def test_file_usage_lists_articles_that_embed_the_upload(self):
        flag = self.page("eotiv/pages/269.md")
        self.assertIn("## Used in articles\n\n- [Unanian Empire (U.E)](3.md)", flag)
        gallery_image = self.page("eotiv/pages/150.md")
        self.assertIn("## Used in articles\n\n- [Greatsword Battle Tank](142.md)", gallery_image)
        self.assertIn(
            "## Used in articles\n\nNo archived articles embed this file.",
            self.page("eotiv/pages/877.md"),
        )

    def test_related_links_include_articles_categories_and_cross_wiki_sources(self):
        heading = "## Related {#archive-related}"
        council = self.page("eotiv/pages/878.md").split(heading, 1)
        self.assertEqual(len(council), 2)
        self.assertEqual(council[1].count("[Unanian Empire (U.E)](3.md)"), 1)
        category = self.page("eotiv/pages/88.md").split(heading, 1)
        self.assertEqual(len(category), 2)
        self.assertIn("[The Kingdom of Edolas (T.K.O.E)](30.md)", category[1])
        main_page = self.page("eotiv/pages/1.md").split(heading, 1)
        self.assertEqual(len(main_page), 2)
        self.assertIn("[Wiki Hub — Main Page](../../home/pages/1.md)", main_page[1])
        self.assertNotIn(heading, self.page("eotiv/pages/269.md"))


if __name__ == "__main__":
    unittest.main()
