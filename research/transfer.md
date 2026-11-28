# Does passage position transfer across question-answering datasets?

On the previously examined Natural Questions split, the deployed retriever placed a reference passage in the top five on 74/88 answerable questions versus 60/88 for BM25. We tested whether that advantage transfers to a second benchmark and whether explicit position features help or hurt transfer.

## Design

The existing exported trees were frozen before this study. The external dataset was the public SQuAD v1.1 development set. Candidate pools comprised all paragraphs of the supplied article. The reference was the paragraph to which SQuAD attached the question. Other paragraphs could also contain valid evidence. The experiment concerns retrieval within a known article.

We excluded normalized article-title and question matches with the project's entire Natural Questions extract. We required more than five candidate paragraphs and selected the first 20 eligible questions per article by SHA-256 of question ID. All 48 articles qualified. Each article contributed equally. No SQuAD labels were used for fitting or tuning.

Two additional boosted-tree models used the original training recipe and answerable Natural Questions training rows. One used passage position, length, punctuation and digit counts alone. The other removed the two explicit passage-position features from the full model. BM25 rank and stable tie-breaking can still carry indirect position information. The question-swap diagnostic used another question from the same article with a different annotated paragraph. This deliberately mismatched control measures sensitivity to the query and does not establish semantic reasoning.

## Findings

| Method | Reference paragraph first | Reference paragraph in top five |
|---|---:|---:|
| BM25 | 779/960 | 916/960 |
| Retrained without explicit position | 754/960 | 916/960 |
| Frozen deployed retriever | 590/960 | 860/960 |
| Article order | 34/960 | 165/960 |
| Structure-only model | 30/960 | 158/960 |
| Frozen model given a different question | 11/960 | 135/960 |

The frozen model trailed BM25 by 19.7 percentage points at rank one. A paired percentile bootstrap of 48 articles with 10,000 draws gave a 95% interval of 16.3–23.5 points for BM25's advantage. Removing explicit position improved rank-one accuracy by 17.1 points (95% interval 13.3–20.9). This implicates the use of explicit position in this training recipe. Dataset construction, annotation practices and paragraph segmentation also differ. This design cannot isolate the cause of the difference between benchmarks.

Both datasets use Wikipedia. SQuAD v1.1 contains answerable questions and the experiment supplies the correct article. The results do not estimate open-domain search, regulatory accuracy or the neural selector's ability to abstain. The public development sample has now been inspected. A later model selected using these results needs a new confirmatory sample.

## Reproduce

Use Python 3.12, NumPy 2.3.5 and scikit-learn 1.8.0. Obtain nq-observed.json.gz from the project's reproduction source bundle and the [SQuAD v1.1 development JSON](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json). The script verifies both file digests.

```sh
python tools/external_retrieval_study.py /path/to/nq-observed.json.gz /path/to/dev-v1.1.json research
```

The output includes per-question reference ranks for every method, the question ID used for the swap, article titles, pool sizes and paired bootstrap intervals. The study reports retrieval outcomes on public benchmark questions. No independent human review of alternative correct passages was performed.
