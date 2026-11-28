# navīkṛtam project overview

A reviewer has an English document and a question. navīkṛtam ranks the document’s passages on CPU and lets the reviewer inspect the wording behind each source. The distinctive part of the workflow is the exported review record. It keeps the experimental selector’s prediction, including abstention, alongside the human’s decision and the text each source ID refers to.

## A review you can inspect

**Which cabinet holds the blue lantern lens?**

In this three-passage synthetic museum inventory, the retriever returned source IDs **2, 1, 3**. Source 2 explicitly gives **cabinet C-14**. The reviewer selected it, while the model returned `abstain`. The screenshot and unedited JSON download were captured from the running app at revision `c32b171` using the released v0.1.2 weights. [Download record](example-review.json) · [Application at the demonstrated revision](https://github.com/SLRICHRIS/navikrtam/blob/c32b17132c7444b96ae6cfe75ca75ed650fba00e/streamlit_app.py)

![The synthetic inventory review shows the question, the supporting sentence, the reviewer’s choice and a separate model abstention.](review-workflow.png)

## How a decision reaches the export

| Component | Responsibility |
|---|---|
| Article retriever | Scores the passages in a supplied article and returns up to five source IDs. [Implementation](../pool_retrieval.py) |
| Neural selector | Scores the shortlisted candidates and can abstain at the release threshold. NumPy runs the model on CPU. [Model and release evaluation](../SELECTOR_RELEASE.md) |
| Streamlit review | Lets the reviewer inspect the sources, choose supporting evidence or record insufficient evidence, and download the review. [Run the app locally](../README.md#run-locally) |

## What the benchmarks establish

BM25, a lexical baseline, ranked the reference first on **77.9%** of 1,000 Wikipedia questions, compared with **58.0%** for the deployed retriever. Retraining without explicit passage-position features raised the result to **74.1%**, a **16.1 percentage-point** gain over the deployed model (95% interval 12.6–19.7). On a separate 102-contract study, the deployed retriever located an annotated clause midpoint in its first five windows **73.1%** of the time, compared with **61.8%** for BM25. That ordering changed when four metadata categories were excluded. [Wikipedia replication](../research/position_replication.md) · [Contract study](../research/cuad_transfer.md)

For the separate question of whether a paragraph supports an answer, the neural selector achieved **52.9% paired concordance** on 700 matched pairs (95% interval 49.4–56.3%). The interval includes chance. A blinded study protocol measures whether the passage ordering actually helps people find a correct source faster and how often they accept unsupported evidence. A human-benefit claim requires completed reviewer results. [Answerability study](../research/answerability.md) · [Human study protocol](../research/reviewer_study/README.md)

## Engineering and maintenance evidence

| Evidence | What a reviewer can verify |
|---|---|
| Packaged install and automated tests | At revision `c32b171`, the release job built and installed the wheel, tested both CLI example decisions from a clean directory, and passed **20 tests**. [Recorded job](https://github.com/SLRICHRIS/navikrtam/actions/runs/46161271365/job/141028899697) · [Current workflow history](https://github.com/SLRICHRIS/navikrtam/actions/workflows/release-checks.yml) |
| Browser interaction | Chromium submitted a synthetic article to the pull-request candidate, selected a source, downloaded the review, and validated the JSON. [Recorded browser job](https://github.com/SLRICHRIS/navikrtam/actions/runs/46161167787/job/141028616154) |
| Incident recovery | A staging monitor detected an incorrect source ID **86.1 seconds** after fault injection. A fresh browser verified a correct download **12.5 seconds** after rollback began. The incident record distinguishes inbox delivery from human acknowledgment, which remained unconfirmed. [Dated drill report](https://github.com/SLRICHRIS/navikrtam/blob/ba8ac4cde65a8aec593dc482d1c2db908618142d/ops/drill-report.md) |
| Ongoing changes | Pull requests, commit dates, and workflow results provide a verifiable activity history. The operating guide covers the private app’s sign-in boundary, release checks and rollback. [Activity](https://github.com/SLRICHRIS/navikrtam/commits/main/) · [Pull requests](https://github.com/SLRICHRIS/navikrtam/pulls?q=is%3Apr+is%3Amerged) · [Runbook](../ops/reliability.md) |

For a hands-on assessment, the repository includes the weights and both CLI examples. The hosted Streamlit app uses viewer sign-in. [Local setup](../README.md#run-locally) · [Hosted app](https://navikrtam.streamlit.app/)
