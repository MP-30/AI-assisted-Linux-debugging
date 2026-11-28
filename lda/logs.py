import asyncio
import os
import subprocess

from lda.commands import Commands


class JournalUnavailable(RuntimeError):
    pass


async def journal_errors():
    try:
        result = await asyncio.to_thread(
            subprocess.run,
            Commands.JOURNAL_ERRORS,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "LC_ALL": "C"},
            timeout=3,
        )
    except FileNotFoundError as error:
        raise JournalUnavailable("journalctl command not found") from error
    except subprocess.TimeoutExpired as error:
        raise JournalUnavailable("journalctl timed out") from error
    except OSError as error:
        raise JournalUnavailable(
            f"Could not run journalctl ({error.strerror})"
        ) from error

    logs = [
        line
        for line in result.stdout.splitlines()
        if line and line != "-- No entries --"
    ]
    detail = result.stderr.strip().splitlines()
    if result.returncode or (not logs and detail):
        message = (
            detail[-1][:200]
            if detail
            else f"journalctl exited with code {result.returncode}"
        )
        raise JournalUnavailable(message)

    return logs
