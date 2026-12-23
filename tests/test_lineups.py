import copy
import unittest

from football_report_analyst.extraction.tables import extract_lineups
from football_report_analyst.extraction.validation import validate_lineups


def lineup_page():
    words = []

    def word(text, x, y, width=None):
        words.append((x, y, x + (width or len(text) * 4.5), y + 9, text, 0, 0, 0))

    word("Teams", 215, 32, 75)
    word("Germany", 60, 71.8)
    word("Côte", 800, 71.81)
    word("d'Ivoire", 838, 71.66)
    for side in ("left", "right"):
        header_x = 33 if side == "left" else 870
        word("STARTING", header_x, 118)
        word("SUBSTITUTES", header_x, 292)
        for shirt in list(range(1, 12)) + [20, 26]:
            y = 133 + (shirt - 1) * 13.5 if shirt <= 11 else (308 if shirt == 20 else 321)
            position = "GK" if shirt == 1 else "MF"
            name = "Starter PLAYER"
            if side == "left":
                if shirt == 1:
                    name = "Manuel NEUER"
                elif shirt == 20:
                    name = "Nadiem AMIRI"
                elif shirt == 26:
                    name = "Deniz UNDAV"
                    position = "FW"
                if shirt == 20:
                    word("20MF", 52, y, 31)
                else:
                    word(str(shirt), 52, y)
                    word(position, 69, y, 14)
                x = 90
            else:
                if shirt == 1:
                    name = "Yahia FOFANA"
                elif shirt == 20:
                    name = "Jean Michael SERI"
                    word("75'", 740, y)
                elif shirt == 26:
                    name = "Christ Inao OULAI"
                if shirt == 26:
                    word("MF26", 882, y, 40)
                else:
                    word(position, 882, y, 14)
                    word(str(shirt), 913, y)
                x = 780
            for name_word in name.split():
                word(name_word, x, y)
                x += len(name_word) * 4.5 + 4
            if side == "left" and shirt == 26:
                for minute, event_x in (("60'", 200), ("68'", 230), ("90+4'", 260)):
                    word(minute, event_x, y)
    # Diagram content must not become a player row.
    word("DF", 460, 133)
    word("99", 500, 133)
    return {
        "source": "example.pdf", "page": 2, "width": 960, "height": 540,
        "text": "Match Summary - Teams", "words": words,
    }


def parse(page=None):
    return extract_lineups(page or lineup_page(), "Germany", "Côte d'Ivoire")


def performance(records):
    return [
        {"team": r["team"], "player": r["player"], "shirt_number": r["shirt_number"],
         "source": r["source"], "page": 42 if r["team"] == "Germany" else 44}
        for r in records if r["lineup_status"] == "starter" or r["shirt_number"] == 20
    ]


class LineupTests(unittest.TestCase):
    def test_rosters_and_starters_without_fixed_squad_size(self):
        records = parse()
        self.assertEqual(len(records), 26)
        for team in ("Germany", "Côte d'Ivoire"):
            roster = [r for r in records if r["team"] == team]
            self.assertEqual(len(roster), 13)
            self.assertEqual(sum(r["lineup_status"] == "starter" for r in roster), 11)
        checks = validate_lineups(records, performance(records))
        self.assertEqual(len(checks), 10)
        self.assertTrue(all(c["status"] == "PASS" for c in checks))

    def test_header_font_height_differences_do_not_reorder_country_words(self):
        records = parse()
        self.assertEqual({r["team"] for r in records}, {"Germany", "Côte d'Ivoire"})

    def test_fused_position_and_shirt_number_tokens(self):
        records = parse()
        left = next(r for r in records if r["team"] == "Germany" and r["shirt_number"] == 20)
        right = next(r for r in records if r["team"] == "Côte d'Ivoire" and r["shirt_number"] == 26)
        self.assertEqual((left["player"], left["position"]), ("Nadiem AMIRI", "MF"))
        self.assertEqual((right["player"], right["position"]), ("Christ Inao OULAI", "MF"))

    def test_event_minutes_and_diagram_numbers_do_not_pollute_names(self):
        records = parse()
        undav = next(r for r in records if r["team"] == "Germany" and r["shirt_number"] == 26)
        seri = next(r for r in records if r["team"] == "Côte d'Ivoire" and r["shirt_number"] == 20)
        self.assertEqual(undav["player"], "Deniz UNDAV")
        self.assertEqual(seri["player"], "Jean Michael SERI")
        self.assertEqual(undav["lineup_status"], "bench")
        self.assertTrue(all(r["shirt_number"] != 99 for r in records))
        self.assertTrue(all(r["source"] == "example.pdf" and r["page"] == 2 for r in records))

    def test_wrong_team_configuration_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "lineup team"):
            extract_lineups(lineup_page(), "Ecuador", "Côte d'Ivoire")

    def test_missing_shirt_number_is_rejected(self):
        page = lineup_page()
        page["words"] = [w for w in page["words"] if not (w[4] == "1" and w[0] == 52 and w[1] == 133)]
        with self.assertRaisesRegex(ValueError, "shirt number"):
            parse(page)

    def test_duplicate_roster_identity_is_rejected(self):
        page = lineup_page()
        extra = [(w[0], w[1] + 25, w[2], w[3] + 25, *w[4:])
                 for w in page["words"] if w[0] < 320 and w[1] == 321]
        page["words"].extend(extra)
        with self.assertRaisesRegex(ValueError, "duplicate/invalid shirt"):
            parse(page)

    def test_performance_player_missing_from_roster_is_detected(self):
        records = parse()
        players = performance(records)
        extra = copy.deepcopy(players[0])
        extra.update(shirt_number=99, player="Missing PLAYER")
        checks = validate_lineups(records, players + [extra])
        self.assertTrue(any(c["statistic"] == "lineup_active_player_coverage" and c["status"] == "MISMATCH" for c in checks))

    def test_missing_starter_is_detected(self):
        records = parse()
        players = performance(records)
        records = [r for r in records if not (r["team"] == "Germany" and r["shirt_number"] == 11)]
        checks = validate_lineups(records, players)
        self.assertTrue(any(c["statistic"] == "lineup_starting_eleven" and c["status"] == "MISMATCH" for c in checks))

    def test_name_mismatch_is_detected(self):
        records = parse()
        players = performance(records)
        players[0]["player"] = "Different PLAYER"
        checks = validate_lineups(records, players)
        self.assertTrue(any(c["statistic"] == "lineup_player_names" and c["status"] == "MISMATCH" for c in checks))


if __name__ == "__main__":
    unittest.main()
