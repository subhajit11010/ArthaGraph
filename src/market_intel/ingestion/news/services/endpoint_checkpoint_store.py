import asyncio
from collections.abc import Awaitable, Callable


class EndpointCheckpointStore:
    def __init__(self) -> None:
        self._last_completed_index: dict[str, int] = {}
        self._lock = asyncio.Lock()

    async def get_start_index(self, site_key: str) -> int:
        async with self._lock:
            last_idx = self._last_completed_index.get(site_key)
            return 0 if last_idx is None else last_idx + 1

    async def mark_completed(self, site_key: str, index: int) -> None:
        async with self._lock:
            self._last_completed_index[site_key] = index

    async def clear(self, site_key: str) -> None:
        async with self._lock:
            self._last_completed_index.pop(site_key, None)