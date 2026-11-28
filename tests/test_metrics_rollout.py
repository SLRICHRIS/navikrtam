"""Warm-worker compatibility for the Streamlit process metrics panel."""
import importlib.util
from functools import lru_cache
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

from service.metrics import RankMetrics


class LegacyCollector:
    """Match the shipped v1 schema, including a mixture of success and errors."""
    def summary(self):
        return {"requests": 7, "errors": 3, "abstained": 1, "selected": 3, "mean_latency_seconds": .1}


class MetricsRolloutTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.ui = MagicMock()
        self.ui.cache_resource = lru_cache(maxsize=None)
        spec = importlib.util.spec_from_file_location("app_under_rollout", root / "streamlit_app.py")
        self.app = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"streamlit": self.ui}):
            spec.loader.exec_module(self.app)

    def test_old_collector_preserves_counts_and_omits_unknown_indicators(self):
        with patch.object(self.app, "RankMetrics", LegacyCollector):
            old = self.app.get_metrics()
            self.app.show_metric_counts(old, old.summary())
        rows = {r["Measure"]: r["Value"] for r in self.ui.table.call_args.args[0]}
        self.assertEqual(rows["Errors (all unsuccessful submissions)"], "3")
        self.assertNotIn("Availability", rows)
        self.assertNotIn("Successful p95 latency (bucket bound)", rows)
        self.assertIn("older metrics format", self.ui.caption.call_args.args[0])
        # Simulate module refresh in the same process with the same live cache.
        current = self.app.get_metrics()
        self.assertIsInstance(current, RankMetrics)
        self.assertIs(current, self.app.get_metrics())
        current.observe("200", "selected", .1)
        self.app.show_metric_counts(current, current.summary())
        rows = {r["Measure"]: r["Value"] for r in self.ui.table.call_args.args[0]}
        self.assertEqual(rows["Availability"], "100.00%")
        self.assertEqual(rows["Successful p95 latency (bucket bound)"], "≤ 100 ms")
