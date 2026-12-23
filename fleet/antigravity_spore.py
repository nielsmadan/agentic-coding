#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4


STARTUP_FILE = "AC_ANTIGRAVITY_STARTUP"
STARTUP_PREFIX = ".ac-antigravity-start-"
ORIGIN_KEYS = (
    "SLIMEMOLD_ATTEMPT_ID",
    "SLIMEMOLD_LAUNCH_ID",
    "SLIMEMOLD_LAUNCH_AGENT",
    "SLIMEMOLD_ORIGIN_FILE",
)
ORIGIN_DEADLINE = "SLIMEMOLD_ORIGIN_DEADLINE"
ORIGIN_ACK_MAX_BYTES = 4096
ORIGIN_ACK_POLL_NS = 25_000_000
NS_PER_SECOND = 1_000_000_000
HLS = "/opt/bin/hooklinesinker"
STARTUP_HOOK = "python3 -I /opt/ac/fleet/antigravity_spore.py"
HOLD = (
    "Automatic registration could not verify the original Antigravity conversation. "
    "Tell the dispatcher and wait before planning."
)
STARTUP_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)


@dataclass(frozen=True)
class OriginAckDeadline:
    unix_seconds: int
    monotonic_limit_ns: int

    def remaining_ns(self) -> int:
        remaining = min(
            self.unix_seconds * NS_PER_SECOND - time.time_ns(),
            self.monotonic_limit_ns - time.monotonic_ns(),
        )
        if remaining <= 0:
            raise ValueError("Antigravity origin acknowledgement deadline expired")
        return remaining


