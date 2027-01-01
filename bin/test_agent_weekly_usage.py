import json
import os
import shlex
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from agent_weekly_usage import (
    google_usage_line,
    limits_rows,
    ringleader_limits,
    subscription_usage_lines,
)

NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
FETCHED_AT = "2027-01-02T09:30:00+00:00"
WEEKLY_RESET = NOW + timedelta(days=5)
MONTHLY_RESET = datetime(2027, 2, 1, tzinfo=timezone.utc)


def local(when, format):
    return when.astimezone().strftime(format)


def result(
    provider,
    label,
    windows=(),
    status="ok",
    diagnostic=None,
    fetched_at=FETCHED_AT,
    account_id=None,
):
    return {
        "provider": provider,
        "status": status,
        "fetched_at": fetched_at,
        "data": {"windows": list(windows)},
        "diagnostic": diagnostic,
        "account": {
            "id": account_id or f"{provider}-0123456789ab",
            "label": label,
            "provider": provider,
            "origin": "detected",
        },
    }


def window(key, label, used, duration, resets_at):
    return {
        "key": key,
        "label": label,
        "used_percent": used,
        "duration_minutes": duration,
        "resets_at": resets_at,
    }


def document(*results, diagnostic=None):
    return {
        "version": 1,
        "kind": "usage_limits",
        "diagnostic": diagnostic,
        "results": list(results),
    }


def rows(*results):
    return limits_rows(document(*results), None, NOW, Path())


