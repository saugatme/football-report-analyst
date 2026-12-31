# Evaluation run local-k5

Model `llama3.1:8b`, embeddings `nomic-embed-text`, context 8192 tokens, machine `laptop-gtx1650`, commit `851083c+uncommitted-changes`.

**Small sample:** 11 questions (3-4 per category). Differences between setups show direction only and are not statistically significant.

## Overall

| Setup | top-k | Correct | Partial | Abstained | Wrong | Recall (any) | Recall (all) | Citation supported | Citation grounded | Mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_retrieval | – | 1/11 | 0 | 10 | 0 | – | – | – | – | 2.5 |
| bm25 | 5 | 3/11 | 2 | 5 | 1 | 4/10 | 3/10 | 3/4 | 4/4 | 35.2 |
| dense | 5 | 2/11 | 1 | 2 | 6 | 6/10 | 3/10 | 6/8 | 8/9 | 39.9 |
| hybrid | 5 | 4/11 | 1 | 3 | 3 | 7/10 | 4/10 | 7/9 | 10/10 | 39.1 |

## Correct answers by category

| Setup | top-k | cross_match | out_of_scope | single_fact | within_match |
|---|---:|---:|---:|---:|---:|
| no_retrieval | – | 0/4 | 1/1 | 0/2 | 0/4 |
| bm25 | 5 | 1/4 | 1/1 | 1/2 | 0/4 |
| dense | 5 | 0/4 | 0/1 | 1/2 | 1/4 |
| hybrid | 5 | 1/4 | 0/1 | 2/2 | 1/4 |

## Per question

✓ correct · ½ partial · ? abstained · ✗ wrong

| Question | Category | no_retrieval k0 | bm25 k5 | dense k5 | hybrid k5 |
|---|---|---|---|---|---|
| easy-1 | single_fact | ? | ✓ | ✓ | ✓ |
| easy-2 | within_match | ? | ? | ✓ | ✓ |
| easy-3 | within_match | ? | ? | ½ | ½ |
| intermediate-1 | single_fact | ? | ✗ | ✗ | ✓ |
| intermediate-2 | within_match | ? | ? | ✗ | ✗ |
| intermediate-3 | within_match | ? | ½ | ✗ | ✗ |
| hard-1 | cross_match | ? | ½ | ✗ | ? |
| hard-2 | cross_match | ? | ✓ | ✗ | ✓ |
| hard-3 | cross_match | ? | ? | ? | ? |
| hard-4 | cross_match | ? | ? | ? | ? |
| god-1 | out_of_scope | ✓ | ✓ | ✗ | ✗ |

## Manual overrides

| Answer | Automatic | Final | Reason |
|---|---|---|---|
| `hard-1 bm25 k5` | correct | partial | Concludes 'Germany won the most matches, with 2 wins'; misses the Côte d'Ivoire tie (named only in its match list) and says Ecuador won the 0-0 match 34. |
| `hard-1 dense k5` | partial | wrong | Concludes 'Ecuador won the most matches'; Germany is matched only from the label 'Ecuador vs Germany'. |
| `hard-2 dense k5` | correct | wrong | Concludes Curaçao scored 3 goals (1 + 0 + 2, reading attempts as goals); the matched '1' is from its working. |
