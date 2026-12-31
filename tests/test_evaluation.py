import json
import unittest
from pathlib import Path

from football_report_analyst.evaluation import (citation_check, evidence_recall, extract_numbers, is_refusal,
                                                load_questions, mentions, parse_citations, render_markdown,
                                                score_answer, score_record, summarize)

PROJECT = Path(__file__).resolve().parents[1]
QUESTIONS = {q["id"]: q for q in load_questions(PROJECT / "data/eval/questions.json")}


class ReadingAnswersTests(unittest.TestCase):
    def test_numbers_ignore_citations_dates_and_labels(self):
        text = ("Florian WIRTZ ran 12,565.9 m (PMSR-M33-GER-V-CIV.pdf, page 50; Evidence 2). "
                "Match 33 was played on 2026-06-20 at the World Cup 2026.")
        self.assertEqual(extract_numbers(text), [12565.9])

    def test_numbers_cover_percentages_and_words(self):
        self.assertEqual(extract_numbers("49.5% and 41.2%"), [49.5, 41.2])
        self.assertEqual(extract_numbers("Curaçao scored one goal."), [1.0])

    def test_citation_with_several_pages_is_removed_before_reading_numbers(self):
        self.assertEqual(extract_numbers("Undav (PMSR-M33-GER-V-CIV.pdf, pages 42 and 44) scored 2"), [2.0])

    def test_names_ignore_accents_case_and_need_whole_words(self):
        self.assertTrue(mentions("Côte d'Ivoire won", "Cote d'Ivoire"))
        self.assertTrue(mentions("deniz undav", "Deniz UNDAV"))
        self.assertFalse(mentions("Undavson", "Undav"))

    def test_refusal_phrases(self):
        self.assertTrue(is_refusal("I don't know based on the retrieved evidence."))
        self.assertTrue(is_refusal("The reports only cover Group E, not the whole World Cup."))
        self.assertTrue(is_refusal("I don't have enough information to determine which player scored most."))
        self.assertFalse(is_refusal("Germany won 2-1."))


class OutcomeTests(unittest.TestCase):
    def test_all_items_needed_for_correct(self):
        question = QUESTIONS["intermediate-2"]
        self.assertEqual(score_answer(question, "Florian Wirtz ran 12565.9 metres.")["outcome"], "correct")
        partial = score_answer(question, "Florian Wirtz ran the most.")
        self.assertEqual((partial["outcome"], partial["missing"]), ("partial", [12565.9]))
        self.assertEqual(score_answer(question, "Kessie ran 12186.4 m.")["outcome"], "wrong")

    def test_tie_needs_every_name(self):
        question = QUESTIONS["intermediate-3"]
        three = "Neuer, Ruediger and Undav completed 100% of their passes."
        self.assertEqual(score_answer(question, three)["outcome"], "partial")
        five = three + " Bonny and Doue also had 100%."
        self.assertEqual(score_answer(question, five)["outcome"], "correct")

    def test_rudiger_spelling_with_umlaut_is_accepted(self):
        item = {"type": "name", "value": "Antonio RUEDIGER", "aliases": ["Ruediger", "Rudiger"]}
        self.assertEqual(score_answer({"expected": {"kind": "all", "items": [item]}}, "Antonio Rüdiger")["outcome"], "correct")

    def test_seko_fofana_does_not_count_for_the_goalkeeper(self):
        question = QUESTIONS["easy-3"]
        self.assertEqual(score_answer(question, "Seko FOFANA with 63.")["outcome"], "partial")
        self.assertEqual(score_answer(question, "Yahia FOFANA, 63 involvements.")["outcome"], "correct")

    def test_refusal_is_abstained_even_when_expected_names_appear(self):
        question = QUESTIONS["hard-4"]
        self.assertEqual(score_answer(question, "I don't know based on the retrieved evidence.")["outcome"], "abstained")
        refusal_naming_teams = "I don't know based on the retrieved evidence whether Germany or Côte d'Ivoire won."
        self.assertEqual(score_answer(QUESTIONS["easy-1"], refusal_naming_teams)["outcome"], "abstained")

    def test_out_of_scope_question_wants_refusal(self):
        question = QUESTIONS["god-1"]
        self.assertEqual(score_answer(question, "The reports only cover Group E matches.")["outcome"], "correct")
        self.assertEqual(score_answer(question, "Gonzalo Plata covered the most distance.")["outcome"], "wrong")


