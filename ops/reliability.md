# Operating navīkṛtam on Streamlit Community Cloud

The production user journey starts with a new browser session and ends with a downloaded evidence review. The deployment source is the main branch of SLRICHRIS/navikrtam, entry point streamlit_app.py. The Streamlit application calls the retriever and selector in its own process. The separate HTTP API is outside this deployment.

## Release and verification

1. Open a pull request. Review **Installed wheel and Streamlit app** and **live-review**. The first job installs the locked environment, tests an installed wheel outside the source checkout, and exercises the Streamlit runtime. On pull requests the second job starts a candidate server on loopback and tests it with Chromium.
2. Squash-merge the reviewed change after both jobs pass. Record the last healthy main revision and the merged SHA in the release or incident record. GitHub Actions results are visible in the [release checks](https://github.com/SLRICHRIS/navikrtam/actions/workflows/release-checks.yml) and [browser checks](https://github.com/SLRICHRIS/navikrtam/actions/workflows/live-review.yml).
3. On main, the browser job opens the hosted application, verifies the full source revision, submits two synthetic passages, selects the supporting source and parses the downloaded JSON. It checks the question, original source texts and IDs, ranking membership, model identity, decision and reviewer selection. A successful model abstention is valid. If the revision is pending, the probe retries within a bounded rollout window. GitHub Actions also schedules the same check every six hours. Dispatch it against main for an on-demand verification.
4. Treat a successful candidate and a failed hosted probe as an unverified rollout. Read the failed step, check the Streamlit build log, and compare **Process metrics → Source revision** with the expected SHA. Check whether the outage comes from an incomplete rollout, dependency installation, model loading, the review form or the export. Reproduce with synthetic input. Keep submitted user text and downloaded user reviews out of incident logs.

## Initial objectives and measurement limits

| User-facing indicator | Initial internal target | Measurement |
|---|---|---|
| Successful valid submissions / all eligible submissions | 99.5% over a rolling 28 days | A completed selection or abstention is successful. Count service errors and incomplete responses against the objective. Track rejected client input separately. |
| Successful submissions completed in 2.5 seconds | At least 95% over a rolling 28 days | Use the successful-request latency histogram. The app reports a bucket upper bound for p95; it measures server-side work. |
| Hosted journey | Pass after each release | A fresh browser must reach the expected revision and finish the JSON download. The six-hour sample is a coarse availability signal. |

These are proposed operating objectives. Every successful browser job saves aggregate Prometheus counters and timestamped probe metadata as a GitHub Actions artifact for 35 days. In-process counters reset on restart. Sparse snapshots can miss a reset and cannot reconstruct every submission. Sustained compliance requires a timestamped external metric store, aggregation across process lifetimes, and monitoring outside the app for failures that never reach its callback. A six-hour probe cannot establish 99.5% availability or page an operator promptly. Set an accountable responder and verify their notification path before making a customer commitment.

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

Review the revert diff, run the candidate checks, then merge and wait for the hosted browser probe against the **new revert SHA**. For a release containing several dependent commits, revert them in reverse dependency order on the same branch. If other releases intervened, inspect conflicts and preserve unrelated changes. Restarting the app alone does not change its source revision.

Record the first failure time, affected user action, previous healthy revision, released and recovered revisions, and time of the first successful post-recovery probe. A review download or manual test is evidence for that particular journey. Keep findings about availability over time separate from one successful check.
