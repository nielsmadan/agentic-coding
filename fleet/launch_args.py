from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

HOME_KEYS = {
    "antigravity": "ANTIGRAVITY_HOME",
    "claude": "CLAUDE_CONFIG_DIR",
    "codex": "CODEX_HOME",
    "pi": "PI_CODING_AGENT_DIR",
}
FLEET_HOMES = {
    "claude": Path("claude"),
    "codex": Path("codex"),
    "pi": Path("pi/agent"),
}
DISPATCH_HANDLE = re.compile(r"spore-[0-9a-f]{32}")
ORIGIN_ACK_FLAG = "--require-origin-ack"


@dataclass(frozen=True)
class Invocation:
    role: str
    prompt_file: Path
    model_args: tuple[str, ...]
    tail: tuple[str, ...] = field(repr=False)
    require_origin_ack: bool = False


def spore_handle(prompt: Path) -> str | None:
    handle = prompt.stem
    if prompt.parent.parent.name == "spores" and DISPATCH_HANDLE.fullmatch(handle):
        return handle
    return None


def autojoin_env(invocation: Invocation) -> dict[str, str]:
    handle = spore_handle(invocation.prompt_file)
    if handle is None:
        return {}
    if invocation.role == "codex-server":
        return {"AC_CODEX_SPORE_STARTUP": "1"}
    if invocation.role == "pi":
        return {
            "AC_PI_SPORE_HANDLE": handle,
            "AC_PI_SPORE_SESSION": str(UUID(invocation.tail[1])),
        }
    return {}


def codex_options(settings):
    return tuple(
        arg
        for k, v in settings.items()
        for arg in ("-c", f"{k}={json.dumps(v, ensure_ascii=False)}")
    )


def unix_endpoint(value, runtime_dir):
    if not value.startswith("unix:///") or not value.isprintable():
        raise ValueError("expected a local Codex endpoint: unix:///path")
    raw = value.removeprefix("unix://")
    path = Path(raw)
    if (
        raw.startswith("//")
        or raw.rsplit("/", 1)[-1] in ("", ".", "..")
        or ".." in path.parts
    ):
        raise ValueError("expected an absolute Codex socket path without traversal")
    if runtime_dir is not None and (
        not runtime_dir.is_absolute() or path.parent.resolve() != runtime_dir.resolve()
    ):
        raise ValueError(
            "Codex socket is outside the configured bellhop runtime directory"
        )


def plan(harness, model, effort, prompt, args, runtime_dir=None):
    if harness not in HOME_KEYS:
        raise ValueError("unknown harness")
    if not prompt.is_absolute() or prompt.is_symlink() or not prompt.is_file():
        raise ValueError("prompt must be an absolute path to a regular file")
    if any(
        not v.strip() or not v.isprintable() or v.startswith("-")
        for v in (model, effort)
    ):
        raise ValueError("invalid model or effort")
    tail = tuple(args)
    if harness == "antigravity":
        require_origin_ack = tail[:1] == (ORIGIN_ACK_FLAG,)
        if require_origin_ack:
            tail = tail[1:]
        if spore_handle(prompt) is None or len(tail) != 2 or tail[0] != "--" or not tail[1].strip():
            raise ValueError("expected a dispatched Antigravity role and one initial message")
        return Invocation(harness, prompt, ("--model", model, "--effort", effort), tail, require_origin_ack)
    if harness == "claude":
        if (
            len(tail) not in (4, 6)
            or tail[0] != "--session-id"
            or tail[2] != "--mcp-config"
            or not Path(tail[3]).is_absolute()
            or (len(tail) == 6 and tail[4] != "--")
        ):
            raise ValueError("expected a Claude session ID and relay from bellhop")
        UUID(tail[1])
        opts = (
            "--model",
            model,
            "--effort",
            effort,
            "--append-system-prompt-file",
            str(prompt),
        )
        return Invocation("claude", prompt, opts, tail)
    if harness == "pi":
        if (
            len(tail) not in (2, 3)
            or tail[0] != "--session-id"
            or (len(tail) == 3 and tail[2].startswith(("-", "@")))
        ):
            raise ValueError(
                "expected a Pi session ID and optional message from bellhop"
            )
        UUID(tail[1])
        provider, _, model_id = model.partition("/")
        if not provider.strip() or not model_id.strip():
            raise ValueError("expected a provider/model for Pi")
        opts = (
            "--model",
            model,
            "--thinking",
            effort,
            "--append-system-prompt",
            str(prompt),
        )
        return Invocation("pi", prompt, opts, tail)
    if len(tail) == 3 and tail[:2] == ("app-server", "--listen"):
        unix_endpoint(tail[2], runtime_dir)
        opts = codex_options({"model": model, "model_reasoning_effort": effort})
        return Invocation("codex-server", prompt, opts, tail)
    if len(tail) == 3 and tail[0] == "--remote" and not tail[2].startswith("-"):
        unix_endpoint(tail[1], runtime_dir)
        return Invocation("codex-ui", prompt, (), tail)
    raise ValueError("expected a local Codex server or remote UI command from bellhop")
