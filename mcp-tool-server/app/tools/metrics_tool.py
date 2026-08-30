"""System Metrics Tool: real numbers from the host, via psutil.

No numbers here are fabricated -- this reads the actual CPU/memory/disk
of whichever container this process is running in. In a demo that means
it reports the container's own resource usage, which is a fair and
honest thing to show ("here is a tool that reports real host state"),
not a claim about the platform's performance at scale.
"""
from __future__ import annotations

import psutil


def get_system_metrics() -> dict:
    cpu_percent = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    return {
        "cpu_percent": cpu_percent,
        "memory": {
            "total_mb": round(mem.total / (1024 * 1024), 1),
            "used_mb": round(mem.used / (1024 * 1024), 1),
            "percent": mem.percent,
        },
        "disk": {
            "total_gb": round(disk.total / (1024 ** 3), 1),
            "used_gb": round(disk.used / (1024 ** 3), 1),
            "percent": disk.percent,
        },
    }
