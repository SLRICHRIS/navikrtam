# Prospective replication of passage-position effects

The [protocol](position_protocol.md) was committed before scoring. We drew 1,000 unique questions from 100 English Wikipedia articles in the SQuAD v1.1 training file, using it exclusively for external evaluation. Normalized title and question exclusions covered the Natural Questions extract and both prior SQuAD development sets. Each article contributed ten questions. Title/text matching cannot detect every near-duplicate. The known article is supplied; retrieval does not search across articles.

| Method | Reference first | Reference in top five | Mean reciprocal rank |
|---|---:|---:|---:|
| Frozen retriever | 58.0% | 88.1% | 0.713 |
| Same retriever, explicit positions permuted | 60.7% | 88.0% | 0.729 |
| Retrained without explicit positions | 74.1% | 94.0% | 0.832 |
| BM25 | 77.9% | 94.8% | 0.852 |

The retrained control improved first-place accuracy by 16.1 percentage points (pointwise 95% article-bootstrap interval 12.6 to 19.7; two-sided Holm-adjusted Monte Carlo p = 0.00001). This replicates the earlier 17.1-point improvement on separate article titles. BM25 remained descriptively strongest.

In a distinct within-model intervention we jointly reassigned the two explicit position features 20 times per article while preserving texts, other features and tie order. Natural minus permuted first-place accuracy was −2.70 points (95% interval −5.29 to −0.15; adjusted p = 0.0431). This smaller result lies close to the decision boundary. Shuffled metadata can produce feature combinations that are rare in natural articles. Its effect does not estimate the gain from retraining or the effect of editorially rearranging real articles.

The model trained without position receives identical features across all 20 permutations; the script verifies this for every question. It checks that the batched scorer exactly matches deployed tree scores on each original pool. Reciprocal rank is the inverse of the reference paragraph's rank, averaged over questions. The 20 permutations are repeated measurements. Article-level inference uses 100 units. These tests do not measure abstention, legal evidence sufficiency, or transfer beyond Wikipedia.

## Reproduce

Use Python 3.12, NumPy 2.3.5 and scikit-learn 1.8.0. Supply the pinned Natural Questions extract and the three SQuAD JSON files. The script verifies each digest.

```sh
OPENBLAS_NUM_THREADS=1 python tools/position_replication.py nq-observed.json.gz dev-v1.1.json dev-v2.0.json train-v1.1.json research
```

[Per-question ranks](position_cases.jsonl) · [Results](position_results.json) · [SQuAD v1.1 training file](https://rajpurkar.github.io/SQuAD-explorer/dataset/train-v1.1.json)
