"""Score generated answers against the agreed evaluation questions.

Pure functions, so the rules can be unit-tested without a model. Each answer gets:

- outcome: correct, partial (some expected items), abstained (said it could not answer),
  or wrong. For out-of-scope questions, abstaining is the correct outcome.
- retrieval recall: was any / every needed evidence page among the retrieved chunks?
- citations: do the pages the answer cites contain the answer (supported), and were they
  all actually retrieved (grounded, i.e. not invented)?

Automatic matching has known blind spots (see the notes in questions.json), so final
outcomes can be overridden by hand with a recorded reason.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

from .search import _normalize

OUTCOMES = ("correct", "partial", "abstained", "wrong")
SETUP_ORDER = ("no_retrieval", "bm25", "dense", "hybrid")

_WORD_NUMBERS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                 "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}

_REFUSAL_PATTERNS = (
    r"\bi (?:do not|don't|dont) know\b", r"\bcannot (?:be )?(?:determine|answer|tell)",
    r"\bcan't (?:determine|answer|tell)", r"\bunable to (?:determine|answer)",
    r"\bnot (?:enough|sufficient) (?:information|evidence|data)", r"\binsufficient (?:information|evidence|data)",
    r"\b(?:do not|don't|dont) have (?:enough|sufficient) (?:information|evidence|data)",
    r"\b(?:evidence|reports?|data) (?:does|do) not (?:contain|include|cover|provide|mention)",
    r"\bno (?:information|evidence|data) (?:about|on|for|regarding)",
    r"\bnot (?:the )?(?:whole|entire|full) (?:world cup|tournament)", r"\bonly covers?\b",
    r"\bnot covered\b", r"\bnot available\b", r"\bnot possible to (?:determine|answer)",
)

# "(PMSR-M33-GER-V-CIV.pdf, page 3)", "PMSR-M33-GER-V-CIV.pdf pages 42 and 44", ...
_CITATION = re.compile(r"(PMSR-[A-Za-z0-9-]+\.pdf)[^\n\d]{0,25}?pages?\s*((?:\d+(?:\s*(?:,|and|&)\s*)?)+)", re.I)
_EVIDENCE_LABEL = re.compile(r"\bevidence\s+(\d+)\b", re.I)


# --- reading answers -------------------------------------------------------------------

def strip_references(text: str) -> str:
    """Remove citations and labels whose digits are not part of the answer."""
    text = _CITATION.sub(" ", text)
    text = re.sub(r"PMSR-[A-Za-z0-9-]+\.pdf", " ", text, flags=re.I)
    text = re.sub(r"\bpages?\s+\d+(?:\s*(?:,|and|&)\s*\d+)*", " ", text, flags=re.I)
    text = re.sub(r"\b(?:evidence|match)\s+\d+\b", " ", text, flags=re.I)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    text = re.sub(r"\bworld cup 2026\b", "world cup", text, flags=re.I)
    return text


def extract_numbers(text: str) -> list[float]:
    """Numbers in an answer, ignoring citations; handles 12,565.9 and number words up to twelve."""
    text = strip_references(text)
    numbers = [float(match.replace(",", ""))
               for match in re.findall(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", text)]
    numbers += [float(_WORD_NUMBERS[word]) for word in re.findall(r"[a-z]+", text.casefold()) if word in _WORD_NUMBERS]
    return numbers


def mentions(answer: str, name: str) -> bool:
    """Whole-word match, ignoring case, accents and punctuation."""
    target = _normalize(name)
    return bool(target) and f" {target} " in f" {_normalize(answer)} "


def is_refusal(answer: str) -> bool:
    text = answer.casefold().replace("’", "'")
    return any(re.search(pattern, text) for pattern in _REFUSAL_PATTERNS)


def item_matched(item: dict, answer: str) -> bool:
    if item["type"] == "number":
        return any(abs(number - item["value"]) <= item.get("tolerance", 0) + 1e-9 for number in extract_numbers(answer))
    if item["type"] == "name":
        return any(mentions(answer, name) for name in [item["value"], *item.get("aliases", [])])
    raise ValueError(f"Unknown expected item type: {item['type']}")


def score_answer(question: dict, answer: str) -> dict:
    """Outcome plus which expected items were found."""
    expected = question["expected"]
    refused = is_refusal(answer)
    if expected["kind"] == "refusal":
        return {"outcome": "correct" if refused else "wrong", "refused": refused, "matched": [], "missing": []}
    if expected["kind"] != "all":
        raise ValueError(f"Unknown expected kind: {expected['kind']}")
    matched, missing = [], []
    for item in expected["items"]:
        (matched if item_matched(item, answer) else missing).append(item["value"])
    # An answer that says it cannot answer is abstained even if expected names appear in its
    # reasoning (e.g. "I don't know who won between Germany and Côte d'Ivoire").
    if refused:
        outcome = "abstained"
    elif not missing:
        outcome = "correct"
    elif matched:
        outcome = "partial"
    else:
        outcome = "wrong"
    return {"outcome": outcome, "refused": refused, "matched": matched, "missing": missing}


# --- retrieval and citations -------------------------------------------------------------

def _has_player(item: dict, player: str) -> bool:
    """The chunk is that player's row, or a whole-table chunk that contains the row."""
    names = [item.get("player") or "", *(item.get("players") or [])]
    return any(mentions(name, player) for name in names)


