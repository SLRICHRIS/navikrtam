"""Process-local Prometheus metrics for POST /v1/rank."""
from bisect import bisect_left
from threading import Lock
from time import perf_counter


class RankMetrics:
    # Seconds, including request-body handling, validation and model inference.
    bounds = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 15)

    def __init__(self):
        self._lock = Lock()
        self._requests = {s: 0 for s in ("200", "400", "408", "413", "415", "422", "500", "503", "no_response")}
        self._decisions = {"selected": 0, "abstain": 0}
        self._buckets = [0] * (len(self.bounds) + 1)
        self._elapsed = 0.0

    def observe(self, status, decision, seconds):
        with self._lock:
            self._requests[status] = self._requests.get(status, 0) + 1
            if status == "200" and decision in self._decisions:
                self._decisions[decision] += 1
            self._buckets[bisect_left(self.bounds, seconds)] += 1
            self._elapsed += seconds

    def summary(self):
        """Return a consistent snapshot for a human-readable operator view."""
        with self._lock:
            total = sum(self._requests.values())
            return {"requests": total, "errors": total - self._requests["200"],
                    "selected": self._decisions["selected"], "abstained": self._decisions["abstain"],
                    "mean_latency_seconds": self._elapsed / total if total else None}

    def render(self):
        with self._lock:
            requests = dict(self._requests)
            decisions = dict(self._decisions)
            buckets = tuple(self._buckets)
            elapsed = self._elapsed
        rows = [
            "# HELP navikrtam_rank_requests_total Rank requests handled by this worker by HTTP status.",
            "# TYPE navikrtam_rank_requests_total counter",
        ]
        for status, count in sorted(requests.items()):
            rows.append(f'navikrtam_rank_requests_total{{status="{status}"}} {count}')
        rows.extend((
            "# HELP navikrtam_rank_decisions_total Successful rank responses by selector decision.",
            "# TYPE navikrtam_rank_decisions_total counter",
        ))
        for decision, count in sorted(decisions.items()):
            rows.append(f'navikrtam_rank_decisions_total{{decision="{decision}"}} {count}')
        metric = "navikrtam_rank_request_duration_seconds"
        rows.extend((f"# HELP {metric} Rank request latency observed inside the application.",
                     f"# TYPE {metric} histogram"))
        cumulative = 0
        for bound, count in zip((*self.bounds, "+Inf"), buckets, strict=True):
            cumulative += count
            rows.append(f'{metric}_bucket{{le="{bound}"}} {cumulative}')
        rows.extend((f"{metric}_sum {elapsed:.12g}", f"{metric}_count {cumulative}"))
        return "\n".join(rows) + "\n"


class ObserveRankRequests:
    def __init__(self, app, metrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != "/v1/rank":
            return await self.app(scope, receive, send)
        started = perf_counter()
        status = "no_response"

        async def capture(event):
            nonlocal status
            if event["type"] == "http.response.start":
                status = str(event["status"])
            await send(event)

        try:
            await self.app(scope, receive, capture)
        except Exception:
            # Unhandled failures received before response start are converted
            # to a 500 by the ASGI server's outer error handler.
            if status == "no_response":
                status = "500"
            raise
        finally:
            decision = scope.get("state", {}).get("rank_decision")
            self.metrics.observe(status, decision, perf_counter() - started)
