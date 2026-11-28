# Staging export incident drill

On 28 November 2026, an authenticated Chromium monitor detected an incorrect reviewer source in a downloaded JSON file. An independent GitHub workflow validated the incident record and generated the maintainer’s ordinary failed-workflow email.

## Deployment and fault

The temporary staging server ran the application from production release `800523a8d70a43a613d68d9f36d963baeeda6296` on a GitHub-hosted Ubuntu runner. A loopback gateway challenged anonymous requests with HTTP 401. The monitor used a fresh staging-only viewer credential. Before fault injection it submitted a synthetic two-passage article, selected source 1, and verified the downloaded JSON and metrics.

The staging fault changed the exported reviewer source to 2. The monitor downloaded the file and verified that correcting just this field made the original production validator pass. Staging used the real Streamlit application and model. The authentication gateway and its identity were specific to the drill. Production stayed on the original revision.

## Timeline

All times below use UTC on 2026-11-28. GitHub and Gmail report mail events to whole seconds.

| UTC | Observed event |
|---|---|
| 15:19:48.794 | Baseline export passed and the anonymous request received HTTP 401. |
| 15:19:48.795 | Fault rollout began. |
| 15:19:49.517 | Faulty Streamlit version became ready. |
| 15:21:14.904 | The authenticated browser downloaded source 2 after selecting source 1. |
| 15:21:23.799 | The independent alert workflow validated the detection artifact. |
| 15:21:47 | GitHub sent the failed-workflow notification. |
| 15:21:48 | Gmail’s inbound server accepted it. |
| 15:21:49 | Gmail recorded final receipt. The message carried the Inbox label and appeared under Updates. |
| 15:25:15.598 | The four-minute acknowledgment wait expired and automatic rollback began. |
| 15:25:28.092 | A new browser session verified the correct export and the aggregate metrics download. |

## Outcome

| Measurement | Result |
|---|---|
| Fault rollout to detection | 86.109 s |
| Detection to final inbox receipt | Approximately 34 s |
| Human acknowledgment in the four-minute window | Unconfirmed. The responder reported twice that the alert was not visible. |
| Rollback start to verified recovery | 12.494 s |
| Fault rollout to verified recovery | 339.297 s, including the acknowledgment wait |

The staging revert commit `3e6806081fd07ad46f1841746bc64fac023932bf` restored the complete Git tree `b1142840d15e624058c6134e464889f45f088c71`, identical to the known-good tree. The recovery probe parsed the downloaded review, verified the selected source and retrieved the expected metric families. The hosted staging job completed successfully. The independent alert job deliberately ended in failure after validating the incident, which exercised the normal GitHub notification route.

**Operational finding.** Email delivery worked. The responder could not find the message during the drill, so timely human response remains unverified. A repeat drill through a channel visible to the responder should measure acknowledgment and escalation. These timings describe one staged incident and the hosted runner's authentication gateway. Continuous monitoring inside the private Streamlit deployment is a separate operational requirement.

## Evidence

- [Hosted staging and recovery run](https://github.com/SLRICHRIS/navikrtam/actions/runs/46159218279)
- [Independent alert run](https://github.com/SLRICHRIS/navikrtam/actions/runs/46159218276)
- [Detection artifact](https://github.com/SLRICHRIS/navikrtam/actions/runs/46159218279/artifacts/15268972915) with SHA-256 `1a0fd98da65eead200122bc70109bb38eb8971e83bcf6a83d0d9fe2be2b1a8a2`
- [Recovery timeline and probe artifacts](https://github.com/SLRICHRIS/navikrtam/actions/runs/46159218279/artifacts/15268608517) with SHA-256 `9d35b5ff362f23231dda36cfef438ac665af0ae080c32c959886b0857f599476`
- [Drill harness at the tested branch commit](https://github.com/SLRICHRIS/navikrtam/tree/b6adb0a03494bb47ee90c7b1b4073660f92cdb3a/ops/drill)