def _fact_found(fact: dict, retrieved: list[dict]) -> bool:
    """A fact is found when a retrieved chunk is on one of its pages and, if the fact names a
    player, holds that player's row (a player-table page holds one row chunk per player)."""
    return any(item["source"] == fact["source"] and int(item["page"]) in fact["pages"]
               and ("player" not in fact or _has_player(item, fact["player"]))
               for item in retrieved)


def evidence_recall(question: dict, retrieved: list[dict] | None) -> dict | None:
    """Recall@k over the question's evidence facts; None when not applicable.

    `retrieved` holds dicts with source, page and (for player chunks) player.
    """
    if not question["evidence"] or retrieved is None:
        return None
    found = [_fact_found(fact, retrieved) for fact in question["evidence"]]
    return {"any": any(found), "all": all(found), "facts_found": sum(found), "facts_total": len(found)}


def parse_citations(answer: str, evidence: list[dict] | None = None) -> set[tuple[str, int]]:
    """Pages the answer cites, by file and page or by its [Evidence N] label."""
    cited = set()
    for match in _CITATION.finditer(answer):
        for page in re.findall(r"\d+", match.group(2)):
            cited.add((match.group(1), int(page)))
    for label in _EVIDENCE_LABEL.findall(answer):
        index = int(label) - 1
        if evidence and 0 <= index < len(evidence):
            cited.add((evidence[index]["source"], int(evidence[index]["page"])))
    return cited


def citation_check(question: dict, answer: str, evidence: list[dict] | None) -> dict | None:
    """supported: a cited page holds an answer fact; grounded: every cited page was retrieved."""
    cited = parse_citations(answer, evidence)
    if not cited:
        return {"cited": [], "supported": None, "grounded": None}
    expected = {(fact["source"], page) for fact in question["evidence"] for page in fact["pages"]}
    retrieved = {(item["source"], int(item["page"])) for item in evidence or []}
    return {"cited": sorted(cited),
            "supported": bool(cited & expected) if expected else None,
            "grounded": cited <= retrieved if evidence is not None else None}


# --- whole runs --------------------------------------------------------------------------

def result_key(question_id: str, setup: str, top_k: int) -> str:
    return f"{question_id}|{setup}|k{top_k}"


def score_record(question: dict, record: dict, overrides: dict | None = None) -> dict:
    """Score one saved answer record, applying a manual override if there is one."""
    scored = score_answer(question, record["answer"])
    evidence = record.get("evidence")
    key = result_key(record["question_id"], record["setup"], record["top_k"])
    override = (overrides or {}).get(key)
    if override and override.get("outcome") not in OUTCOMES:
        raise ValueError(f"Override for {key} has an unknown outcome.")
    return {"key": key, "question_id": record["question_id"], "setup": record["setup"], "top_k": record["top_k"],
            "category": question["category"], "difficulty": question["difficulty"],
            "auto_outcome": scored["outcome"], "outcome": override["outcome"] if override else scored["outcome"],
            "override_reason": override.get("reason") if override else None,
            "matched": scored["matched"], "missing": scored["missing"],
            "recall": evidence_recall(question, evidence),
            "citations": citation_check(question, record["answer"], evidence),
            "seconds": (record.get("generation") or {}).get("total_seconds")}


def _rate(values) -> dict | None:
    values = [value for value in values if value is not None]
    return {"count": sum(values), "of": len(values)} if values else None


def summarize(scores: list[dict]) -> dict:
    """Totals per setup (and top-k), overall and per category."""
    groups = defaultdict(list)
    for score in scores:
        groups[(score["setup"], score["top_k"])].append(score)

    def totals(rows):
        counts = {outcome: sum(row["outcome"] == outcome for row in rows) for outcome in OUTCOMES}
        seconds = [row["seconds"] for row in rows if row["seconds"] is not None]
        return {"n": len(rows), **counts,
                "recall_any": _rate(row["recall"]["any"] if row["recall"] else None for row in rows),
                "recall_all": _rate(row["recall"]["all"] if row["recall"] else None for row in rows),
                "citation_supported": _rate(row["citations"]["supported"] if row["citations"] else None for row in rows),
                "citation_grounded": _rate(row["citations"]["grounded"] if row["citations"] else None for row in rows),
                "mean_seconds": round(sum(seconds) / len(seconds), 1) if seconds else None}

    order = {setup: index for index, setup in enumerate(SETUP_ORDER)}
    setups = []
    for (setup, top_k), rows in sorted(groups.items(), key=lambda item: (order.get(item[0][0], 99), item[0][1])):
        by_category = defaultdict(list)
        for row in rows:
            by_category[row["category"]].append(row)
        setups.append({"setup": setup, "top_k": top_k, "overall": totals(rows),
                       "by_category": {category: totals(items) for category, items in sorted(by_category.items())}})
    matrix = defaultdict(dict)
    for score in scores:
        matrix[score["question_id"]][f"{score['setup']} k{score['top_k']}"] = score["outcome"]
    return {"setups": setups, "per_question": dict(matrix),
            "overrides": [{"key": s["key"], "auto": s["auto_outcome"], "final": s["outcome"], "reason": s["override_reason"]}
                          for s in scores if s["override_reason"] is not None]}


