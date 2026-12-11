"""Lightweight snapshots of the Mac resources shared by the local models."""

from time import monotonic

import psutil


class ResourceMonitor:
    def __init__(self):
        psutil.cpu_percent(interval=None)
        self.last_sample = monotonic()
        self.cpu_percent: float | None = None

    def snapshot(self) -> dict[str, float | int | None]:
        now = monotonic()
        if now - self.last_sample >= 1:
            self.cpu_percent = psutil.cpu_percent(interval=None)
            self.last_sample = now
        memory = psutil.virtual_memory()
        return {
            "cpu_percent": self.cpu_percent,
            "ram_used_bytes": memory.total - memory.available,
            "ram_total_bytes": memory.total,
        }
