import unittest
from datetime import UTC, datetime

from agent_weekly_usage import google_usage_line


class GoogleQuotaTests(unittest.TestCase):
    def test_google_row_shows_the_monthly_pool(self):
        now = datetime(2026, 12, 17, tzinfo=UTC)
        ultra = {
            "remainingPercentage": 75,
            "resetTime": "2027-01-01T08:00:00Z",
        }
        monthly = google_usage_line(ultra, now)
        self.assertIn("Google AI Ultra 25% used (monthly)", monthly)
        reset = datetime.fromisoformat(ultra["resetTime"]).astimezone()
        self.assertIn(reset.strftime("resets %b %d %H:%M"), monthly)

    def test_missing_quota_data_is_reported_as_unavailable(self):
        now = datetime(2026, 12, 17, tzinfo=UTC)
        self.assertEqual(
            google_usage_line({}, now),
            "  Google AI Ultra Monthly usage unavailable",
        )
