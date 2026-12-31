import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from football_report_analyst.extraction.evidence import capture_pages
from football_report_analyst.retrieval import chunk_document
from test_retrieval_chunks import document


class PageEvidenceTests(unittest.TestCase):
    def test_capture_preserves_all_pages_and_reuses_cache(self):
        with tempfile.TemporaryDirectory(prefix="football-evidence-") as temporary:
            root = Path(temporary)
            source = root / "example.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((50, 50), "Evidence page with a numeric label 12.5")
                pdf.new_page()
                pdf.save(source)
            records = capture_pages(source, root / "output", scale=1)
            self.assertEqual([r["page"] for r in records], [1, 2])
            self.assertIn("12.5", records[0]["text"])
            self.assertTrue(records[0]["words"])
            self.assertTrue(records[0]["text_blocks"])
            self.assertTrue(all((root / "output" / r["image_path"]).is_file() for r in records))
            with patch("football_report_analyst.extraction.evidence.pymupdf.open", side_effect=AssertionError("cache should avoid re-opening PDF")):
                self.assertEqual(capture_pages(source, root / "output", scale=1), records)

    def test_page_and_layout_chunks_are_marked_unverified(self):
        data = document()
        data["page_records"] = [{
            "source": data["source"], "page": 12, "search_eligible": True,
            "page_type": "passing_networks", "structured_support": "not_implemented",
            "text": "Passing networks: this layout needs its page image.",
            "image_path": "page_assets/example/page_012.png",
            "detected_tables": [{"table_id": 0, "bbox": [0, 0, 100, 100],
                                 "header": ["Player", "Passes"], "rows": [["Example PLAYER", "7"]]}],
        }]
        chunks = chunk_document(data)
        evidence = [c for c in chunks if c["metadata"]["record_type"] in {"page_text", "layout_table"}]
        self.assertEqual(len(evidence), 2)
        self.assertTrue(all(c["metadata"]["requires_visual_verification"] for c in evidence))
        self.assertTrue(all(c["metadata"]["page"] == 12 and not c["units"] for c in evidence))
        self.assertIn("Example PLAYER | 7", evidence[1]["text"])

    def test_long_pages_are_split_without_crossing_citations(self):
        data = document()
        data["page_records"] = [{
            "source": data["source"], "page": 29, "search_eligible": True,
            "page_type": "defensive_pressure", "structured_support": "not_implemented",
            "text": " ".join(f"word{i}" for i in range(800)),
            "image_path": "page_assets/example/page_029.png", "detected_tables": [],
        }]
        evidence = [c for c in chunk_document(data) if c["metadata"]["record_type"] == "page_text"]
        self.assertEqual(len(evidence), 3)
        self.assertTrue(all(c["metadata"]["page"] == 29 for c in evidence))
        self.assertIn("word310", evidence[0]["text"])
        self.assertIn("word310", evidence[1]["text"])

    def test_blank_and_divider_pages_are_not_indexed(self):
        data = document()
        data["page_records"] = [{"search_eligible": False, "page": 52, "image_path": "page_assets/example/page_052.png"}]
        chunks = chunk_document(data)
        self.assertFalse(any(c["metadata"]["record_type"] in {"page_text", "layout_table"} for c in chunks))
        self.assertFalse(any(c["metadata"]["page"] == 52 for c in chunks))


if __name__ == "__main__":
    unittest.main()
