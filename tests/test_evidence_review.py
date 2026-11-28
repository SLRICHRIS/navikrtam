"""Exercise review rendering and exports independently of network and browser state."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch


class EvidenceReviewTest(unittest.TestCase):
    def setUp(self):
        self.ui = MagicMock()
        self.ui.cache_resource = lambda f: f
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("review_app_under_test", root / "streamlit_app.py")
        self.app = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"streamlit": self.ui, "service.metrics": MagicMock()}):
            spec.loader.exec_module(self.app)
        self.sources = [dict(id="A", title="First", text="First passage"),
                        dict(id="B", title="Second", text="Second passage")]
        self.ui.radio.return_value = "Experimental reranker"
        self.ui.session_state = dict(question="Which source?", review_sources=self.sources,
            review_ranking=self.sources[::-1], response=dict(model_id="test", decision="abstain",
            candidates=[], null_probability=.9, confidence=.1, threshold=.93))

    def test_review_preserves_evidence_and_model_disagreement(self):
        self.ui.selectbox.return_value = "Source B"
        self.app.show_result()
        record = json.loads(self.ui.download_button.call_args.kwargs["data"])
        self.assertEqual(record["reviewer_source_id"], "B")
        self.assertEqual(record["review_order"], ["B", "A"])
        self.assertEqual(record["passages"], self.sources)
        self.assertEqual(record["model_prediction"]["decision"], "abstain")
        for passage in self.sources:
            self.ui.text.assert_any_call(passage["text"])

    def test_insufficient_evidence_has_no_selected_id(self):
        self.ui.selectbox.return_value = "Insufficient evidence"
        self.app.show_result()
        record = json.loads(self.ui.download_button.call_args.kwargs["data"])
        self.assertIsNone(record["reviewer_source_id"])
        self.assertEqual(record["reviewer_decision"], "insufficient_evidence")

    def test_pending_review_and_invalidated_review(self):
        self.ui.selectbox.return_value = "Review pending"
        self.app.show_result()
        self.ui.download_button.assert_not_called()
        self.ui.session_state["review_choice"] = "Source B"
        self.app.clear_result()
        self.assertEqual(self.ui.session_state, {"question": "Which source?"})
        self.app.show_result()
        self.ui.download_button.assert_not_called()
