"""Per-tenant sliding-window limit for interactive geo calls (geocoding)."""

import time
from collections import defaultdict, deque

from app.domain.worldfactory.errors import WFError


class TenantLimiter:
    def __init__(self, max_calls: int, window_s: float):
        self.max_calls = max_calls
        self.window_s = window_s
        self._calls: dict[str, deque[float]] = defaultdict(deque)

    def check(self, tenant_id: str) -> None:
        now = time.monotonic()
        calls = self._calls[tenant_id]
        while calls and now - calls[0] > self.window_s:
            calls.popleft()
        if len(calls) >= self.max_calls:
            retry = max(1, int(self.window_s - (now - calls[0])) + 1)
            raise WFError(429, "rate_limited",
                          f"trop de recherches d'adresse ; réessayer dans {retry} s",
                          {"retry_after_s": retry})
        calls.append(now)

    def reset(self) -> None:
        self._calls.clear()


geocode_limiter = TenantLimiter(max_calls=20, window_s=60.0)