class GoogleQuotaTests(unittest.TestCase):
    def test_google_row_shows_the_monthly_pool(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        ultra = {
            "remainingPercentage": 75,
            "resetTime": "2027-01-01T08:00:00Z",
        }
        monthly = google_usage_line(ultra, now)
        self.assertIn("Google AI Ultra 25% used (monthly)", monthly)
        reset = datetime(2027, 1, 1, 8, tzinfo=timezone.utc).astimezone()
        self.assertIn(reset.strftime("resets %b %d %H:%M"), monthly)

    def test_missing_quota_data_is_reported_as_unavailable(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.assertEqual(
            google_usage_line({}, now),
            "  Google AI Ultra Monthly usage unavailable",
        )


class LimitsRowTests(unittest.TestCase):
    def test_each_account_and_window_gets_its_own_row(self):
        claude = result(
            "claude",
            "Claude Code",
            [
                window(
                    "five_hour", "5-hour", 12.5, 300, (NOW + timedelta(hours=3)).isoformat()
                ),
                window("seven_day", "Weekly", 17.0, 10080, WEEKLY_RESET.isoformat()),
            ],
        )
        second_claude = result(
            "claude",
            "Claude Code (work)",
            [window("seven_day", "Weekly", 40.0, 10080, WEEKLY_RESET.isoformat())],
            account_id="claude-work-0123456789ab",
        )
        antigravity = result(
            "antigravity",
            "Antigravity",
            [
                window("3p-weekly", "Third-party weekly", None, 10080, None),
                window("gemini-weekly", "Gemini weekly", 37.0, 10080, WEEKLY_RESET.isoformat()),
            ],
        )
        with patch("agent_weekly_usage.daily_balance", return_value="+3 pp today"):
            hourly, weekly, work, gemini = rows(claude, second_claude, antigravity)
        self.assertIn("12.5% used (5-hour)", hourly)
        self.assertIn("37% used (Gemini weekly)", gemini)
        self.assertIn("40% used (Weekly)", work)
        self.assertIn("+3 pp today", weekly)
        self.assertIn(local(WEEKLY_RESET, "resets %a %H:%M"), weekly)
        self.assertNotIn("pp today", hourly)
        self.assertIn(
            local(datetime(2027, 1, 2, 9, 30, tzinfo=timezone.utc), "as of %b %d %H:%M"),
            weekly,
        )

    def test_monthly_window_without_a_percentage_keeps_label_and_reset(self):
        vercel = result(
            "vercel-token-pass",
            "Vercel Token Pass (environment)",
            [
                window("monthly", "Monthly", None, None, MONTHLY_RESET.isoformat()),
                window("rolling", "5-hour", 44.4, 300, (NOW + timedelta(hours=2)).isoformat()),
            ],
        )
        monthly, rolling = rows(vercel)
        self.assertIn("usage unknown (Monthly)", monthly)
        self.assertIn(local(MONTHLY_RESET, "resets %b %d %H:%M"), monthly)
        self.assertIn("44.4% used (5-hour)", rolling)
        self.assertIn(local(NOW + timedelta(hours=2), "resets %a %H:%M"), rolling)

    def test_accounts_without_a_current_figure_say_so(self):
        elapsed = result(
            "claude",
            "Claude Code",
            [window("seven_day", "Weekly", 17.0, 10080, (NOW - timedelta(hours=1)).isoformat())],
        )
        unsigned = result(
            "codex",
            "Codex",
            status="not_configured",
            diagnostic={"code": "opt_in_required", "message": "Reading the default Codex login needs opt-in."},
        )
        limited = result(
            "openrouter",
            "OpenRouter (environment)",
            status="error",
            diagnostic={"code": "rate_limited", "message": "HTTP 429"},
        )
        elapsed_row, unsigned_row, limited_row = rows(elapsed, unsigned, limited)
        self.assertEqual(
            elapsed_row, "  Claude Code     No current usage window"
        )
        self.assertEqual(
            unsigned_row, "  Codex           No current usage snapshot (usage fetch not enabled)"
        )
        self.assertEqual(
            limited_row, "  OpenRouter (environment) No current usage snapshot (provider rate limited)"
        )

    def test_subscription_report_messages(self):
        cases = (
            (
                "command failure",
                {},
                "Ringleader not installed",
                "  Limits unavailable (Ringleader not installed)",
            ),
            (
                "reported diagnostic",
                document(diagnostic={"code": "list_unreadable"}),
                None,
                "  Limits unavailable (Ringleader: list_unreadable)",
            ),
            ("empty report", document(), None, "  No subscription accounts reported by Ringleader"),
            (
                "unsupported version",
                {**document(), "version": 2},
                None,
                "  Limits unavailable (unexpected Ringleader report)",
            ),
        )
        for case, report, failure, expected in cases:
            with self.subTest(case=case):
                self.assertEqual(limits_rows(report, failure, NOW, Path()), [expected])


class FakeRingleader:
    def __init__(self, directory, body, exit_code=0):
        self.argv = Path(directory) / "rl-argv"
        self.output = Path(directory) / "rl-output"
        self.output.write_text(body)
        (Path(directory) / "rl").write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$@\" >> {shlex.quote(str(self.argv))}\n"
            f"cat {shlex.quote(str(self.output))}\nexit {exit_code}\n"
        )
        (Path(directory) / "rl").chmod(0o755)

    def arguments(self):
        return self.argv.read_text().splitlines()


class RingleaderLimitsTests(unittest.TestCase):
    def test_cached_mode_runs_exactly_one_usage_limits_call(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = FakeRingleader(directory, json.dumps(document()) + "\n")
            with patch.dict(os.environ, {"PATH": f"{directory}:/usr/bin:/bin"}):
                document_read, failure = ringleader_limits(False)
            self.assertIsNone(failure)
            self.assertEqual(document_read["kind"], "usage_limits")
            self.assertEqual(fake.arguments(), ["usage", "limits", "--json"])

    def test_failed_refresh_keeps_the_saved_figure_and_reports_its_failure(self):
        saved = result(
            "codex",
            "Codex",
            [window("weekly", "Weekly", 17.0, 10080, WEEKLY_RESET.isoformat())],
        )
        refreshed = result(
            "codex",
            "Codex (work)",
            [window("weekly", "Weekly", 24.0, 10080, WEEKLY_RESET.isoformat())],
            account_id="codex-work-0123456789ab",
        )
        partial = {
            **document(saved, refreshed),
            "refresh": [
                {"account": saved["account"], "outcome": "failed", "code": "http_timeout"},
                {"account": refreshed["account"], "outcome": "refreshed", "code": None},
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            fake = FakeRingleader(directory, json.dumps(partial) + "\n", exit_code=1)
            with patch.dict(os.environ, {"PATH": f"{directory}:/usr/bin:/bin"}):
                document_read, failure = ringleader_limits(True)
            self.assertIsNone(failure)
            self.assertEqual(fake.arguments(), ["usage", "limits", "--json", "--refresh"])
            with patch("agent_weekly_usage.daily_balance", return_value="0 pp today"):
                saved_row, refreshed_row = limits_rows(document_read, None, NOW, Path())
            self.assertIn("17% used (Weekly)", saved_row)
            self.assertIn("refresh failed (provider timed out)", saved_row)
            self.assertIn("24% used (Weekly)", refreshed_row)
            self.assertNotIn("refresh failed", refreshed_row)

    def test_refresh_mode_prefixes_sops_exec_when_available(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = FakeRingleader(directory, json.dumps(document()) + "\n")
            wrapper_args = Path(directory) / "sops-exec-argv"
            sops_exec = Path(directory) / "sops-exec"
            sops_exec.write_text(
                f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {shlex.quote(str(wrapper_args))}\n"
                'exec "$@"\n'
            )
            sops_exec.chmod(0o755)
            with patch.dict(os.environ, {"PATH": f"{directory}:/usr/bin:/bin"}):
                _, failure = ringleader_limits(True)
            self.assertIsNone(failure)
            self.assertEqual(wrapper_args.read_text().splitlines(), ["rl", *fake.arguments()])


class SubscriptionUsageLinesTests(unittest.TestCase):
    def test_ringleader_rows_render_before_the_google_pilot_row(self):
        now = datetime.now(timezone.utc)
        fetched_at = (now - timedelta(minutes=30)).isoformat()
        reset = (now + timedelta(days=5)).isoformat()
        report = document(
            result(
                "claude",
                "Claude Code",
                [window("seven_day", "Weekly", 17.0, 10080, reset)],
                fetched_at=fetched_at,
            ),
            result(
                "antigravity",
                "Antigravity",
                [window("gemini-weekly", "Gemini weekly", 37.0, 10080, reset)],
                fetched_at=fetched_at,
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            FakeRingleader(directory, json.dumps(report) + "\n")
            with (
                patch.dict(os.environ, {"PATH": f"{directory}:/usr/bin:/bin"}),
                patch("agent_weekly_usage.google_ai_ultra_quota", return_value={}),
                patch("agent_weekly_usage.daily_balance", return_value="+3 pp today"),
            ):
                lines = list(subscription_usage_lines(False, Path(directory)))
        self.assertEqual(len(lines), 3)
        self.assertIn("17% used (Weekly)", lines[0])
        self.assertIn("37% used (Gemini weekly)", lines[1])
        self.assertEqual(lines[2], "  Google AI Ultra Monthly usage unavailable")

    def test_missing_ringleader_still_prints_the_google_pilot_row(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.dict(os.environ, {"PATH": directory}),
                patch("agent_weekly_usage.google_ai_ultra_quota", return_value={}),
            ):
                lines = list(subscription_usage_lines(False, Path(directory)))
            self.assertEqual(
                lines,
                [
                    "  Limits unavailable (Ringleader not installed)",
                    "  Google AI Ultra Monthly usage unavailable",
                ],
            )


if __name__ == "__main__":
    unittest.main()
