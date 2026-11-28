"""Regression checks with an in-memory TEST reviewer and the frozen assignment."""
import copy
import json
import unittest

from research.reviewer_study import analyze as analysis, design


class AnalysisTest(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads((design.ROOT / "cases.json").read_text())
        self.key = json.loads((design.ROOT / "key.json").read_text())
        self.assignment = design.load_assignment("TEST-AUTOMATED")
        self.roster = design.roster()
        self.gold = {case["id"]: case for case in self.key["cases"]}
        self.session = {**self.assignment, "completed": True, "trials": []}
        plan = design.schedule(self.assignment["allocation_slot"], self.cases, self.key)
        for trial, (case_id, arm) in zip(self.assignment["trials"], plan):
            label = self.gold[case_id]
            output = {"case_id": case_id, "choice": None, "elapsed_ms": 10_000,
                      "outcome": "insufficient"}
            if arm == "a" and label["supported"]:
                output.update(choice=label["gold_passage_ids"][0], outcome="selected")
            if arm == "b" and not label["supported"]:
                output.update(choice=trial["passages"][0]["id"], outcome="selected")
            self.session["trials"].append(output)

    def run_analysis(self, sessions, provenance="synthetic"):
        return analysis.analyze(sessions, self.cases, self.key, self.roster, design.schedule, provenance)

    def test_real_schedule_scoring_and_separation(self):
        result = self.run_analysis([self.session])
        effects = result["effects_navikrtam_minus_bm25"]
        self.assertEqual(effects["supported_penalized_time_seconds"]["mean_paired_difference"], -170)
        self.assertEqual(effects["unsupported_acceptance_rate"]["mean_paired_difference"], -1)
        self.assertIsNone(effects["supported_penalized_time_seconds"]["descriptive_interval_95"])
        self.assertEqual(result["status"], "non_study_data")
        human = self.run_analysis([self.session], "human")
        self.assertEqual(human["completed_sessions"], 0)
        self.assertIsNone(human["effects_navikrtam_minus_bm25"]["unsupported_acceptance_rate"]
                          ["mean_paired_difference"])

    def test_partial_timeout_and_wrong_source(self):
        session = copy.deepcopy(self.session)
        selected = [x for x in session["trials"] if x["outcome"] == "selected" and
                    self.gold[x["case_id"]]["supported"]]
        selected[0].update(choice=None, elapsed_ms=180_000, outcome="timeout")
        available = next(t["passages"] for t in self.assignment["trials"] if t["case_id"] == selected[1]["case_id"])
        selected[1]["choice"] = next(p["id"] for p in available
                                     if p["id"] not in self.gold[selected[1]["case_id"]]["gold_passage_ids"])
        result = self.run_analysis([session])
        counts = result["included_trial_outcomes"]["supported"]["navikrtam"]
        self.assertEqual(counts, {"correct": 4, "incorrect": 1, "timeout": 1, "insufficient": 0})
        self.assertAlmostEqual(result["effects_navikrtam_minus_bm25"]["supported_penalized_time_seconds"]
                               ["mean_by_arm"]["navikrtam"], (4 * 10 + 2 * 180) / 6)
        session.update(completed=False, trials=session["trials"][:3])
        partial = self.run_analysis([session])
        self.assertEqual(partial["incomplete_sessions_excluded"], 1)
        self.assertEqual(partial["observed_trials_in_excluded_sessions"], 3)
        self.assertEqual(partial["completed_sessions"], 0)

    def test_invalid_exports_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "Duplicate reviewer"):
            self.run_analysis([self.session, self.session])
        for mutation, error in [
            (lambda s: s.update(provenance="human"), "provenance"),
            (lambda s: s.update(allocation_slot=4), "allocation"),
            (lambda s: s["trials"].reverse(), "Trial order"),
            (lambda s: s["trials"].pop(), "missing trials"),
            (lambda s: s["trials"][0].update(elapsed_ms=True), "elapsed time"),
            (lambda s: s["trials"][0].update(elapsed_ms=180_000), "deadline outcome"),
            (lambda s: s["trials"][0].update(choice="outside", outcome="selected"), "absent"),
        ]:
            with self.subTest(error=error):
                bad = copy.deepcopy(self.session)
                mutation(bad)
                with self.assertRaisesRegex(ValueError, error):
                    self.run_analysis([bad])

    def test_interval_operates_on_reviewers_and_suppresses_degenerate_interval(self):
        self.assertIsNone(analysis.paired_summary({i: [0, 0] for i in range(4)})["descriptive_interval_95"])
        fixture = {i: [-3, -1] for i in range(4)}
        result = analysis.paired_summary(fixture)
        self.assertEqual(result["mean_paired_difference"], -2)
        self.assertEqual(result, analysis.paired_summary(dict(reversed(list(fixture.items())))))
        low, high = result["descriptive_interval_95"]
        self.assertLess(low, -2)
        self.assertGreater(high, -2)


if __name__ == "__main__":
    unittest.main()