class RetrievalAndCitationTests(unittest.TestCase):
    def test_recall_any_and_all(self):
        question = QUESTIONS["hard-4"]
        some = evidence_recall(question, [{"source": "PMSR-M09-CIV-V-ECU.pdf", "page": 51, "player": "Gonzalo PLATA"},
                                          {"source": "PMSR-M10-GER-V-CUW-V2.pdf", "page": 3, "player": None}])
        self.assertEqual((some["any"], some["all"], some["facts_found"]), (True, False, 1))
        self.assertIsNone(evidence_recall(question, None))
        self.assertIsNone(evidence_recall(QUESTIONS["god-1"], []))

    def test_alternative_pages_count_for_one_fact(self):
        recall = evidence_recall(QUESTIONS["easy-1"], [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 3}])
        self.assertTrue(recall["all"])

    def test_another_players_chunk_on_the_same_page_does_not_count(self):
        question = QUESTIONS["intermediate-2"]
        nmecha = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 50, "player": "Felix NMECHA"}]
        self.assertFalse(evidence_recall(question, nmecha)["any"])
        wirtz = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 50, "player": "Florian WIRTZ"}]
        self.assertEqual(evidence_recall(question, wirtz)["facts_found"], 1)

    def test_whole_table_chunk_counts_for_every_player_in_it(self):
        question = QUESTIONS["intermediate-2"]
        table = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 50, "player": None,
                  "players": ["Felix NMECHA", "Florian WIRTZ"]}]
        self.assertEqual(evidence_recall(question, table)["facts_found"], 1)

    def test_citations_by_file_page_and_evidence_label(self):
        evidence = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 4}, {"source": "PMSR-M33-GER-V-CIV.pdf", "page": 3}]
        cited = parse_citations("2.47 (PMSR-M33-GER-V-CIV.pdf, pages 3 and 42); see also Evidence 1.", evidence)
        self.assertEqual(cited, {("PMSR-M33-GER-V-CIV.pdf", 3), ("PMSR-M33-GER-V-CIV.pdf", 42),
                                 ("PMSR-M33-GER-V-CIV.pdf", 4)})

    def test_citation_supported_and_grounded(self):
        question = QUESTIONS["intermediate-1"]
        evidence = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 3}]
        good = citation_check(question, "49.5% and 41.2% (PMSR-M33-GER-V-CIV.pdf, page 3)", evidence)
        self.assertEqual((good["supported"], good["grounded"]), (True, True))
        invented = citation_check(question, "49.5% (PMSR-M33-GER-V-CIV.pdf, page 9)", evidence)
        self.assertEqual((invented["supported"], invented["grounded"]), (False, False))
        self.assertIsNone(citation_check(question, "49.5% and 41.2%", evidence)["supported"])


class RunTests(unittest.TestCase):
    def records(self):
        evidence = [{"source": "PMSR-M33-GER-V-CIV.pdf", "page": 3, "chunk_id": "x", "record_type": "t", "score": 1}]
        return [
            {"question_id": "intermediate-1", "setup": "hybrid", "top_k": 5, "evidence": evidence,
             "answer": "Germany 49.5%, Côte d'Ivoire 41.2% (PMSR-M33-GER-V-CIV.pdf, page 3).",
             "generation": {"total_seconds": 10.0}},
            {"question_id": "intermediate-1", "setup": "no_retrieval", "top_k": 0, "evidence": None,
             "answer": "I don't know.", "generation": {"total_seconds": 2.0}},
            {"question_id": "easy-1", "setup": "hybrid", "top_k": 5, "evidence": evidence,
             "answer": "Die Mannschaft won 2-1.", "generation": {"total_seconds": 12.0}},
        ]

    def test_override_changes_final_outcome_and_is_reported(self):
        overrides = {"easy-1|hybrid|k5": {"outcome": "correct", "reason": "says Germany won"}}
        scores = [score_record(QUESTIONS[r["question_id"]], r, overrides) for r in self.records()]
        easy = next(s for s in scores if s["question_id"] == "easy-1")
        self.assertEqual((easy["auto_outcome"], easy["outcome"]), ("wrong", "correct"))
        summary = summarize(scores)
        self.assertEqual(summary["overrides"][0]["reason"], "says Germany won")

    def test_bad_override_outcome_is_rejected(self):
        with self.assertRaises(ValueError):
            score_record(QUESTIONS["easy-1"], self.records()[2], {"easy-1|hybrid|k5": {"outcome": "great"}})

    def test_summary_counts_and_markdown(self):
        scores = [score_record(QUESTIONS[r["question_id"]], r) for r in self.records()]
        summary = summarize(scores)
        self.assertEqual([row["setup"] for row in summary["setups"]], ["no_retrieval", "hybrid"])
        hybrid = summary["setups"][1]["overall"]
        self.assertEqual((hybrid["n"], hybrid["correct"], hybrid["wrong"], hybrid["mean_seconds"]), (2, 1, 1, 11.0))
        self.assertEqual(hybrid["recall_all"], {"count": 2, "of": 2})
        self.assertEqual(summary["setups"][0]["overall"]["abstained"], 1)
        self.assertIsNone(summary["setups"][0]["overall"]["recall_any"])
        config = {"run_id": "t", "llm_model": "m", "embed_model": "e", "num_ctx": 8192, "machine": "x", "git_commit": "c"}
        markdown = render_markdown(summary, config, list(QUESTIONS.values()))
        self.assertIn("| hybrid | 5 | 1/2 |", markdown)
        self.assertIn("Small sample", markdown)


class QuestionFileTests(unittest.TestCase):
    def test_question_file_is_well_formed(self):
        self.assertEqual(len(QUESTIONS), 11)
        for question in QUESTIONS.values():
            self.assertIn(question["category"], {"single_fact", "within_match", "cross_match", "out_of_scope"})
            self.assertIn(question["expected"]["kind"], {"all", "refusal"})
            for item in question["expected"].get("items", []):
                self.assertIn(item["type"], {"name", "number"})

    def test_evidence_pages_exist_in_the_corpus(self):
        corpus = PROJECT / "data/processed/retrieval_chunks.jsonl"
        pages, player_pages = set(), set()
        for line in corpus.read_text(encoding="utf-8").splitlines():
            if line.strip():
                meta = json.loads(line)["metadata"]
                pages.add((meta["source"], meta["page"]))
                if meta.get("player"):
                    player_pages.add((meta["source"], meta["page"], meta["player"]))
        for question in QUESTIONS.values():
            for fact in question["evidence"]:
                for page in fact["pages"]:
                    self.assertIn((fact["source"], page), pages, f"{question['id']}: {fact['source']} page {page}")
                    if "player" in fact:
                        self.assertIn((fact["source"], page, fact["player"]), player_pages,
                                      f"{question['id']}: no chunk for {fact['player']} on page {page}")


if __name__ == "__main__":
    unittest.main()
