import asyncio
import subprocess

from lda.commands import Commands


async def _run_command_async(command):
    try:
        result = await asyncio.to_thread(
            subprocess.run,
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except subprocess.TimeoutExpired:
        return "Failed (Timed out)"
    except FileNotFoundError:
        return f"Failed (Command not found: '{command[0]}')"
    except OSError as error:
        return f"Failed ({error.strerror})"

    if result.returncode == 0:
        return "OK"
    return f"Failed (Exit code {result.returncode})"


async def check_dns():
    return await _run_command_async(Commands.DNS_GOOGLE)


async def ping_test():
    return await _run_command_async(Commands.PING_GOOGLE)


async def network_info():
    dns_status, ping_status = await asyncio.gather(check_dns(), ping_test())
    return {"dns": dns_status, "ping_google": ping_status}
