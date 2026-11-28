"""Exercise the article callback with real retrieval, selection and counters."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

import pool_retrieval
from service.metrics import RankMetrics

class ArticleSubmissionTest(unittest.TestCase):
    def setUp(self):
        ui = MagicMock()
        ui.cache_resource = lambda fn: fn
        spec = importlib.util.spec_from_file_location("article_app", Path(__file__).resolve().parents[1] / "streamlit_app.py")
        self.app = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"streamlit": ui}):
            spec.loader.exec_module(self.app)
        self.state = dict(pool_question="Who won?", pool_title="Final", pool_text="Alice won.\n\nBob finished second.",
                          slots=[], next_slot=0, response={"old": True}, review_choice="Old")
        ui.session_state = self.state
        self.metrics = RankMetrics()
        self.app.get_metrics = lambda: self.metrics

    def test_success_records_one_submission(self):
        self.app.load_article_pool()
        self.assertEqual(len(self.state["review_sources"]), 2)
        self.assertIn(self.state["response"]["decision"], ("abstain", "selected"))
        self.assertEqual(self.metrics.summary()["requests"], 1)
        self.assertEqual(self.metrics.summary()["errors"], 0)

    def test_oversize_input_rejected_before_retrieval(self):
        self.state["pool_text"] = "a" * 500001
        with patch.object(self.app, "retrieve") as retrieve:
            self.app.load_article_pool()
        retrieve.assert_not_called()
        self.assertIn("pool_issue", self.state)
        self.assertNotIn("response", self.state)
        self.assertEqual(self.metrics.summary()["errors"], 1)

    def test_failure_then_retry(self):
        with patch.object(self.app, "retrieve", side_effect=RuntimeError("private passage")):
            with self.assertLogs(self.app.LOGGER, level="ERROR") as logs:
                self.app.load_article_pool()
        self.assertNotIn("private passage", str(logs.output) + self.state["pool_issue"])
        self.assertNotIn("review_choice", self.state)
        self.assertNotIn("response", self.state)
        self.app.load_article_pool()
        self.assertIn("response", self.state)
        self.assertNotIn("pool_issue", self.state)
        self.assertEqual(self.metrics.summary()["requests"], 2)
        self.assertEqual(self.metrics.summary()["errors"], 1)

    def test_damaged_weights_rejected(self):
        pool_retrieval.trees.cache_clear()
        with patch.object(Path, "read_bytes", return_value=b"[]"):
            with self.assertRaisesRegex(ValueError, "integrity"):
                pool_retrieval.trees()
        self.assertTrue(pool_retrieval.trees())
