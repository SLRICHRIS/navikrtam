# Can the selector tell when the supplied paragraph supports an answer?

The earlier transfer study tested whether a retriever could find the annotated paragraph. Here the passage is held fixed. Each pair contains an answerable question and a question that SQuAD 2.0 annotates as impossible from that same paragraph. No retrieval, gold answer span, or other passage is available to the model.

## Sampling and controls

We used the public SQuAD 2.0 development data. We excluded normalized question matches with the entire Natural Questions extract and IDs or normalized question matches with the 960 previously evaluated SQuAD 1.1 questions. Paragraphs and articles can recur across studies. Within each eligible paragraph we chose one question per label by hash of question ID. Within each article we chose up to 20 eligible paragraphs by hash of paragraph text. The resulting sample has 20 pairs per article for 35 articles. Results describe this balanced sample of mixed-label paragraphs. Production prevalence and multi-passage behavior can differ.

We used the released FP32 weights (SHA-256 79d5e6cee8e1524a9702c81f0a473befe0ca849b4b66ad1989fd437bdf81640a) and threshold 0.93. No fitting or threshold search used these labels. We also computed an exploratory baseline: the fraction of distinct non-stopword question terms occurring in the paragraph. Within-pair concordance awards one point when the answerable question scores higher and half a point for a tie. Intervals are percentile intervals from 10,000 paired article bootstrap samples.

## Operating point and score ordering

| Decision on the two questions | Pairs |
|---|---:|
| Abstained on both | 516 |
| Selected only for the answerable question | 81 |
| Selected only for the unanswerable question | 67 |
| Selected on both | 36 |

The selector accepted 117/700 supported cases and 103/700 unsupported cases. Balanced accuracy was 51.0%. Precision among accepted cases was 117/220 (53.2%) at this sample's 50% prevalence. The within-pair concordance was 52.9% (article-bootstrap 95% interval 49.4–56.3%). The exploratory overlap baseline achieved 55.7%. The paired difference of model minus overlap was −2.9 percentage points (95% interval −8.1 to +2.4), leaving their ordering uncertain. The result gives little support for interpreting model confidence as evidence sufficiency. Simply moving the global threshold cannot change the within-pair ordering.

## Reproduce

Use Python 3.12 and NumPy. From the project root run the following against the pinned release's Natural Questions archive and the official SQuAD development files. The script verifies file digests and uses the earlier study's saved question IDs for exclusions.

```sh
OPENBLAS_NUM_THREADS=1 python tools/paired_answerability.py nq-observed.json.gz dev-v1.1.json dev-v2.0.json research
```

[Official SQuAD 2.0 development data](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v2.0.json) · [Study results](answerability_results.json) · [Per-pair scores and source IDs](answerability_cases.jsonl)
