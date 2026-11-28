import asyncio

from .cpu import cpu_info
from .disk import disk_info
from .docker_stats import docker_info
from .logs import JournalUnavailable, journal_errors
from .logs_new import classify_log, extract_actionable_issues
from .memory import memory_info
from .network import network_info
from .processes import top_processes


async def _journal_summary():
    try:
        logs = await journal_errors()
    except JournalUnavailable as error:
        return [], {"Non_actionable": [], "Not_matched": []}, str(error)

    matches, ignored = classify_log(logs)
    return extract_actionable_issues(matches), ignored, None


async def full_summary():
    cpu, memory, disk, network, processes, docker, journal = await asyncio.gather(
        cpu_info(),
        memory_info(),
        disk_info(),
        network_info(),
        top_processes(3),
        docker_info(),
        _journal_summary(),
    )
    issues, ignored, journal_error = journal
    health = "degraded" if issues else "healthy"
    if journal_error is not None:
        health = "unknown"

    return {
        "cpu": cpu,
        "memory": memory,
        "disk": disk,
        "network": network,
        "top_process": processes,
        "docker": docker,
        "health": health,
        "actionable_issues": issues,
        "ignored_error_count": sum(map(len, ignored.values())),
        "ignored_error": ignored,
        "journal_error": journal_error,
    }
