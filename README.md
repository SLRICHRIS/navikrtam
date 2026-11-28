---
license: apache-2.0
language:
  - en
datasets:
  - google-research-datasets/natural_questions
tags:
  - passage-ranking
  - information-retrieval
  - numpy
---

# navīkṛtam

navīkṛtam helps a reviewer find supporting passages in an English document. Its CPU-based retriever builds a shortlist. A separate 1,020,197-parameter neural selector scores up to five passages and can abstain. The reviewer inspects the source text and records which passage supports the answer, or marks the evidence insufficient.

[Open the Streamlit app](https://navikrtam.streamlit.app/) · [Research index](research/README.md) · [Operations runbook](ops/reliability.md) · [Selector v0.1.2 release details](SELECTOR_RELEASE.md)

## Try it

1. Open the app and choose a built-in example, paste up to five candidate passages, or expand **Retrieve from a full article** and paste passages in their original order.
2. Rank the passages and inspect the source text. The experimental model suggestion appears separately from the reviewer's decision.
3. Choose a supporting source or **Insufficient evidence**. Download the review as JSON to retain the question, source passages, ranking, model prediction and reviewer decision.

## What the evaluations show

| Task | Result | Interpretation |
|---|---|---|
| Rank paragraphs in a supplied Wikipedia article | On 1,000 questions, BM25 ranked the reference first for 77.9%, the retriever trained without explicit position for 74.1%, and the deployed retriever for 58.0%. | Explicit position reduced first-place accuracy in this setting. [Replication](research/position_replication.md) |
| Locate clauses in a supplied commercial contract | Across 102 contracts, the deployed retriever placed an annotated clause midpoint in its first five windows 73.1% of the time. BM25 reached 61.8%. | The ranking depended on the category mix. BM25 led in an exploratory subset excluding four metadata categories. [Contract study](research/cuad_transfer.md) |
| Distinguish supported from unsupported questions | With the paragraph held fixed, the selector achieved 52.9% paired concordance (95% interval 49.4–56.3%). | Evidence sufficiency still requires human review. [Answerability study](research/answerability.md) |

## Run locally

From the repository root, use Python 3.12 to start the same Streamlit entry point used by the hosted app.

```sh
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

To run the neural selector from the command line on the bundled example, run the following.

```sh
python -m pip install .
python -m ncm_sd_rag --input examples/request.json
```

Supply a question and up to five candidates in retrieval order. Each candidate requires a unique string `id` and passage `text`. A `title` is optional. The example returns `abstain` because the best passage score falls below the release threshold.

## Repository guide

| Entry point | Purpose |
|---|---|
| [Streamlit app](streamlit_app.py) | Retrieve, compare and review passages |
| [Article retriever](pool_retrieval.py) | Score paragraphs from one article using the learned retrieval model |
| [Neural selector](ncm_sd_rag/selector.py) | Load verified weights and select a source or abstain |
| HTTP service (`POST /v1/rank`) | Serve programmatic ranking requests |
| [Research index](research/README.md) | Find study protocols, benchmark results, scripts and limitations |
| [Selector release record](SELECTOR_RELEASE.md) | Inspect checkpoint provenance, training data, release evaluation and licensing |

Original model code and weights are distributed under Apache-2.0 to the extent of contributors' rights. Dataset and example passages retain their respective attribution and license terms. [License](LICENSE)
