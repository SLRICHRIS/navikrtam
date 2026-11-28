# Research index

These studies ask three questions. Can a retriever put useful evidence in a short list? Does the advantage transfer to another document type? Can the neural selector tell when a passage supports an answer?

| Study | Design and result | Reproduce |
|---|---|---|
| [Wikipedia transfer](transfer.md) | On 960 SQuAD questions, BM25 ranked the reference paragraph first on 779, the retriever trained without explicit position on 754, and the frozen retriever on 590. | [Script](../tools/external_retrieval_study.py) · [Results](transfer_results.json) |
| [Matched answerability](answerability.md) | Each of 700 paragraphs was paired with one supported and one unsupported question. The selector's paired concordance was 52.9%, with half credit for ties (95% interval 49.4–56.3%). | [Script](../tools/paired_answerability.py) · [Results](answerability_results.json) |
| [Paired statistical analysis](paired_inference.md) | Six post hoc comparisons used article-level sign flips and Holm adjustment. At rank one, BM25 beat the frozen retriever on 46 of 48 articles, with two ties. | [Script](../tools/paired_inference.py) · [Results](paired_inference.json) |
| [Position replication](position_replication.md) | On 1,000 questions across 100 new Wikipedia articles, retraining without explicit passage position improved rank-one retrieval by 16.1 percentage points (95% interval 12.6–19.7). | [Locked protocol](position_protocol.md) · [Script](../tools/position_replication.py) · [Results](position_results.json) |
| [Commercial contract transfer](cuad_transfer.md) | On 1,244 answerable CUAD questions across 102 contracts, the same rank-one comparison yielded +0.4 percentage points (95% interval −2.4 to +3.4). | [Locked protocol](cuad_protocol.md) · [Script](../tools/cuad_transfer.py) · [Results](cuad_results.json) |

## Human reviewer study

The [blinded reviewer study](reviewer_study/README.md) compares navīkṛtam and BM25 on time to a correct source and acceptance of unsupported evidence. Its protocol, materials and analysis are separate from the completed benchmark studies.

## Interpreting the evidence

**Retrieval.** Rank-one and top-five measures describe where a reference passage appears. The Wikipedia studies supply the relevant article. The contract study supplies the relevant agreement and averages results equally across contracts. Its primary measure counts a window containing the midpoint of any annotated clause. A second measure requires the entire span.

**Selection.** The neural selector makes a separate decision after retrieval. It can choose a source or abstain. Its score has not been calibrated for factual correctness. The matched-question study evaluates this decision with the paragraph held fixed.

**Scope.** The locked protocols were committed before scoring their respective samples. The statistical reanalysis and the CUAD metadata-category sensitivity analysis are exploratory. The studies measure benchmark performance. Reviewer time, missed clauses in practice, and downstream legal outcomes remain unmeasured.

Each study report gives its dataset inputs, sampling rules, reproduction command and per-case output. The reproduction scripts expect the pinned source archives identified in the reports.
