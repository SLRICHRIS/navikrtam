# Article-level paired statistical analysis

These six exploratory contrasts reuse the two published external evaluations. They were selected after the original results were known. Holm adjustment addresses the six listed comparisons; it cannot correct for the wider research and model selection process.

## Methods

Each article contributes its mean paired difference across 20 observations. For transfer these are questions, and for answerability these are matched pairs sharing a paragraph. The estimand weights articles equally. The primary two-sided Monte Carlo test flips the sign of each whole article difference (199,999 draws; seed 20261128; plus-one correction). Its null assumes independent articles and sign-exchangeable article differences. This is a model-based assumption, since algorithms were not randomly assigned. Holm controls familywise error across all six primary tests. The percentile intervals use 20,000 whole-article bootstrap draws; each interval has nominal 95% coverage individually.

As sensitivity checks, the results file gives an exact two-sided article sign test excluding ties, and the range of point estimates after omitting one article at a time. The sign test examines consistency of direction across articles and can have low power with many ties. Its p-values are descriptive and unadjusted. Neither inference method measures uncertainty across retraining seeds or generalization beyond the benchmark sampling frame.

| Contrast (first minus second) | Difference in percentage points | Pointwise 95% interval | Holm-adjusted p | Articles positive / negative / tied |
|---|---:|---:|---:|---:|
| BM25 vs frozen, rank 1 | +19.69 | +16.15 to +23.44 | 0.00003 | 46 / 0 / 2 |
| BM25 vs frozen, top 5 | +5.83 | +4.06 to +7.60 | 0.00003 | 30 / 2 / 16 |
| Retrained without explicit position vs frozen, rank 1 | +17.08 | +13.33 to +20.94 | 0.00003 | 44 / 3 / 1 |
| Model paired concordance vs 50% | +2.86 | −0.57 to +6.29 | 0.427 | 18 / 11 / 6 |
| Model vs overlap, paired concordance | −2.86 | −8.14 to +2.36 | 0.618 | 14 / 20 / 1 |
| Acceptance of supported vs unsupported questions | +2.00 | −2.00 to +6.00 | 0.618 | 16 / 11 / 8 |

The three small adjusted p-values share the same Monte Carlo resolution. The observed BM25 rank-one advantage extends to 46 distinct articles, with two ties. The uncertainty interval for paired concordance allows a modest positive effect. Establishing practical equivalence to chance would require a justified equivalence margin. These findings concern retrieval and conditional paragraph support on SQuAD; legal or regulatory accuracy requires separate observations.

## Reproduction

Run `python tools/paired_inference.py` from the repository root with NumPy and SciPy installed. The input files contain benchmark identifiers and per-case results. The script regenerates [paired_inference.json](paired_inference.json).
