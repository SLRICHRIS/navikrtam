"""Verify allocation balance and the respondent path on the release runtime."""
from collections import Counter
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from streamlit.runtime.pages_manager import PagesManager
from research.reviewer_study import design


class ReviewerStudyTest(unittest.TestCase):
    def test_main_routes_to_study_on_a_warm_worker(self):
        root = Path(__file__).resolve().parents[1]
        with patch.object(PagesManager, "uses_pages_directory", False):
            app = AppTest.from_file(str(root / "streamlit_app.py"), default_timeout=20).run()
            app.switch_page("pages/1_Reviewer_study.py").run()
            self.assertFalse(app.exception)
            self.assertEqual([title.value for title in app.title], ["Passage review study"])

    def test_counterbalance_across_enrollment_blocks(self):
        cases = json.loads((design.ROOT / "cases.json").read_text())
        key = json.loads((design.ROOT / "key.json").read_text())
        roster = [r for r in design.roster().values() if r["provenance"] == "human"]
        self.assertEqual(sorted(r["allocation_slot"] for r in roster), list(range(32)))
        self.assertEqual(len({r["token_sha256"] for r in roster}), 32)
        for start in range(0, 32, 4):
            forms = [r["allocation_slot"] % 4 for r in roster[start:start + 4]]
            self.assertEqual(sorted(forms), list(range(4)))
        across_forms = Counter(pair for slot in range(4) for pair in design.schedule(slot, cases, key))
        self.assertEqual(len(across_forms), 48)
        self.assertEqual(set(across_forms.values()), {2})

    def test_consent_first_trial_timeout_and_withdrawal(self):
        path = Path(__file__).resolve().parents[1] / "pages" / "1_Reviewer_study.py"
        page = AppTest.from_file(str(path), default_timeout=20).run()
        def button(label):
            return next(b for b in page.button if b.label == label)
        self.assertTrue(button("Enter study").disabled)
        page.checkbox(key="study_consent").check().run()
        page.text_input(key="study_token").set_value("TEST-AUTOMATED").run()
        button("Enter study").click().run()
        button("Start question").click().run()
        self.assertIsNone(page.radio[0].value)
        self.assertTrue(button("Submit response").disabled)
        state = page.session_state["reviewer_study_session"]
        state["started"] = time.monotonic() - 181
        page.run()
        self.assertFalse(page.exception)
        self.assertEqual(state["records"][0]["outcome"], "timeout")
        self.assertEqual(state["records"][0]["elapsed_ms"], 180000)
        button("Withdraw from study").click().run()
        self.assertEqual([b.label for b in page.get("download_button")], ["Download my responses"])
