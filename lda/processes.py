import asyncio
import time

import psutil


def _get_top_processes(limit):
    sampled = []
    for pid in psutil.pids():
        try:
            process = psutil.Process(pid)
            process.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        sampled.append(process)

    time.sleep(0.5)

    processes = []
    for process in sampled:
        try:
            if not process.is_running():
                continue
            cpu = process.cpu_percent(interval=None)
            if cpu > 0:
                processes.append(
                    {"pid": process.pid, "cpu": cpu, "name": process.name()}
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return sorted(processes, key=lambda process: process["cpu"], reverse=True)[:limit]


async def top_processes(limit=3):
    return await asyncio.to_thread(_get_top_processes, limit)
