import asyncio

import psutil


async def cpu_info():
    return {
        "usage_percent": await asyncio.to_thread(psutil.cpu_percent, interval=1),
        "core_count": psutil.cpu_count(),
        "load_avg": psutil.getloadavg(),
    }
