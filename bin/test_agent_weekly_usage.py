import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from agent_weekly_usage import antigravity_usage_lines, google_usage_line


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


class AntigravityQuotaTests(unittest.TestCase):
    def test_antigravity_row_shows_gemini_weekly_usage(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        reset_time = "2026-12-24T11:00:00Z"
        quota = {
            "command": {
                "data": {
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "buckets": [
                                {"window": "5h", "remaining_fraction": 0.1},
                                {
                                    "window": "weekly",
                                    "remaining_fraction": 0.6,
                                    "reset_time": reset_time,
                                },
                            ],
                        },
                        {
                            "name": "Claude and GPT Models",
                            "buckets": [
                                {"window": "weekly", "remaining_fraction": 0.2}
                            ],
                        },
                    ],
                },
            },
        }
        with patch("agent_weekly_usage.daily_balance", return_value="+3 pp today"):
            (line,) = antigravity_usage_lines(quota, now, Path())
        self.assertIn("Antigravity     40% used (weekly, Gemini Models)", line)
        reset = datetime(2026, 12, 24, 11, tzinfo=timezone.utc).astimezone()
        self.assertIn(reset.strftime("resets %b %d %H:%M"), line)

    def test_unavailable_antigravity_usage_has_its_own_row(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.assertEqual(
            antigravity_usage_lines({"command": {"data": None}}, now, Path()),
            ["  Antigravity     Weekly Gemini usage unavailable"],
        )
