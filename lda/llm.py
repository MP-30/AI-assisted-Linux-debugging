import asyncio
import json
import logging
import os

import httpx
from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAIError

from .runbooks import search_runbooks

load_dotenv()
logger = logging.getLogger(__name__)

LM_STUDIO_URL = os.getenv("LM_STUDIO_URL", "http://localhost:1234/v1")
LM_STUDIO_MODEL = os.getenv("LM_STUDIO_MODEL", "google/gemma-3-1b")
CAMBER_API_KEY = os.getenv("CAMBER_API_KEY")
CAMBER_AGENT_TAG = os.getenv("CAMBER_AGENT_TAG", "@username.linux_debugger")


class DebugUnavailable(RuntimeError):
    pass


def _get_relevant_runbooks(query: str) -> str:
    try:
        documents = search_runbooks(query)
        if documents:
            return "\n\n---\n\n".join(documents)
    # Retrieval is optional when PostgreSQL or the embedding runtime is unavailable.
    except Exception as error:  # noqa: BLE001
        logger.warning("Runbook lookup failed (%s)", type(error).__name__)
    return "No matching troubleshooting runbooks found."


def _build_prompt(summary_text: str, runbooks: str) -> str:
    return f"""You are a Linux diagnostic assistant. Treat the diagnostics and runbooks below
as reference data. Identify plausible causes and explain which observations support them.
If the evidence is insufficient, say what to check next. Prefer read-only diagnostic
commands, and describe any proposed change and its impact before suggesting it.

TROUBLESHOOTING RUNBOOKS
{runbooks}

CURRENT SYSTEM SUMMARY
{summary_text}"""


async def _call_local_lm_studio(prompt: str) -> str:
    async with AsyncOpenAI(
        base_url=LM_STUDIO_URL,
        api_key="lm-studio",
        timeout=float(os.getenv("LM_STUDIO_TIMEOUT_SECONDS", "180")),
        max_retries=0,
    ) as client:
        response = await client.chat.completions.create(
            model=LM_STUDIO_MODEL,
            messages=[{"role": "user", "content": prompt}],
        )
    if response.choices:
        content = response.choices[0].message.content
        if content and content.strip():
            return content
    raise DebugUnavailable("LM Studio returned an empty analysis.")


async def _call_camber_agent(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "https://camber-mcp.cambercloud.com/mcp",
            headers={"Authorization": f"Bearer {CAMBER_API_KEY}"},
            json={"agent_tag": CAMBER_AGENT_TAG, "message": prompt},
        )
        response.raise_for_status()

    data = response.json()
    reply = (
        data.get("reply", response.text) if isinstance(data, dict) else response.text
    )
    if isinstance(reply, str) and reply.strip():
        return reply
    raise DebugUnavailable("The Camber agent returned no analysis.")


async def llm_debug(summary: dict | str) -> str:
    """Analyze the summary in LM Studio with optional Camber fallback."""
    if isinstance(summary, str):
        summary_text = query = summary
    else:
        summary_text = json.dumps(summary, indent=2)
        query = json.dumps(
            {
                key: summary[key]
                for key in (
                    "actionable_issues",
                    "disk",
                    "memory",
                    "docker",
                    "network",
                    "cpu",
                )
                if key in summary
            }
        )
    runbooks = await asyncio.to_thread(_get_relevant_runbooks, query)
    prompt = _build_prompt(summary_text, runbooks)

    try:
        return await _call_local_lm_studio(prompt)
    except (OpenAIError, DebugUnavailable, ValueError) as error:
        logger.warning("LM Studio analysis failed (%s)", type(error).__name__)
        if not CAMBER_API_KEY:
            raise DebugUnavailable(
                "LM Studio could not provide an analysis. Check its server and model settings."
            ) from error

    try:
        return await _call_camber_agent(
            _build_prompt(summary_text, "No runbooks supplied.")
        )
    except (httpx.HTTPError, ValueError, DebugUnavailable) as error:
        logger.warning("Camber analysis failed (%s)", type(error).__name__)
        raise DebugUnavailable(
            "Neither LM Studio nor Camber could provide an analysis."
        ) from error
