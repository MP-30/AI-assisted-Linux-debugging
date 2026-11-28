import io
import json
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import cli
from lda import llm
from lda.llm import DebugUnavailable
from lda.logs import JournalUnavailable, journal_errors
from lda.logs_new import classify_log, extract_actionable_issues
from lda.summary import full_summary
from main import app


class LogTests(unittest.IsolatedAsyncioTestCase):
    def test_service_regex_and_disk_and_network_issues(self):
        logs = [
            "systemd: UNIT nginx.service FAILED",
            "app: No space left on device",
            "bluetoothd: Connection timed out",
            "kernel: ACPI BIOS noise",
        ]

        matches, ignored = classify_log(logs)

        self.assertEqual(
            [issue["error"] for issue in extract_actionable_issues(matches)],
            ["Service failed", "Filesystem issue", "Network connectivity issue"],
        )
        self.assertEqual(ignored, {"Non_actionable": [logs[-1]], "Not_matched": []})

    async def test_missing_journal_is_unavailable_even_with_success_exit_code(self):
        result = subprocess.CompletedProcess(
            ["journalctl"], 0, "-- No entries --\n", "No journal files were found.\n"
        )
        with (
            patch("lda.logs.subprocess.run", return_value=result),
            self.assertRaisesRegex(JournalUnavailable, "No journal files"),
        ):
            await journal_errors()

    async def test_empty_journal_is_a_successful_read(self):
        result = subprocess.CompletedProcess(
            ["journalctl"], 0, "-- No entries --\n", ""
        )
        with patch("lda.logs.subprocess.run", return_value=result):
            self.assertEqual(await journal_errors(), [])

    async def test_summary_preserves_metrics_when_journal_fails(self):
        with (
            patch(
                "lda.summary.cpu_info", AsyncMock(return_value={"usage_percent": 10})
            ),
            patch("lda.summary.network_info", AsyncMock(return_value={})),
            patch("lda.summary.top_processes", AsyncMock(return_value=[])),
            patch(
                "lda.summary.docker_info",
                AsyncMock(return_value={"status": "unavailable"}),
            ),
            patch(
                "lda.summary.journal_errors",
                AsyncMock(side_effect=JournalUnavailable("unreadable")),
            ),
        ):
            summary = await full_summary()

        self.assertEqual(summary["cpu"], {"usage_percent": 10})
        self.assertEqual(summary["health"], "unknown")
        self.assertEqual(summary["journal_error"], "unreadable")
        self.assertEqual(summary["ignored_error_count"], 0)
        self.assertEqual(summary["actionable_issues"], [])


class ApiTests(unittest.TestCase):
    def test_debug_awaits_provider(self):
        summary = {"health": "degraded"}
        with (
            TestClient(app) as client,
            patch("main.full_summary", AsyncMock(return_value=summary)),
            patch(
                "main.llm_debug", AsyncMock(return_value="Check the filesystem.")
            ) as analyze,
        ):
            response = client.get("/debug")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"analysis": "Check the filesystem."})
        analyze.assert_awaited_once_with(summary)

    def test_debug_returns_503_when_provider_is_unavailable(self):
        with (
            TestClient(app) as client,
            patch("main.full_summary", AsyncMock(return_value={})),
            patch(
                "main.llm_debug",
                AsyncMock(side_effect=DebugUnavailable("Model unavailable")),
            ),
        ):
            response = client.get("/debug")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Model unavailable"})


class CliTests(unittest.IsolatedAsyncioTestCase):
    async def test_summary_prints_json(self):
        output = io.StringIO()
        with (
            patch("cli.full_summary", AsyncMock(return_value={"health": "healthy"})),
            redirect_stdout(output),
        ):
            self.assertEqual(await cli.run_command("summary"), 0)

        self.assertEqual(json.loads(output.getvalue()), {"health": "healthy"})

    async def test_debug_reports_provider_failure(self):
        output = io.StringIO()
        with (
            patch("cli.full_summary", AsyncMock(return_value={})),
            patch(
                "cli.llm_debug",
                AsyncMock(side_effect=DebugUnavailable("Model unavailable")),
            ),
            redirect_stderr(output),
        ):
            self.assertEqual(await cli.run_command("debug"), 1)

        self.assertIn("Model unavailable", output.getvalue())


class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_cloud_fallback_receives_summary_and_local_model_gets_runbooks(self):
        with (
            patch.object(llm, "CAMBER_API_KEY", "test-key"),
            patch.object(llm, "_get_relevant_runbooks", return_value="Local runbook"),
            patch.object(
                llm,
                "_call_local_lm_studio",
                AsyncMock(side_effect=DebugUnavailable("empty")),
            ) as local,
            patch.object(
                llm, "_call_camber_agent", AsyncMock(return_value="Check the disk")
            ) as cloud,
            self.assertLogs(llm.__name__, level="WARNING"),
        ):
            analysis = await llm.llm_debug({"disk": {"used_percent": 99}})

        self.assertEqual(analysis, "Check the disk")
        self.assertIn("Local runbook", local.await_args.args[0])
        self.assertIn('"used_percent": 99', cloud.await_args.args[0])
        self.assertNotIn("Local runbook", cloud.await_args.args[0])
