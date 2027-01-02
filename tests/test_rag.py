import io
import json
import tempfile
import unittest
import urllib.error
import zlib
from pathlib import Path
from unittest import mock

from football_report_analyst.embeddings import (StaleEmbeddingsError, build_embeddings, dense_search,
                                                load_embeddings)
from football_report_analyst.ollama_client import OllamaConfig, OllamaError, chat, embed
from football_report_analyst.rag import (RAG_RECORD_TYPES, VISUAL_NOTE, answer, answer_without_retrieval,
                                         reciprocal_rank_fusion, retrieve)
from football_report_analyst.search import _normalize, build_index
from test_search import corpus

CONFIG = OllamaConfig(url="http://ollama.invalid", llm_model="fake-llm", embed_model="nomic-embed-text")


def fake_embed(texts, config=None):
    """Deterministic bag-of-words vectors: texts sharing words are similar. No network."""
    vectors = []
    for text in texts:
        vector = [1e-3] * 64
        for word in _normalize(text.split(": ", 1)[-1]).split():
            vector[zlib.crc32(word.encode()) % 64] += 1.0
        vectors.append(vector)
    return vectors


class FakeChat:
    def __init__(self):
        self.prompts, self.systems = [], []

    def __call__(self, prompt, system=None, config=None):
        self.prompts.append(prompt)
        self.systems.append(system)
        return {"text": "Fake answer (match-33.pdf, page 3).", "model": "fake-llm", "prompt_tokens": 10,
                "output_tokens": 5, "total_seconds": 0.1, "context_possibly_truncated": False}


def chunk(chunk_id):
    return {"chunk_id": chunk_id, "text": chunk_id, "metadata": {}, "data": {}, "units": {}, "score": 0.0}


class FusionTests(unittest.TestCase):
    def test_chunk_found_by_both_retrievers_ranks_first(self):
        fused = reciprocal_rank_fusion([[chunk("a"), chunk("b")], [chunk("c"), chunk("b")]], top_k=3)
        self.assertEqual([item["chunk_id"] for item in fused], ["b", "a", "c"])
        self.assertAlmostEqual(fused[0]["score"], 2 / 62)

    def test_ties_break_on_chunk_id_and_top_k_is_respected(self):
        fused = reciprocal_rank_fusion([[chunk("z")], [chunk("y")]], top_k=1)
        self.assertEqual([item["chunk_id"] for item in fused], ["y"])


class RagProjectTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="football-rag-")
        self.project = Path(self.temporary.name)
        self.processed = self.project / "data" / "processed"
        self.processed.mkdir(parents=True)
        self.corpus_path = self.processed / "retrieval_chunks.jsonl"
        self.index = self.processed / "retrieval.sqlite3"
        rows = corpus()
        rows.append({"chunk_id": "33:page_text:chart", "text": "Germany passing network chart, raw layout text.",
                     "metadata": {"source": "match-33.pdf", "page": 20, "match_id": 33, "match_date": "2026-06-20",
                                  "group": "E", "stage": "group_stage", "left_team": "Germany",
                                  "right_team": "Côte d'Ivoire", "record_type": "page_text",
                                  "requires_visual_verification": True},
                     "data": {}, "units": {}})
        rows.append({"chunk_id": "33:table:team_summary", "data": {}, "units": {},
                     "text": "Match 33: Germany vs Côte d'Ivoire. Full table: Team statistics.\n"
                             "Statistic | Germany | Côte d'Ivoire\nExpected goals (xG) | 2.47 | 1.27",
                     "metadata": {"source": "match-33.pdf", "page": 3, "match_id": 33, "match_date": "2026-06-20",
                                  "group": "E", "stage": "group_stage", "left_team": "Germany",
                                  "right_team": "Côte d'Ivoire", "record_type": "table",
                                  "table_type": "team_summary_records", "players": []}})
        self.corpus_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        build_index(self.corpus_path, self.index)
        build_embeddings(self.corpus_path, self.processed, config=CONFIG, batch_size=7, embed_fn=fake_embed)

    def tearDown(self):
        self.temporary.cleanup()

    def store(self, config=CONFIG):
        return load_embeddings(self.processed, self.corpus_path, config=config)

    def test_dense_search_finds_relevant_chunk_and_applies_filters(self):
        evidence = dense_search(self.index, self.store(), "Germany expected goals xG", top_k=1,
                                match_id=33, team="Germany", config=CONFIG, embed_fn=fake_embed)
        self.assertEqual(evidence[0]["data"]["xg"], 2.47)
        filtered = dense_search(self.index, self.store(), "expected goals", top_k=50, match_id=10,
                                config=CONFIG, embed_fn=fake_embed)
        self.assertTrue(filtered)
        self.assertTrue(all(item["metadata"]["match_id"] == 10 for item in filtered))

    def test_nomic_task_prefixes_are_used(self):
        seen = []

        def recording_embed(texts, config=None):
            seen.extend(texts)
            return fake_embed(texts)

        build_embeddings(self.corpus_path, self.processed, config=CONFIG, embed_fn=recording_embed)
        dense_search(self.index, self.store(), "xg", config=CONFIG, embed_fn=recording_embed)
        self.assertTrue(all(text.startswith("search_document: ") for text in seen[:-1]))
        self.assertEqual(seen[-1], "search_query: xg")

    def test_changed_corpus_makes_embeddings_stale(self):
        with self.corpus_path.open("a", encoding="utf-8") as stream:
            stream.write("\n")
        with self.assertRaisesRegex(StaleEmbeddingsError, "--build-embeddings"):
            self.store()

    def test_other_embedding_model_is_refused(self):
        with self.assertRaisesRegex(StaleEmbeddingsError, "other-model"):
            self.store(OllamaConfig(embed_model="other-model"))

    def test_missing_embeddings_are_reported(self):
        (self.processed / "embeddings.npy").unlink()
        with self.assertRaisesRegex(StaleEmbeddingsError, "No embeddings"):
            self.store()

    def test_each_retriever_uses_filters_named_in_question(self):
        for retriever in ("bm25", "dense", "hybrid"):
            with self.subTest(retriever=retriever):
                result = retrieve(self.project, "What was Germany's xG against Ivory Coast?", retriever=retriever,
                                  top_k=3, config=CONFIG, embed_fn=fake_embed)
                self.assertEqual(result["filters"]["match_id"], 33)
                self.assertTrue(result["evidence"])
                self.assertTrue(all(item["metadata"]["match_id"] == 33 for item in result["evidence"]))

    def test_rag_searches_tables_not_per_row_chunks(self):
        for retriever in ("bm25", "dense", "hybrid"):
            with self.subTest(retriever=retriever):
                result = retrieve(self.project, "What was Germany's xG against Ivory Coast?", retriever=retriever,
                                  top_k=5, config=CONFIG, embed_fn=fake_embed)
                types = {item["metadata"]["record_type"] for item in result["evidence"]}
                self.assertLessEqual(types, set(RAG_RECORD_TYPES))
                self.assertIn("33:table:team_summary", [item["chunk_id"] for item in result["evidence"]])

    def test_named_player_narrows_by_team_without_excluding_tables(self):
        result = retrieve(self.project, "How many goals did Kai Havertz score in Group E?", retriever="bm25",
                          config=CONFIG, embed_fn=fake_embed)
        self.assertEqual((result["player_mentioned"], result["filters"]["player"], result["filters"]["team"]),
                         ("Kai HAVERTZ", None, "Germany"))

    def test_unknown_retriever_is_rejected(self):
        with self.assertRaises(ValueError):
            retrieve(self.project, "xg", retriever="graph")

    def test_answer_sends_retrieved_evidence_and_uses_no_sql(self):
        fake_chat = FakeChat()
        result = answer(self.project, "Who scored the most goals in Group E?", config=CONFIG,
                        embed_fn=fake_embed, chat_fn=fake_chat)
        self.assertEqual(result["mode"], "standard_rag")
        self.assertEqual(result["answer"], "Fake answer (match-33.pdf, page 3).")
        prompt = fake_chat.prompts[0]
        self.assertIn("Question: Who scored the most goals in Group E?", prompt)
        self.assertIn("[Evidence 1]", prompt)
        self.assertLess(prompt.index("[Evidence 1]"), prompt.index("Question:"))
        self.assertIn("Use only facts stated in the evidence", fake_chat.systems[0])
        self.assertNotIn("computed_player_ranking", json.dumps(result))
        self.assertEqual(len(result["evidence"]), 5)
        self.assertTrue(all({"source", "page", "chunk_id"} <= set(item) for item in result["evidence"]))

    def test_visual_only_passages_are_labelled_for_the_model(self):
        fake_chat = FakeChat()
        result = answer(self.project, "Germany passing network chart", retriever="bm25", top_k=1,
                        config=CONFIG, embed_fn=fake_embed, chat_fn=fake_chat)
        self.assertTrue(result["evidence"][0]["requires_visual_verification"])
        self.assertIn(VISUAL_NOTE, fake_chat.prompts[0])

    def test_no_retrieval_baseline_sends_no_evidence(self):
        fake_chat = FakeChat()
        result = answer_without_retrieval("Who won Group E?", config=CONFIG, chat_fn=fake_chat)
        self.assertEqual(result["mode"], "no_retrieval")
        self.assertNotIn("Evidence", fake_chat.prompts[0])
        self.assertIsNone(fake_chat.systems[0])
        self.assertIn("Who won Group E?", fake_chat.prompts[0])


class OllamaClientTests(unittest.TestCase):
    def test_unreachable_server_explains_how_to_start_it(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("refused")):
            with self.assertRaisesRegex(OllamaError, "ollama serve"):
                embed(["text"], CONFIG)

    def test_missing_model_explains_how_to_pull_it(self):
        error = urllib.error.HTTPError(CONFIG.url, 404, "Not Found", {},
                                       io.BytesIO(b'{"error":"model \\"fake-llm\\" not found"}'))
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(OllamaError, "ollama pull fake-llm"):
                chat("hi", config=CONFIG)

    def test_chat_sends_deterministic_options_and_flags_truncation(self):
        sent = {}

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout):
            sent.update(json.loads(request.data))
            return Response(json.dumps({"model": "fake-llm", "message": {"content": " Hi "},
                                        "prompt_eval_count": CONFIG.num_ctx, "eval_count": 1,
                                        "total_duration": 2e9, "done_reason": "length"}).encode())

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            reply = chat("hello", config=CONFIG)
        self.assertEqual(sent["options"]["temperature"], 0.0)
        self.assertFalse(sent["stream"])
        self.assertEqual(reply["text"], "Hi")
        self.assertTrue(reply["context_possibly_truncated"])
        self.assertEqual(sent["options"]["num_predict"], CONFIG.num_predict)
        self.assertTrue(reply["hit_token_limit"])


if __name__ == "__main__":
    unittest.main()
