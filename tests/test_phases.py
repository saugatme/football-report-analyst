import copy
import unittest

from football_report_analyst.extraction.tables import extract_phases_of_play
from football_report_analyst.extraction.validation import validate_phases


PHASE_TEXT = """20 June 2026 - Toronto Stadium - 16:00
Germany                  Phases of Play                 Côte d'Ivoire
IN POSSESSION
32% Build Up Unopposed 34%
17% Build Up Opposed 17%
23% Progression 12%
23% Final Third 15%
1% Long Ball 5%
11% Attacking Transition 16%
1% Counter Attack 3%
5% Set Piece 4%
OUT OF POSSESSION
9% High Press 2%
5% Mid Press 4%
1% Low Press 1%
6% High Block 4%
18% Mid Block 21%
15% Low Block 33%
9% Recovery 5%
16% Defensive Transition 11%
11% Counter-press 9%
"""


def parse(text=PHASE_TEXT, left="Germany", right="Côte d'Ivoire"):
    return extract_phases_of_play(
        {"source": "example.pdf", "page": 4, "text": text}, left, right,
    )


class PhasesTests(unittest.TestCase):
    def test_extracts_all_categories_with_correct_teams_and_citations(self):
        records = parse()
        self.assertEqual(len(records), 34)
        germany_build_up = next(r for r in records if r["team"] == "Germany" and r["phase"] == "build_up_unopposed")
        civ_low_block = next(r for r in records if r["team"] == "Côte d'Ivoire" and r["phase"] == "low_block")
        self.assertEqual(germany_build_up["value"], 32)
        self.assertEqual(civ_low_block["value"], 33)
        self.assertEqual(civ_low_block["possession_state"], "out_of_possession")
        self.assertEqual((civ_low_block["source"], civ_low_block["page"], civ_low_block["unit"]), ("example.pdf", 4, "%"))
        checks = validate_phases(records)
        self.assertEqual(len(checks), 36)
        self.assertTrue(all(c["status"] == "PASS" for c in checks))

    def test_section_percentages_are_not_required_to_sum_to_100(self):
        records = parse()
        total = sum(r["value"] for r in records if r["team"] == "Germany" and r["possession_state"] == "in_possession")
        self.assertEqual(total, 113)
        self.assertTrue(all(c["status"] == "PASS" for c in validate_phases(records)))

    def test_zero_percentages_are_preserved(self):
        records = parse(PHASE_TEXT.replace("1% Counter Attack 3%", "0% Counter Attack 3%"))
        record = next(r for r in records if r["team"] == "Germany" and r["phase"] == "counter_attack")
        self.assertEqual(record["value"], 0)

    def test_reversed_team_configuration_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "configured order"):
            parse(left="Côte d'Ivoire", right="Germany")

    def test_missing_phase_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing phases"):
            parse(PHASE_TEXT.replace("1% Long Ball 5%\n", ""))

    def test_duplicate_phase_is_rejected(self):
        row = "32% Build Up Unopposed 34%\n"
        with self.assertRaisesRegex(ValueError, "duplicate phase"):
            parse(PHASE_TEXT.replace(row, row + row))

    def test_unknown_phase_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown phase"):
            parse(PHASE_TEXT.replace("Long Ball", "Unknown Phase"))

    def test_out_of_range_percentage_fails_validation(self):
        records = parse(PHASE_TEXT.replace("32% Build Up", "132% Build Up"))
        self.assertTrue(any(c["status"] == "MISMATCH" for c in validate_phases(records)))

    def test_validation_catches_missing_or_duplicated_categories(self):
        records = parse()
        for modified in (records[1:], records + [copy.deepcopy(records[0])]):
            with self.subTest(count=len(modified)):
                checks = validate_phases(modified)
                self.assertTrue(any(c["statistic"] == "phase_category_coverage" and c["status"] == "MISMATCH" for c in checks))

    def test_mixed_source_records_are_rejected(self):
        records = parse()
        records[0]["source"] = "other.pdf"
        with self.assertRaisesRegex(ValueError, "same source page"):
            validate_phases(records)


if __name__ == "__main__":
    unittest.main()
