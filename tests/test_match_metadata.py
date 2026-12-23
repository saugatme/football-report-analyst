import unittest

from football_report_analyst.extraction.reader import extract_match_metadata
from football_report_analyst.extraction.validation import validate_match_metadata


COVER_TEXT = """Germany 2 - 1 Côte d'Ivoire
Group E - Match 33
20 June 2026
16:00 Kick Of
Toronto Stadium
POST MATCH SUMMARY REPORT
"""


def parse(text=COVER_TEXT):
    return extract_match_metadata({"text": text, "source": "example.pdf", "page": 1})


def summary():
    return [
        {"team": "Germany", "goals": 2, "source": "example.pdf", "page": 3},
        {"team": "Côte d'Ivoire", "goals": 1, "source": "example.pdf", "page": 3},
    ]


class MatchMetadataTests(unittest.TestCase):
    def test_extracts_match_identity_local_time_and_citation(self):
        metadata = parse()
        self.assertEqual(metadata["match_id"], 33)
        self.assertEqual(metadata["group"], "E")
        self.assertEqual(metadata["stage"], "group_stage")
        self.assertEqual(metadata["date"], "2026-06-20")
        self.assertEqual(metadata["kickoff_local_time"], "16:00")
        self.assertEqual(metadata["venue"], "Toronto Stadium")
        self.assertEqual((metadata["left_score"], metadata["right_score"]), (2, 1))
        self.assertEqual((metadata["source"], metadata["page"]), ("example.pdf", 1))
        self.assertNotIn("timezone", metadata)
        checks = validate_match_metadata(metadata, summary())
        self.assertEqual(len(checks), 4)
        self.assertTrue(all(c["status"] == "PASS" for c in checks))

    def test_retains_zero_zero_score(self):
        metadata = parse(COVER_TEXT.replace("Germany 2 - 1", "Germany 0 - 0"))
        self.assertEqual((metadata["left_score"], metadata["right_score"]), (0, 0))

    def test_handles_font_ligature_and_full_kickoff_label(self):
        for label in ("Kick Off", "Kick Oﬀ"):
            with self.subTest(label=label):
                self.assertEqual(parse(COVER_TEXT.replace("Kick Of", label))["kickoff_local_time"], "16:00")

    def test_wrapped_venue_is_preserved(self):
        text = COVER_TEXT.replace("Toronto Stadium", "New York/New Jersey\nStadium")
        self.assertEqual(parse(text)["venue"], "New York/New Jersey Stadium")

    def test_missing_venue_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing venue"):
            parse(COVER_TEXT.replace("Toronto Stadium\n", ""))

    def test_invalid_calendar_date_is_rejected(self):
        with self.assertRaises(ValueError):
            parse(COVER_TEXT.replace("20 June", "31 June"))

    def test_invalid_clock_time_is_rejected(self):
        with self.assertRaises(ValueError):
            parse(COVER_TEXT.replace("16:00", "24:00"))

    def test_duplicate_match_line_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 2"):
            parse(COVER_TEXT + "Group E - Match 34\n")

    def test_wrong_team_and_score_are_detected(self):
        records = summary()
        records[0].update(team="Ecuador", goals=7)
        checks = validate_match_metadata(parse(), records)
        failed = [c["statistic"] for c in checks if c["status"] == "MISMATCH"]
        self.assertEqual(failed, ["match_cover_team_identity", "match_cover_score"])

    def test_typographic_apostrophe_matches_configured_team_name(self):
        metadata = parse(COVER_TEXT.replace("d'Ivoire", "d’Ivoire"))
        self.assertTrue(all(c["status"] == "PASS" for c in validate_match_metadata(metadata, summary())))

    def test_mixed_source_records_are_rejected(self):
        records = summary()
        records[0]["source"] = "other.pdf"
        with self.assertRaisesRegex(ValueError, "same PDF"):
            validate_match_metadata(parse(), records)


if __name__ == "__main__":
    unittest.main()
