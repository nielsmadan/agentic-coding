from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class Roots:
    claude_projects: Path
    claude_archive: Path
    codex_sessions: Path
    devin_db: Path
    droid_sessions: Path
    opencode_db: Path
    pi_sessions: Path

    @classmethod
    def from_environment(cls) -> "Roots":
        home = Path.home()
        xdg_data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
        claude_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR", home / ".claude"))
        codex_dir = Path(os.environ.get("CODEX_HOME", home / ".codex"))
        pi_dir = Path(os.environ.get("PI_CODING_AGENT_DIR", home / ".pi" / "agent"))
        factory_dir = Path(os.environ.get("FACTORY_HOME_OVERRIDE", home)) / ".factory"
        devin_dir = Path(os.environ.get("DEVIN_SESSIONS_DIR") or xdg_data / "devin" / "cli")
        return cls(
            claude_projects=claude_dir / "projects",
            claude_archive=xdg_data / "ringleader" / "archive",
            codex_sessions=codex_dir / "sessions",
            devin_db=devin_dir / "sessions.db",
            droid_sessions=factory_dir / "sessions",
            opencode_db=xdg_data / "opencode" / "opencode.db",
            pi_sessions=Path(os.environ.get("PI_CODING_AGENT_SESSION_DIR", pi_dir / "sessions")),
        )


@dataclass(frozen=True)
class Scope:
    cwd: str
    scope: str
    app: str | None
    cutoff: float | None


def encode_claude_path(path: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]", "-", path)


def normalized_path(path: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.expanduser(path)))


def cwd_in_scope(session_cwd: str | None, scope: Scope) -> bool:
    if not session_cwd:
        return scope.scope == "all" and not scope.app
    actual = normalized_path(session_cwd)
    if scope.app:
        return scope.app.lower() in actual.lower()
    target = normalized_path(scope.cwd)
    if scope.scope == "all":
        return True
    if scope.scope == "current":
        return actual == target
    return actual == target or os.path.dirname(actual) == os.path.dirname(target)


def iso_from_millis(value: int | float | None) -> str | None:
    if value is None:
        return None
    return datetime.fromtimestamp(float(value) / 1000, timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def iso_from_seconds(value: int | float | None) -> str | None:
    return None if value is None else iso_from_millis(float(value) * 1000)


def flatten_content(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (flatten_content(item) for item in value)))
    if not isinstance(value, dict):
        return ""
    parts: list[str] = []
    for key in ("text", "thinking", "reason", "name", "tool", "arguments", "input", "output",
                "content", "error"):
        if key in value:
            item = value[key]
            if isinstance(item, (dict, list)):
                parts.append(json.dumps(item, ensure_ascii=False))
            elif item is not None:
                parts.append(str(item))
    return "\n".join(parts)


def recent_enough(path: Path, cutoff: float | None) -> bool:
    if cutoff is None:
        return True
    try:
        return path.stat().st_mtime >= cutoff
    except OSError:
        return False


def jsonl_records(path: Path) -> Iterator[dict]:
    try:
        with path.open(errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    yield value
    except OSError:
        return


def claude_candidate_paths(root: Path, scope: Scope) -> Iterator[Path]:
    if not root.is_dir():
        return
    directories = [path for path in root.iterdir() if path.is_dir()]
    if not scope.app and scope.scope != "all":
        target = encode_claude_path(normalized_path(scope.cwd))
        if scope.scope == "current":
            directories = [path for path in directories if path.name == target]
        else:
            parent = encode_claude_path(os.path.dirname(normalized_path(scope.cwd))) + "-"
            directories = [
                path for path in directories if path.name == target or path.name.startswith(parent)
            ]
    elif scope.app:
        needle = scope.app.lower()
        directories = [path for path in directories if needle in path.name.lower()]
    for directory in directories:
        for path in directory.rglob("*.jsonl"):
            if recent_enough(path, scope.cutoff):
                yield path


def open_readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def devin_session_rows(connection: sqlite3.Connection, cutoff: float | None) -> list[sqlite3.Row]:
    rows = connection.execute(
        "SELECT id, working_directory, last_activity_at, main_chain_id FROM sessions"
    ).fetchall()
    return [row for row in rows if cutoff is None or row["last_activity_at"] >= cutoff]


def devin_kept_nodes(rows: list[sqlite3.Row], heads: list[int]) -> list[sqlite3.Row]:
    by_id = {row["node_id"]: row for row in rows}
    kept: set[int] = set()
    for head in heads:
        node = head
        while node in by_id and node not in kept:
            kept.add(node)
            node = by_id[node]["parent_node_id"]
    return [by_id[node] for node in sorted(kept)]


def devin_message(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def devin_messages(
    connection: sqlite3.Connection, session_id: str, main_chain_id: int | None
) -> list[tuple[dict, str | None]]:
    rows = connection.execute(
        "SELECT node_id, parent_node_id, chat_message, created_at FROM message_nodes"
        " WHERE session_id = ?",
        (session_id,),
    ).fetchall()
    subagents = connection.execute(
        "SELECT chain_node_id FROM subagent_heads WHERE session_id = ?", (session_id,)
    ).fetchall()
    # Off-chain siblings are streamed drafts and rebuilt prompts; the heads mark the kept history.
    heads = [head for head in (main_chain_id, *(row[0] for row in subagents)) if head is not None]
    if not heads and rows:
        heads = [max(row["node_id"] for row in rows)]
    parsed = (
        (devin_message(row["chat_message"]), iso_from_seconds(row["created_at"]))
        for row in devin_kept_nodes(rows, heads)
    )
    return [(message, fallback) for message, fallback in parsed if message]


def devin_metadata(message: dict) -> dict:
    metadata = message.get("metadata")
    return metadata if isinstance(metadata, dict) else {}


def devin_source(message: dict) -> str | None:
    telemetry = devin_metadata(message).get("telemetry")
    return telemetry.get("source") if isinstance(telemetry, dict) else None


def devin_typed_prompt(message: dict) -> str:
    extensions = devin_metadata(message).get("extensions")
    blocks = extensions.get("chisel/acp-content-blocks") if isinstance(extensions, dict) else None
    if not isinstance(blocks, list):
        return ""
    return "\n".join(
        block["text"]
        for block in blocks
        if isinstance(block, dict) and isinstance(block.get("text"), str)
    )


def devin_timestamp(message: dict, fallback: str | None) -> str | None:
    stamp = devin_metadata(message).get("created_at")
    return stamp if isinstance(stamp, str) else fallback
