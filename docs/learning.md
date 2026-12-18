# Learn RAG alongside the project

## Connect desktop ChatGPT with this repository

1. Create a ChatGPT Project named **Football Report Analyst — RAG learning**.
2. In ChatGPT settings, open **Plugins → GitHub** (some versions label this Apps).
   Connect your account and authorize `saugatme/football-report-analyst` in GitHub's
   repository access settings. GitHub connection availability depends on your plan
   and workspace.
3. In a project chat, select GitHub if available and ask it to read this repository's
   `README.md`, `docs/plan.md`, and this file. If GitHub is unavailable in that surface,
   upload those files instead and refresh the copies after important changes.
4. You may upload your local proposal to the private ChatGPT Project for context;
   it does not need to be on GitHub.

GitHub access can retrieve committed repository files. It does not merge this Codex
conversation, local files, or ChatGPT conversations into one shared history. Use the
repo docs and the short handoff below to carry context between sessions.

Reference: [OpenAI GitHub connection guide](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)
and [ChatGPT Projects guide](https://help.openai.com/en/articles/10169521-projects-in-chatgpt).

## Paste into your ChatGPT Project instructions

```text
I am building Football Report Analyst for ID2223.
Repository: https://github.com/saugatme/football-report-analyst
Read README.md and docs/plan.md when repository access is available.
I want to understand and implement the core RAG pipeline myself.
Teach one concept at a time using our FIFA reports as examples.
Explain the intuition, work through a small example, then give me a small exercise.
Let me attempt it before giving a full implementation.
Help me reason about outputs and mistakes, rather than only supplying code.
Keep suggestions simple and consistent with the current milestone.
End each session with a concise handoff I can paste into Codex.
```

## Learning sequence

| Session | Topic | Exercise in this project |
| --- | --- | --- |
| 1 | Why RAG; indexing versus answering | Draw both flows and identify where a wrong answer can originate |
| 2 | PDF extraction and provenance | Inspect one extracted page against its original |
| 3 | Chunks, tokens, and overlap | Split one page two ways and explain which preserves meaning |
| 4 | Embeddings and cosine similarity | Retrieve evidence for five questions before adding an LLM |
| 5 | Context and citations | Answer from retrieved chunks; try an unanswerable question |
| 6 | Evaluation | Separate a retrieval failure, arithmetic failure, and hallucination |
| 7 | SQL/tools and optional agents | Compare a computed cross-match answer with a text-only answer |

Start with: "Teach me how indexing differs from answering in RAG, using this project.
Give me a small exercise before any code."

## Handoff between sessions

```text
Current milestone:
Concept I can explain:
Decision made and why:
Files/commit discussed:
Next small implementation task:
Expected output / how to check it:
Open question:
```

Save personal notes locally if useful (`docs/learning-notes.local.md` is ignored).
Put decisions that affect the team into the relevant GitHub issue or plan instead.
