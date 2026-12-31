# Evaluation run local-k5

Model `llama3.1:8b`, embeddings `nomic-embed-text`, context 8192 tokens, machine `laptop-gtx1650`, commit `851083c+uncommitted-changes`.

**Small sample:** 11 questions (3-4 per category). Differences between setups show direction only and are not statistically significant.

## Overall

| Setup | top-k | Correct | Partial | Abstained | Wrong | Recall (any) | Recall (all) | Citation supported | Citation grounded | Mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_retrieval | – | 1/11 | 0 | 10 | 0 | – | – | – | – | 1.4 |
| bm25 | 5 | 1/11 | 2 | 5 | 3 | 3/10 | 1/10 | 4/5 | 5/5 | 35.0 |
| dense | 5 | 1/11 | 1 | 4 | 5 | 3/10 | 1/10 | 5/7 | 8/8 | 26.9 |
| hybrid | 5 | 1/11 | 2 | 4 | 4 | 3/10 | 1/10 | 4/7 | 8/8 | 30.9 |

## Correct answers by category

| Setup | top-k | cross_match | out_of_scope | single_fact | within_match |
|---|---:|---:|---:|---:|---:|
| no_retrieval | – | 0/4 | 1/1 | 0/2 | 0/4 |
| bm25 | 5 | 0/4 | 1/1 | 0/2 | 0/4 |
| dense | 5 | 1/4 | 0/1 | 0/2 | 0/4 |
| hybrid | 5 | 1/4 | 0/1 | 0/2 | 0/4 |

## Per question

✓ correct · ½ partial · ? abstained · ✗ wrong

| Question | Category | no_retrieval k0 | bm25 k5 | dense k5 | hybrid k5 |
|---|---|---|---|---|---|
| easy-1 | single_fact | ? | ? | ? | ? |
| easy-2 | within_match | ? | ? | ? | ? |
| easy-3 | within_match | ? | ? | ½ | ? |
| intermediate-1 | single_fact | ? | ✗ | ? | ✗ |
| intermediate-2 | within_match | ? | ✗ | ✗ | ✗ |
| intermediate-3 | within_match | ? | ½ | ✗ | ½ |
| hard-1 | cross_match | ? | ½ | ? | ½ |
| hard-2 | cross_match | ? | ✗ | ✓ | ✓ |
| hard-3 | cross_match | ? | ? | ✗ | ? |
| hard-4 | cross_match | ? | ? | ✗ | ✗ |
| god-1 | out_of_scope | ✓ | ✓ | ✗ | ✗ |

## Manual overrides

| Answer | Automatic | Final | Reason |
|---|---|---|---|
| `hard-1 bm25 k5` | correct | partial | Concludes 'Germany won the most matches, with 2 wins'; misses the Côte d'Ivoire tie (named only in its match list) and says Ecuador won the 0-0 match 34. |
| `hard-1 hybrid k5` | correct | partial | Concludes 'Ecuador and Germany, who both won 2 matches': Germany is right, Côte d'Ivoire is missing (named only in its match list). |
| `hard-2 bm25 k5` | correct | wrong | Concludes Curaçao scored 3 goals (1 + 0 + 2); the matched '1' is from its working, not the answer. |
