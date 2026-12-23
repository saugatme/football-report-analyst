import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from football_report_analyst.extraction.reader import classify_page, write_page_inventory


def page(text, player_header=False):
    return {
        "text": text, "source": "example.pdf", "page": 3,
        "words": [(0, 0, 1, 1, "Player", 0, 0, 0)] if player_header else [],
    }


class PageInventoryTests(unittest.TestCase):
    def test_supported_families_and_pdf_heading_alias(self):
        cases = (
            ("Match Summary - Key Statistics", "team_summary", False),
            ("Germany Phases of Play Ecuador", "phases_of_play", False),
            ("In Possession - Distributions", "player_distributions", True),
            ("In Possession - Ofers & Receptions", "player_offers", True),
            ("Physical Data", "player_physical", True),
            ("Out of Possession", "player_defensive", True),
        )
        for heading, family, has_player in cases:
            with self.subTest(family=family):
                self.assertEqual(classify_page(page(heading, has_player)), (family, "parser_available"))

    def test_empty_pages_and_section_dividers_are_not_missing_parsers(self):
        self.assertEqual(classify_page(page(" \n ")), ("blank", "not_applicable"))
        self.assertEqual(classify_page(page("OUT OF POSSESSION\nGermany v Ecuador")),
                         ("section_divider", "not_applicable"))
        self.assertEqual(classify_page(page("INDIVIDUAL DATA\nPHYSICAL")),
                         ("section_divider", "not_applicable"))

    def test_supported_heading_requires_player_header(self):
        self.assertNotEqual(classify_page(page("Date\nPhysical Data"))[1], "parser_available")

    def test_lineups_leave_diagram_content_partially_supported(self):
        self.assertEqual(classify_page(page("Date\nMatch Summary - Teams")),
                         ("team_lineups", "partial_parser_available"))

    def test_body_mentions_do_not_create_false_support(self):
        text = "Unknown title\nline two\nline three\nline four\nMatch Summary - Key Statistics"
        self.assertEqual(classify_page(page(text)), ("unclassified", "not_implemented"))

    def test_known_unimplemented_families(self):
        self.assertEqual(classify_page(page("Date\nPassing Networks")),
                         ("passing_networks", "not_implemented"))
        self.assertEqual(classify_page(page("POST MATCH SUMMARY REPORT")),
                         ("match_cover", "parser_available"))

    def test_csv_quotes_previews_and_preserves_citations(self):
        sample = page("Date, venue\nPhysical Data\nCôte d'Ivoire", True)
        with tempfile.TemporaryDirectory(prefix="football-inventory-") as temporary:
            output = Path(temporary) / "inventory.csv"
            with patch("football_report_analyst.extraction.reader.read_pdf", return_value=[sample]):
                write_page_inventory(["example.pdf"], output)
            with output.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source"], "example.pdf")
            self.assertEqual(rows[0]["page"], "3")
            self.assertIn("Date, venue", rows[0]["preview"])
            self.assertIn("Côte d'Ivoire", rows[0]["preview"])

    def test_empty_input_does_not_replace_existing_inventory(self):
        with tempfile.TemporaryDirectory(prefix="football-inventory-") as temporary:
            output = Path(temporary) / "inventory.csv"
            output.write_text("existing inventory", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "No report PDFs"):
                write_page_inventory([], output)
            self.assertEqual(output.read_text(encoding="utf-8"), "existing inventory")


if __name__ == "__main__":
    unittest.main()
