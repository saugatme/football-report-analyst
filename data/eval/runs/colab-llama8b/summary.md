# Evaluation run colab-llama8b

Model `llama3.1:8b`, embeddings `nomic-embed-text`, context 16384 tokens, machine `colab-t4`, commit `aa8d440`.

**Small sample:** 11 questions (3-4 per category). Differences between setups show direction only and are not statistically significant.

## Overall

| Setup | top-k | Correct | Partial | Abstained | Wrong | Recall (any) | Recall (all) | Citation supported | Citation grounded | Mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_retrieval | – | 1/11 | 0 | 10 | 0 | – | – | – | – | 15.7 |
| bm25 | 5 | 3/11 | 2 | 5 | 1 | 4/10 | 3/10 | 3/4 | 4/4 | 8.5 |
| bm25 | 10 | 3/11 | 2 | 3 | 3 | 5/10 | 4/10 | 5/8 | 8/8 | 17.1 |
| bm25 | 20 | 4/11 | 2 | 2 | 3 | 6/10 | 6/10 | 6/8 | 7/8 | 10.8 |
| dense | 5 | 3/11 | 1 | 2 | 5 | 6/10 | 3/10 | 6/8 | 8/9 | 6.2 |
| dense | 10 | 3/11 | 2 | 2 | 4 | 7/10 | 4/10 | 6/7 | 8/8 | 9.4 |
| dense | 20 | 3/11 | 2 | 1 | 5 | 8/10 | 6/10 | 6/7 | 8/8 | 15.8 |
| hybrid | 5 | 4/11 | 1 | 2 | 4 | 7/10 | 4/10 | 7/8 | 9/9 | 6.6 |
| hybrid | 10 | 4/11 | 2 | 2 | 3 | 7/10 | 5/10 | 7/8 | 9/9 | 8.6 |
| hybrid | 20 | 3/11 | 2 | 2 | 4 | 9/10 | 7/10 | 8/9 | 9/10 | 14.9 |

## Correct answers by category

| Setup | top-k | cross_match | out_of_scope | single_fact | within_match |
|---|---:|---:|---:|---:|---:|
| no_retrieval | – | 0/4 | 1/1 | 0/2 | 0/4 |
| bm25 | 5 | 1/4 | 1/1 | 1/2 | 0/4 |
| bm25 | 10 | 1/4 | 1/1 | 1/2 | 0/4 |
| bm25 | 20 | 0/4 | 1/1 | 2/2 | 1/4 |
| dense | 5 | 1/4 | 0/1 | 1/2 | 1/4 |
| dense | 10 | 1/4 | 0/1 | 2/2 | 0/4 |
| dense | 20 | 1/4 | 0/1 | 2/2 | 0/4 |
| hybrid | 5 | 1/4 | 0/1 | 2/2 | 1/4 |
| hybrid | 10 | 1/4 | 0/1 | 2/2 | 1/4 |
| hybrid | 20 | 1/4 | 0/1 | 2/2 | 0/4 |

## Per question

✓ correct · ½ partial · ? abstained · ✗ wrong

| Question | Category | no_retrieval k0 | bm25 k5 | bm25 k10 | bm25 k20 | dense k5 | dense k10 | dense k20 | hybrid k5 | hybrid k10 | hybrid k20 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| easy-1 | single_fact | ? | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| easy-2 | within_match | ? | ? | ? | ✓ | ✓ | ✗ | ✗ | ✓ | ✓ | ? |
| easy-3 | within_match | ? | ? | ? | ½ | ½ | ½ | ½ | ½ | ½ | ½ |
| intermediate-1 | single_fact | ? | ✗ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ |
| intermediate-2 | within_match | ? | ? | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| intermediate-3 | within_match | ? | ½ | ½ | ✗ | ✗ | ½ | ✗ | ✗ | ½ | ½ |
| hard-1 | cross_match | ? | ½ | ½ | ½ | ✗ | ✗ | ½ | ✗ | ✗ | ✗ |
| hard-2 | cross_match | ? | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| hard-3 | cross_match | ? | ? | ? | ? | ? | ? | ? | ? | ? | ? |
| hard-4 | cross_match | ? | ? | ✗ | ? | ? | ? | ✗ | ? | ? | ✗ |
| god-1 | out_of_scope | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

## Manual overrides

| Answer | Automatic | Final | Reason |
|---|---|---|---|
| `hard-1 bm25 k5` | correct | partial | Concludes 'Germany won the most matches, with 2 wins'; misses the Côte d'Ivoire tie (named only in its match list) and says Ecuador won the 0-0 match 34. |
| `hard-1 bm25 k10` | correct | partial | Concludes Germany alone, with 3 wins; misses the Côte d'Ivoire tie. |
| `hard-1 bm25 k20` | correct | partial | Concludes 'Germany and Ecuador' tied on 2 wins; Germany is right, Ecuador is wrong and Côte d'Ivoire is missing. |
| `hard-1 dense k5` | partial | wrong | Concludes 'Ecuador won the most matches'; Germany is matched only from the label 'Ecuador vs Germany'. |
| `hard-1 dense k10` | correct | wrong | Concludes Ecuador won the most matches; both expected teams appear only in its match list. |
| `hard-1 dense k20` | correct | partial | Concludes a tie between Germany and Curaçao on 2 wins; Germany is right, Curaçao is wrong and Côte d'Ivoire is missing. |
| `hard-1 hybrid k5` | correct | wrong | Concludes Ecuador won the most matches, with 1 win; both expected teams appear only in its match list. |
| `hard-1 hybrid k10` | correct | wrong | Concludes Ecuador won the most matches, with 2 wins; both expected teams appear only in its match list. |
| `hard-1 hybrid k20` | correct | wrong | Concludes Ecuador won the most matches (2 wins, others 1); both expected teams appear only in its match list. |