def parse_origin_deadline(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise ValueError(f"{ORIGIN_DEADLINE} must be canonical positive Unix seconds")
    return int(value)


def require_local_tree(path: Path) -> None:
    if path.resolve() != path:
        raise ValueError(f"Antigravity profile path must stay in the fleet home: {path}")
    for directory, subdirs, files in os.walk(path, followlinks=False):
        if any((Path(directory) / entry).is_symlink() for entry in (*subdirs, *files)):
            raise ValueError(f"linked entries are not supported in the Antigravity profile: {directory}")


def isolated_home(value: str | None, account_home: Path) -> Path:
    requested = Path(value or "")
    if not requested.is_absolute() or not requested.is_dir():
        raise ValueError("ANTIGRAVITY_HOME must name an existing absolute fleet home")
    home = requested.resolve(strict=True)
    if home == account_home.resolve() or home.name != "antigravity":
        raise ValueError("ANTIGRAVITY_HOME must name the dedicated antigravity fleet directory")
    gemini = home / ".gemini"
    for path in (gemini, gemini / "antigravity-cli", gemini / "antigravity-cli/settings.json"):
        if path.resolve() != path:
            raise ValueError("the Antigravity configuration trees must stay in the fleet home")
    require_local_tree(gemini / "config")
    return home


def require_spore_config(home: Path) -> None:
    config = home / ".gemini/config"
    settings = home / ".gemini/antigravity-cli/settings.json"
    if not (config / "AGENTS.md").is_file() or not settings.is_file() or not (config / "hooks.json").is_file():
        raise ValueError("render the Antigravity spore profile before launching a worker")
    policy = json.loads(settings.read_text(encoding="utf-8"))
    if not isinstance(policy, dict) or policy.get("enableTerminalSandbox") is not True:
        raise ValueError("the Antigravity spore profile must enable the terminal sandbox")
    hooks = json.loads((config / "hooks.json").read_text(encoding="utf-8"))
    expected = {
        "hooklinesinker": f"{HLS} ingest --agent antigravity --event SessionStart",
        "zz-callboard-autojoin": STARTUP_HOOK,
    }
    for name, command in expected.items():
        group = hooks.get(name) if isinstance(hooks, dict) else None
        handlers = group.get("SessionStart") if isinstance(group, dict) else None
        if (
            not isinstance(handlers, list)
            or len(handlers) != 1
            or group.get("enabled") is False
            or not isinstance(handlers[0], dict)
            or handlers[0].get("type") != "command"
            or handlers[0].get("command") != command
        ):
            raise ValueError(f"missing Antigravity SessionStart hook: {name}")


def process_start(pid: int) -> str:
    answer = subprocess.run(
        ["/bin/ps", "-o", "lstart=", "-p", str(pid)],
        env={"LC_ALL": "C", "TZ": "UTC0"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=True,
        timeout=3,
    )
    stamp = datetime.strptime(answer.stdout.strip(), "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
    return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def origin_directory_id(info: os.stat_result) -> list[int]:
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("the Antigravity origin directory must be private")
    return [info.st_dev, info.st_ino]


def managed_origin(metadata: dict, role_file: Path, state_home: Path) -> dict | None:
    if not isinstance(metadata, dict) or (metadata and metadata.keys() != set(ORIGIN_KEYS)):
        raise ValueError("incomplete Antigravity origin metadata")
    if not metadata:
        return None
    attempt, launch, handle, requested = (metadata[key] for key in ORIGIN_KEYS)
    if (
        not isinstance(attempt, str)
        or not re.fullmatch(r"[a-f0-9]{32}", attempt)
        or launch != attempt
        or handle != f"spore-{attempt}"
        or handle != role_file.stem
    ):
        raise ValueError("Antigravity origin metadata does not match the dispatched role")
    if not state_home.is_absolute():
        raise ValueError("the Antigravity clock state home must be absolute")
    clock = state_home / "slimemold/clock"
    directory = clock.resolve(strict=True) / "attempt-origins"
    name = f"{attempt}.json"
    destination = clock / "attempt-origins" / name
    if requested not in (str(directory / name), str(destination)):
        raise ValueError("Antigravity origin file must match the configured clock state and attempt")
    if directory.resolve(strict=True) != directory:
        raise ValueError("the Antigravity origin directory must stay in the clock state")
    return {
        "attempt_id": attempt,
        "launch_id": launch,
        "file": str(destination),
        "directory_id": origin_directory_id(directory.lstat()),
    }


def prepare_startup(
    role_file: Path,
    role: str,
    message: str,
    app_home: Path,
    account_home: Path,
    origin: dict | None = None,
    *,
    ack_deadline: OriginAckDeadline | None = None,
) -> tuple[str, Path]:
    if ack_deadline is not None and origin is None:
        raise ValueError("Antigravity acknowledgement requires a managed origin")
    pid = os.getpid()
    initial = (
        f"[Fleet startup {uuid4().hex}]\n"
        "Wait for the dispatcher's startup check before planning or starting the task.\n\n"
        f"{message}"
    )
    startup = {
        "handle": role_file.stem,
        "pid": pid,
        "started_at": process_start(pid),
        "initial_digest": digest(initial),
        "role_path": str(role_file),
        "role_digest": digest(role),
        "fleet_root": str(account_home / "fleet"),
    }
    if origin is not None:
        startup["origin"] = origin
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=app_home, prefix=STARTUP_PREFIX, delete=False
    ) as record:
        json.dump(startup, record)
        slot = Path(record.name)
    if ack_deadline is not None:
        try:
            wait_for_origin_ack(origin, startup, ack_deadline)
        except (OSError, ValueError):
            with suppress(OSError):
                slot.unlink(missing_ok=True)
            raise
    return initial, slot


def read_private_record(path: Path, *, consume: bool = False) -> dict:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as record:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("invalid Antigravity startup handoff")
        if consume:
            # A failed first root must not leave the assigned handle available to a later root.
            path.unlink()
        return json.load(record)


def original_input(event: dict, startup: dict, home: Path) -> tuple[str, str]:
    conversation = event.get("conversationId")
    initial = event.get("lastUserInput")
    if (
        not isinstance(conversation, str)
        or str(UUID(conversation)) != conversation
        or event.get("rootConversationId") != conversation
        or not isinstance(initial, str)
        or digest(initial) != startup["initial_digest"]
    ):
        raise ValueError("Antigravity startup event did not match the initial prompt")
    transcript = Path(event.get("transcriptPath") or "")
    logs = home / ".gemini/antigravity-cli/brain" / conversation / ".system_generated/logs"
    if transcript.parent != logs or transcript.name not in ("transcript.jsonl", "transcript_full.jsonl"):
        raise ValueError("Antigravity startup event did not match the fleet transcript path")
    return conversation, str(transcript)


def command_json(args: list[str], env: dict[str, str]) -> dict:
    result = subprocess.run(
        args, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True, text=True, timeout=5
    )
    value = json.loads(result.stdout)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def verify_root(snapshot: dict, startup: dict, conversation: str, transcript: str) -> None:
    if (
        type(snapshot.get("protocol")) is not int
        or snapshot["protocol"] != 1
        or snapshot.get("problems") != []
    ):
        raise ValueError("incomplete Hooklinesinker snapshot")
    running = [row for row in snapshot["sessions"] if row.get("running") is True]
    routes = [row for row in running if (row.get("session") or {}).get("id") == conversation]
    roots = [
        row for row in running
        if row.get("agent") == "antigravity"
        and (row.get("process") or {}).get("pid") == startup["pid"]
        and row["process"].get("startedAt") == startup["started_at"]
    ]
    if len(roots) != 1 or len(routes) != 1 or roots[0] != routes[0]:
        raise ValueError("expected one unambiguous Antigravity root for this launch")
    root = roots[0]
    session = root["session"]
    if (
        type(root.get("protocol")) is not int
        or root["protocol"] != 1
        or root["remoteHost"] is not None
        or root.get("event") != "SessionStart"
        or session.get("id") != conversation
        or session.get("transcriptPath") != transcript
    ):
        raise ValueError("Hooklinesinker did not corroborate the Antigravity startup event")


def record_root(path: Path, startup: dict, conversation: str) -> None:
    original = {
        "schema_version": 1,
        "handle": startup["handle"],
        "native_session_id": conversation,
        "pid": startup["pid"],
        "started_at": startup["started_at"],
    }
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as record:
        json.dump(original, record)
        record.flush()
        os.link(record.name, path.with_suffix(".root.json"))


def origin_generation(startup: dict) -> dict:
    pid = startup["pid"]
    stamp = datetime.fromisoformat(startup["started_at"])
    if stamp.tzinfo is None or stamp.astimezone(timezone.utc).microsecond:
        raise ValueError("Antigravity process start must be whole-second UTC")
    started_at = int(stamp.timestamp())
    if type(pid) is not int or pid <= 0 or started_at <= 0:
        raise ValueError("invalid Antigravity process generation")
    return {"pid": pid, "started_at": started_at}


@contextmanager
def checked_origin_directory(origin: dict):
    path = Path(origin["file"])
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if origin_directory_id(os.fstat(directory)) != origin["directory_id"]:
            raise ValueError("the Antigravity origin directory changed after launch")
        yield directory
    finally:
        os.close(directory)


def publish_origin_record(directory: int, name: str, record: dict) -> os.stat_result:
    temp = f".{name}.{uuid4().hex}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(temp, flags, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
            published = os.fstat(stream.fileno())
        os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
    finally:
        os.unlink(temp, dir_fd=directory)
    os.fsync(directory)
    return published


def publish_origin(origin: dict, startup: dict, conversation: str) -> None:
    path = Path(origin["file"])
    receipt = {
        "schema_version": 1,
        "attempt_id": origin["attempt_id"],
        "handle": startup["handle"],
        "harness": "antigravity",
        "launch_id": origin["launch_id"],
        "process": origin_generation(startup),
        "native_session_id": conversation,
    }
    with checked_origin_directory(origin) as directory:
        published = publish_origin_record(directory, path.name, receipt)
        if origin_directory_id(path.parent.lstat()) != origin["directory_id"] or not os.path.samestat(
            path.lstat(), published
        ):
            raise ValueError("the Antigravity origin receipt moved before claim")


def require_unused_origin_paths(directory: int, *names: str) -> None:
    for name in names:
        try:
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise ValueError("an Antigravity origin handoff file already exists")


def unique_origin_ack_fields(pairs: list[tuple]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate Antigravity origin acknowledgement fields")
    return fields


def read_origin_ack(directory: int, name: str, expected: str) -> os.stat_result | None:
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError("Antigravity origin acknowledgement must be a private regular file")
        contents = stream.read(ORIGIN_ACK_MAX_BYTES + 1)
    if len(contents) > ORIGIN_ACK_MAX_BYTES:
        raise ValueError("Antigravity origin acknowledgement is too large")
    try:
        ack = json.loads(contents.decode("utf-8"), object_pairs_hook=unique_origin_ack_fields)
        echoed = json.dumps(ack, sort_keys=True)
    except (ValueError, RecursionError):
        raise ValueError("invalid Antigravity origin acknowledgement") from None
    if echoed != expected:
        raise ValueError("Antigravity origin acknowledgement does not match the ready record")
    return info


def wait_for_origin_ack(origin: dict, startup: dict, deadline: OriginAckDeadline) -> None:
    deadline.remaining_ns()
    path = Path(origin["file"])
    ready_path = path.with_suffix(".ready.json")
    ack_path = path.with_suffix(".ack.json")
    ready = {
        "schema_version": 1,
        "attempt_id": origin["attempt_id"],
        "handle": startup["handle"],
        "harness": "antigravity",
        "launch_id": origin["launch_id"],
        "deadline": deadline.unix_seconds,
        "process": origin_generation(startup),
        "phase_nonce": uuid4().hex,
    }
    expected = json.dumps(ready, sort_keys=True)
    if len(expected.encode("utf-8")) > ORIGIN_ACK_MAX_BYTES:
        raise ValueError("Antigravity origin ready record is too large")
    with checked_origin_directory(origin) as directory:
        require_unused_origin_paths(directory, path.name, ready_path.name, ack_path.name)
        ready_info = publish_origin_record(directory, ready_path.name, ready)
        while True:
            deadline.remaining_ns()
            ack_info = read_origin_ack(directory, ack_path.name, expected)
            if ack_info is not None:
                break
            time.sleep(min(deadline.remaining_ns(), ORIGIN_ACK_POLL_NS) / NS_PER_SECOND)
        require_unused_origin_paths(directory, path.name)
        if (
            origin_directory_id(path.parent.lstat()) != origin["directory_id"]
            or not os.path.samestat(ready_path.lstat(), ready_info)
            or not os.path.samestat(ack_path.lstat(), ack_info)
        ):
            raise ValueError("the Antigravity origin acknowledgement moved before exec")
        deadline.remaining_ns()


def claim(handle: str, conversation: str, env: dict[str, str]) -> bool:
    answer = command_json(
        ["callboard", "join", handle, "--native-session", conversation, "--json"],
        {**env, "ANTIGRAVITY_CONVERSATION_ID": conversation},
    )
    participant = answer.get("participant") or {}
    return (
        type(answer.get("schema_version")) is int
        and answer["schema_version"] == 1
        and answer.get("status") == "ok"
        and participant.get("handle") == handle
        and participant.get("kind") == "agent"
        and participant.get("route") == conversation
        and answer.get("displaced") == []
    )


def startup_message(event: dict, env: dict[str, str]) -> str | None:
    if event.get("hookEventName") != "SessionStart" or STARTUP_FILE not in env:
        return None
    root = event.get("rootConversationId")
    conversation = event.get("conversationId")
    if (
        isinstance(conversation, str) and conversation
        and isinstance(root, str) and root
        and root != conversation
    ):
        return None
    try:
        home = Path(env["HOME"])
        path = Path(env[STARTUP_FILE])
        if path.parent != home or not path.name.startswith(STARTUP_PREFIX):
            return HOLD
        startup = read_private_record(path, consume=True)
        conversation, transcript = original_input(event, startup, home)
        snapshot = command_json([HLS, "sessions", "--json"], env)
        verify_root(snapshot, startup, conversation, transcript)
        role_file = Path(startup["role_path"])
        if role_file.is_symlink():
            return HOLD
        role = role_file.read_text(encoding="utf-8")
        if digest(role) != startup["role_digest"]:
            return HOLD
        if "origin" in startup:
            publish_origin(startup["origin"], startup, conversation)
        else:
            record_root(path, startup, conversation)
    except STARTUP_ERRORS:
        return HOLD
    handle = startup["handle"]
    try:
        joined = claim(handle, conversation, env)
    except STARTUP_ERRORS:
        joined = False
    if not joined:
        return "Automatic Callboard registration could not be confirmed. Tell the dispatcher and wait before planning."
    return (
        f"{role}\n\n"
        f"In the fleet role, resolve ~/fleet as {startup['fleet_root']}. "
        f"Callboard handle {handle} joined. Wait for the dispatcher's startup check before planning."
    )


def main() -> None:
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            event = {"hookEventName": "SessionStart"}
    except (OSError, ValueError):
        event = {"hookEventName": "SessionStart"}
    note = startup_message(event, dict(os.environ))
    if note is not None:
        print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": note}}]}))


if __name__ == "__main__":
    main()
