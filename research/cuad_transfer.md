# Does the Wikipedia position effect transfer to commercial contracts?

On two Wikipedia samples, retraining without explicit passage position improved first-passage retrieval by 17.1 and 16.1 percentage points. We froze the [cross-domain protocol](cuad_protocol.md) before scoring the authors' CUAD test split. CUAD is an expert-annotated commercial contract review benchmark. These labels concern clauses in agreements. They do not establish performance on statutes, jurisdiction-specific obligations or regulatory advice.

## Design

Of 4,182 contract/category questions across 102 contracts, 1,244 contained reference spans and entered the retrieval analysis. The other 2,938 had no annotated answer; this study did not evaluate rejection of absent clauses. All supplied positive spans matched the source offsets. Each contract received equal weight. The methods used identical question text and overlapping windows of 160 whitespace tokens at stride 120. A midpoint hit localizes any annotated span to a window. A complete-span hit requires a window containing the entire span. The contract-macro complete-span ceiling was 94.0%.

| Method | Midpoint first | Midpoint in five | Complete span first | Complete span in five |
|---|---:|---:|---:|---:|
| Original order | 33.5% | 45.4% | 33.3% | 44.5% |
| BM25 | 34.6% | 61.8% | 31.0% | 56.7% |
| Frozen learned retriever | 33.6% | 73.1% | 30.4% | 68.5% |
| Retrained without explicit position | 34.0% | 61.5% | 30.7% | 56.5% |

## Locked comparisons

The primary rank-one midpoint effect of removing explicit position was +0.39 percentage points (pointwise paired 95% contract-bootstrap interval −2.38 to +3.37). BM25 minus frozen at rank one was +0.93 points (−1.94 to +3.96); removing position for complete-span rank one gave +0.28 points (−2.32 to +3.06). All three two-sided sign-flip tests had Holm-adjusted p = 1.00. The intervals allow small effects; none supports a gain comparable to the earlier 16-point estimate. The cross-study difference itself is descriptive: annotation targets, segmentation, topics and document type change together.

## Exploratory category sensitivity

After inspecting the aggregate results we removed Document Name, Parties, Agreement Date and Effective Date using the category suffix of the published question ID. This left 877 answerable queries across 93 contracts. Recomputing contract-macro midpoint hit@5 yielded BM25 74.8%, position ablation 73.7%, frozen 65.2%, and original order 17.4%. The corresponding full-set values were 61.8%, 61.5%, 73.1% and 45.4%. The leader changes with the evaluation mix. This subset was selected after inspection, changes both category and contract composition, and needs independent replication. It cannot identify a causal mechanism.

## Reproduction and limits

Run with Python 3.12, NumPy 2.3.5 and scikit-learn 1.8.0. Use the release's Natural Questions reproduction extract and the [authors' CUAD archive](https://github.com/TheAtticusProject/cuad/blob/main/data.zip). The script verifies both SHA-256 digests. Each saved case contains its contract, query ID, candidate-window count, and first relevant rank for each method and outcome. Source documents are not redistributed here.

```sh
OPENBLAS_NUM_THREADS=1 python tools/cuad_transfer.py nq-observed.json.gz data.zip research
```

[Per-case results](cuad_cases.jsonl) · [Numerical report](cuad_results.json) · [Evaluation code](../tools/cuad_transfer.py)

All comparisons are conditional on supplying the correct contract. Repeated question templates and possible document families limit generalization; whole-contract resampling does not account for dependencies between related contracts. The public benchmark, absence of an independent replication team, and lack of reviewer outcome data limit broader claims.
