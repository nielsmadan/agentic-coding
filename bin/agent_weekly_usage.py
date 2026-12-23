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


@dataclass(frozen=True)
class UsageWindow:
    used_percent: float
    observed_at: datetime
    resets_at: datetime | None


def ringleader_usage(*args: str, timeout: int = 10) -> dict:
    command = ["rl", "usage", *args, "--json"]
    if "--refresh" in args and (sops_exec := shutil.which("sops-exec")):
        command.insert(0, sops_exec)
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        data = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    return data if isinstance(data, dict) else {}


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


def antigravity_quota() -> dict:
    try:
        output = subprocess.check_output(
            ["agy", "usage", "--json"],
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=8,
        )
        data = json.loads(output)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    return data if isinstance(data, dict) else {}


def parse_usage_timestamp(value: str) -> datetime:
    if isinstance(value, str):
        if value.endswith("Z"):
            value = value.removesuffix("Z") + "+00:00"
        value = re.sub(
            r"\.(\d+)(?=[+-]\d{2}:\d{2}$)",
            lambda match: "." + match[1][:6].ljust(6, "0"),
            value,
        )
    return datetime.fromisoformat(value)


def window(snapshot: dict, observed: str | None, now: datetime) -> UsageWindow | None:
    used = snapshot.get("used_percent")
    if type(used) not in (int, float) or not 0 <= used < float("inf") or not observed:
        return None
    try:
        observed_at = parse_usage_timestamp(observed)
        reset = snapshot.get("resets_at")
        resets_at = parse_usage_timestamp(reset) if reset is not None else None
        if observed_at > now or (resets_at is not None and resets_at <= now):
            return None
    except (TypeError, ValueError):
        return None
    return UsageWindow(used, observed_at, resets_at)


def current_window(
    provider: str, local: dict, report: dict, now: datetime
) -> UsageWindow | None:
    candidates = [window(local, local.get("as_of"), now)]
    candidates.extend(
        window(snapshot, report.get("fetched_at"), now)
        for snapshot in (report.get("data") or {}).get("windows", [])
        if snapshot.get("duration_minutes") == 7 * 24 * 60
        and (
            snapshot.get("key") == "seven_day"
            if provider == "claude"
            else snapshot.get("key", "").startswith("codex:")
        )
    )
    return max(
        (sample for sample in candidates if sample is not None),
        key=lambda sample: sample.observed_at,
        default=None,
    )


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


def usage_summary(usage: UsageWindow, reset_format: str, *details: str) -> str:
    reset = (
        [usage.resets_at.astimezone().strftime(reset_format)]
        if usage.resets_at is not None
        else []
    )
    observed = usage.observed_at.astimezone().strftime("as of %b %d %H:%M")
    return "  ·  ".join((*details, *reset, observed))


def weekly_usage_lines(refresh: bool, jq_dir: Path) -> list[str]:
    local = ringleader_usage("windows")
    remote = ringleader_usage(
        "subscription", "--refresh" if refresh else "--cached", timeout=30
    )
    reports = {report["provider"]: report for report in remote.get("results", [])}
    now = datetime.now(timezone.utc)
    lines = []
    for provider, label in (("claude", "Anthropic"), ("codex", "OpenAI")):
        report = reports.get(provider, {})
        usage = current_window(
            provider, local.get(provider, {}).get("weekly", {}), report, now
        )
        if usage is None:
            diagnostic = report.get("diagnostic") or {}
            if diagnostic.get("code") in ("rate_limited", "backoff"):
                summary = "No current weekly snapshot (provider rate limited)"
            else:
                summary = "No current weekly snapshot"
        else:
            summary = usage_summary(
                usage,
                "resets %a %H:%M",
                f"{usage.used_percent:g}% used",
                daily_balance(usage, now, jq_dir),
            )
        lines.append(f"  {label:<15} {summary}")
    return lines


def window_from_remaining(
    remaining: object, total: int, resets_at: object, now: datetime
) -> UsageWindow | None:
    if type(remaining) not in (int, float) or not 0 <= remaining <= total:
        return None
    used = round(100 * (total - remaining) / total, 1)
    return window({"used_percent": used, "resets_at": resets_at}, now.isoformat(), now)


def google_usage_line(payload: dict, now: datetime) -> str:
    monthly = window_from_remaining(
        payload.get("remainingPercentage"), 100, payload.get("resetTime"), now
    )
    summary = (
        usage_summary(
            monthly, "resets %b %d %H:%M", f"{monthly.used_percent:g}% used (monthly)"
        )
        if monthly is not None
        else "Monthly usage unavailable"
    )
    return f"  {'Google AI Ultra':<15} {summary}"


def json_objects(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def antigravity_usage_lines(payload: dict, now: datetime, jq_dir: Path) -> list[str]:
    command = payload.get("command")
    data = command.get("data") if isinstance(command, dict) else None
    groups = json_objects(data.get("groups")) if isinstance(data, dict) else []
    lines = []
    for group in groups:
        name = group.get("name")
        if not isinstance(name, str) or "gemini" not in name.casefold():
            continue
        weekly = next(
            (
                bucket
                for bucket in json_objects(group.get("buckets"))
                if bucket.get("window") == "weekly"
            ),
            {},
        )
        usage = window_from_remaining(
            weekly.get("remaining_fraction"), 1, weekly.get("reset_time"), now
        )
        if usage is None:
            continue
        summary = usage_summary(
            usage,
            "resets %b %d %H:%M",
            f"{usage.used_percent:g}% used (weekly, {name})",
            daily_balance(usage, now, jq_dir),
        )
        lines.append(f"  {'Antigravity':<15} {summary}")
    return lines or [f"  {'Antigravity':<15} Weekly Gemini usage unavailable"]


def subscription_usage_lines(refresh: bool, root: Path) -> Iterator[str]:
    jq_dir = root / "loadout/module-config/claude/hooks"
    with ThreadPoolExecutor(max_workers=2) as executor:
        ultra = executor.submit(google_ai_ultra_quota, root / ".airc")
        antigravity = executor.submit(antigravity_quota)
        yield from weekly_usage_lines(refresh, jq_dir)
        yield google_usage_line(ultra.result(), datetime.now(timezone.utc))
        yield from antigravity_usage_lines(
            antigravity.result(), datetime.now(timezone.utc), jq_dir
        )
