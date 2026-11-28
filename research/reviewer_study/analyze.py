"""Analyze blinded review sessions against their sealed assignment manifest."""

import argparse
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path


if __package__:
    from .design import DEADLINE_MS, PLANNED_N as HUMAN_TARGET, STUDY_VERSION, roster, schedule
else:
    from design import DEADLINE_MS, PLANNED_N as HUMAN_TARGET, STUDY_VERSION, roster, schedule

BOOTSTRAP_REPLICATES = 10_000
BOOTSTRAP_SEED = 20261128
HERE = Path(__file__).resolve().parent
PROVENANCES = ("human", "pilot", "synthetic")
METRICS = {
    "supported_penalized_time_seconds": True,
    "unsupported_acceptance_rate": False,
}


def score_supported(choice, accepted_ids, elapsed_ms):
    """Penalize any failure to find a supporting source by the deadline."""
    if choice in accepted_ids and elapsed_ms <= DEADLINE_MS:
        return elapsed_ms / 1000
    return DEADLINE_MS / 1000


def percentile(values, probability):
    """Linearly interpolated sample quantile, for ordered bootstrap values."""
    index = (len(values) - 1) * probability
    left = int(index)
    right = min(left + 1, len(values) - 1)
    return values[left] + (index - left) * (values[right] - values[left])


def paired_summary(by_schedule):
    """Each participant contributes one within-person arm difference."""
    deltas = [delta for group in by_schedule.values() for delta in group]
    result = {
        "mean_paired_difference": statistics.fmean(deltas) if deltas else None,
        "descriptive_interval_95": None,
    }
    if len(by_schedule) != 4 or any(len(group) < 2 for group in by_schedule.values()):
        result["interval_status"] = "requires_two_completed_reviewers_per_schedule"
        return result
    if all(min(group) == max(group) for group in by_schedule.values()):
        result["interval_status"] = "insufficient_within_schedule_variation"
        return result
    rng = random.Random(BOOTSTRAP_SEED)
    ordered_groups = [sorted(by_schedule[key]) for key in sorted(by_schedule)]
    replicates = []
    for _ in range(BOOTSTRAP_REPLICATES):
        total = sum(sum(rng.choices(group, k=len(group))) for group in ordered_groups)
        replicates.append(total / len(deltas))
    replicates.sort()
    result["descriptive_interval_95"] = [percentile(replicates, .025), percentile(replicates, .975)]
    result["interval_status"] = "participant_bootstrap_stratified_by_schedule"
    return result


def check(condition, message):
    if not condition:
        raise ValueError(message)


def indexed(document, name):
    check(document.get("schema_version") == 1, f"Unknown {name} schema")
    rows = document["cases"]
    by_id = {row["id"]: row for row in rows}
    check(len(rows) == len(by_id) == 24, f"{name} requires 24 unique cases")
    return by_id


def validate_stimuli(cases, key):
    items = indexed(cases, "case manifest")
    gold = indexed(key, "scoring key")
    check(items.keys() == gold.keys(), "Stimulus and scoring case IDs differ")
    check(set(key["arms"]) == {"a", "b"} and set(key["arms"].values()) == {"navikrtam", "bm25"},
          "Unexpected ranker codebook")
    for case_id, item in items.items():
        ids = [p["id"] for p in item["passages"]]
        available = set(ids)
        check(len(ids) == len(available) and all(isinstance(i, str) for i in ids),
              f"Invalid passage IDs in {case_id}")
        check(set(item["orders"]) == set(key["arms"]), f"Incomplete ranking in {case_id}")
        for ranked in item["orders"].values():
            check(ranked and len(ranked) == len(available) and set(ranked) == available,
                  f"Invalid candidate order in {case_id}")
        label = gold[case_id]
        accepts = label["gold_passage_ids"]
        check(type(label["supported"]) is bool and label["supported"] == bool(accepts)
              and len(accepts) == len(set(accepts)) and set(accepts) <= available,
              f"Invalid reference labels in {case_id}")
    check(sum(label["supported"] for label in gold.values()) == 12,
          "Study requires 12 supported and 12 unsupported cases")
    return items, gold


def score_session(session, roster, schedule_fn, cases, key, items, gold):
    check(session.get("study_version") == STUDY_VERSION, "Unknown session study version")
    reviewer = session["reviewer_id"]
    check(isinstance(reviewer, str) and reviewer in roster, "Unassigned reviewer ID")
    assignment = roster[reviewer]
    origin = session["provenance"]
    slot = session["allocation_slot"]
    check(origin in PROVENANCES and origin == assignment["provenance"],
          "Session provenance differs from assignment")
    check(type(slot) is int and slot >= 0 and slot == assignment["allocation_slot"],
          "Session allocation slot differs from assignment")
    check(origin != "human" or slot < HUMAN_TARGET, "Human slot outside planned cohort")
    plan = schedule_fn(slot, cases, key)
    cells = Counter((gold[i]["supported"], arm) for i, arm in plan)
    check(len(plan) == len({i for i, _ in plan}) == 24 and len(cells) == 4 and set(cells.values()) == {6},
          "Assignment must balance each arm and answerability stratum")
    completed, trials = session["completed"], session["trials"]
    check(type(completed) is bool and isinstance(trials, list) and len(trials) <= len(plan),
          "Invalid session completion fields")
    check(not completed or len(trials) == len(plan), "A completed session is missing trials")
    scores = defaultdict(list)
    outcomes = Counter()
    for trial, (case_id, arm_code) in zip(trials, plan):
        check(trial["case_id"] == case_id, "Trial order differs from the assigned schedule")
        choice, elapsed, outcome = trial["choice"], trial["elapsed_ms"], trial["outcome"]
        check(type(elapsed) is int and 0 <= elapsed <= DEADLINE_MS, "Invalid trial elapsed time")
        check(outcome in {"selected", "insufficient", "timeout"}, "Unknown trial outcome")
        check((elapsed == DEADLINE_MS) == (outcome == "timeout"), "Invalid deadline outcome")
        check((isinstance(choice, str) if outcome == "selected" else choice is None),
              "Selected source and outcome disagree")
        if choice is not None:
            check(choice in items[case_id]["orders"][arm_code], "Choice absent from assigned candidates")
        arm = key["arms"][arm_code]
        label = gold[case_id]
        supported = label["supported"]
        if supported:
            scores[supported, arm].append(score_supported(choice, label["gold_passage_ids"], elapsed))
            category = ("correct" if choice in label["gold_passage_ids"] else "incorrect") if choice else outcome
        else:
            scores[supported, arm].append(float(choice is not None))
            category = "accepted" if choice is not None else outcome
        outcomes["supported" if supported else "unsupported", arm, category] += 1
    return origin, slot, completed, len(trials), scores, outcomes


