from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import TypeGuard

WEEK_MINUTES = 7 * 24 * 60
CACHED_TIMEOUT = 10.0
REFRESH_TIMEOUT = 70.0


@dataclass(frozen=True)
class UsageWindow:
    used_percent: float
    observed_at: datetime
    resets_at: datetime | None


def ringleader_limits(refresh: bool) -> tuple[dict, str | None]:
    command = ["rl", "usage", "limits", "--json"]
    if refresh:
        command.append("--refresh")
        if sops_exec := shutil.which("sops-exec"):
            command.insert(0, sops_exec)
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=REFRESH_TIMEOUT if refresh else CACHED_TIMEOUT,
            check=False,
        )
        data = json.loads(result.stdout)
    except FileNotFoundError:
        return {}, "Ringleader not installed"
    except subprocess.TimeoutExpired:
        return {}, "Ringleader timed out"
    except (OSError, ValueError):
        return {}, "Ringleader returned no report"
    if not isinstance(data, dict):
        return {}, "Ringleader returned no report"
    return data, None


def google_ai_ultra_quota(airc: Path) -> dict:
    try:
        token = subprocess.check_output(
            [
                "zsh",
                "-f",
                "-c",
                'source "$1" && pi auth print-bearer-token --provider google-ai-ultra',
                "agents",
                str(airc),
            ],
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if not token or any(character.isspace() for character in token):
            return {}
        with closing(
            HTTPSConnection("generativelanguage.googleapis.com", timeout=5)
        ) as connection:
            connection.request(
                "GET",
                "/v1alpha:getUsagePerUserQuota",
                headers={"Authorization": f"Bearer {token}"},
            )
            response = connection.getresponse()
            data = json.loads(response.read(65536)) if response.status == 200 else {}
    except (OSError, ValueError, HTTPException, subprocess.SubprocessError):
        return {}
    return data if isinstance(data, dict) else {}


def parse_usage_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Usage timestamp must be a string")
    if value.endswith("Z"):
        value = value.removesuffix("Z") + "+00:00"
    value = re.sub(
        r"\.(\d+)(?=[+-]\d{2}:\d{2}$)",
        lambda match: "." + match[1][:6].ljust(6, "0"),
        value,
    )
    return datetime.fromisoformat(value)


def current_times(
    observed: object, reset: object, now: datetime
) -> tuple[datetime, datetime | None] | None:
    try:
        observed_at = parse_usage_timestamp(observed)
        resets_at = parse_usage_timestamp(reset) if reset is not None else None
        if observed_at > now or (resets_at is not None and resets_at <= now):
            return None
    except (TypeError, ValueError):
        return None
    return observed_at, resets_at


def valid_usage(used: object) -> TypeGuard[int | float]:
    return type(used) in (int, float) and 0 <= used < float("inf")


def daily_balance(sample: UsageWindow, now: datetime, jq_dir: Path) -> str:
    if sample.resets_at is None:
        return "reset time unavailable"
    payload = {
        "used_percentage": sample.used_percent,
        "resets_at": sample.resets_at.timestamp(),
    }
    try:
        output = subprocess.check_output(
            [
                "jq",
                "-r",
                "-L",
                str(jq_dir),
                "--argjson",
                "at",
                str(now.timestamp()),
                'include "weekly-usage"; today_left($at)',
            ],
            input=json.dumps(payload),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        points = int(output)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "pace unavailable"
    return f"{points:+d} pp today" if points else "0 pp today"


def usage_summary(
    observed_at: datetime, resets_at: datetime | None, reset_format: str, *details: str
) -> str:
    reset = [resets_at.astimezone().strftime(reset_format)] if resets_at else []
    observed = observed_at.astimezone().strftime("as of %b %d %H:%M")
    return "  ·  ".join((*details, *reset, observed))


def window_from_remaining(
    remaining: object, total: int, resets_at: object, now: datetime
) -> UsageWindow | None:
    if type(remaining) not in (int, float) or not 0 <= remaining <= total:
        return None
    used = round(100 * (total - remaining) / total, 1)
    times = current_times(now.isoformat(), resets_at, now)
    return UsageWindow(used, *times) if times is not None else None


def google_usage_line(payload: dict, now: datetime) -> str:
    monthly = window_from_remaining(
        payload.get("remainingPercentage"), 100, payload.get("resetTime"), now
    )
    summary = (
        usage_summary(
            monthly.observed_at,
            monthly.resets_at,
            "resets %b %d %H:%M",
            f"{monthly.used_percent:g}% used (monthly)",
        )
        if monthly is not None
        else "Monthly usage unavailable"
    )
    return f"  {'Google AI Ultra':<15} {summary}"


def json_objects(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


UNAVAILABLE_REASONS = {
    "cache_miss": "no saved report yet",
    "no_capture": "no status-line capture yet",
    "capture_invalid": "status-line capture unreadable",
    "not_signed_in": "not signed in",
    "opt_in_required": "usage fetch not enabled",
    "missing_key": "no key configured",
    "not_configured": "not configured",
    "report_failed": "saved report unreadable",
    "rate_limited": "provider rate limited",
    "backoff": "provider rate limited",
    "http_timeout": "provider timed out",
    "credential_store_unavailable": "no credential store",
}


def diagnostic_reason(diagnostic: object) -> str | None:
    code = diagnostic.get("code") if isinstance(diagnostic, dict) else None
    if not isinstance(code, str) or not code:
        return None
    return UNAVAILABLE_REASONS.get(code, code)


def account_label(result: dict) -> str:
    account = result.get("account")
    label = account.get("label") if isinstance(account, dict) else None
    if isinstance(label, str) and label:
        return label
    provider = result.get("provider")
    return provider if isinstance(provider, str) and provider else "Unknown account"


def account_id(result: dict) -> str:
    account = result.get("account")
    identifier = account.get("id") if isinstance(account, dict) else None
    return identifier if isinstance(identifier, str) else ""


def window_summary(
    raw: dict, fetched_at: object, now: datetime, jq_dir: Path
) -> str | None:
    times = current_times(fetched_at, raw.get("resets_at"), now)
    if times is None:
        return None
    observed_at, resets_at = times
    used = raw.get("used_percent")
    duration = raw.get("duration_minutes")
    pace = []
    if valid_usage(used):
        detail = f"{used:g}% used"
        if duration == WEEK_MINUTES:
            pace = [daily_balance(UsageWindow(used, observed_at, resets_at), now, jq_dir)]
    elif used is None and resets_at is not None:
        detail = "usage unknown"
    else:
        return None
    window_label = raw.get("label")
    if isinstance(window_label, str) and window_label:
        detail += f" ({window_label})"
    reset_format = "resets %b %d %H:%M" if duration is None else "resets %a %H:%M"
    return usage_summary(observed_at, resets_at, reset_format, detail, *pace)


def account_rows(result: dict, now: datetime, jq_dir: Path) -> list[str]:
    label = account_label(result)
    if result.get("status") == "ok":
        fetched_at = result.get("fetched_at")
        data = result.get("data")
        windows = json_objects(data.get("windows")) if isinstance(data, dict) else []
        rows = [
            f"  {label:<15} {summary}"
            for raw in windows
            if (summary := window_summary(raw, fetched_at, now, jq_dir)) is not None
        ]
        return rows or [f"  {label:<15} No current usage window"]
    reason = diagnostic_reason(result.get("diagnostic"))
    summary = "No current usage snapshot"
    if reason:
        summary += f" ({reason})"
    return [f"  {label:<15} {summary}"]


def limits_rows(
    document: dict, failure: str | None, now: datetime, jq_dir: Path
) -> list[str]:
    if failure:
        return [f"  Limits unavailable ({failure})"]
    if document.get("kind") != "usage_limits" or document.get("version") != 1:
        return ["  Limits unavailable (unexpected Ringleader report)"]
    reason = diagnostic_reason(document.get("diagnostic"))
    if reason:
        return [f"  Limits unavailable (Ringleader: {reason})"]
    results = json_objects(document.get("results"))
    if not results:
        return ["  No subscription accounts reported by Ringleader"]
    failures = {
        identifier: diagnostic_reason(entry) or "unknown error"
        for entry in json_objects(document.get("refresh"))
        if entry.get("outcome") == "failed" and (identifier := account_id(entry))
    }
    rows = []
    for result in results:
        first, *rest = account_rows(result, now, jq_dir)
        if failure := failures.get(account_id(result)):
            first += f"  ·  refresh failed ({failure})"
        rows.extend((first, *rest))
    return rows


def subscription_usage_lines(refresh: bool, root: Path) -> Iterator[str]:
    jq_dir = root / "loadout/module-config/claude/hooks"
    with ThreadPoolExecutor(max_workers=1) as executor:
        ultra = executor.submit(google_ai_ultra_quota, root / ".airc")
        document, failure = ringleader_limits(refresh)
        yield from limits_rows(document, failure, datetime.now(timezone.utc), jq_dir)
        yield google_usage_line(ultra.result(), datetime.now(timezone.utc))
