# Blinded passage-review study

Does changing the order of five passages help an English reader identify the supporting source sooner, without increasing acceptance of unsupported evidence? This prospective, fixed-corpus pilot compares navīkṛtam's deployed default retriever with BM25. It measures the contribution of passage order. Both conditions use the same interface and texts and hide scores and model predictions.

## Coordinator instructions

1. Open the private [study page](https://navikrtam.streamlit.app/Reviewer_study) with an authorized Streamlit viewer account. Use `PILOT-PRACTICE` for rehearsal. Anyone who has practiced, read the scoring key or inspected the question bank should use the practice code only.
2. Enroll up to 32 independent adult volunteers who can read English. Give each person the next unused code from the coordinator's private enrollment sheet, in row order. Send each volunteer only their code and the study link. Verify private viewer access first. Keep any contact list separate from response files. Agree on a private return channel with each volunteer before they start.
3. Ask each person to work alone on one device, using only the supplied text. Give the same instructions to all participants. Do not explain the ranking conditions or give hints on specific items. The participant can pause between questions, withdraw, and decide whether to return a partial file.
4. Record how many codes were issued, how many volunteers withdrew, and how many files came back. Keep one verified export per enrolled participant. Reconcile duplicate, partial, or edited returns before analysis. The files use participant IDs and are unsigned. Only the coordinator can confirm who supplied them. Keep individual responses outside the source repository.
5. Analyze the returned files from this study version with the command below. A run with no inputs reports zero completions and leaves both effect estimates empty. Keep the release commit alongside the aggregate output. Report the actual enrollment and missing-file counts separately.

```sh
python research/reviewer_study/analyze.py --provenance human --output summary.json reviewer-exports/*.json
```

**Invitation text.** We are studying how people locate evidence in short English passages. You will read 24 questions, select a passage or choose “Insufficient evidence,” and privately return a file with your choices and response times. Each question allows up to three minutes, with breaks between questions. Taking part is voluntary. You may stop at any point.

## Locked design

The [corpus description](CORPUS.md) records question sources, licensing, pre-enrollment screening, source digests and reproduction commands.

| Design choice | Specification |
|---|---|
| Cases | 24 questions from 24 distinct SQuAD 2.0 Wikipedia articles. Twelve have annotated supporting text. Twelve are labeled unanswerable within the supplied paragraph. Each paragraph is divided into five snippets. Readers use the whole paragraph for context and identify the snippet containing the supporting evidence. |
| Intervention | Frozen displayed orders produced by the deployed default article retriever and the repository's BM25 baseline. Both arms display all five snippets. The selector's prediction and the optional experimental reranker are outside this comparison. |
| Assignment | Each person sees each case once, with six supported and six unsupported cases per arm. Two complementary arm assignments cross with forward and reverse case order to make four forms. Each consecutive block of four enrollment codes contains a random permutation of the four forms. Across a complete block each case appears twice under each method. |
| Masking | The participant sees numbered passages, the question, and identical controls in both conditions. The coordinator and scoring software can recover assignment. The app gives no correctness feedback. |
| Planned enrollment | 32 volunteers, giving eight per form if everyone completes. This is a feasibility target. A minimum detectable effect or a clinically relevant equivalence margin has not been established. Keep incomplete enrollment labeled interim. |
| Observation | The clock starts when the server handles “Start question” and ends when it receives a submitted choice. Rendering and network delay are part of the observed interval. At 180 seconds the trial times out. Between-question breaks are untimed. Closing the tab can lose the session. |

## Endpoints and interpretation

The fixed orders differ on 20 of 24 questions. On five of the twelve supported questions the reference snippet changes rank. Keep all 24 cases in the primary analysis, including ties in ordering. This modest difference between the two conditions limits the effect this pilot can detect.

1. **Time to a correct source on supported questions.** Use elapsed seconds for a correct choice. Score an incorrect choice, abstention, or timeout as 180 seconds. This capped measure prevents an arm from appearing faster by dropping its failures. Report correct, incorrect, abstained, and timed-out counts alongside the mean.
2. **Acceptance of unsupported evidence.** On unsupported questions, count any selected passage as an acceptance. The denominator is all six unsupported cases in that person's arm. Timeouts and explicit “Insufficient evidence” both contribute zero acceptances. Report these counts separately so high timeout rates are visible.

For each endpoint, compute one navīkṛtam-minus-BM25 difference per completed reviewer, then average reviewers equally. For acceptance, multiply a difference in proportions by 100 to report percentage points. Lower values favor navīkṛtam for both endpoints. Do not claim that the method helps reviewers on the strength of speed alone, especially if unsupported acceptance increases.

Report the two marginal descriptive 95% percentile intervals from 10,000 resamples of reviewers within form, with seed 20261128. Each interval requires at least two completers per form and some within-form variation. These intervals describe this fixed question set. Incomplete sessions are counted and excluded from the two primary estimates. Report attrition by form where available and flag selective completion. Neither practice nor automated sessions contribute to human estimates. A small or imprecise difference does not establish equivalence.

The cases represent short, supplied Wikipedia paragraphs. The trial cannot establish full-document retrieval quality, performance on legal documents, or whether reviewers would benefit from seeing the neural selector's suggestion. Document changes to the case set or scoring rules under a new study version before pooling any further sessions.
