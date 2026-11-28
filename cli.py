import argparse
import asyncio
import json
import sys

from lda.llm import DebugUnavailable, llm_debug
from lda.summary import full_summary


async def run_command(command):
    summary = await full_summary()
    if command == "summary":
        print(json.dumps(summary, indent=2))
        return 0

    try:
        print(await llm_debug(summary))
    except DebugUnavailable as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description="Inspect or diagnose this Linux host.")
    parser.add_argument("command", choices=["summary", "debug"])
    args = parser.parse_args()
    return asyncio.run(run_command(args.command))


if __name__ == "__main__":
    sys.exit(main())
