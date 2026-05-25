import time
from dataclasses import dataclass

from app.schemas.query import QueryResponse


@dataclass
class CacheEntry:
    value: QueryResponse
    expires_at: float


class QueryCache:
    def __init__(self, ttl_seconds: int) -> None:
        self.ttl_seconds = ttl_seconds
        self._data: dict[str, CacheEntry] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> QueryResponse | None:
        entry = self._data.get(key)
        now = time.time()
        if entry is None or entry.expires_at < now:
            self.misses += 1
            if entry is not None:
                self._data.pop(key, None)
            return None
        self.hits += 1
        return entry.value

    def set(self, key: str, value: QueryResponse) -> None:
        self._data[key] = CacheEntry(value=value, expires_at=time.time() + self.ttl_seconds)

    def invalidate_repo(self, repo_id: str) -> None:
        prefix = f"{repo_id}::"
        for key in list(self._data.keys()):
            if key.startswith(prefix):
                self._data.pop(key, None)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total


query_cache = QueryCache(ttl_seconds=300)
