"""Regression tests for service-side reliability telemetry."""
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import AsyncMock
from service.metrics import ObserveRankRequests, RankMetrics


class ServiceIndicatorsTest(unittest.TestCase):
    def test_eligibility_and_missing_samples(self):
        metrics = RankMetrics()
        metrics.observe("422", None, 0.1)
        self.assertIsNone(metrics.summary()["availability"])
        self.assertIsNone(metrics.summary()["success_p95_upper_seconds"])
        metrics.observe("200", "abstain", 1)
        metrics.observe("500", None, 0.1)
        metrics.observe("no_response", None, 1)
        summary = metrics.summary()
        self.assertEqual(summary["client_errors"], 1)
        self.assertEqual(summary["service_failures"], 2)
        self.assertEqual(summary["eligible"], 3)
        self.assertEqual(summary["availability"], 1/3)
        self.assertEqual(summary["abstained"], 1)

    def test_successful_latency_bound_and_overflow(self):
        m = RankMetrics()
        for _ in range(19):
            m.observe("200", "selected", .51)
        m.observe("200", "selected", 30)
        m.observe("422", None, 15)
        self.assertEqual(m.summary()["success_p95_upper_seconds"], 1)
        self.assertIn('navikrtam_rank_success_duration_seconds_bucket{le="1"} 19\n', m.render())
        self.assertIn('navikrtam_rank_success_duration_seconds_count 20\n', m.render())
        self.assertIn('navikrtam_rank_request_duration_seconds_count 21\n', m.render())
        m.observe("200", "abstain", 16)
        self.assertEqual(m.summary()["success_p95_upper_seconds"], float("inf"))

    def test_parallel_observations_and_bounded_labels(self):
        m = RankMetrics()
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: m.observe("200", "selected", 0.03), range(500)))
        m.observe('private passage', 'private question', .1)
        self.assertEqual(m.summary()["selected"], 500)
        self.assertEqual(m.summary()["requests"], 501)
        self.assertNotIn("private", m.render())


class ResponseLifecycleTest(unittest.IsolatedAsyncioTestCase):
    async def test_partial_response_is_a_service_failure(self):
        async def app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200})
            await send({"type": "http.response.body", "body": b"data", "more_body": True})
            raise RuntimeError("interrupted")
        metrics = RankMetrics()
        scope = {"type":"http", "method":"POST", "path":"/v1/rank", "state":{"rank_decision":"selected"}}
        with self.assertRaises(RuntimeError):
            await ObserveRankRequests(app, metrics)(scope, AsyncMock(), AsyncMock())
        self.assertEqual(metrics.summary()["availability"], 0.)
        self.assertEqual(metrics.summary()["selected"], 0)
        self.assertIn('navikrtam_rank_requests_total{status="no_response"} 1', metrics.render())
