import math
from collections import deque


class OpsMetrics:
    def __init__(self, window: int = 500) -> None:
        self.query_latencies_ms: deque[int] = deque(maxlen=window)
        self.retrieval_latencies_ms: deque[int] = deque(maxlen=window)
        self.query_failures = 0
        self.query_success = 0
        self.timeout_count = 0

    def record_query(self, latency_ms: int, success: bool) -> None:
        self.query_latencies_ms.append(latency_ms)
        if success:
            self.query_success += 1
        else:
            self.query_failures += 1

    def record_retrieval(self, latency_ms: int) -> None:
        self.retrieval_latencies_ms.append(latency_ms)

    def record_timeout(self) -> None:
        self.timeout_count += 1

    def snapshot(self) -> dict:
        return {
            "query_p95_ms": self._p95(self.query_latencies_ms),
            "retrieval_p95_ms": self._p95(self.retrieval_latencies_ms),
            "query_success": self.query_success,
            "query_failures": self.query_failures,
            "timeout_count": self.timeout_count,
            "fail_rate": self.fail_rate,
        }

    @property
    def fail_rate(self) -> float:
        total = self.query_success + self.query_failures
        if total == 0:
            return 0.0
        return self.query_failures / total

    @staticmethod
    def _p95(values: deque[int]) -> int:
        if not values:
            return 0
        arr = sorted(values)
        idx = max(0, math.ceil(0.95 * len(arr)) - 1)
        return int(arr[idx])


ops_metrics = OpsMetrics()