def _fmt(rate) -> str:
    return "–" if not rate else f"{rate['count']}/{rate['of']}"


SYMBOLS = {"correct": "✓", "partial": "½", "abstained": "?", "wrong": "✗"}


def render_markdown(summary: dict, config: dict, questions: list[dict]) -> str:
    lines = [f"# Evaluation run {config['run_id']}", "",
             f"Model `{config['llm_model']}`, embeddings `{config['embed_model']}`, context {config['num_ctx']} tokens, "
             f"machine `{config['machine']}`, commit `{config['git_commit']}`.", "",
             f"**Small sample:** {len(questions)} questions (3-4 per category). Differences between setups show "
             "direction only and are not statistically significant.", "",
             "## Overall", "",
             "| Setup | top-k | Correct | Partial | Abstained | Wrong | Recall (any) | Recall (all) | Citation supported | Citation grounded | Mean s |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summary["setups"]:
        o = row["overall"]
        k = "–" if row["setup"] == "no_retrieval" else row["top_k"]
        lines.append(f"| {row['setup']} | {k} | {o['correct']}/{o['n']} | {o['partial']} | {o['abstained']} | {o['wrong']} | "
                     f"{_fmt(o['recall_any'])} | {_fmt(o['recall_all'])} | {_fmt(o['citation_supported'])} | "
                     f"{_fmt(o['citation_grounded'])} | {o['mean_seconds'] if o['mean_seconds'] is not None else '–'} |")
    lines += ["", "## Correct answers by category", "", "| Setup | top-k | " +
              " | ".join(sorted({c for row in summary["setups"] for c in row["by_category"]})) + " |"]
    categories = sorted({c for row in summary["setups"] for c in row["by_category"]})
    lines.append("|---|---:|" + "---:|" * len(categories))
    for row in summary["setups"]:
        k = "–" if row["setup"] == "no_retrieval" else row["top_k"]
        cells = [f"{row['by_category'][c]['correct']}/{row['by_category'][c]['n']}" if c in row["by_category"] else "–"
                 for c in categories]
        lines.append(f"| {row['setup']} | {k} | " + " | ".join(cells) + " |")
    columns = [f"{row['setup']} k{row['top_k']}" for row in summary["setups"]]
    lines += ["", "## Per question", "", "✓ correct · ½ partial · ? abstained · ✗ wrong", "",
              "| Question | Category | " + " | ".join(columns) + " |", "|---|---|" + "---|" * len(columns)]
    for question in questions:
        outcomes = summary["per_question"].get(question["id"], {})
        lines.append(f"| {question['id']} | {question['category']} | " +
                     " | ".join(SYMBOLS.get(outcomes.get(column), "") for column in columns) + " |")
    if summary["overrides"]:
        lines += ["", "## Manual overrides", "", "| Answer | Automatic | Final | Reason |", "|---|---|---|---|"]
        lines += [f"| `{o['key'].replace('|', ' ')}` | {o['auto']} | {o['final']} | {o['reason'].replace('|', '/')} |"
                  for o in summary["overrides"]]
    return "\n".join(lines) + "\n"


def render_review(scores: list[dict], records: dict, questions: dict) -> str:
    """Local file for checking answers by hand; contains model output, so it is not committed."""
    lines = ["# Answers to review", "",
             "To change an outcome, add an entry to overrides.json, then rescore with --rescore:", "",
             '```json\n{"easy-1|hybrid|k5": {"outcome": "correct", "reason": "names Germany as the winner"}}\n```', ""]
    for score in scores:
        question = questions[score["question_id"]]
        record = records[score["key"]]
        flag = " ⚠ review by hand" if "by hand" in question.get("notes", "") else ""
        if (record.get("generation") or {}).get("hit_token_limit"):
            flag += " ⚠ cut off at the token limit"
        lines += [f"## {score['key']}: {score['outcome']}{flag}", "",
                  f"**Q:** {question['question']}  ", f"**Expected:** {question['answer']}  ",
                  f"**Matched:** {score['matched']} · **Missing:** {score['missing']}  ",
                  f"**Recall:** {score['recall']} · **Citations:** {score['citations']}", "",
                  "> " + record["answer"].replace("\n", "\n> "), ""]
    return "\n".join(lines)


def load_questions(path: str | Path) -> list[dict]:
    questions = json.loads(Path(path).read_text(encoding="utf-8"))["questions"]
    ids = [question["id"] for question in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("Question ids must be unique.")
    return questions
