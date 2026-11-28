import psutil


async def memory_info():
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    return {
        "total_ram_gb": round(memory.total / 1e9, 2),
        "used_percent_ram": memory.percent,
        "total_swap_gb": round(swap.total / 1e9, 2),
        "used_percent_swap": swap.percent,
    }
