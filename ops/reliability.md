# Operating navīkṛtam on Streamlit Community Cloud

The production user journey starts with a new browser session and ends with a downloaded evidence review. The deployment source is the main branch of SLRICHRIS/navikrtam, entry point streamlit_app.py. The Streamlit application calls the retriever and selector in its own process. The separate HTTP API is outside this deployment.

## Release and verification

1. Open a pull request. Review **Installed wheel and Streamlit app** and **live-review**. The first job installs the locked environment, tests an installed wheel outside the source checkout, and exercises the Streamlit runtime. On pull requests the second job starts a candidate server on loopback and tests it with Chromium.
2. Squash-merge the reviewed change after both jobs pass. Record the last healthy main revision and the merged SHA in the release or incident record. GitHub Actions results are visible in the [release checks](https://github.com/SLRICHRIS/navikrtam/actions/workflows/release-checks.yml) and [browser checks](https://github.com/SLRICHRIS/navikrtam/actions/workflows/live-review.yml).
3. The deployed app is private. On pull requests, main pushes, manual dispatches and the six-hour schedule, the **Signed-out Streamlit access page** job checks that an anonymous visitor to the exact deployment URL reaches Streamlit's sign-in and access prompt. Streamlit can show this prompt for an inaccessible or missing app. A green result verifies the entry page only. GitHub's **live-review** job runs the complete article and export journey on the candidate server for pull requests.
4. After merging, use a fresh signed-in session to verify the **deployed** revision. On a workstation with Python, install `playwright==1.62.0`, run `python -m playwright install chromium`, and run the command below from the updated checkout. Use the full 40-character merged SHA. Sign in as an invited viewer in the temporary browser it opens. If you receive an email sign-in link, open it in the same temporary browser and return to the app tab. The probe checks the source revision, submits two synthetic passages, selects the supporting source, validates the downloaded JSON, and checks the aggregate metric names. The browser closes at the end. Save the resulting probe metadata in the release record. A valid model abstention can coexist with a human source selection.

   ```sh
   python tools/probe_review.py --operator-sign-in --expected-revision FULL_MERGED_SHA --output probe-evidence
   ```

5. If only the candidate or anonymous access page passes, the private rollout is still unverified. If the authenticated journey fails, inspect the Streamlit build log and **Process metrics → Source revision**. Check dependency installation, warm-worker metric compatibility, model loading, the form and the download. Keep credentials, user text and user reviews out of incident records.

## Initial objectives and measurement limits

| User-facing indicator | Initial internal target | Measurement |
|---|---|---|
| Successful valid submissions / all eligible submissions | 99.5% over a rolling 28 days | A completed selection or abstention is successful. Count service errors and incomplete responses against the objective. Track rejected client input separately. |
| Successful submissions completed in 2.5 seconds | At least 95% over a rolling 28 days | Use the successful-request latency histogram. The app reports a bucket upper bound for p95; it measures server-side work. |
| Hosted journey | Pass after each release | An invited viewer must open the expected revision, complete the review and verify the download. Record each release check. The scheduled anonymous access check cannot exercise this path. |

These are proposed operating objectives. Each successful pull-request browser job saves candidate metrics and probe metadata as an artifact for 35 days. An operator-assisted production probe saves separate evidence locally. The scheduled access check has no visibility into production counters. In-process counters reset on restart. Sparse snapshots can miss a reset and cannot reconstruct every submission. Sustained compliance requires a timestamped external metric store, aggregation across process lifetimes, and monitoring outside the app for failures that never reach its callback. For this private pilot, the maintainer is the primary responder. Use failed-workflow email for build, candidate or access-page failures. Before committing to 24/7 support, assign a backup, deploy independent authenticated monitoring and verify acknowledgment and escalation with a controlled page.

For a 99.5% submission objective, the 28-day error budget is 0.5% of eligible submissions. If historical telemetry shows the budget is exhausted, prioritize recovery and reliability fixes before ordinary feature releases. During an incident, inspect eligibility counts and error ratios together; a single failure at low volume can move the ratio sharply. For early capacity planning, use the [local concurrency measurements](../research/article_load.md), then stage representative traffic on infrastructure with the same resource allocation as production.

## Rollback

Use a new revert pull request so other contributors' work and the deployment history remain intact. For a squash-merged release, start from an up-to-date main and replace BAD_SQUASH_SHA with the actual release commit.

```sh
git switch main
git pull --ff-only
git switch -c revert-failed-release
git revert BAD_SQUASH_SHA
git push -u origin revert-failed-release
```

Review the revert diff, run the candidate checks, then merge and run the operator-assisted private production probe against the **new revert SHA**. For a release containing several dependent commits, revert them in reverse dependency order on the same branch. If other releases intervened, inspect conflicts and preserve unrelated changes. Restarting the app alone does not change its source revision.

Record the first failure time, affected user action, previous healthy revision, released and recovered revisions, and time of the first successful post-recovery probe. A review download or manual test is evidence for that particular journey. Keep findings about availability over time separate from one successful check.