def analyze(sessions, cases, key, roster, schedule_fn, provenance="human"):
    check(provenance in PROVENANCES, "Unknown requested provenance")
    items, gold = validate_stimuli(cases, key)
    reviewers, allocations = set(), set()
    seen_by_origin = Counter()
    totals = Counter()
    by_form = Counter()
    observed_outcomes = Counter()
    deltas = {name: defaultdict(list) for name in METRICS}
    arm_means = {name: defaultdict(list) for name in METRICS}
    for session in sessions:
        check(isinstance(session, dict), "Expected one session object per file")
        origin, slot, complete, trial_count, scores, outcomes = score_session(
            session, roster, schedule_fn, cases, key, items, gold)
        reviewer = session["reviewer_id"]
        check(reviewer not in reviewers and (origin, slot) not in allocations,
              "Duplicate reviewer or allocation slot; supply exactly one export per reviewer")
        reviewers.add(reviewer)
        allocations.add((origin, slot))
        seen_by_origin[origin] += 1
        if origin != provenance:
            continue
        if not complete:
            totals["incomplete_sessions"] += 1
            totals["trials_in_incomplete_sessions"] += trial_count
            continue
        totals["complete_sessions"] += 1
        by_form[slot % 4] += 1
        observed_outcomes.update(outcomes)
        for metric_name, supported in METRICS.items():
            means = {arm: statistics.fmean(scores[supported, arm]) for arm in ("navikrtam", "bm25")}
            deltas[metric_name][slot % 4].append(means["navikrtam"] - means["bm25"])
            for arm, mean in means.items():
                arm_means[metric_name][arm].append(mean)
    n = totals["complete_sessions"]
    metrics = {}
    for name in METRICS:
        metric = paired_summary(deltas[name])
        metric["mean_by_arm"] = {
            arm: statistics.fmean(arm_means[name][arm]) if n else None for arm in ("navikrtam", "bm25")}
        metrics[name] = metric
    counts = {}
    for stratum in ("supported", "unsupported"):
        flags = ("correct", "incorrect", "insufficient", "timeout") if stratum == "supported" else (
            "accepted", "insufficient", "timeout")
        counts[stratum] = {arm: {x: observed_outcomes[stratum, arm, x] for x in flags}
                           for arm in ("navikrtam", "bm25")}
    status = "non_study_data"
    if provenance == "human":
        status = "planned_sample_complete" if n == HUMAN_TARGET else "interim"
    return {
        "study_version": STUDY_VERSION, "provenance": provenance, "status": status,
        "planned_human_reviewers": HUMAN_TARGET, "completed_sessions": n,
        "incomplete_sessions_excluded": totals["incomplete_sessions"],
        "observed_trials_in_excluded_sessions": totals["trials_in_incomplete_sessions"],
        "sessions_supplied_by_provenance": {p: seen_by_origin[p] for p in PROVENANCES},
        "completers_by_schedule": {str(k): by_form[k] for k in range(4)},
        "included_trial_outcomes": counts, "effects_navikrtam_minus_bm25": metrics,
        "interpretation": (
            "Lower is better for both outcomes. Each completed reviewer contributes one difference between "
            "their arm averages on distinct counterbalanced cases. Unsupported acceptance is a proportion. "
            "Incorrect choices, abstentions, and timeouts on supported cases receive the 180-second penalty. "
            "Incomplete sessions are excluded and reported. The two descriptive intervals are marginal, "
            "conditional on these fixed cases and observed schedule counts; they do not establish domain "
            "transfer, a causal effect of recruitment, or confirmatory significance."),
        "bootstrap": {"replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED,
                      "resampling_unit": "reviewer within allocation schedule"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sessions", nargs="*", type=Path, help="One JSON session export per reviewer")
    parser.add_argument("--cases", type=Path, default=HERE / "cases.json")
    parser.add_argument("--key", type=Path, default=HERE / "key.json")
    parser.add_argument("--provenance", choices=PROVENANCES, default="human")
    parser.add_argument("--output", type=Path, help="Write aggregate JSON to this file")
    args = parser.parse_args()
    try:
        sessions = [json.loads(path.read_text(encoding="utf-8")) for path in args.sessions]
        result = analyze(sessions, json.loads(args.cases.read_text(encoding="utf-8")),
                         json.loads(args.key.read_text(encoding="utf-8")), roster(), schedule, args.provenance)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(2, f"Analysis rejected: {exc}\n")
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
