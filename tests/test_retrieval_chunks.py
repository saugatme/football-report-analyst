import copy
import json
import tempfile
import unittest
from pathlib import Path

from football_report_analyst.retrieval import build_chunks, chunk_document


def document():
    source = "PMSR-M33-GER-V-CIV.pdf"

    def row(team="Germany", page=3, **values):
        return {
            "source": source, "page": page, "team": team,
            "match_id": 33, "match_date": "2026-06-20", "group": "E", "stage": "group_stage",
            **values,
        }

    def player(page, **values):
        return row(page=page, player="Deniz UNDAV", shirt_number=26, **values)

    return {
        "source": source,
        "match_metadata": {
            "source": source, "page": 1, "match_id": 33,
            "date": "2026-06-20", "group": "E", "stage": "group_stage",
            "left_team": "Germany", "right_team": "Côte d'Ivoire",
            "left_score": 2, "right_score": 1, "venue": "Toronto Stadium",
            "kickoff_local_time": "16:00",
        },
        "team_summary_records": [row(xg=2.47, goals=2), row("Côte d'Ivoire", xg=1.27, goals=1)],
        "team_summary_units": {"xg": "expected goals", "goals": "count"},
        "records": [player(42, passes_attempted=7, passes_completed=7, goals=2)],
        "physical_records": [player(50, total_distance_m=12345.67, top_speed_kmh=30.3)],
        "physical_units": {"total_distance_m": "m", "top_speed_kmh": "km/h"},
        "offer_records": [player(43, total_offers=6, offers_received=5)],
        "defensive_records": [player(47, tackles_made=0, tackles_won=0)],
        "lineup_records": [
            player(2, position="FW", lineup_status="bench", has_performance_record=True),
            row(page=2, player="Oliver BAUMANN", shirt_number=12, position="GK",
                lineup_status="bench", has_performance_record=False),
        ],
        "phase_records": [
            row(page=4, possession_state="out_of_possession", phase="low_block", label="Low Block", value=15, unit="%"),
            row("Côte d'Ivoire", page=4, possession_state="out_of_possession", phase="low_block", label="Low Block", value=33, unit="%"),
        ],
        "possession_in_contest": {
            "source": source, "page": 3, "match_id": 33,
            "match_date": "2026-06-20", "group": "E", "stage": "group_stage", "value": 9.3, "unit": "%",
        },
        "validation": [{"status": "PASS", "note": "validation_is_not_retrieval_evidence"}],
    }


