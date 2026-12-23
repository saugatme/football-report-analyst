"""Summary-parser checks use a small fixture, without requiring local PDFs."""
import copy
import unittest

from football_report_analyst.extraction.tables import extract_team_summary
from football_report_analyst.extraction.validation import validate_team_summary


SUMMARY_TEXT = """Match Summary - Key Statistics
Germany                       Côte d'Ivoire
2                 1
Possession
Total 49.5% 9.3% 41.2% Total
2 Goals 1
2.47 xG (Expected Goals) 1.27
16 (7) Attempts at Goal (On Target) 9 (2)
634 (578) Total Passes (Complete) 449 (387)
91 % Pass Completion % 86 %
133 Completed Line Breaks 92
13 Defensive Line Breaks 9
215 Receptions in the Final Third 92
20 Crosses 12
28 Ball Progressions 50
293 (59) Defensive Pressures Applied (Direct Pressures) 316 (57)
47 Forced Turnovers 43
69 Second Balls 60
125.8 km Total Distance Covered 113.1 km
7.6 km Zone 4 – Low Speed Sprinting: 20-25 km/h 5.3 km
"""


def parse(text=SUMMARY_TEXT):
    return extract_team_summary(
        {"source": "example.pdf", "page": 3, "text": text},
        "Germany", "Côte d'Ivoire",
    )


class TeamSummaryTests(unittest.TestCase):
    def test_pairings_units_and_in_contest(self):
        summary = parse()
        left, right = summary["records"]
        self.assertEqual((left["xg"], right["xg"]), (2.47, 1.27))
        self.assertEqual((left["attempts_at_goal"], left["attempts_on_target"]), (16, 7))
        self.assertEqual((right["passes_attempted"], right["passes_completed"]), (449, 387))
        self.assertEqual(left["total_distance_m"], 125800)
        self.assertEqual(right["zone_4_distance_m"], 5300)
        self.assertEqual((left["possession_pct"], right["possession_pct"]), (49.5, 41.2))
        self.assertEqual(summary["in_contest"]["value"], 9.3)
        self.assertEqual(summary["units"]["total_distance_m"], "m")
        self.assertEqual(left["page"], 3)
        checks = validate_team_summary(summary)
        self.assertEqual(len(checks), 13)
        self.assertTrue(all(c["status"] == "PASS" for c in checks))

    def test_zero_goals_are_preserved(self):
        records = parse(SUMMARY_TEXT.replace("2 Goals 1", "0 Goals 0"))["records"]
        self.assertEqual([r["goals"] for r in records], [0, 0])

    def test_missing_required_row_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "xG"):
            parse(SUMMARY_TEXT.replace("xG (Expected Goals)", "Unknown Metric"))

    def test_duplicate_row_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 2"):
            parse(SUMMARY_TEXT + "2 Goals 1\n")

    def test_shots_on_target_cannot_exceed_attempts(self):
        summary = parse()
        summary["records"][0]["attempts_on_target"] = 17
        checks = validate_team_summary(summary)
        self.assertTrue(any(c["statistic"] == "team_summary_shots_on_target"
                            and c["status"] == "MISMATCH" for c in checks))

    def test_possession_rounding_and_mismatch(self):
        summary = parse()
        summary["records"][0]["possession_pct"] = 49.6
        self.assertEqual(validate_team_summary(summary)[-1]["status"], "PASS")
        summary["records"][0]["possession_pct"] = 49.8
        self.assertEqual(validate_team_summary(summary)[-1]["status"], "MISMATCH")

    def test_incorrect_pass_rate_is_detected(self):
        summary = parse()
        summary["records"][0]["pass_completion_pct"] = 92
        checks = validate_team_summary(summary)
        self.assertTrue(any(c["statistic"] == "team_summary_pass_completion_rate"
                            and c["status"] == "MISMATCH" for c in checks))

    def test_zero_passes_do_not_divide_by_zero(self):
        summary = parse()
        summary["records"][0].update(
            passes_attempted=0, passes_completed=0, pass_completion_pct=0,
        )
        self.assertTrue(all(c["status"] == "PASS" for c in validate_team_summary(summary)))

    def test_mixed_source_records_are_rejected(self):
        summary = copy.deepcopy(parse())
        summary["records"][1]["source"] = "other.pdf"
        with self.assertRaisesRegex(ValueError, "same source page"):
            validate_team_summary(summary)


if __name__ == "__main__":
    unittest.main()
