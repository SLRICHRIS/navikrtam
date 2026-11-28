"""Process-local rank metrics shared by the HTTP API and Streamlit."""
from bisect import bisect_left
from threading import Lock
from time import perf_counter


class RankMetrics:
    # Increment when the cached collector state or summary contract changes.
    schema_version = 2
    # Seconds, including request-body handling, validation and model inference.
    bounds = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 15)

    def __init__(self):
        self._lock = Lock()
        self._requests = {s: 0 for s in ("200", "400", "408", "413", "415", "422", "500", "503", "no_response")}
        self._decisions = {"selected": 0, "abstain": 0}
        self._buckets = [0] * (len(self.bounds) + 1)
        self._elapsed = 0.0
        self._success_buckets = [0] * (len(self.bounds) + 1)
        self._success_elapsed = 0.0

    def observe(self, status, decision, seconds):
        # Only HTTP codes and the incomplete-response sentinel are label values.
        if not (isinstance(status, str) and len(status) == 3 and status.isascii()
                and status.isdigit() and 100 <= int(status) <= 599):
            status = "no_response"
        bucket = bisect_left(self.bounds, seconds)
        with self._lock:
            self._requests[status] = self._requests.get(status, 0) + 1
            if status == "200":
                self._success_buckets[bucket] += 1
                self._success_elapsed += seconds
                if decision in self._decisions:
                    self._decisions[decision] += 1
            self._buckets[bucket] += 1
            self._elapsed += seconds

    def summary(self):
        """Return a consistent snapshot for a human-readable operator view."""
        with self._lock:
            total = sum(self._requests.values())
            successes = self._requests["200"]
            rejected = sum(count for status, count in self._requests.items() if status.startswith("4"))
            eligible = total - rejected
            p95 = None
            if successes:
                remaining = (95 * successes + 99) // 100
                for bound, count in zip((*self.bounds, float("inf")), self._success_buckets, strict=True):
                    remaining -= count
                    if remaining <= 0:
                        p95 = bound
                        break
            return {"requests": total, "errors": total - successes,
                    "client_errors": rejected, "service_failures": eligible - successes,
                    "eligible": eligible, "availability": successes / eligible if eligible else None,
                    "success_p95_upper_seconds": p95,
                    "selected": self._decisions["selected"], "abstained": self._decisions["abstain"],
                    "mean_latency_seconds": self._elapsed / total if total else None}

    def render(self):
        with self._lock:
            requests = dict(self._requests)
            decisions = dict(self._decisions)
            buckets = tuple(self._buckets)
            elapsed = self._elapsed
            success_buckets = tuple(self._success_buckets)
            success_elapsed = self._success_elapsed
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
        histograms = (
            ("navikrtam_rank_request_duration_seconds", "Rank request latency observed inside the application.",
             buckets, elapsed),
            ("navikrtam_rank_success_duration_seconds", "Latency of completed successful rank requests.",
             success_buckets, success_elapsed),
        )
        for metric, description, counts, seconds in histograms:
            rows.extend((f"# HELP {metric} {description}", f"# TYPE {metric} histogram"))
            cumulative = 0
            for bound, count in zip((*self.bounds, "+Inf"), counts, strict=True):
                cumulative += count
                rows.append(f'{metric}_bucket{{le="{bound}"}} {cumulative}')
            rows.extend((f"{metric}_sum {seconds:.12g}", f"{metric}_count {cumulative}"))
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
        started_status = None
        trailers = False

        async def capture(event):
            nonlocal status, started_status, trailers
            await send(event)
            if event["type"] == "http.response.start":
                started_status = str(event["status"])
                trailers = event.get("trailers", False)
            elif event["type"] == "http.response.body" and not trailers and not event.get("more_body", False):
                status = started_status or "no_response"
            elif event["type"] == "http.response.trailers" and not event.get("more_trailers", False):
                status = started_status or "no_response"

        try:
            await self.app(scope, receive, capture)
        except Exception:
            if started_status is None:
                status = "500"
            raise
        finally:
            decision = scope.get("state", {}).get("rank_decision")
            self.metrics.observe(status, decision, perf_counter() - started)