class RetrievalChunkTests(unittest.TestCase):
    def test_one_chunk_per_record_and_no_validation_text(self):
        chunks = chunk_document(document())
        records = [c for c in chunks if c["metadata"]["record_type"] != "table"]
        self.assertEqual(len(records), 12)
        self.assertEqual(len({c["chunk_id"] for c in chunks}), len(chunks))
        self.assertTrue(all("validation_is_not_retrieval_evidence" not in c["text"] for c in chunks))

    def test_each_table_is_also_one_whole_chunk(self):
        tables = {(c["metadata"]["table_type"], c["metadata"].get("team")): c
                  for c in chunk_document(document()) if c["metadata"]["record_type"] == "table"}
        # 4 player tables + lineup for Germany (the fixture's only player team), plus the
        # two-team summary and phases tables.
        self.assertEqual(len(tables), 7)
        physical = tables[("physical_records", "Germany")]
        self.assertIn("Total distance (m)", physical["text"])
        self.assertIn("Deniz UNDAV (26) | 12345.67 | 30.3", physical["text"])
        self.assertEqual((physical["metadata"]["players"], physical["metadata"]["page"]), (["Deniz UNDAV"], 50))
        self.assertEqual(physical["units"], {})
        summary = tables[("team_summary_records", None)]
        self.assertIn("Statistic | Germany | Côte d'Ivoire", summary["text"])
        self.assertIn("Expected goals (xG) | 2.47 | 1.27", summary["text"])
        self.assertIn("In-contest possession (not assigned to either team): 9.3%", summary["text"])
        self.assertIn("Out of possession: Low Block (%) | 15 | 33", tables[("phase_records", None)]["text"])

    def test_match_result_is_stated_in_words(self):
        cover = next(c for c in chunk_document(document()) if c["metadata"]["record_type"] == "match_metadata")
        self.assertIn("Result: Germany won 2-1 against Côte d'Ivoire; winner: Germany.", cover["text"])
        draw = document()
        draw["match_metadata"]["right_score"] = 2
        cover = next(c for c in chunk_document(draw) if c["metadata"]["record_type"] == "match_metadata")
        self.assertIn("Result: Germany and Côte d'Ivoire drew 2-2; neither team won.", cover["text"])

    def test_context_and_citation_are_preserved(self):
        chunk = next(c for c in chunk_document(document()) if c["metadata"]["record_type"] == "physical_records")
        metadata = chunk["metadata"]
        self.assertEqual((metadata["match_id"], metadata["match_date"], metadata["group"]), (33, "2026-06-20", "E"))
        self.assertEqual((metadata["team"], metadata["opponent"]), ("Germany", "Côte d'Ivoire"))
        self.assertEqual((metadata["player"], metadata["shirt_number"], metadata["page"]), ("Deniz UNDAV", 26, 50))
        self.assertIn("Source: PMSR-M33-GER-V-CIV.pdf, page 50.", chunk["text"])

    def test_precision_units_and_structured_values_are_preserved(self):
        chunk = next(c for c in chunk_document(document()) if c["metadata"]["record_type"] == "physical_records")
        self.assertIn("Total distance: 12345.67 m.", chunk["text"])
        self.assertEqual(chunk["data"]["total_distance_m"], 12345.67)
        self.assertEqual(chunk["units"]["top_speed_kmh"], "km/h")

    def test_zero_and_false_values_are_not_dropped(self):
        chunks = chunk_document(document())
        defense = next(c for c in chunks if c["metadata"]["record_type"] == "defensive_records")
        self.assertIn("Tackles won: 0 count.", defense["text"])
        bench = next(c for c in chunks if c["metadata"].get("player") == "Oliver BAUMANN")
        self.assertIn("Present in performance table: no.", bench["text"])
        self.assertIn("Position: goalkeeper (GK).", bench["text"])
        self.assertFalse(bench["data"]["has_performance_record"])

    def test_in_contest_is_not_assigned_to_a_team(self):
        chunk = next(c for c in chunk_document(document()) if c["metadata"]["record_type"] == "possession_in_contest")
        self.assertNotIn("team", chunk["metadata"])
        self.assertIn("In-contest possession: 9.3%.", chunk["text"])

    def test_duplicate_record_identity_is_rejected(self):
        data = document()
        data["records"].append(copy.deepcopy(data["records"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate record"):
            chunk_document(data)

    def test_invalid_page_citations_are_rejected(self):
        for value in (None, 0, False):
            with self.subTest(page=value):
                data = document()
                data["physical_records"][0]["page"] = value
                with self.assertRaisesRegex(ValueError, "page citation"):
                    chunk_document(data)

    def test_inconsistent_source_and_match_context_are_rejected(self):
        for field, value in (("source", "other.pdf"), ("match_id", 99), ("team", "Ecuador")):
            with self.subTest(field=field):
                data = document()
                data["records"][0][field] = value
                with self.assertRaises(ValueError):
                    chunk_document(data)

    def test_source_data_is_not_mutated(self):
        data = document()
        original = copy.deepcopy(data)
        chunks = chunk_document(data)
        self.assertEqual(data, original)
        chunks[0]["data"]["venue"] = "Changed"
        self.assertEqual(data, original)

    def test_ids_are_stable_across_runs_and_value_updates(self):
        data = document()
        before = chunk_document(data)
        self.assertEqual(before, chunk_document(data))
        data["physical_records"][0]["total_distance_m"] = 12345.68
        after = chunk_document(data)
        self.assertEqual([c["chunk_id"] for c in before], [c["chunk_id"] for c in after])
        self.assertNotEqual(before, after)

    def test_jsonl_round_trip(self):
        with tempfile.TemporaryDirectory(prefix="football-chunks-") as temporary:
            root = Path(temporary)
            (root / "example_extraction.json").write_text(json.dumps(document(), ensure_ascii=False), encoding="utf-8")
            output = build_chunks(root, root / "chunks.jsonl")
            chunks = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(chunks), 19)  # 12 record chunks + 7 table chunks
            self.assertTrue(any("Côte d'Ivoire" in c["text"] for c in chunks))

    def test_empty_or_invalid_input_preserves_existing_corpus(self):
        with tempfile.TemporaryDirectory(prefix="football-chunks-") as temporary:
            root = Path(temporary)
            output = root / "chunks.jsonl"
            output.write_text("existing corpus", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_chunks(root, output)
            data = document()
            data["records"][0].pop("page")
            (root / "example_extraction.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                build_chunks(root, output)
            self.assertEqual(output.read_text(encoding="utf-8"), "existing corpus")

    def test_failed_validation_is_not_indexed(self):
        with tempfile.TemporaryDirectory(prefix="football-chunks-") as temporary:
            root = Path(temporary)
            data = document()
            data["validation"][0]["status"] = "MISMATCH"
            (root / "example_extraction.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "incomplete validation"):
                build_chunks(root, root / "chunks.jsonl")

    def test_input_report_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory(prefix="football-chunks-") as temporary:
            root = Path(temporary)
            source = root / "example_extraction.json"
            contents = json.dumps(document())
            source.write_text(contents, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "overwrite an input"):
                build_chunks(root, source)
            self.assertEqual(source.read_text(encoding="utf-8"), contents)


if __name__ == "__main__":
    unittest.main()
