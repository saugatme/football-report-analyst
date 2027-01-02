# Evaluation run colab-qwen14b

Model `qwen2.5:14b`, embeddings `nomic-embed-text`, context 16384 tokens, machine `colab-t4`, commit `fcfa0e3`.

**Small sample:** 11 questions (3-4 per category). Differences between setups show direction only and are not statistically significant.

## Overall

| Setup | top-k | Correct | Partial | Abstained | Wrong | Recall (any) | Recall (all) | Citation supported | Citation grounded | Mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| no_retrieval | – | 1/11 | 0 | 10 | 0 | – | – | – | – | 11.1 |
| bm25 | 10 | 3/11 | 2 | 4 | 2 | 5/10 | 4/10 | 5/7 | 8/8 | 18.0 |
| dense | 10 | 2/11 | 1 | 2 | 6 | 7/10 | 4/10 | 7/8 | 9/9 | 24.8 |
| hybrid | 10 | 5/11 | 2 | 1 | 3 | 7/10 | 5/10 | 7/9 | 10/10 | 17.6 |

## Correct answers by category

| Setup | top-k | cross_match | out_of_scope | single_fact | within_match |
|---|---:|---:|---:|---:|---:|
| no_retrieval | – | 0/4 | 1/1 | 0/2 | 0/4 |
| bm25 | 10 | 1/4 | 1/1 | 1/2 | 0/4 |
| dense | 10 | 0/4 | 0/1 | 1/2 | 1/4 |
| hybrid | 10 | 1/4 | 0/1 | 2/2 | 2/4 |

## Per question

✓ correct · ½ partial · ? abstained · ✗ wrong

| Question | Category | no_retrieval k0 | bm25 k10 | dense k10 | hybrid k10 |
|---|---|---|---|---|---|
| easy-1 | single_fact | ? | ✓ | ✓ | ✓ |
| easy-2 | within_match | ? | ? | ✓ | ✓ |
| easy-3 | within_match | ? | ✗ | ✗ | ✗ |
| intermediate-1 | single_fact | ? | ? | ✗ | ✓ |
| intermediate-2 | within_match | ? | ✗ | ✗ | ✓ |
| intermediate-3 | within_match | ? | ½ | ½ | ½ |
| hard-1 | cross_match | ? | ½ | ✗ | ½ |
| hard-2 | cross_match | ? | ✓ | ✗ | ✓ |
| hard-3 | cross_match | ? | ? | ? | ✗ |
| hard-4 | cross_match | ? | ? | ? | ? |
| god-1 | out_of_scope | ✓ | ✓ | ✗ | ✗ |

## Manual overrides

| Answer | Automatic | Final | Reason |
|---|---|---|---|
| `easy-3 bm25 k10` | partial | wrong | Concludes the Germany goalkeeper had the most involvement (50 vs 30); the matched 63 is from its reading of the timeline. |
| `intermediate-1 dense k10` | partial | wrong | Gives Germany 49.5% but invents 50.5% for Côte d'Ivoire (100 minus 49.5) and concludes Côte d'Ivoire had more possession. |
| `intermediate-3 bm25 k10` | correct | partial | Answers Manuel NEUER alone; the other 100% players appear only in its list of every player's percentage. |
| `intermediate-3 dense k10` | correct | partial | Answers BONNY, DOUE, RUEDIGER and wrongly Yahia FOFANA; NEUER and UNDAV are only in its working. |
| `hard-1 bm25 k10` | correct | partial | Concludes Germany alone, with 3 wins (says Germany won match 56); misses the Côte d'Ivoire tie. |
| `hard-1 dense k10` | abstained | wrong | Concludes 'Ecuador won the most matches' before hedging; both expected teams appear only in its match list. |
| `hard-1 hybrid k10` | correct | partial | Concludes 'Ecuador and Germany' tied on 2 wins; Germany is right, Ecuador is wrong and Côte d'Ivoire is missing. |
| `hard-2 dense k10` | correct | wrong | Concludes Curaçao scored 2 goals (adds a goal in match 55, lost 0-2); the matched '1' is from its working. |
