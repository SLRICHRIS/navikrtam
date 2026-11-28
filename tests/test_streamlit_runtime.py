"""Release regression covering a full Streamlit rerun and a case transition."""
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


class RuntimeTest(unittest.TestCase):
    def test_rank_review_and_change_case(self):
        app = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=30
        ).run()
        self.assertFalse(app.exception)
        app.button(key="rank").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["response"]["selected_id"], "0")
        app.selectbox(key="review_choice").select("Source 0").run()
        self.assertFalse(app.exception)
        self.assertIn("Download reviewed evidence", [b.label for b in app.get("download_button")])
        app.selectbox(key="case").select("The Man in the High Castle").run()
        self.assertFalse(app.exception)
        self.assertNotIn("response", app.session_state)
        self.assertNotIn("Download reviewed evidence", [b.label for b in app.get("download_button")])
        app.button(key="rank").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["response"]["decision"], "abstain")
